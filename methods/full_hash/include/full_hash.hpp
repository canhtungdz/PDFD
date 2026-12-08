#pragma once
#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>
namespace full_hash {
namespace fs = std::filesystem;
constexpr std::size_t buffer_size = 256 * 1024;
using Digest = std::array<unsigned char, 32>;
struct Options {
    fs::path input;
    fs::path output;
    int threads = 1;
    std::string schedule = "dynamic";
};
struct File {
    fs::path path;
    std::string relative;
    std::uintmax_t size = 0;
    fs::file_time_type modified;
};
struct HashedFile { File file; Digest digest{}; };
struct Group { std::uintmax_t size = 0; std::vector<std::string> files; };
struct Metrics {
    std::size_t scanned = 0, hashed = 0;
    std::uintmax_t hash_bytes = 0, verify_bytes = 0;
    std::size_t comparisons = 0;
    int threads_actual = 1;
    double scan_ms = 0, hash_ms = 0, verify_ms = 0, stability_ms = 0, detect_ms = 0;
};
struct Result {
    std::vector<Group> groups;
    Metrics metrics;
    std::vector<File> snapshot; // Reuse for output alias checks; not serialized.
};
std::vector<File> scan(const fs::path& root);
Digest hash_file(const File& file);
// Exposed to test collision handling with injected digests, not a weak-hash CLI mode.
std::vector<Group> verify_candidates(const std::vector<HashedFile>& files, Metrics& metrics);
Result detect(Options& options);
void write_result(const Options& options, const Result& result);
std::string hex_digest(const Digest& digest);
} // namespace full_hash
