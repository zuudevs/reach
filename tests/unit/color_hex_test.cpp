#include <array>
#include <gtest/gtest.h>
#include <string_view>
#include <utils/color_hex.hpp>

namespace app::test {
namespace {

template <typename TColor> void expectDefaultColor(const TColor &color) {
    EXPECT_EQ(color.r, 0);
    EXPECT_EQ(color.g, 0);
    EXPECT_EQ(color.b, 0);
    EXPECT_EQ(color.a, 255);
}

} // namespace

TEST(ColorHexTest, RgbParsesSixDigitValue) {
    const auto color = app::util::rgb("1a2b3c");

    EXPECT_EQ(color.r, 0x1a);
    EXPECT_EQ(color.g, 0x2b);
    EXPECT_EQ(color.b, 0x3c);
    EXPECT_EQ(color.a, 255);
}

TEST(ColorHexTest, RgbParsesHashPrefixedValue) {
    const auto color = app::util::rgb("#1a2b3c");

    EXPECT_EQ(color.r, 0x1a);
    EXPECT_EQ(color.g, 0x2b);
    EXPECT_EQ(color.b, 0x3c);
    EXPECT_EQ(color.a, 255);
}

TEST(ColorHexTest, RgbRejectsMalformedLengths) {
    constexpr std::array<std::string_view, 5> kMalformedRgbValues{
        "",
        "12345",
        "1234567",
        "#12345",
        "12345678",
    };

    for (const auto value : kMalformedRgbValues) {
        expectDefaultColor(app::util::rgb(value));
    }
}

TEST(ColorHexTest, RgbaDefaultsAlphaForRgbValues) {
    const auto without_hash = app::util::rgba("1a2b3c");
    const auto with_hash    = app::util::rgba("#1a2b3c");

    EXPECT_EQ(without_hash.r, 0x1a);
    EXPECT_EQ(without_hash.g, 0x2b);
    EXPECT_EQ(without_hash.b, 0x3c);
    EXPECT_EQ(without_hash.a, 255);
    EXPECT_EQ(with_hash.r, 0x1a);
    EXPECT_EQ(with_hash.g, 0x2b);
    EXPECT_EQ(with_hash.b, 0x3c);
    EXPECT_EQ(with_hash.a, 255);
}

TEST(ColorHexTest, RgbaParsesAlphaChannel) {
    const auto color    = app::util::rgba("1a2b3c4d");
    const auto prefixed = app::util::rgba("#1a2b3c4d");

    EXPECT_EQ(color.r, 0x1a);
    EXPECT_EQ(color.g, 0x2b);
    EXPECT_EQ(color.b, 0x3c);
    EXPECT_EQ(color.a, 0x4d);
    EXPECT_EQ(prefixed.r, 0x1a);
    EXPECT_EQ(prefixed.g, 0x2b);
    EXPECT_EQ(prefixed.b, 0x3c);
    EXPECT_EQ(prefixed.a, 0x4d);
}

TEST(ColorHexTest, RgbaRejectsMalformedLengths) {
    constexpr std::array<std::string_view, 4> kMalformedRgbaValues{
        "",
        "12345",
        "123456789",
        "1234567890",
    };

    for (const auto value : kMalformedRgbaValues) {
        expectDefaultColor(app::util::rgba(value));
    }
}

} // namespace app::test
