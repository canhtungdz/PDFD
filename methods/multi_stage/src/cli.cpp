#include "dedup.hpp"

#include <charconv>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string_view>

namespace multi_stage {
void print_help() {
    std::cout << "Usage: dedup_multi --input <directory> --threads <N> --output <result.json>\n"
              << "Multi-stage duplicate detection (Contract v1.0).\n"
              << "Stages: size -> SHA-256 first 64 KiB -> SHA-256 last 64 KiB\n"
              << "        -> full SHA-256 -> byte-by-byte verification.\n"
              << "N must be a positive integer. Symlinks are skipped; hardlinks are included.\n"
              << "Output must be outside the input directory. Source files are never modified.\n";
}

Options parse_options(int argc, char* argv[]) {
    Options options;
    if (argc == 2 && std::string_view(argv[1]) == "--help") {
        options.help = true;
        return options;
    }
    std::set<std::string> seen;
    for (int index = 1; index < argc; ++index) {
        const std::string key = argv[index];
        if (key != "--input" && key != "--threads" && key != "--output") {
            throw std::runtime_error("Unknown argument: " + key + "; use --help");
        }
        if (!seen.insert(key).second) throw std::runtime_error("Repeated argument: " + key);
        if (++index == argc || std::string_view(argv[index]).empty()) {
            throw std::runtime_error("Missing value for " + key);
        }
        const std::string value = argv[index];
        if (key == "--input") options.input = fs::u8path(value);
        if (key == "--output") options.output = fs::u8path(value);
        if (key == "--threads") {
            const auto parsed = std::from_chars(value.data(), value.data() + value.size(), options.threads);
            if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || options.threads < 1) {
                throw std::runtime_error("--threads must be a positive integer within int range");
            }
        }
    }
    if (seen.size() != 3) throw std::runtime_error("Required: --input, --threads, --output; use --help");
    options.input = fs::canonical(options.input);
    if (!fs::is_directory(options.input)) throw std::runtime_error("--input must be a directory");
    options.output = fs::absolute(options.output).lexically_normal();
    // Check before canonicalization so a final-component symlink is not followed.
    validate_output(options, {});
    options.output = fs::weakly_canonical(options.output);
    return options;
}
}  // namespace multi_stage
