#include "bmh.hpp"
#include "utf8.hpp"

#include <cstddef>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

void check(const std::string& name,
           const std::vector<std::size_t>& actual,
           const std::vector<std::size_t>& expected) {
    if (actual != expected) {
        throw std::runtime_error("FAILED: " + name);
    }
    std::cout << "PASSED: " << name << '\n';
}

int main() {
    using namespace std::string_literals;

    check("English overlaps", bmh_search("BANANA"s, "ANA"s), {1, 3});
    check("Repeated letters", bmh_search("AAAAA"s, "AAA"s), {0, 1, 2});
    check("Full shift", bmh_search("XYZANA"s, "ANA"s), {3});
    check("No match", bmh_search("HELLO"s, "XYZ"s), {});
    check("Pattern longer than text", bmh_search("AB"s, "ABC"s), {});
    check("Empty pattern", bmh_search("ABC"s, ""s), {});
    check("Single symbol", bmh_search("ABA"s, "A"s), {0, 2});

    const std::string text = "مرحبا مرحبا";
    const std::string pattern = "مرحبا";

    check("Arabic bytes", bmh_search(text, pattern), {0, 11});
    check("Arabic code points",
          bmh_search(decode_utf8(text), decode_utf8(pattern)), {0, 6});
}
