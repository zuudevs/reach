#include <gtest/gtest.h>
#include <widgets/slider.hpp>

// Test inputs intentionally use direct numeric values to make expected layout
// arithmetic easy to audit.
// NOLINTBEGIN(readability-magic-numbers)

namespace app::test {

TEST(SliderTest, BindingHitBoxesCalculatesPositionAndValue) {
    app::widget::Slider slider;

    slider.bind_path_hit_box(SDL_FPoint{10.0F, 4.0F}, SDL_FPoint{100.0F, 8.0F});
    slider.bind_pointer_hit_box(
        SDL_FPoint{60.0F, 2.0F},
        SDL_FPoint{20.0F, 12.0F}
    );

    EXPECT_FLOAT_EQ(slider.get_min_pos(), 10.0F);
    EXPECT_FLOAT_EQ(slider.get_max_pos(), 110.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 70.0F);
    EXPECT_FLOAT_EQ(slider.get_slider_val(), 0.6F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 60.0F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().w, 20.0F);
}

TEST(SliderTest, SetSliderValueUpdatesPointerPosition) {
    app::widget::Slider slider;

    slider.bind_path_hit_box(SDL_FPoint{10.0F, 0.0F}, SDL_FPoint{100.0F, 4.0F});
    slider.bind_pointer_hit_box(
        SDL_FPoint{10.0F, 0.0F},
        SDL_FPoint{20.0F, 8.0F}
    );
    slider.set_slider_val(0.25F);

    EXPECT_FLOAT_EQ(slider.get_current_pos(), 35.0F);
    EXPECT_FLOAT_EQ(slider.get_slider_val(), 0.25F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 25.0F);
}

TEST(SliderTest, SetSliderValueClampsRatio) {
    app::widget::Slider slider;

    slider.bind_path_hit_box(SDL_FPoint{10.0F, 0.0F}, SDL_FPoint{100.0F, 4.0F});
    slider.bind_pointer_hit_box(
        SDL_FPoint{10.0F, 0.0F},
        SDL_FPoint{20.0F, 8.0F}
    );

    slider.set_slider_val(-1.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 10.0F);
    EXPECT_FLOAT_EQ(slider.get_slider_val(), 0.0F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 0.0F);

    slider.set_slider_val(2.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 110.0F);
    EXPECT_FLOAT_EQ(slider.get_slider_val(), 1.0F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 100.0F);
}

TEST(SliderTest, UpdatePointerPositionClampsToPath) {
    app::widget::Slider slider;

    slider.bind_path_hit_box(SDL_FPoint{10.0F, 0.0F}, SDL_FPoint{100.0F, 4.0F});
    slider.bind_pointer_hit_box(
        SDL_FPoint{10.0F, 0.0F},
        SDL_FPoint{20.0F, 8.0F}
    );

    slider.update_pointer_pos(200.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 110.0F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 100.0F);

    slider.update_pointer_pos(-20.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 10.0F);
    EXPECT_FLOAT_EQ(slider.get_pointer_hit_box().x, 0.0F);
}

TEST(SliderTest, ZeroLengthPathReportsZeroValue) {
    app::widget::Slider slider;

    slider.bind_path_hit_box(SDL_FPoint{25.0F, 0.0F}, SDL_FPoint{0.0F, 4.0F});
    slider.bind_pointer_hit_box(
        SDL_FPoint{25.0F, 0.0F},
        SDL_FPoint{10.0F, 8.0F}
    );

    EXPECT_FLOAT_EQ(slider.get_min_pos(), 25.0F);
    EXPECT_FLOAT_EQ(slider.get_max_pos(), 25.0F);
    EXPECT_FLOAT_EQ(slider.get_current_pos(), 25.0F);
    EXPECT_FLOAT_EQ(slider.get_slider_val(), 0.0F);
}

} // namespace app::test

// NOLINTEND(readability-magic-numbers)
