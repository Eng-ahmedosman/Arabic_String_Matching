#include "aho_corasick.hpp"
#include "bmh.hpp"
#include "kmp.hpp"
#include "utf8.hpp"

#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

template <typename Sequence>
std::vector<std::size_t> reference_positions(const Sequence& text,
                                             const Sequence& pattern) {
    std::vector<std::size_t> positions;
    if (pattern.empty()) {
        return positions;
    }

    auto from = text.begin();
    while (from != text.end()) {
        const auto hit = std::search(from, text.end(),
                                     pattern.begin(), pattern.end());
        if (hit == text.end()) {
            break;
        }
        positions.push_back(static_cast<std::size_t>(hit - text.begin()));
        from = hit + 1;  // Keep overlapping matches.
    }
    return positions;
}

template <typename Sequence>
void check_all(const Sequence& text, const std::vector<Sequence>& patterns,
               const std::string& label) {
    const AhoCorasick matcher(patterns);
    std::vector<std::vector<std::size_t>> aho_positions(patterns.size());
    for (const auto& hit : matcher.search(text)) {
        aho_positions.at(hit.pattern_id).push_back(hit.start);
    }

    for (std::size_t id = 0; id < patterns.size(); ++id) {
        const auto& pattern = patterns[id];
        const auto expected = reference_positions(text, pattern);
        const auto context = label + ", pattern " + std::to_string(id);

        if (kmp_search(text, pattern) != expected) {
            throw std::runtime_error("KMP failed: " + context);
        }
        if (bmh_search(text, pattern) != expected) {
            throw std::runtime_error("BMH failed: " + context);
        }
        if (aho_positions[id] != expected) {
            throw std::runtime_error("Aho-Corasick failed: " + context);
        }
    }
    std::cout << "PASSED: " << label << '\n';
}

int main() {
    const std::string text = "علم، عَلَم، كتاب وكتاب. BANANA";
    const std::vector<std::string> patterns = {
        "علم", "عَلَم", "كتاب", "تاب", "ANA", "غائب", ""
    };

    check_all(text, patterns, "UTF-8 bytes");

    const auto decoded_text = decode_utf8(text);
    std::vector<std::vector<std::uint32_t>> decoded_patterns;
    for (const auto& pattern : patterns) {
        decoded_patterns.push_back(decode_utf8(pattern));
    }
    check_all(decoded_text, decoded_patterns, "Unicode code points");
}
