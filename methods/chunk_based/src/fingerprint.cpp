#include "digest.hpp"

namespace chunk {
Digest fingerprint(std::uint64_t size, std::uint64_t chunk_size, const std::vector<Digest>& hashes) {
    if (!chunk_size || hashes.size() != size / chunk_size + (size % chunk_size != 0))
        throw std::runtime_error("Inconsistent fingerprint dimensions");
    Sha256 hash;
    hash.update(domain, sizeof(domain) - 1);
    for (std::uint64_t value : {size, chunk_size, static_cast<std::uint64_t>(hashes.size())}) {
        std::array<unsigned char, 8> encoded {};
        for (int i = 7; i >= 0; --i) { encoded[i] = static_cast<unsigned char>(value & 255); value >>= 8; }
        hash.update(encoded.data(), encoded.size());
    }
    for (const auto& digest : hashes) hash.update(digest.data(), digest.size());
    return hash.finish();
}
} // namespace chunk
