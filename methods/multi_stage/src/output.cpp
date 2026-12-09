#include <iostream>
#include "dedup.hpp"

#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <unistd.h>

namespace multi_stage {
namespace {
std::string quote(const std::string& value) {
    constexpr char hex[] = "0123456789abcdef";
    std::string result = "\"";
    for (const unsigned char byte : value) {
        if (byte == '"' || byte == '\\') { result += '\\'; result += static_cast<char>(byte); }
        else if (byte < 0x20) { result += "\\u00"; result += hex[byte >> 4]; result += hex[byte & 15]; }
        else result += static_cast<char>(byte);
    }
    return result + '"';
}
}  // namespace

std::string serialize_result(const Result& result, int threads) {
    std::ostringstream json;
    json.imbue(std::locale::classic());
    json << std::fixed << std::setprecision(6)
         << "{\n  \"schema_version\": \"1.0\",\n  \"method\": \"multi_stage\",\n  \"threads\": " << threads
         << ",\n  \"threads_actual\": " << result.threads_actual << ",\n  \"duplicate_groups\": [";
    for (std::size_t index = 0; index < result.duplicates.size(); ++index) {
        const auto& group = result.duplicates[index];
        json << (index ? ",\n" : "\n") << "    {\"size_bytes\": " << result.files[group.front()].size() << ", \"files\": [";
        for (std::size_t member = 0; member < group.size(); ++member) {
            if (member) json << ", ";
            json << quote(result.files[group[member]].relative);
        }
        json << "]}";
    }
    json << "\n  ],\n  \"errors\": [],\n  \"metrics\": {\n    \"files_scanned\": " << result.files.size()
         << ",\n    \"sample_size_bytes\": " << result.sample_size << ",\n    \"bytes_read\": " << result.bytes_read
         << ",\n    \"byte_comparisons\": " << result.comparisons << ",\n    \"scan_ms\": " << result.scan_ms
         << ",\n    \"validation_ms\": " << result.validation_ms << ",\n    \"processing_ms\": " << result.processing_ms
         << ",\n    \"stages\": [\n";
    for (std::size_t index = 0; index < result.stages.size(); ++index) {
        const auto& stage = result.stages[index];
        if (index) json << ",\n";
        json << "      {\"name\": " << quote(stage.name) << ", \"input_files\": " << stage.input_files
             << ", \"surviving_files\": " << stage.surviving_files << ", \"candidate_groups\": " << stage.candidate_groups
             << ", \"bytes_read\": " << stage.bytes_read << ", \"milliseconds\": " << stage.milliseconds << '}';
    }
    json << "\n    ]\n  }\n}\n";
    return json.str();
}

void write_atomic(const fs::path& output, const std::string& contents) {
    if (output == "-") {
        std::cout << contents;
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("Cannot write JSON to stdout");
        return;
    }
    fs::create_directories(output.parent_path());
    std::string pattern = (output.parent_path() / ".dedup_multi.XXXXXX").string();
    std::vector<char> name(pattern.begin(), pattern.end());
    name.push_back('\0');
    int fd = ::mkstemp(name.data());
    if (fd < 0) throw std::runtime_error("Cannot create output temporary file: " + std::string(std::strerror(errno)));
    try {
        std::size_t done = 0;
        while (done < contents.size()) {
            const auto written = ::write(fd, contents.data() + done, contents.size() - done);
            if (written < 0 && errno == EINTR) continue;
            if (written <= 0) throw std::runtime_error("Cannot write output: " + std::string(std::strerror(errno)));
            done += static_cast<std::size_t>(written);
        }
        const auto closed = ::close(fd);
        fd = -1;
        if (closed != 0) throw std::runtime_error("Cannot close output: " + std::string(std::strerror(errno)));
        if (::rename(name.data(), output.c_str()) != 0) throw std::runtime_error("Cannot replace output: " + std::string(std::strerror(errno)));
    } catch (...) {
        if (fd >= 0) ::close(fd);
        ::unlink(name.data());
        throw;
    }
}
}  // namespace multi_stage
