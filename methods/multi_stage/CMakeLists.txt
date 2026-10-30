cmake_minimum_required(VERSION 3.16)
project(dedup_multi LANGUAGES CXX)

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_executable(dedup_multi src/main.cpp)
target_compile_features(dedup_multi PRIVATE cxx_std_17)
set_target_properties(dedup_multi PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(dedup_multi PRIVATE OpenMP::OpenMP_CXX OpenSSL::Crypto)

