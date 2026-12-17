#include "kmp.hpp"
#include "utf8.hpp"

#include <iostream>
#include <string>
#include <vector>
#include <stdexcept>

void check(
    const std::vector<std::size_t>& actual,
    const std::vector<std::size_t>& expected,
    const std::string& test_name
) {
    if (actual != expected) {
        std::cout << "FAILED: " << test_name << "\n";
        throw std::runtime_error("Test failed");
    }

    std::cout << "PASSED: " << test_name << "\n";
}

int main() {

    // Test 1: English matching
    check(
        kmp_search(
            std::string("BANANA"),
            std::string("ANA")
        ),
        {1, 3},
        "English matching"
    );

    // Test 2: Overlapping matches
    check(
        kmp_search(
            std::string("AAAAA"),
            std::string("AAA")
        ),
        {0, 1, 2},
        "Overlapping matches"
    );

    // Test 3: Arabic byte matching
    std::string arabic_text = "مرحبا مرحبا";
    std::string arabic_pattern = "مرحبا";

    check(
        kmp_search(arabic_text, arabic_pattern),
        {0, 11},
        "Arabic byte matching"
    );

    // Test 4: Arabic code-point matching
    auto text_cp = decode_utf8(arabic_text);
    auto pattern_cp = decode_utf8(arabic_pattern);

    check(
        kmp_search(text_cp, pattern_cp),
        {0, 6},
        "Arabic code-point matching"
    );

    // Test 5: Pattern not found
    check(
        kmp_search(
            std::string("HELLO WORLD"),
            std::string("XYZ")
        ),
        {},
        "Pattern not found"
    );

    // Test 6: UTF-8 decoding
    if (pattern_cp.size() != 5) {
        throw std::runtime_error("UTF-8 decoding failed");
    }

    std::cout << "PASSED: UTF-8 decoding\n";

    std::cout << "\nAll tests passed!\n";

    return 0;
}