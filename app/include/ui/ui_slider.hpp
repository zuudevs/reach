#pragma once

#include <SDL3/SDL_rect.h>
#include <algorithm>
#include <type_traits>
#include <variables/atlas_data.hpp>

namespace app::ui {

namespace {

template <typename T>
    requires(std::is_integral_v<T> || std::is_floating_point_v<T>)
[[nodiscard]] constexpr T clamp(T val, T min, T max) noexcept {
    if (min > max) {
        std::swap(min, max);
    }
    return val < min ? min : (val > max ? max : val);
}

} // namespace

class UiSlider {
  public:
    UiSlider(variables::AssetId asset_id) noexcept {}
    ~UiSlider() = default;

    void bind_pointer_hit_box(SDL_FPoint rel_pos, SDL_FPoint size) noexcept {
        m_pointer_hit_box = {rel_pos.x, rel_pos.y, size.x, size.y};
        recalculate_bounds();
    }

    void bind_path_hit_box(SDL_FPoint rel_pos, SDL_FPoint size) noexcept {
        m_path_hit_box = {rel_pos.x, rel_pos.y, size.x, size.y};
        recalculate_bounds();
    }

    [[nodiscard]] float get_slider_val() const noexcept {
        const float ratio =
            clamp(get_pos_ratio(m_min_pos, m_max_pos, m_curr_pos), 0.0f, 1.0f);
        return ratio * 100.0f;
    }

    [[nodiscard]] constexpr float get_current_pos() const noexcept {
        return m_curr_pos;
    }

    [[nodiscard]] constexpr const SDL_FRect &
    get_pointer_hit_box() const noexcept {
        return m_pointer_hit_box;
    }

    [[nodiscard]] constexpr const SDL_FRect &get_path_hit_box() const noexcept {
        return m_path_hit_box;
    }

    [[nodiscard]] consteval const float get_min_pos() const noexcept {
        return m_min_pos;
    }
    [[nodiscard]] consteval const float get_max_pos() const noexcept {
        return m_max_pos;
    }

    void update_pointer_pos(float target_pos) noexcept {
        const float clamped_center = clamp(target_pos, m_min_pos, m_max_pos);
        m_curr_pos                 = clamped_center;
        m_pointer_hit_box.x = clamped_center - (m_pointer_hit_box.w * 0.5f);
    }

    void set_min_pos() noexcept { m_curr_pos = m_min_pos; }
    void set_max_pos() noexcept { m_curr_pos = m_max_pos; }

  protected:
    SDL_FRect m_pointer_hit_box{};
    SDL_FRect m_path_hit_box{};
    float     m_min_pos{};
    float     m_max_pos{};
    float     m_curr_pos{};

    void      recalculate_bounds() noexcept {
        const float half_w = m_pointer_hit_box.w * 0.5f;
        m_min_pos          = m_path_hit_box.x;
        m_max_pos          = m_path_hit_box.x + m_path_hit_box.w;

        if (m_min_pos > m_max_pos) {
            m_max_pos = m_min_pos;
        }

        m_curr_pos = clamp(m_pointer_hit_box.x + half_w, m_min_pos, m_max_pos);
        m_pointer_hit_box.x = m_curr_pos - half_w;
    }

    [[nodiscard]] static constexpr float
    get_pos_ratio(float min_pos, float max_pos, float current_pos) noexcept {
        const float span = max_pos - min_pos;
        if (span == 0.0f) {
            return 0.0f;
        }
        return (current_pos - min_pos) / span;
    }
};

} // namespace app::ui