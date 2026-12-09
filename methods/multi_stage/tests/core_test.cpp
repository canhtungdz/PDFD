#include "dedup.hpp"

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <unistd.h>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

void write(const std::filesystem::path& path, const std::string& bytes) {
    std::ofstream stream(path, std::ios::binary);
    stream << bytes;
    if (!stream) throw std::runtime_error("Cannot create fixture");
}
}

int main() {
    std::string pattern = (std::filesystem::temp_directory_path() / "multi-stage-core-XXXXXX").string();
    std::vector<char> name(pattern.begin(), pattern.end());
    name.push_back('\0');
    if (!::mkdtemp(name.data())) return 1;
    const std::filesystem::path root(name.data());
    try {
        write(root / "a", "AAAA");
        write(root / "b", "BBBB");
        write(root / "c", "AAAA");
        write(root / "d", "BBBB");
        write(root / "e", "CCCC");
        const auto files = multi_stage::scan_files(root);
        // Deliberately put distinct contents in the same fingerprint bucket to
        // exercise collision handling without weakening production SHA-256.
        for (const auto threads : {1, 4}) {
            const auto verified = multi_stage::verify_groups(files, {{0, 1, 2, 3, 4}}, threads);
            require(verified.groups == multi_stage::Groups{{0, 2}, {1, 3}}, "Fingerprint collision was not partitioned correctly");
            require(verified.bytes_read > 0 && verified.comparisons > 0, "Verification counters missing");
        }
        for (const auto sample : {1ULL, 4ULL, 65536ULL}) {
            multi_stage::Options options;
            options.input = root;
            options.output = root.parent_path() / (root.filename().string() + "-unused.json");
            options.threads = 4;
            options.sample_size = sample;
            const auto detected = multi_stage::detect(options);
            require(detected.duplicates == multi_stage::Groups{{0, 2}, {1, 3}}, "Sample-size changed duplicate groups");
            require(detected.sample_size == sample, "Sample-size metric incorrect");
            if (sample >= 4) {
                require(detected.stages[2].bytes_read == 0 && detected.stages[3].bytes_read == 0, "Full-range digest was not reused");
            }
        }
        write(root / "a", "changed size");
        bool rejected = false;
        try { multi_stage::Reader reader(files.front()); }
        catch (const std::exception&) { rejected = true; }
        require(rejected, "Changed file was accepted by Reader");
        rejected = false;
        try { multi_stage::validate_dataset(root, files); }
        catch (const std::exception&) { rejected = true; }
        require(rejected, "Changed dataset was accepted");
        const auto rescanned = multi_stage::scan_files(root);
        std::filesystem::remove(root / "e");
        rejected = false;
        try { multi_stage::validate_dataset(root, rescanned); }
        catch (const std::exception&) { rejected = true; }
        require(rejected, "Removed file was accepted");
        std::filesystem::remove_all(root);
        std::cout << "PASS: collision partitioning and changed/deleted files\n";
        return 0;
    } catch (const std::exception& error) {
        std::filesystem::remove_all(root);
        std::cerr << error.what() << '\n';
        return 1;
    }
}
