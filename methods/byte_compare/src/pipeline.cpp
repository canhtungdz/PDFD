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
    // A complete size bucket belongs to one iteration. Equivalence classes are local.
    std::vector<std::vector<Group>> groups(candidates.size());
    std::vector<Metrics> counters(candidates.size());
    std::vector<std::exception_ptr> failures(candidates.size());
    started = milliseconds();
    if (!candidates.empty()) {
        const int workers = static_cast<int>(std::min<std::size_t>(options.threads, candidates.size()));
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
