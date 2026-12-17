#include "utf8.hpp"

#include <stdexcept>

std::vector<std::uint32_t> decode_utf8(
    std::string_view input
) {
    std::vector<std::uint32_t> result;

    std::size_t i = 0;

    while (i < input.size()) {

        unsigned char c =
            static_cast<unsigned char>(input[i]);

        std::uint32_t cp = 0;
        std::size_t length = 0;

        // Determine UTF-8 sequence length
        if (c <= 0x7F) {
            cp = c;
            length = 1;
        }
        else if ((c & 0xE0) == 0xC0) {
            cp = c & 0x1F;
            length = 2;
        }
        else if ((c & 0xF0) == 0xE0) {
            cp = c & 0x0F;
            length = 3;
        }
        else if ((c & 0xF8) == 0xF0) {
            cp = c & 0x07;
            length = 4;
        }
        else {
            throw std::runtime_error("Invalid UTF-8");
        }

        // Check remaining bytes
        if (length > input.size() - i) {
            throw std::runtime_error("Incomplete UTF-8");
        }

        // Decode continuation bytes
        for (std::size_t j = 1; j < length; ++j) {

            unsigned char next =
                static_cast<unsigned char>(input[i + j]);

            if ((next & 0xC0) != 0x80) {
                throw std::runtime_error("Invalid UTF-8");
            }

            cp = (cp << 6) | (next & 0x3F);
        }

        // Validate Unicode code point
        if ((length == 2 && cp < 0x80) ||
            (length == 3 && cp < 0x800) ||
            (length == 4 && cp < 0x10000) ||
            (cp >= 0xD800 && cp <= 0xDFFF) ||
            cp > 0x10FFFF) {

            throw std::runtime_error("Invalid UTF-8");
        }

        result.push_back(cp);

        i += length;
    }

    return result;
}