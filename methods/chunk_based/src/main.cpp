#include "chunk.hpp"
#include <exception>
#include <iostream>

int main(int argc, char** argv) {
    try {
        auto options = chunk::parse_options(argc, argv);
        if (options.help) {
            std::cout << "Usage: dedup_chunk --input <directory> --threads <N> --output <result.json> [--chunk-size <bytes>]\n"
                      << "Parallel chunk SHA-256 (OpenSSL EVP), followed by exact byte verification.\n"
                      << "Default chunk size: 1048576 bytes. Use --output - for stdout; file output must be outside input.\n";
            return 0;
        }
        auto result = chunk::detect(options);
        chunk::validate_output(options);
        chunk::write_output(options.output, chunk::serialize(result, options));
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_chunk: " << error.what() << '\n';
        return 1;
    }
}

