cmake_minimum_required(VERSION 3.16)
project(dedup_byte LANGUAGES CXX)

find_package(OpenMP REQUIRED COMPONENTS CXX)

add_executable(dedup_byte src/main.cpp)
target_compile_features(dedup_byte PRIVATE cxx_std_17)
set_target_properties(dedup_byte PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(dedup_byte PRIVATE OpenMP::OpenMP_CXX)

