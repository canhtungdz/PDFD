#include "chunk.hpp"
#include <charconv>
#include <limits>
#include <set>
#include <stdexcept>

namespace chunk {
namespace {
std::uint64_t positive(const std::string& text) {
    std::uint64_t value = 0;
    auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || value == 0)
        throw std::runtime_error("Expected a positive integer: " + text);
    return value;
}
}
Options parse_options(int argc, char** argv) {
    Options options;
    if (argc == 2 && std::string(argv[1]) == "--help") { options.help = true; return options; }
    std::set<std::string> seen;
    for (int i = 1; i < argc; i += 2) {
        std::string key = argv[i];
        if (key != "--input" && key != "--output" && key != "--threads" && key != "--chunk-size")
            throw std::runtime_error("Unknown option: " + key);
        if (!seen.insert(key).second || i + 1 == argc)
            throw std::runtime_error("Repeated option or missing value: " + key);
        std::string value = argv[i + 1];
        if (value.empty()) throw std::runtime_error("Empty option value: " + key);
        if (key == "--input") options.input = fs::u8path(value);
        if (key == "--output") options.output = fs::u8path(value);
        if (key == "--chunk-size") options.chunk_size = positive(value);
        if (key == "--threads") {
            auto count = positive(value);
            if (count > static_cast<unsigned>(std::numeric_limits<int>::max()))
                throw std::runtime_error("Thread count exceeds OpenMP integer range");
            options.threads = static_cast<int>(count);
        }
    }
    for (const auto* key : {"--input", "--output", "--threads"})
        if (!seen.count(key)) throw std::runtime_error(std::string("Missing required option: ") + key);
    if (fs::is_symlink(fs::symlink_status(options.input)) || !fs::is_directory(options.input))
        throw std::runtime_error("Input must be an existing directory, not a symbolic link");
    options.input = fs::canonical(options.input);
    validate_output(options);
    return options;
}
void validate_output(Options& options) {
    if (options.output == "-") return; // Explicit stdout mode; no filesystem output.
    if (fs::is_symlink(fs::symlink_status(options.output)))
        throw std::runtime_error("Output must not be a symbolic link");
    options.output = fs::weakly_canonical(fs::absolute(options.output));
    auto relative = options.output.lexically_relative(options.input);
    if (relative.empty() || *relative.begin() != "..")
        throw std::runtime_error("Output must be outside the input directory");
    if (fs::exists(options.output)) {
        struct stat info {};
        if (::lstat(options.output.c_str(), &info) != 0 || !S_ISREG(info.st_mode) || info.st_nlink != 1)
            throw std::runtime_error("Existing output must be a regular file without hardlink aliases");
    }
}
} // namespace chunk
