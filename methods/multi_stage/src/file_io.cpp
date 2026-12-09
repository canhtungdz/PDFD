#include "dedup.hpp"
#include "parallel.hpp"

#include <algorithm>
#include <cerrno>
#include <fcntl.h>
#include <stdexcept>
#include <system_error>
#include <unistd.h>

namespace multi_stage {
namespace {
std::runtime_error io_error(const std::string& operation, const fs::path& path) {
    const int error = errno;
    return std::runtime_error(operation + " '" + path.u8string() + "': " + std::error_code(error, std::generic_category()).message());
}

bool same_time(const timespec& left, const timespec& right) {
    return left.tv_sec == right.tv_sec && left.tv_nsec == right.tv_nsec;
}

// POSIX permits non-UTF-8 names; fail explicitly instead of producing invalid UTF-8 JSON.
bool valid_utf8(const std::string& text) {
    for (std::size_t index = 0; index < text.size();) {
        const auto lead = static_cast<unsigned char>(text[index++]);
        if (lead < 0x80) continue;
        int continuation = 0;
        std::uint32_t codepoint = 0;
        std::uint32_t minimum = 0;
        if (lead >= 0xc2 && lead <= 0xdf) { continuation = 1; codepoint = lead & 0x1f; minimum = 0x80; }
        else if (lead >= 0xe0 && lead <= 0xef) { continuation = 2; codepoint = lead & 0x0f; minimum = 0x800; }
        else if (lead >= 0xf0 && lead <= 0xf4) { continuation = 3; codepoint = lead & 0x07; minimum = 0x10000; }
        else return false;
        for (int part = 0; part < continuation; ++part) {
            if (index == text.size()) return false;
            const auto next = static_cast<unsigned char>(text[index++]);
            if ((next & 0xc0) != 0x80) return false;
            codepoint = (codepoint << 6) | (next & 0x3f);
        }
        if (codepoint < minimum || codepoint > 0x10ffff || (codepoint >= 0xd800 && codepoint <= 0xdfff)) return false;
    }
    return true;
}
}  // namespace

bool same_snapshot(const struct stat& left, const struct stat& right) {
#ifdef __APPLE__
    const bool timestamps = same_time(left.st_mtimespec, right.st_mtimespec) && same_time(left.st_ctimespec, right.st_ctimespec);
#else
    const bool timestamps = same_time(left.st_mtim, right.st_mtim) && same_time(left.st_ctim, right.st_ctim);
#endif
    return S_ISREG(right.st_mode) && left.st_dev == right.st_dev && left.st_ino == right.st_ino &&
           left.st_size == right.st_size && left.st_mode == right.st_mode && timestamps;
}

std::vector<File> scan_files(const fs::path& root) {
    std::vector<File> files;
    // Default iterator options do not follow directory symlinks or skip permission errors.
    for (const auto& entry : fs::recursive_directory_iterator(root)) {
        struct stat snapshot {};
        if (::lstat(entry.path().c_str(), &snapshot) != 0) throw io_error("Cannot stat", entry.path());
        if (!S_ISREG(snapshot.st_mode)) continue;
        if (snapshot.st_size < 0) throw std::runtime_error("Invalid file size: " + entry.path().u8string());
        const auto relative = entry.path().lexically_relative(root).generic_u8string();
        if (!valid_utf8(relative)) throw std::runtime_error("File path is not valid UTF-8");
        files.push_back({entry.path(), relative, snapshot});
    }
    std::sort(files.begin(), files.end(), [](const File& a, const File& b) { return a.relative < b.relative; });
    return files;
}

Reader::Reader(const File& file) : file_(file) {
    // NONBLOCK also prevents hanging if a file is replaced with a FIFO before open.
    fd_ = ::open(file.path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd_ < 0) throw io_error("Cannot open", file.path);
    try { validate(); }
    catch (...) { ::close(fd_); fd_ = -1; throw; }
}

Reader::~Reader() { if (fd_ >= 0) ::close(fd_); }

void Reader::validate() const {
    struct stat current {};
    if (::fstat(fd_, &current) != 0) throw io_error("Cannot fstat", file_.path);
    if (!same_snapshot(file_.snapshot, current)) throw std::runtime_error("File changed: " + file_.relative);
    if (::lstat(file_.path.c_str(), &current) != 0) throw io_error("Cannot stat", file_.path);
    if (!same_snapshot(file_.snapshot, current)) throw std::runtime_error("File changed or replaced: " + file_.relative);
}

void Reader::read_exact(unsigned char* buffer, std::size_t count, std::uint64_t offset) {
    if (offset > file_.size() || count > file_.size() - offset) throw std::runtime_error("Read outside file snapshot");
    std::size_t done = 0;
    while (done < count) {
        const auto received = ::pread(fd_, buffer + done, count - done, static_cast<off_t>(offset + done));
        if (received < 0) {
            if (errno == EINTR) continue;
            throw io_error("Cannot read", file_.path);
        }
        if (received == 0) throw std::runtime_error("Unexpected end of file (file changed): " + file_.relative);
        done += static_cast<std::size_t>(received);
    }
}

void check_readable(const std::vector<File>& files, int threads, int& actual) {
    parallel_items(files.size(), threads, actual, [&](std::size_t index) { Reader reader(files[index]); });
}

void validate_dataset(const fs::path& root, const std::vector<File>& original) {
    const auto current = scan_files(root);
    if (current.size() != original.size()) throw std::runtime_error("Dataset changed: file count differs");
    for (std::size_t index = 0; index < original.size(); ++index) {
        if (original[index].relative != current[index].relative || !same_snapshot(original[index].snapshot, current[index].snapshot)) {
            throw std::runtime_error("Dataset changed: " + original[index].relative);
        }
    }
}

void validate_output(const Options& options, const std::vector<File>& files) {
    if (options.output == "-") return;
    const auto target = fs::weakly_canonical(options.output);
    auto input_part = options.input.begin();
    auto output_part = target.begin();
    while (input_part != options.input.end() && output_part != target.end() && *input_part == *output_part) {
        ++input_part;
        ++output_part;
    }
    if (input_part == options.input.end()) throw std::runtime_error("--output must be outside --input");
    struct stat output_stat {};
    if (::lstat(options.output.c_str(), &output_stat) == 0) {
        if (!S_ISREG(output_stat.st_mode)) throw std::runtime_error("--output must be a regular file path, not a directory or symlink");
        for (const auto& file : files) {
            if (file.snapshot.st_dev == output_stat.st_dev && file.snapshot.st_ino == output_stat.st_ino) {
                throw std::runtime_error("--output is a hardlink to an input file");
            }
        }
    } else if (errno != ENOENT) throw io_error("Cannot inspect output", options.output);
}
}  // namespace multi_stage
