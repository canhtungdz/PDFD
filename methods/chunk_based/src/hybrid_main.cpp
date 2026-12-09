#include "chunk.hpp"
#include <exception>
#include <iostream>

namespace chunk { Result detect_hybrid(const Options& options); }
int main(int argc, char** argv) {
    try {
        const auto options = chunk::parse_options(argc, argv);
        if (options.help) {
            std::cout << "Usage: dedup_chunk_hybrid --input <directory> --threads <N> --output <result.json> [--chunk-size <bytes>]\n"
                      << "Experimental chunk-based hybrid: file parallelism for <=1 chunk; chunk parallelism otherwise.\n";
            return 0;
        }
        const auto result = chunk::detect_hybrid(options);
        auto json = chunk::serialize(result, options);
        // A fixed top-level label distinguishes the variant while preserving
        // all required Contract v1.0 fields and the chunk_based method name.
        json.insert(json.find('{') + 1, "\n  \"variant\": \"hybrid\",");
        chunk::write_output(options.output, json);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_chunk_hybrid: " << error.what() << '\n';
        return 1;
    }
}
