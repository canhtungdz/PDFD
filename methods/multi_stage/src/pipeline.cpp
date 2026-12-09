#include "dedup.hpp"
#include "parallel.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <map>
#include <memory>
#include <optional>
#include <openssl/evp.h>
#include <stdexcept>

namespace multi_stage {
namespace {
using Clock = std::chrono::steady_clock;
using Digest = std::array<unsigned char, 32>;

double elapsed(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

std::size_t file_count(const Groups& groups) {
    std::size_t count = 0;
    for (const auto& group : groups) count += group.size();
    return count;
}

Digest hash_range(const File& file, std::uint64_t offset, std::uint64_t length) {
    Reader reader(file);
    thread_local const std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> context(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!context || EVP_DigestInit_ex(context.get(), EVP_sha256(), nullptr) != 1) {
        throw std::runtime_error("Cannot initialize SHA-256 for " + file.relative);
    }
    thread_local std::array<unsigned char, buffer_bytes> buffer;
    std::uint64_t done = 0;
    while (done < length) {
        const auto count = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), length - done));
        reader.read_exact(buffer.data(), count, offset + done);
        if (EVP_DigestUpdate(context.get(), buffer.data(), count) != 1) {
            throw std::runtime_error("SHA-256 update failed for " + file.relative);
        }
        done += count;
    }
    Digest digest {};
    unsigned int digest_size = 0;
    if (EVP_DigestFinal_ex(context.get(), digest.data(), &digest_size) != 1 || digest_size != digest.size()) {
        throw std::runtime_error("SHA-256 finalization failed for " + file.relative);
    }
    reader.validate();
    return digest;
}

enum class HashPart { first, last, full };

Groups filter_hash(const std::vector<File>& files, const Groups& candidates, HashPart part,
                   int threads, int& actual, Stage& metrics, std::uint64_t sample_size, std::vector<std::optional<Digest>>& full_cache) {
    const auto started = Clock::now();
    Group work;
    work.reserve(file_count(candidates));
    for (const auto& group : candidates) work.insert(work.end(), group.begin(), group.end());
    metrics.input_files = work.size();
    std::vector<Digest> digests(work.size());
    std::vector<std::uint64_t> read_counts(work.size());
    std::uint64_t budget = 0;
    for (auto i : work) {
        const auto length = part == HashPart::full ? files[i].size() : std::min(sample_size, files[i].size());
        if (!(length == files[i].size() && full_cache[i]))
            budget = std::min<std::uint64_t>(1024 * 1024, budget + std::min<std::uint64_t>(length, 1024 * 1024));
    }
    parallel_items(work.size(), budget < 1024 * 1024 ? 1 : threads, actual, [&](std::size_t index) {
        const auto& file = files[work[index]];
        const auto length = part == HashPart::full ? file.size() : std::min(sample_size, file.size());
        const auto offset = part == HashPart::last ? file.size() - length : 0;
        // Reuse only an exact full-file range (including the empty file).
        // Distinct work indices refer to distinct files within each stage.
        if (length == file.size() && full_cache[work[index]]) {
            digests[index] = *full_cache[work[index]];
        } else {
            digests[index] = hash_range(file, offset, length);
            read_counts[index] = length;
            if (length == file.size()) full_cache[work[index]] = digests[index];
        }
    });

    Groups filtered;
    std::size_t cursor = 0;
    // Refine each existing group separately: never merge different sizes or prefixes.
    for (const auto& group : candidates) {
        std::map<Digest, Group> buckets;
        for (const auto index : group) buckets[digests[cursor++]].push_back(index);
        for (auto& entry : buckets) {
            if (entry.second.size() >= 2) filtered.push_back(std::move(entry.second));
        }
    }
    for (const auto count : read_counts) metrics.bytes_read += count;
    metrics.surviving_files = file_count(filtered);
    metrics.candidate_groups = filtered.size();
    metrics.milliseconds = elapsed(started);
    return filtered;
}

