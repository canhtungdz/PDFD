#include "digest.hpp"
#include <algorithm>
#include <exception>
#include <limits>
#include <omp.h>

namespace chunk {
Digest hash_file(const File& file, const Options& options, Metrics& metrics) {
    if (!options.chunk_size || options.threads < 1) throw std::runtime_error("Invalid hashing options");
    const auto started = milliseconds();
    Reader reader(file); // Shared read-only descriptor: pread does not change its seek position.
    const auto count = file.size() / options.chunk_size + (file.size() % options.chunk_size != 0);
    if (count > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()) ||
        count > std::vector<Digest>().max_size())
        throw std::runtime_error("Too many chunks");
    std::vector<Digest> hashes(static_cast<std::size_t>(count));
    const int workers = static_cast<int>(std::min<std::uint64_t>(options.threads, std::max<std::uint64_t>(1, count)));
    std::vector<std::exception_ptr> failures(workers);
    int actual = 1;
    if (count) {
        #pragma omp parallel num_threads(workers) shared(hashes, failures, actual, reader)
        {
            const int tid = omp_get_thread_num();
            std::array<unsigned char, buffer_size> buffer {};
            std::unique_ptr<Sha256> hash;
            try { hash = std::make_unique<Sha256>(); }
            catch (...) { failures[tid] = std::current_exception(); }
            #pragma omp single
            actual = omp_get_num_threads();
            #pragma omp for schedule(static)
            for (std::int64_t i = 0; i < static_cast<std::int64_t>(count); ++i) {
                if (failures[tid]) continue;
                try {
                    auto offset = static_cast<std::uint64_t>(i) * options.chunk_size;
                    auto remaining = std::min(options.chunk_size, file.size() - offset);
                    hash->reset();
                    while (remaining) {
                        auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), remaining));
                        reader.read(buffer.data(), length, offset);
                        hash->update(buffer.data(), length);
                        remaining -= length;
                        offset += length;
                    }
                    hashes[static_cast<std::size_t>(i)] = hash->finish();
                } catch (...) { failures[tid] = std::current_exception(); }
            }
        } // Barrier completes all chunk hashes before ordered aggregation.
    }
    for (const auto& failure : failures) if (failure) std::rethrow_exception(failure);
    reader.validate();
    metrics.hash_ms += milliseconds() - started;
    metrics.hash_bytes += file.size();
    metrics.chunks += count;
    metrics.threads_actual = std::max(metrics.threads_actual, actual);
    const auto aggregate_started = milliseconds();
    auto result = fingerprint(file.size(), options.chunk_size, hashes);
    metrics.fingerprint_ms += milliseconds() - aggregate_started;
    return result;
}
} // namespace chunk
