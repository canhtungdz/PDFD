#include "full_hash.hpp"
#include <charconv>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>

namespace {
void help() {
    std::cout << "Usage: dedup_full --input <directory> --threads <N> --output <result.json>\n"
              << "                  [--schedule static|dynamic]\n"
              << "Method: full_hash (SHA-256 followed by byte verification)\n"
              << "Default schedule: dynamic, chunk size 1. Buffer: 256 KiB per worker.\n"
              << "Input must remain unchanged. Symlinks are skipped; hardlink paths are kept.\n"
              << "Output must be outside input. Existing output symlinks are rejected.\n";
}
full_hash::Options parse(int argc, char* argv[]) {
    std::map<std::string, std::string> values;
    for (int i = 1; i < argc; ++i) {
        const std::string key = argv[i];
        if (key != "--input" && key != "--threads" && key != "--output" && key != "--schedule")
            throw std::runtime_error("Unknown option: " + key);
        if (values.count(key) != 0) throw std::runtime_error("Repeated option: " + key);
        if (++i >= argc) throw std::runtime_error("Missing value for " + key);
        const std::string value = argv[i];
        if (value.empty() || value.rfind("--", 0) == 0) throw std::runtime_error("Missing value for " + key);
        values.emplace(key, value);
    }
    for (const auto* key : {"--input", "--threads", "--output"})
        if (values.count(key) == 0) throw std::runtime_error(std::string("Missing option: ") + key);
    const auto& text = values.at("--threads");
    int threads = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), threads);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || threads < 1)
        throw std::runtime_error("--threads must be a positive integer within int range");
    const auto schedule = values.count("--schedule") != 0 ? values.at("--schedule") : "dynamic";
    if (schedule != "static" && schedule != "dynamic") throw std::runtime_error("--schedule must be static or dynamic");
    return {std::filesystem::u8path(values.at("--input")), std::filesystem::u8path(values.at("--output")), threads, schedule};
}
} // namespace
int main(int argc, char* argv[]) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--help") { help(); return 0; }
        auto options = parse(argc, argv);
        const auto result = full_hash::detect(options);
        full_hash::write_result(options, result);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "dedup_full: " << error.what() << '\n';
        return 1;
    }
}

