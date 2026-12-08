#include "full_hash.hpp"
#include <openssl/evp.h>
#include <omp.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <exception>
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>
#include <map>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <utility>

namespace full_hash {
namespace {
using Clock = std::chrono::steady_clock;
double elapsed(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}
[[noreturn]] void fail(const std::string& action, const fs::path& path) {
    throw std::runtime_error(action + ": " + path.u8string());
}

// Linux filenames may contain invalid UTF-8; reject rather than corrupt JSON paths.
bool valid_utf8(const std::string& value) {
    std::size_t i = 0;
    while (i < value.size()) {
        const auto c = static_cast<unsigned char>(value[i++]);
        if (c < 0x80) continue;
        unsigned count = 0;
        std::uint32_t code = 0;
        if (c >= 0xc2 && c <= 0xdf) { count = 1; code = c & 0x1fU; }
        else if (c >= 0xe0 && c <= 0xef) { count = 2; code = c & 0x0fU; }
        else if (c >= 0xf0 && c <= 0xf4) { count = 3; code = c & 0x07U; }
        else return false;
        if (i + count > value.size()) return false;
        for (unsigned j = 0; j < count; ++j) {
            const auto next = static_cast<unsigned char>(value[i++]);
            if ((next & 0xc0U) != 0x80U) return false;
            code = (code << 6U) | (next & 0x3fU);
        }
        if ((count == 2 && code < 0x800) || (count == 3 && code < 0x10000) ||
                code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) return false;
    }
    return true;
}
std::string quoted(const std::string& value) {
    if (!valid_utf8(value)) throw std::runtime_error("Path is not valid UTF-8");
    std::ostringstream out;
    out << '"';
    constexpr char digits[] = "0123456789abcdef";
    for (const unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << static_cast<char>(c);
        else if (c < 0x20) out << "\\u00" << digits[c >> 4U] << digits[c & 0x0fU];
        else out << static_cast<char>(c);
    }
    out << '"';
    return out.str();
}
void unchanged(const File& file) {
    const auto state = fs::symlink_status(file.path);
    if (!fs::is_regular_file(state) || fs::file_size(file.path) != file.size ||
            fs::last_write_time(file.path) != file.modified)
        fail("File changed during processing", file.path);
}
std::ifstream open_file(const File& file) {
    unchanged(file);
    std::ifstream stream(file.path, std::ios::binary);
    if (!stream) fail("Cannot open file for reading", file.path);
    return stream;
}
std::size_t read_block(std::ifstream& stream, std::vector<char>& buffer, const File& file) {
    stream.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
    if (stream.bad() || (stream.fail() && !stream.eof())) fail("Read error", file.path);
    return static_cast<std::size_t>(stream.gcount());
}
bool equal_bytes(const File& a, const File& b, Metrics& metrics) {
    auto left = open_file(a);
    auto right = open_file(b);
    std::vector<char> x(buffer_size), y(buffer_size);
    std::uintmax_t total = 0;
    bool same = true;
    ++metrics.comparisons;
    while (true) {
        const auto nx = read_block(left, x, a);
        const auto ny = read_block(right, y, b);
        metrics.verify_bytes += nx + ny;
        total += nx;
        if (nx != ny || !std::equal(x.begin(), x.begin() + static_cast<std::ptrdiff_t>(nx), y.begin())) {
            same = false;
            break;
        }
        if (nx == 0) break;
    }
    unchanged(a);
    unchanged(b);
    if (same && total != a.size) fail("Incomplete read", a.path);
    return same;
}
bool inside(const fs::path& child, const fs::path& parent) {
    auto c = child.begin();
    for (auto p = parent.begin(); p != parent.end(); ++p, ++c)
        if (c == child.end() || *c != *p) return false;
    return true;
}
void check_output(const Options& options, const std::vector<File>& files) {
    const auto status = fs::symlink_status(options.output);
    if (fs::is_symlink(status)) fail("Output must not be a symlink", options.output);
    const auto target = fs::weakly_canonical(options.output);
    if (inside(target, options.input)) fail("Output must be outside input directory", target);
    if (fs::exists(status)) {
        if (!fs::is_regular_file(status)) fail("Output is not a regular file", target);
        for (const auto& file : files)
            if (fs::equivalent(target, file.path)) fail("Output aliases an input file", target);
    }
}
} // namespace

std::vector<File> scan(const fs::path& root) {
    std::vector<File> files;
    // Do not silently skip unreadable directories. Do not follow directory symlinks.
    for (const auto& entry : fs::recursive_directory_iterator(root)) {
        if (!fs::is_regular_file(entry.symlink_status())) continue;
        File file{entry.path(), entry.path().lexically_relative(root).generic_u8string(),
                  entry.file_size(), entry.last_write_time()};
        if (!valid_utf8(file.relative)) fail("Filename is not valid UTF-8", file.path);
        // Even a unique-size file must be readable, but need not be hashed.
        auto stream = open_file(file);
        files.push_back(std::move(file));
    }
    std::sort(files.begin(), files.end(), [](const File& a, const File& b) { return a.relative < b.relative; });
    return files;
}
Digest hash_file(const File& file) {
    auto stream = open_file(file);
    using Context = std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)>;
    Context context(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!context || EVP_DigestInit_ex(context.get(), EVP_sha256(), nullptr) != 1)
        fail("SHA-256 initialization failed", file.path);
    std::vector<char> buffer(buffer_size);
    std::uintmax_t total = 0;
    while (true) {
        const auto count = read_block(stream, buffer, file);
        if (count == 0) break;
        if (EVP_DigestUpdate(context.get(), buffer.data(), count) != 1) fail("SHA-256 update failed", file.path);
        total += count;
    }
    unchanged(file);
    if (total != file.size) fail("Incomplete read", file.path);
    Digest digest{};
    unsigned int length = 0;
    if (EVP_DigestFinal_ex(context.get(), digest.data(), &length) != 1 || length != digest.size())
        fail("SHA-256 finalization failed", file.path);
    return digest;
}
std::string hex_digest(const Digest& digest) {
    std::ostringstream out;
    for (const auto byte : digest) out << std::hex << std::setfill('0') << std::setw(2) << static_cast<unsigned>(byte);
    return out.str();
}
std::vector<Group> verify_candidates(const std::vector<HashedFile>& files, Metrics& metrics) {
    using Key = std::pair<std::uintmax_t, Digest>;
    std::map<Key, std::vector<const File*>> buckets;
    for (const auto& item : files) buckets[{item.file.size, item.digest}].push_back(&item.file);
    std::vector<Group> groups;
    for (const auto& bucket : buckets) {
        if (bucket.second.size() < 2) continue;
        std::vector<std::vector<const File*>> classes;
        for (const auto* file : bucket.second) {
            bool found = false;
            for (auto& members : classes) {
                if (equal_bytes(*members.front(), *file, metrics)) {
                    members.push_back(file);
                    found = true;
                    break;
                }
            }
            if (!found) classes.push_back({file});
        }
        for (const auto& members : classes) {
            if (members.size() < 2) continue;
            Group group{members.front()->size, {}};
            for (const auto* file : members) group.files.push_back(file->relative);
            std::sort(group.files.begin(), group.files.end());
            groups.push_back(std::move(group));
        }
    }
    std::sort(groups.begin(), groups.end(), [](const Group& a, const Group& b) {
        return a.files.front() < b.files.front();
    });
    return groups;
}
Result detect(Options& options) {
    const auto start = Clock::now();
    if (options.threads < 1 || (options.schedule != "static" && options.schedule != "dynamic"))
        throw std::runtime_error("Invalid threads or schedule");
    options.input = fs::canonical(options.input);
    options.output = fs::absolute(options.output).lexically_normal();
    if (!fs::is_directory(options.input)) fail("Input must be a directory", options.input);
    check_output(options, {});
    auto phase = Clock::now();
    const auto files = scan(options.input);
    check_output(options, files);
    Result result;
    result.metrics.scanned = files.size();
    std::map<std::uintmax_t, std::vector<std::size_t>> sizes;
    for (std::size_t i = 0; i < files.size(); ++i) sizes[files[i].size].push_back(i);
    std::vector<HashedFile> candidates;
    for (const auto& bucket : sizes) {
        if (bucket.second.size() < 2) continue;
        for (const auto i : bucket.second) {
            candidates.push_back({files[i], {}});
            result.metrics.hash_bytes += files[i].size;
        }
    }
    result.metrics.hashed = candidates.size();
    result.metrics.scan_ms = elapsed(phase);
    phase = Clock::now();
    if (candidates.size() > static_cast<std::size_t>(std::numeric_limits<std::ptrdiff_t>::max()))
        throw std::runtime_error("Too many candidate files");
    const auto count = static_cast<std::ptrdiff_t>(candidates.size());
    std::vector<std::exception_ptr> errors(candidates.size());
    int actual = 1;
    omp_set_dynamic(0);
    omp_set_schedule(options.schedule == "static" ? omp_sched_static : omp_sched_dynamic,
                     options.schedule == "static" ? 0 : 1);
    if (count != 0) {
        const int requested = options.threads;
        #pragma omp parallel num_threads(requested) default(none) shared(candidates, errors, actual, count)
        {
            #pragma omp single
            actual = omp_get_num_threads();
            #pragma omp for schedule(runtime)
            for (std::ptrdiff_t i = 0; i < count; ++i) {
                const auto index = static_cast<std::size_t>(i);
                try { candidates[index].digest = hash_file(candidates[index].file); }
                catch (...) { errors[index] = std::current_exception(); }
            }
        }
    }
    for (const auto& error : errors) if (error) std::rethrow_exception(error);
    result.metrics.threads_actual = actual;
    result.metrics.hash_ms = elapsed(phase);
    phase = Clock::now();
    result.groups = verify_candidates(candidates, result.metrics);
    result.metrics.verify_ms = elapsed(phase);
    phase = Clock::now();
    const auto after = scan(options.input);
    if (files.size() != after.size()) throw std::runtime_error("Input file set changed during processing");
    for (std::size_t i = 0; i < files.size(); ++i)
        if (files[i].relative != after[i].relative || files[i].size != after[i].size ||
                files[i].modified != after[i].modified) fail("Input changed during processing", files[i].path);
    result.metrics.stability_ms = elapsed(phase);
    result.metrics.detect_ms = elapsed(start);
    result.snapshot = files;
    return result;
}
void write_result(const Options& options, const Result& result) {
    check_output(options, result.snapshot);
    fs::create_directories(options.output.parent_path());
    const auto& m = result.metrics;
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << "{\n  \"schema_version\": \"1.0\",\n  \"method\": \"full_hash\",\n"
        << "  \"threads\": " << options.threads << ",\n  \"duplicate_groups\": [";
    for (std::size_t i = 0; i < result.groups.size(); ++i) {
        const auto& group = result.groups[i];
        out << (i == 0 ? "\n" : ",\n") << "    {\"size_bytes\": " << group.size << ", \"files\": [";
        for (std::size_t j = 0; j < group.files.size(); ++j) {
            if (j != 0) out << ", ";
            out << quoted(group.files[j]);
        }
        out << "]}";
    }
    out << "\n  ],\n  \"errors\": [],\n  \"metrics\": {\n"
        << "    \"schedule\": " << quoted(options.schedule) << ",\n"
        << "    \"threads_actual\": " << m.threads_actual << ",\n"
        << "    \"buffer_size_bytes\": " << buffer_size << ",\n"
        << "    \"files_scanned\": " << m.scanned << ",\n"
        << "    \"files_hashed\": " << m.hashed << ",\n"
        << "    \"hash_bytes_read\": " << m.hash_bytes << ",\n"
        << "    \"verify_bytes_read\": " << m.verify_bytes << ",\n"
        << "    \"byte_comparisons\": " << m.comparisons << ",\n"
        << "    \"scan_ms\": " << m.scan_ms << ",\n"
        << "    \"hash_ms\": " << m.hash_ms << ",\n"
        << "    \"verify_ms\": " << m.verify_ms << ",\n"
        << "    \"stability_ms\": " << m.stability_ms << ",\n"
        << "    \"detect_ms\": " << m.detect_ms << "\n  }\n}\n";
    const auto text = out.str();
    fs::path temp;
    std::FILE* stream = nullptr;
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        temp = options.output;
        temp += ".tmp." + std::to_string(Clock::now().time_since_epoch().count()) + "." + std::to_string(attempt);
#ifdef _WIN32
        stream = _wfopen(temp.c_str(), L"wbx");
#else
        stream = std::fopen(temp.c_str(), "wbx");
#endif
        if (stream != nullptr) break;
    }
    if (stream == nullptr) fail("Cannot create output temporary file", options.output);
    try {
        const auto written = std::fwrite(text.data(), 1, text.size(), stream);
        const int flushed = std::fflush(stream);
        const int closed = std::fclose(stream);
        stream = nullptr;
        if (written != text.size() || flushed != 0 || closed != 0) fail("Cannot write output", options.output);
        check_output(options, {});
        fs::rename(temp, options.output);
    } catch (...) {
        if (stream != nullptr) std::fclose(stream);
        std::error_code ignored;
        fs::remove(temp, ignored);
        throw;
    }
}
} // namespace full_hash
