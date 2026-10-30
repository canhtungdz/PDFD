cmake_minimum_required(VERSION 3.16)
project(dedup_multi LANGUAGES CXX)

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_library(dedup_multi_core
    src/cli.cpp
    src/file_io.cpp
    src/pipeline.cpp
    src/output.cpp
)
target_include_directories(dedup_multi_core PUBLIC src)
target_compile_features(dedup_multi_core PUBLIC cxx_std_17)
set_target_properties(dedup_multi_core PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(dedup_multi_core PUBLIC OpenMP::OpenMP_CXX OpenSSL::Crypto)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(dedup_multi_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(dedup_multi src/main.cpp)
target_link_libraries(dedup_multi PRIVATE dedup_multi_core)
set_target_properties(dedup_multi PROPERTIES CXX_EXTENSIONS OFF)

include(CTest)
if(BUILD_TESTING)
    add_executable(multi_stage_core_test tests/core_test.cpp)
    target_link_libraries(multi_stage_core_test PRIVATE dedup_multi_core)
    add_test(NAME multi_stage_core COMMAND multi_stage_core_test)
    find_package(Python3 3.9 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
        add_test(NAME multi_stage_contract
            COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_correctness.py"
                --exe $<TARGET_FILE:dedup_multi>)
    endif()
endif()

