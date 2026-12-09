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
