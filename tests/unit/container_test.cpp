#include <gtest/gtest.h>
#include <widgets/container.hpp>

// Test inputs intentionally use direct numeric values to make expected layout
// arithmetic easy to audit.
// NOLINTBEGIN(readability-magic-numbers)

namespace app::test {
namespace {

class FakeDrawable final : public app::widget::Drawable {
public:
    explicit FakeDrawable(SDL_FPoint size) noexcept
        : size_{size} {}

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        (void)available;
        return size_;
    }

    void render(SDL_Renderer *renderer) override { (void)renderer; }

private:
    SDL_FPoint size_;
};

} // namespace

TEST(ContainerTest, MeasureIncludesDirectionGapPaddingAndChildExtent) {
    app::widget::Container row(
        app::widget::Container::Config{
            .direction = app::widget::Container::Direction::kRow,
            .gap       = 10.0F,
            .padding =
                {.left = 2.0F, .top = 3.0F, .right = 4.0F, .bottom = 5.0F},
        }
    );
    row.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    row.emplace<FakeDrawable>(SDL_FPoint{30.0F, 15.0F});

    const auto row_size = row.measure(SDL_FPoint{300.0F, 200.0F});
    EXPECT_FLOAT_EQ(row_size.x, 66.0F);
    EXPECT_FLOAT_EQ(row_size.y, 23.0F);

    app::widget::Container column(
        app::widget::Container::Config{
            .direction = app::widget::Container::Direction::kColumn,
            .gap       = 8.0F,
            .padding =
                {.left = 2.0F, .top = 3.0F, .right = 4.0F, .bottom = 5.0F},
        }
    );
    column.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    column.emplace<FakeDrawable>(SDL_FPoint{30.0F, 15.0F});

    const auto column_size = column.measure(SDL_FPoint{300.0F, 200.0F});
    EXPECT_FLOAT_EQ(column_size.x, 36.0F);
    EXPECT_FLOAT_EQ(column_size.y, 41.0F);
}

TEST(ContainerTest, RowLayoutAppliesPaddingGapAndStretch) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction = app::widget::Container::Direction::kRow,
            .gap       = 10.0F,
            .padding =
                {.left = 5.0F, .top = 7.0F, .right = 3.0F, .bottom = 9.0F},
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{30.0F, 15.0F});

    container.layout(SDL_FRect{10.0F, 20.0F, 200.0F, 80.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 15.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 27.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().w, 20.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().h, 64.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 45.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 27.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().w, 30.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().h, 64.0F);
}

TEST(ContainerTest, ColumnLayoutAppliesPaddingGapAndStretch) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction = app::widget::Container::Direction::kColumn,
            .gap       = 8.0F,
            .padding =
                {.left = 4.0F, .top = 6.0F, .right = 2.0F, .bottom = 8.0F},
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{30.0F, 15.0F});

    container.layout(SDL_FRect{10.0F, 20.0F, 200.0F, 100.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 14.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 26.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().w, 194.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().h, 10.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 14.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 44.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().w, 194.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().h, 15.0F);
}

TEST(ContainerTest, RowMainAlignmentCentersContent) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kCenter,
            .cross_align = app::widget::Container::CrossAlign::kStart,
            .gap         = 10.0F,
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{40.0F, 10.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{60.0F, 20.0F});

    container.layout(SDL_FRect{0.0F, 0.0F, 200.0F, 50.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 45.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 0.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 95.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 0.0F);
}

TEST(ContainerTest, ColumnMainAlignmentEndsContent) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kColumn,
            .main_align  = app::widget::Container::MainAlign::kEnd,
            .cross_align = app::widget::Container::CrossAlign::kStart,
            .gap         = 5.0F,
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{20.0F, 20.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{40.0F, 30.0F});

    container.layout(SDL_FRect{0.0F, 0.0F, 100.0F, 100.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 0.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 45.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 0.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 70.0F);
}

TEST(ContainerTest, RowCrossAlignmentCentersChildren) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kCenter,
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{30.0F, 20.0F});

    container.layout(SDL_FRect{0.0F, 0.0F, 100.0F, 50.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 0.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 20.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 20.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 15.0F);
}

TEST(ContainerTest, ColumnCrossAlignmentEndsChildren) {
    app::widget::Container container(
        app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kColumn,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kEnd,
        }
    );
    auto &first  = container.emplace<FakeDrawable>(SDL_FPoint{20.0F, 10.0F});
    auto &second = container.emplace<FakeDrawable>(SDL_FPoint{40.0F, 15.0F});

    container.layout(SDL_FRect{0.0F, 0.0F, 100.0F, 50.0F});

    EXPECT_FLOAT_EQ(first.get_bounds().x, 80.0F);
    EXPECT_FLOAT_EQ(first.get_bounds().y, 0.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().x, 60.0F);
    EXPECT_FLOAT_EQ(second.get_bounds().y, 10.0F);
}

} // namespace app::test

// NOLINTEND(readability-magic-numbers)
