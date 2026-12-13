#pragma once

#include <SDL3/SDL_rect.h>
#include <utils/algo.hpp>

namespace app::widget {

class Slider {
  public:
    Slider() noexcept          = default;
    virtual ~Slider() noexcept = default;

    void bind_pointer_hit_box(SDL_FPoint rel_pos, SDL_FPoint size) noexcept {
        pointer_hit_box_ = {rel_pos.x, rel_pos.y, size.x, size.y};
        recalculate_bounds();
    }

    void bind_path_hit_box(SDL_FPoint rel_pos, SDL_FPoint size) noexcept {
        path_hit_box_ = {rel_pos.x, rel_pos.y, size.x, size.y};
        recalculate_bounds();
    }

    [[nodiscard]] float get_slider_val() const noexcept {
        const float ratio = get_pos_ratio(min_pos_, max_pos_, curr_pos_);
        return util::clamp(ratio, 0.0f, 1.0f);
    }

    void set_slider_val(float ratio) noexcept {
        const float clamped = util::clamp(ratio, 0.0f, 1.0f);
        update_pointer_pos(min_pos_ + clamped * (max_pos_ - min_pos_));
    }

    [[nodiscard]] constexpr float get_current_pos() const noexcept {
        return curr_pos_;
    }

    [[nodiscard]] constexpr const SDL_FRect &
    get_pointer_hit_box() const noexcept {
        return pointer_hit_box_;
    }

    [[nodiscard]] constexpr const SDL_FRect &get_path_hit_box() const noexcept {
        return path_hit_box_;
    }

    [[nodiscard]] constexpr float get_min_pos() const noexcept {
        return min_pos_;
    }

    [[nodiscard]] constexpr float get_max_pos() const noexcept {
        return max_pos_;
    }

    void update_pointer_pos(float target_pos) noexcept {
        const float clamped_center =
            util::clamp(target_pos, min_pos_, max_pos_);
        curr_pos_          = clamped_center;
        pointer_hit_box_.x = clamped_center - (pointer_hit_box_.w * 0.5f);
    }

    void set_min_pos() noexcept { update_pointer_pos(min_pos_); }
    void set_max_pos() noexcept { update_pointer_pos(max_pos_); }

  protected:
    SDL_FRect pointer_hit_box_{};
    SDL_FRect path_hit_box_{};
    float     min_pos_{};
    float     max_pos_{};
    float     curr_pos_{};

    void      recalculate_bounds() noexcept {
        const float half_w = pointer_hit_box_.w * 0.5f;
        min_pos_           = path_hit_box_.x;
        max_pos_           = path_hit_box_.x + path_hit_box_.w;

        if (min_pos_ > max_pos_) {
            max_pos_ = min_pos_;
        }

        curr_pos_ =
            util::clamp(pointer_hit_box_.x + half_w, min_pos_, max_pos_);
        pointer_hit_box_.x = curr_pos_ - half_w;
    }

    [[nodiscard]] static constexpr float
    get_pos_ratio(float min_pos, float max_pos, float current_pos) noexcept {
        const float span = max_pos - min_pos;
        if (span <= 0.0f) {
            return 0.0f;
        }
        return (current_pos - min_pos) / span;
    }
};

} // namespace app::widget