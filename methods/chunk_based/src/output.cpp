#include <iostream>
#include "chunk.hpp"
#include <cerrno>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <sys/resource.h>
#include <unistd.h>

namespace chunk {
namespace {
long peak_rss_kib() {
#ifdef __linux__
    // /proc reports the current executable's high-water mark. getrusage may
    // retain a larger pre-exec RSS inherited from the Python benchmark child.
    std::ifstream status("/proc/self/status");
    std::string line;
    while (std::getline(status, line)) {
        if (line.compare(0, 6, "VmHWM:") == 0) {
            std::istringstream value(line.substr(6));
            long kib = 0;
            if (value >> kib) return kib;
        }
    }
    return -1;
#else
    struct rusage usage {};
    if (::getrusage(RUSAGE_SELF, &usage) != 0) return -1;
#ifdef __APPLE__
    return usage.ru_maxrss / 1024;
#else
    return usage.ru_maxrss;
#endif
#endif
}
std::string quote(const std::string& text) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : text) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<unsigned>(c);
        else out << c;
    }
    out << '"';
    return out.str();
}
}
std::string serialize(const Result& result, const Options& options) {
    const auto rss = peak_rss_kib();
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::setprecision(10);
    out << "{\n  \"schema_version\": \"1.0\",\n  \"method\": \"chunk_based\",\n  \"threads\": " << options.threads
        << ",\n  \"duplicate_groups\": [";
    for (std::size_t i = 0; i < result.duplicates.size(); ++i) {
        const auto& group = result.duplicates[i];
        out << (i ? ",\n" : "\n") << "    {\"size_bytes\": " << result.files[group.front()].size() << ", \"files\": [";
        for (std::size_t j = 0; j < group.size(); ++j) out << (j ? ", " : "") << quote(result.files[group[j]].relative);
        out << "]}";
    }
    const auto& m = result.metrics;
    out << "\n  ],\n  \"errors\": [],\n  \"metrics\": {"
        << "\"files\": " << result.files.size() << ", \"chunk_size\": " << options.chunk_size
        << ", \"threads_actual_max\": " << m.threads_actual << ", \"chunks\": " << m.chunks
        << ", \"verify_threads_actual\": " << m.verify_threads_actual
        << ", \"hash_bytes\": " << m.hash_bytes << ", \"verify_bytes\": " << m.verify_bytes
        << ", \"logical_bytes_read\": " << m.hash_bytes + m.verify_bytes
        << ", \"scan_ms\": " << m.scan_ms << ", \"hash_ms\": " << m.hash_ms
        << ", \"fingerprint_ms\": " << m.fingerprint_ms << ", \"verify_ms\": " << m.verify_ms
        << ", \"validation_ms\": " << m.validation_ms << ", \"peak_rss_kib_before_output\": ";
    if (rss >= 0) out << rss;
    else out << "null";
    out << "}\n}\n";
    return out.str();
}
void write_output(const fs::path& output, const std::string& json) {
    if (output == "-") {
        std::cout << json;
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("Cannot write JSON to stdout");
        return;
    }
    fs::create_directories(output.parent_path());
    std::string pattern = output.string() + ".tmp.XXXXXX";
    std::vector<char> name(pattern.begin(), pattern.end());
    name.push_back('\0');
    int fd = ::mkstemp(name.data());
    if (fd < 0) throw std::runtime_error("Cannot create output temporary file");
    try {
        std::size_t done = 0;
        while (done < json.size()) {
            auto n = ::write(fd, json.data() + done, json.size() - done);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::runtime_error("Cannot write JSON output");
            done += static_cast<std::size_t>(n);
        }
        int close_result = ::close(fd); fd = -1;
        if (close_result != 0) throw std::runtime_error("Cannot close JSON output");
        if (::rename(name.data(), output.c_str()) != 0) throw std::runtime_error("Cannot replace JSON output");
    } catch (...) {
        if (fd >= 0) ::close(fd);
        ::unlink(name.data());
        throw;
    }
}
} // namespace chunk
