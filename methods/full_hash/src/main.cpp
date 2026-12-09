#include "dedup.hpp"
#include <exception>
#include <iostream>

int main(int argc, char** argv) {
    try {
        auto options = full_hash::parse_options(argc, argv);
        if (options.help) {
            std::cout << "Usage: dedup_full --input <directory> --threads <N> --output <result.json>\n"
                      << "Method: full_hash. Use --output - for stdout; file output must be outside input.\n";
            return 0;
        }
        auto result = full_hash::detect(options);
        full_hash::validate_output(options);
        full_hash::write_output(options.output, full_hash::serialize(result, options));
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_full: " << error.what() << '\n';
        return 1;
    }
}

