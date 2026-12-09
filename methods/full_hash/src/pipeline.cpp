#include "digest.hpp"
#include <algorithm>
#include <chrono>
#include <exception>
#include <map>
#include <omp.h>

namespace full_hash {
Digest hash_entire_file(const File& file);
Digest hash_entire_file(const File& file, Sha256& hash, std::array<unsigned char, buffer_size>& buffer);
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
    // Longest files first; dynamic dispatch balances the tail of mixed workloads.
    std::stable_sort(jobs.begin(), jobs.end(), [&](auto a, auto b) { return result.files[a].size() > result.files[b].size(); });
    std::uint64_t parallel_budget = 0;
    for (auto i : jobs) parallel_budget = std::min<std::uint64_t>(1024 * 1024, parallel_budget + std::min<std::uint64_t>(result.files[i].size(), 1024 * 1024));
    std::vector<Digest> hashes(jobs.size());
    std::vector<std::exception_ptr> failures(jobs.size());
    started = milliseconds();
    if (!jobs.empty()) {
        const int workers = parallel_budget < 1024 * 1024 ? 1 : static_cast<int>(std::min<std::size_t>(options.threads, jobs.size()));
        const int batch = result.files[jobs.front()].size() <= buffer_size ? 8 : 1;
        #pragma omp parallel num_threads(workers)
        {
            std::array<unsigned char, buffer_size> buffer;
            std::unique_ptr<Sha256> hash;
            std::exception_ptr initialization_error;
            try { hash = std::make_unique<Sha256>(); }
            catch (...) { initialization_error = std::current_exception(); }
            #pragma omp single
            result.metrics.threads_actual = omp_get_num_threads();
            #pragma omp for schedule(dynamic, batch)
            for (std::size_t i = 0; i < jobs.size(); ++i) {
                try {
                    if (initialization_error) std::rethrow_exception(initialization_error);
                    hashes[i] = hash_entire_file(result.files[jobs[i]], *hash, buffer);
                }
                catch (...) { failures[i] = std::current_exception(); }
            }
        }
    }
    std::map<std::pair<std::uint64_t, Digest>, Group> buckets;
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        if (failures[i]) std::rethrow_exception(failures[i]);
        const auto index = jobs[i];
        result.metrics.hash_bytes += result.files[index].size();
        buckets[{result.files[index].size(), hashes[i]}].push_back(index);
    }
    result.metrics.hash_ms = milliseconds() - started;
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
} // namespace full_hash
