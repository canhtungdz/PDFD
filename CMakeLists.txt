cmake_minimum_required(VERSION 3.16)
project(parallel_duplicate_detection LANGUAGES CXX)
include(CTest)

# Each method can also be configured directly with cmake -S methods/<method>.
add_subdirectory(methods/byte_compare)
add_subdirectory(methods/full_hash)
add_subdirectory(methods/multi_stage)
add_subdirectory(methods/chunk_based)

