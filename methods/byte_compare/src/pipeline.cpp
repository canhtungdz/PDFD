#include "dedup.hpp"
#include <algorithm>
#include <chrono>
#include <exception>
#include <map>
#include <omp.h>

namespace byte_compare {
double milliseconds() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
Result detect(const Options& options) {
    omp_set_dynamic(0);
    Result result;
    auto started = milliseconds();
    result.files = scan(options.input);
    result.metrics.scan_ms = milliseconds() - started;
    std::map<std::uint64_t, Group> sizes;
    for (std::size_t i = 0; i < result.files.size(); ++i) sizes[result.files[i].size()].push_back(i);
    std::vector<Group> candidates;
    for (auto& entry : sizes) if (entry.second.size() >= 2) candidates.push_back(std::move(entry.second));
    // Prefer independent buckets; when there are too few, split comparisons
    // inside large buckets without allowing concurrent class mutation.
    std::uint64_t budget = 0;
    for (const auto& group : candidates) for (auto i : group)
        budget = std::min<std::uint64_t>(1024 * 1024, budget + std::min<std::uint64_t>(result.files[i].size(), 1024 * 1024));
    const int requested = budget < 1024 * 1024 ? 1 : options.threads;
    std::vector<std::vector<Group>> groups(candidates.size());
    std::vector<Metrics> counters(candidates.size());
    std::vector<std::exception_ptr> failures(candidates.size());
    started = milliseconds();
    if (!candidates.empty() && candidates.size() < static_cast<std::size_t>(requested)) {
        for (std::size_t i = 0; i < candidates.size(); ++i)
            groups[i] = verify_bucket_parallel(result.files, candidates[i], counters[i], requested);
    } else if (!candidates.empty()) {
        const int workers = static_cast<int>(std::min<std::size_t>(requested, candidates.size()));
        #pragma omp parallel num_threads(workers)
        {
            #pragma omp single
            result.metrics.threads_actual = omp_get_num_threads();
            #pragma omp for schedule(dynamic, 1)
            for (std::size_t i = 0; i < candidates.size(); ++i) {
                try { groups[i] = verify_candidates(result.files, {candidates[i]}, counters[i]); }
                catch (...) { failures[i] = std::current_exception(); }
            }
        }
    }
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (failures[i]) std::rethrow_exception(failures[i]);
        result.metrics.verify_bytes += counters[i].verify_bytes;
        result.metrics.threads_actual = std::max(result.metrics.threads_actual, counters[i].threads_actual);
        for (auto& group : groups[i]) result.duplicates.push_back(std::move(group));
    }
    std::sort(result.duplicates.begin(), result.duplicates.end(), [](const Group& a, const Group& b) { return a.front() < b.front(); });
    result.metrics.verify_ms = milliseconds() - started;
    started = milliseconds();
    validate_dataset(options.input, result.files);
    result.metrics.validation_ms = milliseconds() - started;
    return result;
}
} // namespace byte_compare
