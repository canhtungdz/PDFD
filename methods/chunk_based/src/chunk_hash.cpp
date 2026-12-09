#include "digest.hpp"
#include <algorithm>
#include <exception>
#include <limits>
#include <omp.h>

namespace chunk {
std::vector<Digest> hash_files(const std::vector<File>& files, const Group& jobs, const Options& options, Metrics& metrics) {
    if (!options.chunk_size || options.threads < 1) throw std::runtime_error("Invalid hashing options");
    std::uint64_t max_chunks = 1;
    for (auto i : jobs) {
        const auto count = files[i].size() / options.chunk_size + (files[i].size() % options.chunk_size != 0);
        if (count > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()) || count > std::vector<Digest>().max_size())
            throw std::runtime_error("Too many chunks");
        max_chunks = std::max(max_chunks, count);
    }
    std::vector<Digest> output(jobs.size());
    if (jobs.empty()) return output;
    const int workers = static_cast<int>(std::min<std::uint64_t>(options.threads, max_chunks));
    std::vector<std::exception_ptr> errors(workers);
    std::vector<Digest> hashes;
    std::unique_ptr<Reader> reader;
    std::int64_t count = 0;
    bool failed = false;
    double started = 0;
    // File order stays serial. The same team and worker-local EVP contexts serve
    // all files; only chunks of the current file execute concurrently.
    #pragma omp parallel num_threads(workers)
    {
        const int tid = omp_get_thread_num();
        std::array<unsigned char, buffer_size> buffer;
        std::unique_ptr<Sha256> hash;
        try { hash = std::make_unique<Sha256>(); }
        catch (...) { errors[tid] = std::current_exception(); }
        #pragma omp barrier
        #pragma omp single
        {
            metrics.threads_actual = std::max(metrics.threads_actual, omp_get_num_threads());
            for (const auto& error : errors) if (error) failed = true;
        }
        for (std::size_t job = 0; job < jobs.size(); ++job) {
            const auto& file = files[jobs[job]];
            #pragma omp single
            {
                started = milliseconds();
                count = static_cast<std::int64_t>(file.size() / options.chunk_size + (file.size() % options.chunk_size != 0));
                if (!failed) try {
                    reader = std::make_unique<Reader>(file);
                    hashes.resize(static_cast<std::size_t>(count));
                } catch (...) { errors[0] = std::current_exception(); failed = true; }
            }
            #pragma omp for schedule(static)
            for (std::int64_t i = 0; i < count; ++i) {
                if (failed || errors[tid]) continue;
                try {
                    auto offset = static_cast<std::uint64_t>(i) * options.chunk_size;
                    auto remaining = std::min(options.chunk_size, file.size() - offset);
                    hash->reset();
                    while (remaining) {
                        const auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), remaining));
                        reader->read(buffer.data(), length, offset);
                        hash->update(buffer.data(), length);
                        offset += length;
                        remaining -= length;
                    }
                    hashes[static_cast<std::size_t>(i)] = hash->finish();
                } catch (...) { errors[tid] = std::current_exception(); }
            }
            // The for barrier completes every indexed chunk before aggregation.
            #pragma omp single
            {
                for (const auto& error : errors) if (error) failed = true;
                if (!failed) try {
                    reader->validate();
                    metrics.hash_ms += milliseconds() - started;
                    metrics.hash_bytes += file.size();
                    metrics.chunks += static_cast<std::uint64_t>(count);
                    const auto aggregate_started = milliseconds();
                    output[job] = fingerprint(file.size(), options.chunk_size, hashes);
                    metrics.fingerprint_ms += milliseconds() - aggregate_started;
                } catch (...) { errors[0] = std::current_exception(); failed = true; }
                reader.reset();
            }
        }
    }
    for (const auto& error : errors) if (error) std::rethrow_exception(error);
    return output;
}
Digest hash_file(const File& file, const Options& options, Metrics& metrics) {
    return hash_files({file}, {0}, options, metrics).front();
}
} // namespace chunk
