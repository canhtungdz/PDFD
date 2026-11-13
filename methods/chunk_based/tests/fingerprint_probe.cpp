// Test-only adapter; no extra production CLI or contract fields.
#include "chunk.hpp"
#include <iomanip>
#include <iostream>
#include <stdexcept>
int main(int argc, char** argv) {
    try {
        if (argc != 4) throw std::runtime_error("probe FILE THREADS CHUNK_SIZE");
        chunk::File file;
        file.path = argv[1]; file.relative = file.path.filename().string();
        if (::lstat(file.path.c_str(), &file.snapshot) != 0) throw std::runtime_error("stat failed");
        chunk::Options options;
        options.threads = std::stoi(argv[2]); options.chunk_size = std::stoull(argv[3]);
        chunk::Metrics metrics;
        auto digest = chunk::hash_file(file, options, metrics);
        for (auto byte : digest) std::cout << std::hex << std::setw(2) << std::setfill('0') << static_cast<unsigned>(byte);
        std::cout << '\n';
        return 0;
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
