#include "dedup.hpp"
#include <algorithm>

namespace byte_compare {
bool equal_bytes(const File& a, const File& b, Metrics& metrics) {
    Reader left(a), right(b);
    if (a.size() != b.size()) return false;
    std::array<unsigned char, buffer_size> x {}, y {};
    bool equal = true;
    for (std::uint64_t offset = 0; offset < a.size();) {
        auto length = static_cast<std::size_t>(std::min<std::uint64_t>(x.size(), a.size() - offset));
        left.read(x.data(), length, offset);
        right.read(y.data(), length, offset);
        metrics.verify_bytes += 2 * length;
        if (!std::equal(x.begin(), x.begin() + length, y.begin())) { equal = false; break; }
        offset += length;
    }
    left.validate(); right.validate();
    return equal;
}
std::vector<Group> verify_candidates(const std::vector<File>& files, const std::vector<Group>& candidates, Metrics& metrics) {
    std::vector<Group> duplicates;
    for (const auto& candidate : candidates) {
        std::vector<Group> classes;
        for (auto index : candidate) {
            bool placed = false;
            for (auto& group : classes) {
                if (equal_bytes(files[group.front()], files[index], metrics)) {
                    group.push_back(index); placed = true; break;
                }
            }
            if (!placed) classes.push_back({index});
        }
        for (auto& group : classes) if (group.size() >= 2) {
            std::sort(group.begin(), group.end());
            duplicates.push_back(std::move(group));
        }
    }
    std::sort(duplicates.begin(), duplicates.end(), [](const Group& a, const Group& b) { return a.front() < b.front(); });
    return duplicates;
}
} // namespace byte_compare
