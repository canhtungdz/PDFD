#include "dedup.hpp"
#include <exception>
#include <iostream>

int main(int argc, char** argv) {
    try {
        auto options = byte_compare::parse_options(argc, argv);
        if (options.help) {
            std::cout << "Usage: dedup_byte --input <directory> --threads <N> --output <result.json>\n"
                      << "Method: byte_compare. Use --output - for stdout; file output must be outside input.\n";
            return 0;
        }
        auto result = byte_compare::detect(options);
        byte_compare::validate_output(options);
        byte_compare::write_output(options.output, byte_compare::serialize(result, options));
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_byte: " << error.what() << '\n';
        return 1;
    }
}

