#include "utf8.hpp"
#include "aho_corasick.hpp"
#include "bmh.hpp"
#include "kmp.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

int main() {
    using Clock = std::chrono::steady_clock;

    // Two matches per line. Prepare the input before starting the timer.
    const std::string line = "قرأت كتاب العلوم ثم فتحت كتاب التاريخ.\n";
    const std::string pattern = "كتاب";
    constexpr std::size_t lines = 12000;
    constexpr std::size_t expected = 2 * lines;

    std::string text;
    text.reserve(lines * line.size());
    for (std::size_t i = 0; i < lines; ++i) {
        text += line;
    }
auto measure = [&]<typename String>(const String& text, const String& pattern,
                                    const char* label) -> int {
    const std::vector<String> patterns = {pattern};
    std::cout << "\nRepresentation: " << label << '\n';
    const std::array<std::string, 4> names = {
        "KMP", "BMH", "Aho-Corasick", "std::string::find"
    };

    // Each method builds what it needs and collects all match positions.
    auto run = [&](std::size_t method) -> std::size_t {
        if (method == 0) {
            return kmp_search(text, pattern).size();
        }
        if (method == 1) {
            return bmh_search(text, pattern).size();
        }
        if (method == 2) {
            const AhoCorasick matcher(patterns);
            return matcher.search(text).size();
        }

        std::vector<std::size_t> positions;
        auto pos = text.find(pattern);
        while (pos != std::string::npos) {
            positions.push_back(pos);
            pos = text.find(pattern, pos + 1);
        }
        return positions.size();
    };

    // One warm-up per method, with a correctness check.
    for (std::size_t method = 0; method < names.size(); ++method) {
        if (run(method) != expected) {
            std::cerr << "Wrong match count during warm-up: " << names[method] << '\n';
            return 1;
        }
    }

    std::array<std::vector<double>, 4> times;
    for (std::size_t round = 0; round < 9; ++round) {
        for (std::size_t slot = 0; slot < names.size(); ++slot) {
            // Rotate the order so the same method does not always run first.
            const auto method = (round + slot) % names.size();
            const auto start = Clock::now();
            const auto count = run(method);
            const auto stop = Clock::now();

            if (count != expected) {
                std::cerr << "Wrong match count: " << names[method] << '\n';
                return 1;
            }
            const std::chrono::duration<double, std::milli> elapsed = stop - start;
            times[method].push_back(elapsed.count());
        }
    }

    std::cout << "Input bytes: " << text.size()
              << " | Matches per run: " << expected << '\n';
    std::cout << "method,median_ms,iqr_ms\n" << std::fixed << std::setprecision(3);

    for (std::size_t method = 0; method < names.size(); ++method) {
        auto& samples = times[method];
        std::sort(samples.begin(), samples.end());
        std::cout << names[method] << ',' << samples[4]
                  << ',' << samples[6] - samples[2] << '\n';
    }
        return 0;
};  // End of measure

if (measure(text, pattern, "UTF-8 bytes") != 0) {
    return 1;
}

const auto decoded_text = decode_utf8(text);
const auto decoded_pattern = decode_utf8(pattern);
const std::u32string text_cp(decoded_text.begin(), decoded_text.end());
const std::u32string pattern_cp(decoded_pattern.begin(), decoded_pattern.end());

return measure(text_cp, pattern_cp, "Unicode code points");
}
