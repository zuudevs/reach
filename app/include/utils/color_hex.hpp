#pragma once

#include <string_view>

namespace app::util {

namespace {

[[nodiscard]] constexpr unsigned char parse_hex(char ch) noexcept {
    if (ch >= '0' && ch <= '9') {
        return static_cast<unsigned char>(ch - '0');
    }
    auto norm = static_cast<char>(ch ^ 0b0010'0000);
    if (norm >= 'A' && norm <= 'F') {
        return static_cast<unsigned char>((norm - 'A') + 10);
    }

    return 0;
}

} // namespace

[[nodiscard]] constexpr auto rgb(std::string_view val) noexcept {
    struct _ {
        unsigned char r{}, g{}, b{}, a{255};
    };

    if (val.size() < 6 || val.size() > 7) {
        return _{};
    }

    const auto begin = val[0] == '#' ? val.data() + 1 : val.data();
    const auto end   = val.data() + val.size();

    return _{.r = static_cast<unsigned char>(parse_hex(begin[0]) << 4 |
                                             parse_hex(begin[1])),
             .g = static_cast<unsigned char>(parse_hex(begin[2]) << 4 |
                                             parse_hex(begin[3])),
             .b = static_cast<unsigned char>(parse_hex(begin[4]) << 4 |
                                             parse_hex(begin[5])),
             .a = 255};
}

[[nodiscard]] constexpr auto rgba(std::string_view val) noexcept {
    struct _ {
        unsigned char r{}, g{}, b{}, a{255};
    };

    if (val.size() < 6 || val.size() > 9) {
        return _{};
    }

    if (val.size() <= 7) {
        auto [r, g, b, a] = rgb(val);
        return _{r, g, b, a};
    }

    const auto begin = val[0] == '#' ? val.data() + 1 : val.data();
    const auto end   = val.data() + val.size();

    return _{.r = static_cast<unsigned char>(parse_hex(begin[0]) << 4 |
                                             parse_hex(begin[1])),
             .g = static_cast<unsigned char>(parse_hex(begin[2]) << 4 |
                                             parse_hex(begin[3])),
             .b = static_cast<unsigned char>(parse_hex(begin[4]) << 4 |
                                             parse_hex(begin[5])),
             .a = static_cast<unsigned char>(parse_hex(begin[7]) << 4 |
                                             parse_hex(begin[8]))};
}

} // namespace app::util