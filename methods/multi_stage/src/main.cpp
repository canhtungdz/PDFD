#include "dedup.hpp"

#include <exception>
#include <iostream>

int main(int argc, char* argv[]) {
    try {
        const auto options = multi_stage::parse_options(argc, argv);
        if (options.help) { multi_stage::print_help(); return 0; }
        const auto result = multi_stage::detect(options);
        multi_stage::write_atomic(options.output, multi_stage::serialize_result(result, options.threads));
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_multi: " << error.what() << '\n';
        return 1;
    }
}

