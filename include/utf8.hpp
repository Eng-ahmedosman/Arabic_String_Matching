#pragma once

#include <cstdint>
#include <string_view>
#include <vector>

std::vector<std::uint32_t> decode_utf8(std::string_view input);
