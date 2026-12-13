#pragma once

#include <SDL3/SDL_events.h>
#include <SDL3/SDL_mouse.h>
#include <SDL3/SDL_render.h>
#include <array>
#include <cstddef>
#include <functional>
#include <utility>
#include <utils/atlas_texture.hpp>
#include <variables/atlas_data.hpp>
#include <widgets/button.hpp>

namespace app::ui {

template <widget::StateType STy>
class AtlasButton : public widget::Button<STy> {
public:
    static constexpr std::size_t kStateCount =
        static_cast<std::size_t>(STy::Size);
    static_assert(
        kStateCount > 0,
        "StateType must define at least one state before Size"
    );

    using AssetMap      = std::array<variable::AssetId, kStateCount>;
    using ClickCallback = std::function<void()>;
    using HoverCallback = std::function<void(bool hovered)>;

    static constexpr float kDefaultSize = 48.0F;

    AtlasButton(
        STy initial_state,
        AssetMap assets,
        ClickCallback on_click = nullptr,
        SDL_FPoint target_size = {kDefaultSize, kDefaultSize}
    ) noexcept
        : widget::Button<STy>(initial_state)
        , assets_(assets)
        , on_click_(std::move(on_click))
        , target_size_(target_size) {}

    AtlasButton(
        STy initial_state,
        AssetMap assets,
        ClickCallback on_click,
        float size
    ) noexcept
        : AtlasButton(
              initial_state,
              assets,
              std::move(on_click),
              SDL_FPoint{size, size}
          ) {}

    void set_state(STy state) noexcept override { this->state_ = state; }

    void set_assets(AssetMap assets) noexcept { assets_ = assets; }

    void set_on_click(ClickCallback on_click) noexcept {
        on_click_ = std::move(on_click);
    }

    void set_on_hover(HoverCallback on_hover) noexcept {
        on_hover_ = std::move(on_hover);
    }

    [[nodiscard]] bool is_hovered() const noexcept { return hovered_; }

    [[nodiscard]] variable::AssetId current_asset() const noexcept {
        const auto idx = static_cast<std::size_t>(this->state_);
        if (idx >= kStateCount) {
            return variable::AssetId::Size;
        }
        return assets_[idx];
    }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        if (available.x <= 0.0F || available.y <= 0.0F ||
            target_size_.x <= 0.0F || target_size_.y <= 0.0F) {
            return SDL_FPoint{0.0F, 0.0F};
        }

        const float aspect = target_size_.x / target_size_.y;
        float w = (target_size_.x < available.x) ? target_size_.x : available.x;
        float h = w / aspect;

        if (h > available.y) {
            h = available.y;
            w = h * aspect;
        }
        return SDL_FPoint{w, h};
    }

    void layout(const SDL_FRect &available) override {
        widget::Drawable::layout(available);

        if (available.w <= 0.0F || available.h <= 0.0F ||
            target_size_.y <= 0.0F) {
            set_dst(SDL_FRect{available.x, available.y, 0.0F, 0.0F});
            return;
        }

        const float aspect = target_size_.x / target_size_.y;

        float w = available.w;
        float h = w / aspect;

        if (h > available.h) {
            h = available.h;
            w = h * aspect;
        }

        set_dst(
            SDL_FRect{
                .x = available.x + ((available.w - w) * 0.5F),
                .y = available.y + ((available.h - h) * 0.5F),
                .w = w,
                .h = h,
            }
        );
    }

    void render(SDL_Renderer *renderer) override {
        if ((renderer == nullptr) || this->dst_.w <= 0.0F ||
            this->dst_.h <= 0.0F) {
            return;
        }

        const auto id = current_asset();
        if (id == variable::AssetId::Size) {
            return;
        }

        const auto sprite = util::AtlasTexture::get_instance().get(id);
        if (!sprite.texture) {
            return;
        }

        SDL_RenderTexture(renderer, sprite.texture, &sprite.src, &this->dst_);
    }

    void dispatch(SDL_Event *event) override {
        if (event == nullptr) {
            return;
        }

        if (event->type == SDL_EVENT_MOUSE_MOTION) {
            const bool now_hovered =
                this->is_triggered(event->motion.x, event->motion.y);

            if (now_hovered != hovered_) {
                hovered_ = now_hovered;

                if (on_hover_) {
                    on_hover_(hovered_);
                }
            }
        } else if (
            event->type == SDL_EVENT_MOUSE_BUTTON_UP &&
            event->button.button == SDL_BUTTON_LEFT
        ) {
            if (this->is_triggered(event->button.x, event->button.y) &&
                on_click_) {
                on_click_();
            }
        } else if (
            (event->type == SDL_EVENT_WINDOW_MOUSE_LEAVE) && (hovered_)
        ) {
            hovered_ = false;
            if (on_hover_) {
                on_hover_(false);
            }
        }
    }

protected:
    void set_dst(const SDL_FRect &dst) noexcept override { this->dst_ = dst; }

private:
    AssetMap assets_;
    ClickCallback on_click_;
    HoverCallback on_hover_;
    SDL_FPoint target_size_{kDefaultSize, kDefaultSize};
    bool hovered_{false};
};

} // namespace app::ui