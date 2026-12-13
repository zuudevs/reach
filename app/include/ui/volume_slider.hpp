#pragma once

#include <SDL3/SDL_events.h>
#include <SDL3/SDL_mouse.h>
#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>
#include <cstdint>
#include <functional>
#include <macros/enum_operator.hpp>
#include <string_view>
#include <utility>
#include <utils/algo.hpp>
#include <utils/atlas_texture.hpp>
#include <utils/color_hex.hpp>
#include <variables/atlas_data.hpp>
#include <widgets/drawable.hpp>
#include <widgets/slider.hpp>

namespace app::ui {

enum class VolumeSliderState : std::uint8_t {
    kNormal    = 0,
    kHover     = 1 << 0,
    kDraggable = 1 << 1,

    kPointer = 1 << 2,
    kPath    = 1 << 3,
    Size     = 9,
};

INSTALL_ENUM_OPERATOR(VolumeSliderState)

class VolumeSlider final : public widget::Slider, public widget::Drawable {
public:
    using ChangeCallback = std::function<void(float value)>;

    static constexpr float kIconSize        = 48.0F;
    static constexpr float kPointerIconSize = 12.0F;
    static constexpr float kPathIconWeight  = 4.0F;

    struct Colors {
        std::string_view active_path   = "#FFFFFF";
        std::string_view inactive_path = "#3A3A3A";
    };

    VolumeSlider() noexcept = default;

    explicit VolumeSlider(Colors colors) noexcept
        : colors_(colors) {}

    void set_on_change(ChangeCallback cb) noexcept {
        on_change_ = std::move(cb);
    }

    void set_colors(Colors colors) noexcept { colors_ = colors; }

    void set_disabled(bool disabled) noexcept {
        if (disabled_ == disabled) {
            return;
        }

        disabled_ = disabled;

        if (disabled_) {
            state_   = VolumeSliderState::kNormal;
            pointer_ = variable::AssetId::kSliderPointer;
        }
    }

    [[nodiscard]] bool is_disabled() const noexcept { return disabled_; }

    [[nodiscard]] bool is_dragging() const noexcept {
        return has_state(VolumeSliderState::kDraggable);
    }

    [[nodiscard]] variable::AssetId get_pointer_asset_id() const noexcept {
        return pointer_;
    }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        const float h = (available.y > 0.0F && available.y < kIconSize)
                            ? available.y
                            : kIconSize;
        const float w = util::max(0.0F, available.x);

        return SDL_FPoint{w, h};
    }

    void layout(const SDL_FRect &available) override {
        const float prev_ratio = get_slider_val();

        Drawable::layout(available);
        slider_dst_ = available;

        const float edge_size =
            slider_dst_.w < slider_dst_.h ? slider_dst_.w : slider_dst_.h;

        const float path_w = util::max(0.0F, slider_dst_.w - edge_size);

        bind_path_hit_box(
            SDL_FPoint{
                edge_size * 0.5F,
                (slider_dst_.h - kPathIconWeight) * 0.5F,
            },
            SDL_FPoint{path_w, kPathIconWeight}
        );

        bind_pointer_hit_box(
            SDL_FPoint{
                (edge_size - kPointerIconSize) * 0.5F,
                (slider_dst_.h - kPointerIconSize) * 0.5F,
            },
            SDL_FPoint{kPointerIconSize, kPointerIconSize}
        );

        set_slider_val(prev_ratio);
    }

    void render(SDL_Renderer *renderer) override {
        if ((renderer == nullptr) || slider_dst_.w <= 0.0F ||
            slider_dst_.h <= 0.0F) {
            return;
        }

        auto draw_rect = [&](std::string_view hex, const SDL_FRect &rect) {
            if (rect.w <= 0.0F || rect.h <= 0.0F) {
                return;
            }

            const auto [r, g, b, a] = util::rgb(hex);

            SDL_SetRenderDrawColor(renderer, r, g, b, a);
            SDL_RenderFillRect(renderer, &rect);
        };

        const SDL_FRect pointer_dst =
            disabled_ ? get_min_pointer_dst() : get_current_pointer_dst();

        const float pointer_center_x = pointer_dst.x + (pointer_dst.w * 0.5F);

        SDL_FRect path_rect = get_path_dst();
        const float total_w = path_rect.w;
        const float active_w =
            util::clamp(pointer_center_x - path_rect.x, 0.0F, total_w);

        path_rect.w = active_w;

        draw_rect(colors_.active_path, path_rect);

        path_rect.x += active_w;
        path_rect.w  = total_w - active_w;
        draw_rect(colors_.inactive_path, path_rect);

        const auto &atlas = util::AtlasTexture::get_instance();

        auto draw_sprite = [&](variable::AssetId id, const SDL_FRect &dst) {
            const auto sprite = atlas.get(id);

            if (sprite.texture && dst.w > 0.0F && dst.h > 0.0F) {
                SDL_RenderTexture(renderer, sprite.texture, &sprite.src, &dst);
            }
        };

        draw_sprite(
            variable::AssetId::kSliderStartEdge,
            get_start_path_edge_dst()
        );

        draw_sprite(variable::AssetId::kSliderEndEdge, get_end_path_edge_dst());
        draw_sprite(pointer_, pointer_dst);
    }

