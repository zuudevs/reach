#pragma once

#include <SDL3/SDL_events.h>
#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>
#include <SDL3/SDL_video.h>
#include <ui/atlas_icon.hpp>
#include <ui/icon_button.hpp>
#include <utility>
#include <widgets/box.hpp>
#include <widgets/container.hpp>
#include <widgets/drawable.hpp>

namespace app::ui {

class WindowBar : public widget::Drawable {
  public:
    static constexpr widget::Container::Padding kPadding = {.left = 8.0f};
    static constexpr float                      kWindowBarHeight = 48.0f;
    static constexpr const char                *kFill            = "#181818";

    explicit WindowBar(float window_w)
        : widget::Drawable(),
          bg_(SDL_FRect{0.0f, 0.0f, window_w, kWindowBarHeight}, kFill),
          container_(widget::Container::Config{
              .direction   = widget::Container::Direction::kRow,
              .main_align  = widget::Container::MainAlign::kSpaceBetween,
              .cross_align = widget::Container::CrossAlign::kCenter,
              .gap         = 0.0f,
              .padding     = kPadding,
          }) {
        logo_ = &container_.emplace<AtlasIcon>(variable::AssetId::kLogo);

        auto &right_side =
            container_.emplace<widget::Container>(widget::Container::Config{
                .direction   = widget::Container::Direction::kRow,
                .main_align  = widget::Container::MainAlign::kEnd,
                .cross_align = widget::Container::CrossAlign::kCenter,
            });

        minimize_btn_ = &right_side.emplace<IconButton>(
            variable::AssetId::kMinimize, variable::AssetId::kMinimizeHover,
            [this]() {
                if (window_) {
                    SDL_MinimizeWindow(window_);
                }
            });

        close_btn_ = &right_side.emplace<IconButton>(
            variable::AssetId::kClose, variable::AssetId::kCloseHover, []() {
                SDL_Event quit_event{};
                quit_event.type = SDL_EVENT_QUIT;
                SDL_PushEvent(&quit_event);
            });

        layout(bg_.dst_);
    }

    void set_on_minimize(IconButton::ClickCallback cb) noexcept {
        if (minimize_btn_) {
            minimize_btn_->set_on_click(std::move(cb));
        }
    }

    void set_on_close(IconButton::ClickCallback cb) noexcept {
        if (close_btn_) {
            close_btn_->set_on_click(std::move(cb));
        }
    }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        return SDL_FPoint{
            .x = available.x > 0.0f ? available.x : bg_.dst_.w,
            .y = kWindowBarHeight,
        };
    }

    void layout(const SDL_FRect &available) override {
        Drawable::layout(available);
        bg_.dst_ = available;
        container_.layout(bg_.dst_);
    }

    void render(SDL_Renderer *renderer) override {
        bg_.render(renderer);
        container_.render(renderer);
    }

    void dispatch(SDL_Event *event) override { container_.dispatch(event); }

    void attach_hit_test(SDL_Window *window) {
        window_ = window;
        SDL_SetWindowHitTest(window, &WindowBar::window_hit_test, this);
    }

    void detach_hit_test(SDL_Window *window) {
        SDL_SetWindowHitTest(window, nullptr, nullptr);
        if (window_ == window) {
            window_ = nullptr;
        }
    }

  private:
    widget::Box                      bg_{};
    widget::Container                container_{};
    SDL_Window                      *window_{nullptr};
    AtlasIcon                       *logo_{nullptr};
    IconButton                      *minimize_btn_{nullptr};
    IconButton                      *close_btn_{nullptr};

    static SDL_HitTestResult SDLCALL window_hit_test(SDL_Window * /*window*/,
                                                     const SDL_Point *area,
                                                     void            *data) {
        const auto *self = static_cast<WindowBar *>(data);
        if (!self || !area) {
            return SDL_HITTEST_NORMAL;
        }

        const float mx = static_cast<float>(area->x);
        const float my = static_cast<float>(area->y);

        if (self->close_btn_ && self->close_btn_->is_triggered(mx, my)) {
            return SDL_HITTEST_NORMAL;
        }

        if (self->minimize_btn_ && self->minimize_btn_->is_triggered(mx, my)) {
            return SDL_HITTEST_NORMAL;
        }

        const SDL_FPoint posf{mx, my};
        if (SDL_PointInRectFloat(&posf, &self->bg_.dst_)) {
            return SDL_HITTEST_DRAGGABLE;
        }

        return SDL_HITTEST_NORMAL;
    }
};

} // namespace app::ui