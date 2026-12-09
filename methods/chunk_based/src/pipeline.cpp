#include "chunk.hpp"
#include <chrono>
#include <map>
#include <omp.h>

namespace chunk {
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
    Group jobs;
    for (const auto& entry : sizes) if (entry.second.size() >= 2)
        jobs.insert(jobs.end(), entry.second.begin(), entry.second.end());
    const auto hashes = hash_files(result.files, jobs, options, result.metrics);
    std::map<std::pair<std::uint64_t, Digest>, Group> buckets;
    for (std::size_t j = 0; j < jobs.size(); ++j)
        buckets[{result.files[jobs[j]].size(), hashes[j]}].push_back(jobs[j]);
    std::vector<Group> candidates;
    for (auto& bucket : buckets) if (bucket.second.size() >= 2) candidates.push_back(std::move(bucket.second));
    started = milliseconds();
    result.duplicates = verify_candidates(result.files, candidates, result.metrics, options.threads);
    result.metrics.verify_ms = milliseconds() - started;
    started = milliseconds();
    validate_dataset(options.input, result.files);
    result.metrics.validation_ms = milliseconds() - started;
    return result;
}
} // namespace chunk
