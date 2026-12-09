#include "dedup.hpp"
#include <algorithm>
#include <atomic>
#include <exception>
#include <memory>
#include <omp.h>

namespace byte_compare {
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
// One persistent team compares a file against read-only class representatives.
// Only the single section changes classes, after all readers have reached a barrier.
std::vector<Group> verify_bucket_parallel(const std::vector<File>& files, const Group& candidate, Metrics& metrics, int threads) {
    if (threads <= 1 || candidate.size() < 64) return verify_candidates(files, {candidate}, metrics);
    const int workers = static_cast<int>(std::min<std::size_t>(threads, candidate.size()));
    std::vector<Group> classes;
    classes.reserve(candidate.size());
    std::vector<std::exception_ptr> errors(workers);
    std::vector<std::uint64_t> bytes(workers);
    std::unique_ptr<Reader> right;
    std::atomic<std::size_t> match;
    bool failed = false;
    #pragma omp parallel num_threads(workers)
    {
        const int tid = omp_get_thread_num();
        std::array<unsigned char, buffer_size> x, y;
        #pragma omp single
        metrics.threads_actual = std::max(metrics.threads_actual, omp_get_num_threads());
        for (auto index : candidate) {
            #pragma omp single
            {
                match.store(classes.size(), std::memory_order_relaxed);
                if (!failed) try { right = std::make_unique<Reader>(files[index]); }
                catch (...) { errors[0] = std::current_exception(); failed = true; }
            }
            #pragma omp for schedule(dynamic, 8)
            for (std::size_t j = 0; j < classes.size(); ++j) {
                if (failed || errors[tid] || j >= match.load(std::memory_order_relaxed)) continue;
                try {
                    Reader left(files[classes[j].front()]);
                    bool equal = true;
                    for (std::uint64_t offset = 0; offset < files[index].size();) {
                        auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer_size, files[index].size() - offset));
                        left.read(x.data(), length, offset);
                        right->read(y.data(), length, offset);
                        bytes[tid] += 2 * length;
                        if (!std::equal(x.begin(), x.begin() + length, y.begin())) { equal = false; break; }
                        offset += length;
                    }
                    left.validate();
                    if (equal) {
                        auto previous = match.load(std::memory_order_relaxed);
                        while (j < previous && !match.compare_exchange_weak(previous, j, std::memory_order_relaxed)) {}
                    }
                } catch (...) { errors[tid] = std::current_exception(); }
            }
            #pragma omp single
            {
                for (const auto& error : errors) if (error) failed = true;
                if (!failed) try {
                    right->validate();
                    const auto found = match.load(std::memory_order_relaxed);
                    if (found < classes.size()) classes[found].push_back(index);
                    else classes.push_back({index});
                } catch (...) { errors[0] = std::current_exception(); failed = true; }
                right.reset();
            }
        }
    }
    for (const auto& error : errors) if (error) std::rethrow_exception(error);
    for (auto count : bytes) metrics.verify_bytes += count;
    std::vector<Group> output;
    for (auto& group : classes) if (group.size() >= 2) {
        std::sort(group.begin(), group.end());
        output.push_back(std::move(group));
    }
    std::sort(output.begin(), output.end(), [](const Group& a, const Group& b) { return a.front() < b.front(); });
    return output;
}
} // namespace byte_compare
