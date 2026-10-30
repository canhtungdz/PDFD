#include <iostream>
#include <string_view>

// TODO: Implement multi_stage according to README.md, Contract v1.0.
// Keep this method independent of the other method directories.
int main(int argc, char* argv[]) {
    if (argc == 2 && std::string_view(argv[1]) == "--help") {
        std::cout
            << "Usage: dedup_multi --input <directory> --threads <N> --output <result.json>\n"
            << "Method: multi_stage\n"
            << "Status: scaffold only; duplicate detection is not implemented.\n";
        return 0;
    }

    std::cerr
        << "dedup_multi: duplicate detection is not implemented yet.\n"
        << "See README.md, Contract v1.0. Use --help for the planned CLI.\n";
    return 1;
}

