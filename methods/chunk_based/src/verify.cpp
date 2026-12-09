#include "chunk.hpp"
#include <algorithm>
#include <exception>
#include <omp.h>

namespace chunk {
bool equal_bytes(const File& a, const File& b, Metrics& metrics) {
    Reader left(a), right(b);
    if (a.size() != b.size()) return false;
    thread_local std::array<unsigned char, buffer_size> x, y;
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
static std::vector<Group> verify_serial(const std::vector<File>& files, const std::vector<Group>& candidates, Metrics& metrics) {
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
std::vector<Group> verify_candidates(const std::vector<File>& files, const std::vector<Group>& candidates, Metrics& metrics, int threads) {
    std::uint64_t budget = 0;
    for (const auto& group : candidates) for (auto i : group)
        budget = std::min<std::uint64_t>(1024 * 1024, budget + std::min<std::uint64_t>(files[i].size(), 1024 * 1024));
    if (threads <= 1 || candidates.size() < 2 || budget < 1024 * 1024)
        return verify_serial(files, candidates, metrics);
    const int workers = static_cast<int>(std::min<std::size_t>(threads, candidates.size()));
    std::vector<std::vector<Group>> groups(candidates.size());
    std::vector<Metrics> counters(candidates.size());
    std::vector<std::exception_ptr> errors(candidates.size());
    int actual = 1;
    #pragma omp parallel num_threads(workers)
    {
        #pragma omp single
        actual = omp_get_num_threads();
        #pragma omp for schedule(dynamic, 1)
        for (std::size_t i = 0; i < candidates.size(); ++i) {
            try { groups[i] = verify_serial(files, {candidates[i]}, counters[i]); }
            catch (...) { errors[i] = std::current_exception(); }
        }
    }
    std::vector<Group> output;
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (errors[i]) std::rethrow_exception(errors[i]);
        metrics.verify_bytes += counters[i].verify_bytes;
        for (auto& group : groups[i]) output.push_back(std::move(group));
    }
    metrics.verify_threads_actual = std::max(metrics.verify_threads_actual, actual);
    std::sort(output.begin(), output.end(), [](const Group& a, const Group& b) { return a.front() < b.front(); });
    return output;
}
} // namespace chunk
