#include "digest.hpp"
#include <algorithm>
#include <exception>
#include <map>
#include <omp.h>

namespace chunk {
// Experimental variant: the fingerprint/verification contract is identical;
// only the placement of parallel work differs. The default executable does
// not call this pipeline.
Result detect_hybrid(const Options& options) {
    if (options.threads < 1 || !options.chunk_size) throw std::runtime_error("Invalid hashing options");
    omp_set_dynamic(0);
    Result result;
    auto started = milliseconds();
    result.files = scan(options.input);
    result.metrics.scan_ms = milliseconds() - started;
    std::map<std::uint64_t, Group> sizes;
    for (std::size_t i = 0; i < result.files.size(); ++i) sizes[result.files[i].size()].push_back(i);
    Group small, large;
    std::uint64_t budget = 0;
    for (const auto& entry : sizes) if (entry.second.size() >= 2) {
        for (auto index : entry.second) {
            if (result.files[index].size() <= options.chunk_size) {
                small.push_back(index);
                budget = std::min<std::uint64_t>(1024 * 1024, budget + std::min<std::uint64_t>(result.files[index].size(), 1024 * 1024));
            } else large.push_back(index);
        }
    }
    // Small files have zero or one chunk. Each worker owns a descriptor,
    // reusable SHA-256 context and buffer, and writes one indexed digest.
    std::vector<Digest> digests(small.size());
    std::vector<std::exception_ptr> errors(small.size());
    started = milliseconds();
    if (!small.empty()) {
        const int workers = budget < 1024 * 1024 ? 1 : static_cast<int>(std::min<std::size_t>(options.threads, small.size()));
        const int batch = static_cast<int>(std::min<std::size_t>(8, std::max<std::size_t>(1, small.size() / (static_cast<std::size_t>(workers) * 4))));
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
            for (std::size_t j = 0; j < small.size(); ++j) {
                try {
                    if (initialization_error) std::rethrow_exception(initialization_error);
                    const auto& file = result.files[small[j]];
                    Reader reader(file);
                    hash->reset();
                    for (std::uint64_t offset = 0; offset < file.size();) {
                        const auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), file.size() - offset));
                        reader.read(buffer.data(), length, offset);
                        hash->update(buffer.data(), length);
                        offset += length;
                    }
                    reader.validate();
                    digests[j] = hash->finish();
                } catch (...) { errors[j] = std::current_exception(); }
            }
        }
    }
    for (const auto& error : errors) if (error) std::rethrow_exception(error);
    result.metrics.hash_ms += milliseconds() - started;
    std::map<std::pair<std::uint64_t, Digest>, Group> buckets;
    for (std::size_t j = 0; j < small.size(); ++j) {
        const auto& file = result.files[small[j]];
        const std::vector<Digest> chunks = file.size() ? std::vector<Digest>{digests[j]} : std::vector<Digest>{};
        const auto aggregate_started = milliseconds();
        const auto digest = fingerprint(file.size(), options.chunk_size, chunks);
        result.metrics.fingerprint_ms += milliseconds() - aggregate_started;
        buckets[{file.size(), digest}].push_back(small[j]);
        result.metrics.hash_bytes += file.size();
        result.metrics.chunks += file.size() != 0;
    }
    // This team has ended before the chunk team begins: no nested teams.
    const auto large_hashes = hash_files(result.files, large, options, result.metrics);
    for (std::size_t j = 0; j < large.size(); ++j)
        buckets[{result.files[large[j]].size(), large_hashes[j]}].push_back(large[j]);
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
