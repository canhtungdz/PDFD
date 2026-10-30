cmake_minimum_required(VERSION 3.16)
project(dedup_chunk LANGUAGES CXX)

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_executable(dedup_chunk src/main.cpp)
target_compile_features(dedup_chunk PRIVATE cxx_std_17)
set_target_properties(dedup_chunk PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(dedup_chunk PRIVATE OpenMP::OpenMP_CXX OpenSSL::Crypto)

