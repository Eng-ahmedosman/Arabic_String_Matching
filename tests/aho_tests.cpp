#include "aho_corasick.hpp"
#include "utf8.hpp"

#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

void check(const std::string& name,
           std::vector<AhoMatch> actual,
           std::vector<AhoMatch> expected) {
    // Both methods may report the same matches in a different order.
    const auto by_position = [](const AhoMatch& a, const AhoMatch& b) {
        return std::tie(a.start, a.pattern_id) < std::tie(b.start, b.pattern_id);
    };

    std::sort(actual.begin(), actual.end(), by_position);
    std::sort(expected.begin(), expected.end(), by_position);

    if (actual != expected) {
        throw std::runtime_error("FAILED: " + name);
    }
    std::cout << "PASSED: " << name << '\n';
}

template <typename Sequence>
std::vector<AhoMatch> brute_force(const Sequence& text,
                                  const std::vector<Sequence>& patterns) {
    std::vector<AhoMatch> matches;

    for (std::size_t id = 0; id < patterns.size(); ++id) {
        const auto& pattern = patterns[id];
        if (pattern.empty() || pattern.size() > text.size()) {
            continue;
        }

        for (std::size_t start = 0; start <= text.size() - pattern.size(); ++start) {
            if (std::equal(pattern.begin(), pattern.end(), text.begin() + start)) {
                matches.push_back({id, start});
            }
        }
    }
    return matches;
}

int main() {
    // Each expected pair is {pattern_id, start}, counting from zero.
    const std::string arabic = "كتاب";
    const std::vector<std::string> words = {"كتاب", "تاب"};
    const AhoCorasick byte_matcher(words);
    check("Arabic suffix in bytes", byte_matcher.search(arabic),
          {{0, 0}, {1, 2}});

    const std::vector<std::vector<std::uint32_t>> decoded_words = {
        decode_utf8(words[0]), decode_utf8(words[1])
    };
    const AhoCorasick point_matcher(decoded_words);
    check("Arabic suffix in code points", point_matcher.search(decode_utf8(arabic)),
          {{0, 0}, {1, 1}});

    // Exercise overlapping matches, suffixes, duplicate IDs and empty inputs.
    const std::vector<std::string> patterns = {
        "a", "aa", "aaa", "he", "she", "hers", "his", "he", ""
    };
    const AhoCorasick matcher(patterns);
    const std::vector<std::string> samples = {
        "aaaa", "ushers", "ahishers", "xyz", ""
    };
    for (const auto& text : samples) {
        check("Reference comparison [" + text + "]",
              matcher.search(text), brute_force(text, patterns));
    }
}
