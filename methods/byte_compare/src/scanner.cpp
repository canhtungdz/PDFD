#include "dedup.hpp"
#include <algorithm>
#include <stdexcept>

namespace byte_compare {
namespace {
bool valid_utf8(const std::string& text) {
    for (std::size_t i = 0; i < text.size();) {
        auto lead = static_cast<unsigned char>(text[i++]);
        if (lead < 0x80) continue;
        unsigned code = 0, minimum = 0;
        std::size_t remaining = 0;
        if ((lead & 0xe0) == 0xc0) { code = lead & 0x1f; minimum = 0x80; remaining = 1; }
        else if ((lead & 0xf0) == 0xe0) { code = lead & 0x0f; minimum = 0x800; remaining = 2; }
        else if ((lead & 0xf8) == 0xf0) { code = lead & 0x07; minimum = 0x10000; remaining = 3; }
        else return false;
        if (remaining > text.size() - i) return false;
        while (remaining--) {
            auto next = static_cast<unsigned char>(text[i++]);
            if ((next & 0xc0) != 0x80) return false;
            code = (code << 6) | (next & 0x3f);
        }
        if (code < minimum || code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) return false;
    }
    return true;
}
}
std::vector<File> scan(const fs::path& root) {
    std::vector<File> files;
    // Default options propagate permission errors and do not follow directory symlinks.
    for (const auto& entry : fs::recursive_directory_iterator(root)) {
        const auto type = entry.symlink_status();
        if (fs::is_symlink(type) || !fs::is_regular_file(type)) continue;
        File file;
        file.path = entry.path();
        file.relative = file.path.lexically_relative(root).generic_u8string();
        // POSIX permits arbitrary filename bytes; JSON Contract v1.0 requires UTF-8.
        // Reject rather than replace bytes and accidentally merge distinct paths.
        if (!valid_utf8(file.relative))
            throw std::runtime_error("File path is not valid UTF-8 and cannot be represented in JSON");
        if (::lstat(file.path.c_str(), &file.snapshot) != 0 || !S_ISREG(file.snapshot.st_mode) || file.snapshot.st_size < 0)
            throw std::runtime_error("Cannot snapshot regular file: " + file.relative);
        // Check singleton-size files too: unreadable input must never look like success.
        Reader readable(file);
        files.push_back(std::move(file));
    }
    std::sort(files.begin(), files.end(), [](const File& a, const File& b) { return a.relative < b.relative; });
    return files;
}
void validate_dataset(const fs::path& root, const std::vector<File>& files) {
    const auto current = scan(root);
    if (current.size() != files.size()) throw std::runtime_error("Dataset inventory changed during processing");
    for (std::size_t i = 0; i < files.size(); ++i)
        if (current[i].relative != files[i].relative || !same_snapshot(current[i].snapshot, files[i].snapshot))
            throw std::runtime_error("Dataset changed: " + files[i].relative);
}
} // namespace byte_compare
