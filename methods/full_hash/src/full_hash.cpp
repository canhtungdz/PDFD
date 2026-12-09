#include "digest.hpp"
#include <algorithm>

namespace full_hash {
Digest hash_entire_file(const File& file, Sha256& hash, std::array<unsigned char, buffer_size>& buffer) {
    Reader reader(file);
    hash.reset();
    for (std::uint64_t offset = 0; offset < file.size();) {
        auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), file.size() - offset));
        reader.read(buffer.data(), length, offset);
        hash.update(buffer.data(), length);
        offset += length;
    }
    reader.validate();
    return hash.finish(); // SHA-256 of all file bytes, including SHA256(empty).
}
Digest hash_entire_file(const File& file) {
    Sha256 hash;
    std::array<unsigned char, buffer_size> buffer;
    return hash_entire_file(file, hash, buffer);
}
} // namespace full_hash