    void dispatch(SDL_Event *event) override {
        if (event == nullptr) {
            return;
        }

        if (disabled_) {
            state_   = VolumeSliderState::kNormal;
            pointer_ = variable::AssetId::kSliderPointer;
            return;
        }

        if (event->type == SDL_EVENT_MOUSE_BUTTON_DOWN &&
            event->button.button == SDL_BUTTON_LEFT) {
            const SDL_FPoint pos{event->button.x, event->button.y};
            const SDL_FRect ptr_box{
                slider_dst_.x + pointer_hit_box_.x,
                slider_dst_.y + pointer_hit_box_.y,
                pointer_hit_box_.w,
                pointer_hit_box_.h,
            };

            if (SDL_PointInRectFloat(&pos, &ptr_box)) {
                state_ =
                    VolumeSliderState::kPointer | VolumeSliderState::kDraggable;
                pointer_ = variable::AssetId::kSliderPointerHover;

                return;
            }

            if (SDL_PointInRectFloat(&pos, &slider_dst_)) {
                state_ =
                    VolumeSliderState::kPath | VolumeSliderState::kDraggable;
                pointer_ = variable::AssetId::kSliderPointerHover;
                apply_drag(event->button.x);

                return;
            }

            state_   = VolumeSliderState::kNormal;
            pointer_ = variable::AssetId::kSliderPointer;
        } else if (
            event->type == SDL_EVENT_MOUSE_BUTTON_UP &&
            event->button.button == SDL_BUTTON_LEFT
        ) {
            if (has_state(VolumeSliderState::kDraggable)) {
                const SDL_FPoint pos{event->button.x, event->button.y};
                const SDL_FRect ptr_box{
                    slider_dst_.x + pointer_hit_box_.x,
                    slider_dst_.y + pointer_hit_box_.y,
                    pointer_hit_box_.w,
                    pointer_hit_box_.h,
                };

                if (SDL_PointInRectFloat(&pos, &ptr_box)) {
                    state_ =
                        VolumeSliderState::kPointer | VolumeSliderState::kHover;
                    pointer_ = variable::AssetId::kSliderPointerHover;
                } else {
                    state_   = VolumeSliderState::kNormal;
                    pointer_ = variable::AssetId::kSliderPointer;
                }
            }
        } else if (event->type == SDL_EVENT_MOUSE_MOTION) {
            if (has_state(VolumeSliderState::kDraggable)) {
                apply_drag(event->motion.x);

                return;
            }

            const SDL_FPoint pos{event->motion.x, event->motion.y};
            const SDL_FRect ptr_box{
                slider_dst_.x + pointer_hit_box_.x,
                slider_dst_.y + pointer_hit_box_.y,
                pointer_hit_box_.w,
                pointer_hit_box_.h,
            };

            if (SDL_PointInRectFloat(&pos, &ptr_box)) {
                state_ =
                    VolumeSliderState::kPointer | VolumeSliderState::kHover;
                pointer_ = variable::AssetId::kSliderPointerHover;
                return;
            }

            state_   = VolumeSliderState::kNormal;
            pointer_ = variable::AssetId::kSliderPointer;
        } else if (
            (event->type == SDL_EVENT_WINDOW_MOUSE_LEAVE) &&
            (!has_state(VolumeSliderState::kDraggable))
        ) {
            state_   = VolumeSliderState::kNormal;
            pointer_ = variable::AssetId::kSliderPointer;
        }
    }

    [[nodiscard]] SDL_FRect get_current_pointer_dst() const noexcept {
        const float min =
            slider_dst_.w > slider_dst_.h ? slider_dst_.h : slider_dst_.w;

        return SDL_FRect{
            slider_dst_.x + curr_pos_ - (min * 0.5F),
            slider_dst_.y,
            min,
            min,
        };
    }

    [[nodiscard]] SDL_FRect get_min_pointer_dst() const noexcept {
        const float min =
            slider_dst_.w > slider_dst_.h ? slider_dst_.h : slider_dst_.w;

        return SDL_FRect{
            slider_dst_.x + min_pos_ - (min * 0.5F),
            slider_dst_.y,
            min,
            min,
        };
    }

    [[nodiscard]] SDL_FRect get_max_pointer_dst() const noexcept {
        const float min =
            slider_dst_.w > slider_dst_.h ? slider_dst_.h : slider_dst_.w;

        return SDL_FRect{
            slider_dst_.x + max_pos_ - (min * 0.5F),
            slider_dst_.y,
            min,
            min,
        };
    }

    [[nodiscard]] SDL_FRect get_start_path_edge_dst() const noexcept {
        const float min =
            slider_dst_.w > slider_dst_.h ? slider_dst_.h : slider_dst_.w;

        return SDL_FRect{slider_dst_.x, slider_dst_.y, min, min};
    }

    [[nodiscard]] SDL_FRect get_end_path_edge_dst() const noexcept {
        const float min =
            slider_dst_.w > slider_dst_.h ? slider_dst_.h : slider_dst_.w;

        return SDL_FRect{
            slider_dst_.x + slider_dst_.w - min,
            slider_dst_.y,
            min,
            min,
        };
    }

    [[nodiscard]] SDL_FRect get_path_dst() const noexcept {
        return SDL_FRect{
            slider_dst_.x + path_hit_box_.x,
            slider_dst_.y + path_hit_box_.y,
            path_hit_box_.w,
            path_hit_box_.h,
        };
    }

private:
    SDL_FRect slider_dst_{};
    variable::AssetId pointer_{variable::AssetId::kSliderPointer};
    VolumeSliderState state_{VolumeSliderState::kNormal};
    Colors colors_{};
    ChangeCallback on_change_;
    bool disabled_{false};

    void apply_drag(float mouse_x) noexcept {
        const float prev_val = get_slider_val();

        update_pointer_pos(mouse_x - slider_dst_.x);

        const float new_val = get_slider_val();

        if (new_val != prev_val && on_change_) {
            on_change_(new_val);
        }
    }

    [[nodiscard]] bool has_state(VolumeSliderState state) const noexcept {
        return static_cast<std::underlying_type_t<VolumeSliderState>>(
                   state_ & state
               ) != 0;
    }
};

} // namespace app::ui