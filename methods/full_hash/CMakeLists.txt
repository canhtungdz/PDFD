cmake_minimum_required(VERSION 3.16)
project(dedup_full LANGUAGES CXX)

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_executable(dedup_full src/main.cpp)
target_compile_features(dedup_full PRIVATE cxx_std_17)
set_target_properties(dedup_full PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(dedup_full PRIVATE OpenMP::OpenMP_CXX OpenSSL::Crypto)

