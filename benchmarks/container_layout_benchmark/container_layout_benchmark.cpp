// Container layout benchmark for the Reach widget tree.
//
// The benchmark measures the production container code in
// app/include/widgets/container.hpp over the widget tree that
// app/src/main.cpp builds at startup. That tree is the hot path of the
// application: main.cpp re-lays out the whole root container on every
// recording-timer tick and on every window resize.
//
// The leaf widgets are stand-ins that reproduce the measure() contract of the
// real widgets without requiring an SDL renderer, a TTF font, or an atlas
// texture. Using the real widgets would measure SDL and font rendering
// instead of the container arithmetic. The measurement contract covers the
// real widget headers and this file in its dataset checksum, so a change to
// either invalidates the recorded baseline.

#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>
#include <benchmark/benchmark.h>
#include <memory>
#include <widgets/container.hpp>
#include <widgets/drawable.hpp>

namespace {

// The default Reach window is 480 x 144: a 48 px window bar above a 96 px
// application area. These values mirror app/CMakeLists.txt.
constexpr float kWindowWidth     = 480.0F;
constexpr float kAppHeight       = 96.0F;
constexpr float kWindowBarHeight = 48.0F;

// The atlas icons used by the Bluetooth, record, and speaker buttons are 48 px
// squares. See ui::AtlasButton::kDefaultSize.
constexpr float kIconSize = 48.0F;

// The production timer label renders "00:00:00" with the regular Noto Sans
// font at 24 px. The stand-in reports a representative extent of that text so
// the label does not need a TTF font; the value only has to be a realistic
// non-zero size because the container clamps it against the available space.
constexpr float kTimerLabelWidth  = 95.0F;
constexpr float kTimerLabelHeight = 33.0F;

// The application body is inset by 8 px on the left and the right, and the
// button groups inside a row are separated by an 8 px gap.
constexpr float kBodyInset = 8.0F;
constexpr float kButtonGap = 8.0F;

// Mirrors ui::WindowBar::measure. The window bar spans the full width.
class WindowBarStandIn final : public app::widget::Drawable {
public:
    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        return SDL_FPoint{
            .x = available.x > 0.0F ? available.x : kWindowWidth,
            .y = kWindowBarHeight,
        };
    }

    void render(SDL_Renderer *renderer) override { (void)renderer; }
};

// Mirrors ui::AtlasButton::measure, which scales a square icon down to fit
// the available space.
class AtlasButtonStandIn final : public app::widget::Drawable {
public:
    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        if (available.x <= 0.0F || available.y <= 0.0F) {
            return SDL_FPoint{0.0F, 0.0F};
        }

        float width  = kIconSize < available.x ? kIconSize : available.x;
        float height = width;

        if (height > available.y) {
            height = available.y;
            width  = height;
        }

        return SDL_FPoint{width, height};
    }

    void render(SDL_Renderer *renderer) override { (void)renderer; }
};

// Mirrors ui::VolumeSlider::measure, which fills the available width and
// keeps a 48 px height.
class VolumeSliderStandIn final : public app::widget::Drawable {
public:
    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        const float height = (available.y > 0.0F && available.y < kIconSize)
                                 ? available.y
                                 : kIconSize;
        const float width  = available.x > 0.0F ? available.x : 0.0F;

        return SDL_FPoint{width, height};
    }

    void layout(const SDL_FRect &available) override {
        app::widget::Drawable::layout(available);
        last_bounds_ = available;
    }

    void render(SDL_Renderer *renderer) override { (void)renderer; }

    [[nodiscard]] SDL_FRect last_bounds() const noexcept {
        return last_bounds_;
    }

private:
    SDL_FRect last_bounds_{};
};

// Mirrors widget::Label::measure, which reports the text extent clamped
// against the available space.
class TimerLabelStandIn final : public app::widget::Drawable {
public:
    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        float width  = kTimerLabelWidth;
        float height = kTimerLabelHeight;

        if (available.x > 0.0F && width > available.x) {
            width = available.x;
        }

        if (available.y > 0.0F && height > available.y) {
            height = available.y;
        }

        return SDL_FPoint{width, height};
    }

    void render(SDL_Renderer *renderer) override { (void)renderer; }
};

// The Reach application tree. The structure, gaps, padding, and alignments
// mirror app/src/main.cpp.
struct ApplicationTree {
    std::unique_ptr<app::widget::Container> root;
    VolumeSliderStandIn *volume_slider{nullptr};
};

ApplicationTree buildApplicationTree() {
    auto root =
        std::make_unique<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kColumn,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kStretch,
            .gap         = 0.0F,
        });

    root->emplace<WindowBarStandIn>();

    auto &body =
        root->emplace<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kColumn,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kStretch,
            .padding     = app::widget::Container::Padding{
                .left  = kBodyInset,
                .right = kBodyInset,
            },
        });

    auto &row1 =
        body.emplace<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kSpaceBetween,
            .cross_align = app::widget::Container::CrossAlign::kCenter,
        });

    auto &lgroup =
        row1.emplace<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kStart,
            .gap         = kButtonGap,
        });

    lgroup.emplace<AtlasButtonStandIn>();
    lgroup.emplace<AtlasButtonStandIn>();

    auto &rgroup =
        row1.emplace<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kEnd,
            .cross_align = app::widget::Container::CrossAlign::kCenter,
        });

    rgroup.emplace<TimerLabelStandIn>();

    auto &row2 =
        body.emplace<app::widget::Container>(app::widget::Container::Config{
            .direction   = app::widget::Container::Direction::kRow,
            .main_align  = app::widget::Container::MainAlign::kStart,
            .cross_align = app::widget::Container::CrossAlign::kCenter,
            .gap         = kButtonGap,
        });

    row2.emplace<AtlasButtonStandIn>();
    auto &volume_slider = row2.emplace<VolumeSliderStandIn>();

    return ApplicationTree{
        .root          = std::move(root),
        .volume_slider = &volume_slider,
    };
}

// Google Benchmark requires the benchmark functions to keep the BM_ prefix,
// which does not match the camelBack function naming of the repository.
// NOLINTNEXTLINE(readability-identifier-naming)
void BM_ContainerLayout(benchmark::State &state) {
    ApplicationTree tree = buildApplicationTree();

    const SDL_FRect bounds{
        .x = 0.0F,
        .y = 0.0F,
        .w = kWindowWidth,
        .h = kWindowBarHeight + kAppHeight,
    };

    for (auto iteration : state) {
        (void)iteration;
        tree.root->layout(bounds);
        SDL_FRect laid_out = tree.volume_slider->last_bounds();
        benchmark::DoNotOptimize(laid_out.w);
    }
}

// NOLINTNEXTLINE(readability-identifier-naming)
void BM_ContainerMeasure(benchmark::State &state) {
    ApplicationTree tree = buildApplicationTree();

    const SDL_FPoint available{kWindowWidth, kWindowBarHeight + kAppHeight};

    for (auto iteration : state) {
        (void)iteration;
        SDL_FPoint size = tree.root->measure(available);
        benchmark::DoNotOptimize(size.x);
    }
}

} // namespace

BENCHMARK(BM_ContainerLayout)->Threads(1);
BENCHMARK(BM_ContainerMeasure)->Threads(1);
