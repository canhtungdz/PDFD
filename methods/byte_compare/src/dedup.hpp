#pragma once
#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <sys/stat.h>
#include <vector>

namespace byte_compare {
namespace fs = std::filesystem;
using Digest = std::array<unsigned char, 32>;
using Group = std::vector<std::size_t>;
constexpr std::size_t buffer_size = 64 * 1024;
struct Options {
    fs::path input, output;
    int threads = 1;
    bool help = false;
};
struct File {
    fs::path path;
    std::string relative;
    struct stat snapshot {};
    std::uint64_t size() const { return static_cast<std::uint64_t>(snapshot.st_size); }
};
struct Metrics {
    double scan_ms = 0, hash_ms = 0, verify_ms = 0, validation_ms = 0;
    std::uint64_t hash_bytes = 0, verify_bytes = 0;
    int threads_actual = 1;
};
struct Result {
    std::vector<File> files;
    std::vector<Group> duplicates;
    Metrics metrics;
};
Options parse_options(int argc, char** argv);
bool same_snapshot(const struct stat& a, const struct stat& b);
std::vector<File> scan(const fs::path& root);
void validate_dataset(const fs::path& root, const std::vector<File>& files);
void validate_output(Options& options);
class Reader {
public:
    explicit Reader(const File& file);
    ~Reader();
    Reader(const Reader&) = delete;
    Reader& operator=(const Reader&) = delete;
    void read(unsigned char* data, std::size_t size, std::uint64_t offset) const;
    void validate() const;
private:
    const File& file_;
    int fd_ = -1;
};
bool equal_bytes(const File& a, const File& b, Metrics& metrics);
std::vector<Group> verify_candidates(const std::vector<File>& files, const std::vector<Group>& candidates, Metrics& metrics);
std::vector<Group> verify_bucket_parallel(const std::vector<File>& files, const Group& candidate, Metrics& metrics, int threads);
Result detect(const Options& options);
std::string serialize(const Result& result, const Options& options);
void write_output(const fs::path& output, const std::string& json);
double milliseconds();
} // namespace byte_compare
