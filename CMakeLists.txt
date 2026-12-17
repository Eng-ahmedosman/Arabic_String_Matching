cmake_minimum_required(VERSION 3.20)

project(ArabicStringMatching LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Compiler warnings
add_compile_options(-Wall -Wextra -Wpedantic)

# UTF-8 Decoder Library
add_library(string_matching
    src/utf8.cpp
)

target_include_directories(string_matching
    PUBLIC include
)

# KMP Correctness Tests
add_executable(kmp_tests
    tests/kmp_tests.cpp
)

target_link_libraries(kmp_tests
    PRIVATE string_matching
)

# Enable testing
enable_testing()

add_test(
    NAME KMP_Correctness
    COMMAND kmp_tests
)
add_executable(bmh_tests tests/bmh_tests.cpp)
target_link_libraries(bmh_tests PRIVATE string_matching)
add_test(NAME BMH_Correctness COMMAND bmh_tests)
add_executable(aho_tests tests/aho_tests.cpp)
target_link_libraries(aho_tests PRIVATE string_matching)
add_test(NAME Aho_Correctness COMMAND aho_tests)
add_executable(shared_correctness tests/shared_correctness.cpp)
target_link_libraries(shared_correctness PRIVATE string_matching)
add_test(NAME Shared_Correctness COMMAND shared_correctness)
add_executable(pilot benchmarks/pilot.cpp)
target_link_libraries(pilot PRIVATE string_matching)