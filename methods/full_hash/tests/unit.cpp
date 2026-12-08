#include "full_hash.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace full_hash;
void require(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
int main() {
    const auto root = fs::temp_directory_path() /
        ("full-hash-unit-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directory(root);
    try {
        auto put = [&](const char* name, const std::string& data) {
            std::ofstream out(root / name, std::ios::binary); out << data;
            if (!out) throw std::runtime_error("Fixture write failed");
        };
        put("a", "abc"); put("b", "abc"); put("c", "xyz"); put("d", "xyz");
        put("e", "def"); put("empty", "");
        const auto files = scan(root);
        require(hex_digest(hash_file(files[0])) ==
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "abc SHA-256 vector");
        require(hex_digest(hash_file(files.back())) ==
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "empty SHA-256 vector");
        put("million", std::string(1000000, 'a'));
        const auto with_large = scan(root);
        require(hex_digest(hash_file(with_large.back())) ==
            "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0", "Streaming SHA-256 vector");
        std::vector<HashedFile> collisions;
        // Force equal digests for DIFFERENT contents to exercise equivalence classes.
        for (const auto& file : files) collisions.push_back({file, {}});
        Metrics metrics;
        const auto groups = verify_candidates(collisions, metrics);
        require(groups.size() == 2, "Collision must split into two duplicate groups");
        require(groups[0].files == std::vector<std::string>{"a", "b"}, "First collision class");
        require(groups[1].files == std::vector<std::string>{"c", "d"}, "Second collision class");
        require(metrics.comparisons > 0, "Byte verification must run");
        put("a", "changed");
        bool rejected = false;
        try { (void)hash_file(files[0]); } catch (const std::exception&) { rejected = true; }
        require(rejected, "Stale metadata must be rejected");
        fs::remove_all(root);
        std::cout << "PASS: SHA-256 vectors, forced collisions, stale metadata\n";
        return 0;
    } catch (const std::exception& e) {
        fs::remove_all(root);
        std::cerr << e.what() << '\n'; return 1;
    }
}
