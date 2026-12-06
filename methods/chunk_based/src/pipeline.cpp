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
    std::vector<Group> candidates;
    for (const auto& entry : sizes) {
        if (entry.second.size() < 2) continue;
        std::map<Digest, Group> fingerprints;
        for (auto i : entry.second) fingerprints[hash_file(result.files[i], options, result.metrics)].push_back(i);
        for (auto& bucket : fingerprints) if (bucket.second.size() >= 2) candidates.push_back(std::move(bucket.second));
    }
    started = milliseconds();
    result.duplicates = verify_candidates(result.files, candidates, result.metrics);
    result.metrics.verify_ms = milliseconds() - started;
    started = milliseconds();
    validate_dataset(options.input, result.files);
    result.metrics.validation_ms = milliseconds() - started;
    return result;
}
} // namespace chunk
