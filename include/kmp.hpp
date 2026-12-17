#pragma once

#include <vector>
#include <cstddef>

template <typename Sequence>
std::vector<std::size_t> kmp_search(
    const Sequence& text,
    const Sequence& pattern
) {
    std::vector<std::size_t> matches;

    if (pattern.empty())
        return matches;

    const std::size_t n = text.size();
    const std::size_t m = pattern.size();

    // Step 1: Build LPS Array
    std::vector<std::size_t> lps(m, 0);

    std::size_t len = 0;
    std::size_t i = 1;

    while (i < m) {

        if (pattern[i] == pattern[len]) {
            len++;
            lps[i] = len;
            i++;
        }
        else if (len != 0) {
            len = lps[len - 1];
        }
        else {
            lps[i] = 0;
            i++;
        }
    }

    // Step 2: Search
    i = 0;
    std::size_t j = 0;

    while (i < n) {

        if (text[i] == pattern[j]) {
            i++;
            j++;
        }

        if (j == m) {
            matches.push_back(i - j);
            j = lps[j - 1];
        }
        else if (i < n && text[i] != pattern[j]) {

            if (j != 0)
                j = lps[j - 1];
            else
                i++;
        }
    }

    return matches;
}