bool equal_bytes(const File& left, const File& right, std::uint64_t& bytes_read) {
    Reader a(left);
    Reader b(right);
    if (left.size() != right.size()) return false;
    const auto capacity = static_cast<std::size_t>(std::min<std::uint64_t>(buffer_bytes, left.size()));
    std::vector<unsigned char> left_buffer(capacity), right_buffer(capacity);
    bool equal = true;
    for (std::uint64_t offset = 0; offset < left.size();) {
        const auto count = static_cast<std::size_t>(std::min<std::uint64_t>(capacity, left.size() - offset));
        a.read_exact(left_buffer.data(), count, offset);
        b.read_exact(right_buffer.data(), count, offset);
        bytes_read += static_cast<std::uint64_t>(count) * 2;
        if (std::memcmp(left_buffer.data(), right_buffer.data(), count) != 0) { equal = false; break; }
        offset += count;
    }
    a.validate();
    b.validate();
    return equal;
}
}  // namespace

Verification verify_groups(const std::vector<File>& files, const Groups& candidates, int threads) {
    Verification result;
    struct LocalResult { Groups groups; std::uint64_t bytes = 0; std::uint64_t comparisons = 0; };
    std::vector<LocalResult> local(candidates.size());
    parallel_items(candidates.size(), threads, result.threads_actual, [&](std::size_t index) {
        auto& output = local[index];
        // Hash equality only produces candidates. A collision may split a bucket into
        // several byte-equivalence classes, each with its own representative.
        for (const auto file : candidates[index]) {
            bool found = false;
            for (auto& group : output.groups) {
                ++output.comparisons;
                if (equal_bytes(files[group.front()], files[file], output.bytes)) {
                    group.push_back(file);
                    found = true;
                    break;
                }
            }
            if (!found) output.groups.push_back({file});
        }
    });
    for (auto& item : local) {
        result.bytes_read += item.bytes;
        result.comparisons += item.comparisons;
        for (auto& group : item.groups) {
            if (group.size() >= 2) {
                std::sort(group.begin(), group.end());
                result.groups.push_back(std::move(group));
            }
        }
    }
    std::sort(result.groups.begin(), result.groups.end(), [](const Group& a, const Group& b) { return a.front() < b.front(); });
    return result;
}

Result detect(const Options& options) {
    const auto started = Clock::now();
    Result result;
    result.sample_size = options.sample_size;
    omp_set_dynamic(0);
    const auto scan_started = Clock::now();
    result.files = scan_files(options.input);
    validate_output(options, result.files);
    // Probe all regular files, including unique-size files and empty files.
    check_readable(result.files, options.threads, result.threads_actual);
    result.scan_ms = elapsed(scan_started);

    const auto size_started = Clock::now();
    std::map<std::uint64_t, Group> sizes;
    for (std::size_t index = 0; index < result.files.size(); ++index) sizes[result.files[index].size()].push_back(index);
    Groups candidates;
    for (auto& entry : sizes) if (entry.second.size() >= 2) candidates.push_back(std::move(entry.second));
    result.stages.push_back({"size", result.files.size(), file_count(candidates), candidates.size(), 0, elapsed(size_started)});

    std::vector<std::optional<Digest>> full_cache(result.files.size());
    for (const auto part : {HashPart::first, HashPart::last, HashPart::full}) {
        Stage stage;
        stage.name = part == HashPart::first ? "first_64k" : part == HashPart::last ? "last_64k" : "full_sha256";
        if (options.sample_size != sample_bytes && part != HashPart::full)
            stage.name = part == HashPart::first ? "first_sample" : "last_sample";
        candidates = filter_hash(result.files, candidates, part, options.threads, result.threads_actual, stage, options.sample_size, full_cache);
        result.bytes_read += stage.bytes_read;
        result.stages.push_back(stage);
    }

    const auto verify_started = Clock::now();
    auto verified = verify_groups(result.files, candidates, options.threads);
    result.threads_actual = std::max(result.threads_actual, verified.threads_actual);
    result.comparisons = verified.comparisons;
    result.bytes_read += verified.bytes_read;
    result.stages.push_back({"verify_bytes", file_count(candidates), file_count(verified.groups), verified.groups.size(), verified.bytes_read, elapsed(verify_started)});
    result.duplicates = std::move(verified.groups);

    const auto validation_started = Clock::now();
    validate_dataset(options.input, result.files);
    result.validation_ms = elapsed(validation_started);
    result.processing_ms = elapsed(started);
    return result;
}
}  // namespace multi_stage
