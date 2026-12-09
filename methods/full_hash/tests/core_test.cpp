#include "dedup.hpp"
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <unistd.h>

namespace full_hash { Digest hash_entire_file(const File& file); }
namespace {
void require(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
template<class F> void must_fail(F action) {
    bool failed = false;
    try { action(); } catch (const std::exception&) { failed = true; }
    require(failed, "Expected failure was not reported");
}
}
int main() {
    char name[] = "/tmp/pdfd-chunk-core-XXXXXX";
    auto* created = ::mkdtemp(name);
    if (!created) return 1;
    full_hash::fs::path root(created);
    try {
        // Force different contents into one candidate bucket: simulate a hash collision.
        std::ofstream(root / "a") << "same A";
        std::ofstream(root / "b") << "same B";
        std::ofstream(root / "c") << "same A";
        std::ofstream(root / "d") << "same B";
        std::ofstream(root / "e") << "unique";
        auto files = full_hash::scan(root);
        auto digest = full_hash::hash_entire_file(files[0]);
        require(digest != full_hash::hash_entire_file(files[1]), "Different contents hashed equally");
        require(digest == full_hash::hash_entire_file(files[2]), "Copies have different full hashes");
        full_hash::Metrics metrics;
        auto groups = full_hash::verify_candidates(files, {{0, 1, 2, 3, 4}}, metrics);
        require(groups == std::vector<full_hash::Group>{{0, 2}, {1, 3}}, "Collision partition failed");
        full_hash::fs::path parallel_root = root / "parallel";
        full_hash::fs::create_directory(parallel_root);
        for (int i = 0; i < 96; ++i) {
            std::string content(32768, static_cast<char>(i % 12));
            std::ofstream(parallel_root / std::to_string(i), std::ios::binary) << content;
        }
        auto parallel_files = full_hash::scan(parallel_root);
        full_hash::Group all(parallel_files.size());
        std::iota(all.begin(), all.end(), 0);
        full_hash::Metrics serial_metrics, parallel_metrics;
        const auto expected = full_hash::verify_candidates(parallel_files, {all}, serial_metrics);
        std::vector<full_hash::Group> independent;
        for (std::size_t i = 0; i < all.size(); i += 4)
            independent.push_back({all[i], all[i+1], all[i+2], all[i+3]});
        full_hash::Metrics reference_metrics;
        const auto reference = full_hash::verify_candidates(parallel_files, independent, reference_metrics);
        require(full_hash::verify_candidates(parallel_files, independent, parallel_metrics, 4) == reference, "Parallel verification partition failed");
        require(parallel_metrics.verify_bytes == reference_metrics.verify_bytes, "Parallel byte counters differ");
        std::ofstream(parallel_files.front().path, std::ios::trunc) << "changed";
        must_fail([&] { full_hash::verify_candidates(parallel_files, independent, parallel_metrics, 4); });
        full_hash::Reader reader(files[0]);
        unsigned char buffer[16];
        must_fail([&] { reader.read(buffer, sizeof(buffer), 0); }); // EOF is an error.
        std::ofstream(root / "a", std::ios::trunc) << "changed size";
        must_fail([&] { reader.validate(); });
        must_fail([&] { full_hash::Reader stale(files[0]); });
        must_fail([&] { full_hash::validate_dataset(root, files); });
        auto fresh = full_hash::scan(root);
        std::ofstream(root / "added") << "new";
        must_fail([&] { full_hash::validate_dataset(root, fresh); });
        fresh = full_hash::scan(root);
        full_hash::fs::remove(root / "added");
        must_fail([&] { full_hash::validate_dataset(root, fresh); });
        fresh = full_hash::scan(root);
        full_hash::fs::remove(root / "a");
        full_hash::fs::create_symlink(root / "b", root / "a");
        must_fail([&] { full_hash::Reader replaced(fresh[0]); });
        full_hash::fs::remove_all(root);
        std::cout << "PASS: collision partition, short reads, stale snapshots, inventory changes, symlink replacement\n";
        return 0;
    } catch (const std::exception& error) {
        full_hash::fs::remove_all(root);
        std::cerr << error.what() << '\n';
        return 1;
    }
}
