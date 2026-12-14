#include <gtest/gtest.h>
#include <utils/algo.hpp>

namespace app::test {

TEST(AlgoTest, MaxReturnsLargerValue) {
    EXPECT_EQ(app::util::max(7, 3), 7);
    EXPECT_EQ(app::util::max(-3, -7), -3);
    EXPECT_EQ(app::util::max(4.5F, 4.5F), 4.5F);
}

TEST(AlgoTest, MinReturnsSmallerValue) {
    EXPECT_EQ(app::util::min(7, 3), 3);
    EXPECT_EQ(app::util::min(-3, -7), -7);
    EXPECT_EQ(app::util::min(4.5F, 4.5F), 4.5F);
}

TEST(AlgoTest, ClampConstrainsValueToBounds) {
    EXPECT_EQ(app::util::clamp(-1, 0, 10), 0);
    EXPECT_EQ(app::util::clamp(5, 0, 10), 5);
    EXPECT_EQ(app::util::clamp(11, 0, 10), 10);
}

TEST(AlgoTest, FunctionsAreUsableAtCompileTime) {
    static_assert(app::util::max(2, 3) == 3);
    static_assert(app::util::min(2, 3) == 2);
    static_assert(app::util::clamp(4, 0, 3) == 3);
}

} // namespace app::test
