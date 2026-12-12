#pragma once

#include <cstdint>
#include <macros/enum_operator.hpp>
#include <ui/ui_slider.hpp>

namespace app::ui {

enum class VolumeSliderState : std::uint8_t {
    // condition
    kNormal    = 0,
    kHover     = 1 << 0,
    kDraggable = 1 << 1,

    // target
    kPointer   = 1 << 2,
    kPath      = 1 << 3,
    Size,
};

INSTALL_ENUM_OPERATOR(VolumeSliderState);

class VolumeSlider : public UiSlider {
  public:
    VolumeSlider() noexcept : UiSlider(variables::AssetId::kSliderPointer) {}

    void handle_on_hover(float x, float y) noexcept {
        if (has_state(VolumeSliderState::kDraggable)) {
            update_pointer_pos(x - m_slider_dst.x);
            return;
        }

        SDL_FPoint      pos{x, y};
        const SDL_FRect hit_box{m_slider_dst.x + m_pointer_hit_box.x,
                                m_slider_dst.y + m_pointer_hit_box.y,
                                m_pointer_hit_box.w, m_pointer_hit_box.h};

        if (SDL_PointInRectFloat(&pos, &hit_box)) {
            m_state   = VolumeSliderState::kPointer | VolumeSliderState::kHover;
            m_pointer = variables::AssetId::kSliderPointerHover;
            return;
        }

        m_state   = VolumeSliderState::kNormal;
        m_pointer = variables::AssetId::kSliderPointer;
    }

    void handle_on_click(float x, float y) noexcept {
        SDL_FPoint      pos{x, y};
        const SDL_FRect hit_box{m_slider_dst.x + m_pointer_hit_box.x,
                                m_slider_dst.y + m_pointer_hit_box.y,
                                m_pointer_hit_box.w, m_pointer_hit_box.h};

        if (SDL_PointInRectFloat(&pos, &hit_box)) {
            m_state =
                VolumeSliderState::kPointer | VolumeSliderState::kDraggable;
            m_pointer = variables::AssetId::kSliderPointerHover;
            return;
        }

        m_state   = VolumeSliderState::kNormal;
        m_pointer = variables::AssetId::kSliderPointer;
    }

    void handle_on_release() noexcept {
        if (has_state(VolumeSliderState::kDraggable)) {
            m_state   = VolumeSliderState::kNormal;
            m_pointer = variables::AssetId::kSliderPointer;
        }
    }

    [[nodiscard]] bool is_dragging() const noexcept {
        return has_state(VolumeSliderState::kDraggable);
    }

    [[nodiscard]] variables::AssetId get_pointer_asset_id() const noexcept {
        return m_pointer;
    }

    void set_dst_rect(SDL_FRect dst_rect) noexcept { m_slider_dst = dst_rect; }

    [[nodiscard]] SDL_FRect get_current_pointer_dst() const noexcept {
        const float min =
            m_slider_dst.w > m_slider_dst.h ? m_slider_dst.h : m_slider_dst.w;
        return SDL_FRect{m_slider_dst.x + m_curr_pos - (min * 0.5f),
                         m_slider_dst.y, min, min};
    }

    [[nodiscard]] SDL_FRect get_min_pointer_dst() const noexcept {
        const float min =
            m_slider_dst.w > m_slider_dst.h ? m_slider_dst.h : m_slider_dst.w;
        return SDL_FRect{m_slider_dst.x + m_min_pos - (min * 0.5f),
                         m_slider_dst.y, min, min};
    }

    [[nodiscard]] SDL_FRect get_max_pointer_dst() const noexcept {
        const float min =
            m_slider_dst.w > m_slider_dst.h ? m_slider_dst.h : m_slider_dst.w;
        return SDL_FRect{m_slider_dst.x + m_max_pos - (min * 0.5f),
                         m_slider_dst.y, min, min};
    }

    [[nodiscard]] SDL_FRect get_start_path_edge_dst() const noexcept {
        const float min =
            m_slider_dst.w > m_slider_dst.h ? m_slider_dst.h : m_slider_dst.w;
        return SDL_FRect{m_slider_dst.x, m_slider_dst.y, min, min};
    }

    [[nodiscard]] SDL_FRect get_end_path_edge_dst() const noexcept {
        const float min =
            m_slider_dst.w > m_slider_dst.h ? m_slider_dst.h : m_slider_dst.w;
        return SDL_FRect{m_slider_dst.x + m_slider_dst.w - min, m_slider_dst.y,
                         min, min};
    }

    [[nodiscard]] SDL_FRect get_path_dst() const noexcept {
        return SDL_FRect{m_slider_dst.x + m_path_hit_box.x,
                         m_slider_dst.y + m_path_hit_box.y, m_path_hit_box.w,
                         m_path_hit_box.h};
    }

  private:
    SDL_FRect          m_slider_dst{};
    variables::AssetId m_pointer{variables::AssetId::kSliderPointer};
    VolumeSliderState  m_state{VolumeSliderState::kNormal};

    [[nodiscard]] bool has_state(VolumeSliderState state) const noexcept {
        return static_cast<std::underlying_type_t<VolumeSliderState>>(
                   m_state & state) != 0;
    }
};

} // namespace app::ui