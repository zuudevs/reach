#include <cstdint>
#include <gtest/gtest.h>
#include <macros/enum_operator.hpp>

namespace app::test {

enum class TestFlags : std::uint8_t {
    kNone = 0,
    kA    = 1U << 0U,
    kB    = 1U << 1U,
    kC    = 1U << 2U,
};

// The analyzer treats synthesized flag combinations outside the named
// enumerators as invalid even though the fixed underlying type permits them.
// NOLINTNEXTLINE(clang-analyzer-optin.core.EnumCastOutOfRange)
INSTALL_ENUM_OPERATOR(TestFlags);

TEST(EnumOperatorTest, BitwiseOperatorsCombineFlags) {
    const auto union_flags  = TestFlags::kA | TestFlags::kB;
    const auto intersection = TestFlags::kA & TestFlags::kB;
    const auto difference   = TestFlags::kA ^ TestFlags::kB;

    EXPECT_EQ(static_cast<std::uint8_t>(union_flags), 0x03U);
    EXPECT_EQ(static_cast<std::uint8_t>(intersection), 0x00U);
    EXPECT_EQ(static_cast<std::uint8_t>(difference), 0x03U);
}

TEST(EnumOperatorTest, ComplementOperatorInvertsBits) {
    const auto inverted = ~TestFlags::kA;

    EXPECT_EQ(
        static_cast<std::uint8_t>(inverted),
        static_cast<std::uint8_t>(~0x01U)
    );
}

TEST(EnumOperatorTest, CompoundAssignmentsUpdateAndReturnValue) {
    auto flags = TestFlags::kA;

    EXPECT_EQ(static_cast<std::uint8_t>(flags |= TestFlags::kB), 0x03U);
    EXPECT_EQ(static_cast<std::uint8_t>(flags &= TestFlags::kA), 0x01U);
    EXPECT_EQ(static_cast<std::uint8_t>(flags ^= TestFlags::kA), 0x00U);
}

} // namespace app::test
