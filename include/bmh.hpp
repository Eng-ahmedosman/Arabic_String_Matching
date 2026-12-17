#pragma once

#include <cstddef>
#include <unordered_map>
#include <vector>

template <typename Sequence>
std::vector<std::size_t> bmh_search(
    const Sequence& text,
    const Sequence& pattern
) {
    std::vector<std::size_t> matches;
    const std::size_t m = pattern.size();

    if (m == 0 || m > text.size()) {
        return matches;
    }

    // Build the shift table from all pattern symbols except the last.
    using Symbol = typename Sequence::value_type;
    std::unordered_map<Symbol, std::size_t> shifts;
    for (std::size_t i = 0; i < m - 1; ++i) {
        shifts[pattern[i]] = m - 1 - i;
    }

    std::size_t start = 0;
    while (start <= text.size() - m) {
        // Compare the current window from right to left.
        std::size_t j = m;
        while (j > 0 && pattern[j - 1] == text[start + j - 1]) {
            --j;
        }

        if (j == 0) {
            matches.push_back(start);
        }

        const auto last_symbol = text[start + m - 1];
        const auto entry = shifts.find(last_symbol);
        start += (entry == shifts.end()) ? m : entry->second;
    }

    return matches;
}
