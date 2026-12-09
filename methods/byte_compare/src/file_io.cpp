#include "dedup.hpp"
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <stdexcept>
#include <unistd.h>

namespace byte_compare {
bool same_snapshot(const struct stat& a, const struct stat& b) {
#ifdef __APPLE__
    const auto am = a.st_mtimespec, bm = b.st_mtimespec, ac = a.st_ctimespec, bc = b.st_ctimespec;
#else
    const auto am = a.st_mtim, bm = b.st_mtim, ac = a.st_ctim, bc = b.st_ctim;
#endif
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino && a.st_mode == b.st_mode &&
        a.st_size == b.st_size && am.tv_sec == bm.tv_sec && am.tv_nsec == bm.tv_nsec &&
        ac.tv_sec == bc.tv_sec && ac.tv_nsec == bc.tv_nsec;
}
Reader::Reader(const File& file) : file_(file) {
    fd_ = ::open(file.path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd_ < 0) throw std::runtime_error("Cannot open " + file.relative + ": " + std::strerror(errno));
    try { validate(); } catch (...) { ::close(fd_); fd_ = -1; throw; }
}
Reader::~Reader() { if (fd_ >= 0) ::close(fd_); }
void Reader::validate() const {
    struct stat current {};
    if (::fstat(fd_, &current) != 0 || !S_ISREG(current.st_mode) || !same_snapshot(file_.snapshot, current))
        throw std::runtime_error("File changed or cannot stat: " + file_.relative);
}
void Reader::read(unsigned char* data, std::size_t size, std::uint64_t offset) const {
    while (size) {
        auto count = ::pread(fd_, data, size, static_cast<off_t>(offset));
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) throw std::runtime_error("Read failed or unexpected EOF: " + file_.relative);
        data += count;
        size -= static_cast<std::size_t>(count);
        offset += static_cast<std::uint64_t>(count);
    }
}
} // namespace byte_compare
