#pragma once

#include <cstdint>
#include <filesystem>
#include <string>
#include <sys/stat.h>
#include <vector>

namespace multi_stage {
namespace fs = std::filesystem;
using Group = std::vector<std::size_t>;
using Groups = std::vector<Group>;
constexpr std::uint64_t sample_bytes = 64 * 1024;
constexpr std::size_t buffer_bytes = 256 * 1024;

struct Options {
    fs::path input;
    fs::path output;
    int threads = 1;
    std::uint64_t sample_size = sample_bytes;
    bool help = false;
};

struct File {
    fs::path path;
    std::string relative;
    struct stat snapshot {};
    std::uint64_t size() const { return static_cast<std::uint64_t>(snapshot.st_size); }
};

struct Stage {
    std::string name;
    std::size_t input_files = 0;
    std::size_t surviving_files = 0;
    std::size_t candidate_groups = 0;
    std::uint64_t bytes_read = 0;
    double milliseconds = 0;
};

struct Verification {
    Groups groups;
    std::uint64_t bytes_read = 0;
    std::uint64_t comparisons = 0;
    int threads_actual = 1;
};

struct Result {
    std::vector<File> files;
    Groups duplicates;
    std::vector<Stage> stages;
    int threads_actual = 1;
    std::uint64_t comparisons = 0;
    std::uint64_t sample_size = sample_bytes;
    std::uint64_t bytes_read = 0;
    double scan_ms = 0;
    double validation_ms = 0;
    double processing_ms = 0;
};

Options parse_options(int argc, char* argv[]);
void print_help();
std::vector<File> scan_files(const fs::path& root);
bool same_snapshot(const struct stat& left, const struct stat& right);
void check_readable(const std::vector<File>& files, int threads, int& actual);
void validate_dataset(const fs::path& root, const std::vector<File>& original);
void validate_output(const Options& options, const std::vector<File>& files);

// Each reader owns its descriptor. No shared seek position or mutable buffer.
class Reader {
public:
    explicit Reader(const File& file);
    ~Reader();
    Reader(const Reader&) = delete;
    Reader& operator=(const Reader&) = delete;
    void read_exact(unsigned char* buffer, std::size_t count, std::uint64_t offset);
    void validate() const;
private:
    const File& file_;
    int fd_ = -1;
};

Verification verify_groups(const std::vector<File>& files, const Groups& candidates, int threads);
Result detect(const Options& options);
std::string serialize_result(const Result& result, int threads);
void write_atomic(const fs::path& output, const std::string& contents);
}  // namespace multi_stage
