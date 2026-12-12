#pragma once

#include <SDL3/SDL_render.h>
#include <string_view>
#include <type_traits>
#include <ui/bluetooth_button.hpp>
#include <ui/close_button.hpp>
#include <ui/minimize_button.hpp>
#include <ui/record_button.hpp>
#include <ui/speaker_button.hpp>
#include <ui/ui_image.hpp>
#include <ui/volume_slider.hpp>
#include <utils/atlas_texture.hpp>

namespace app::ui {

struct UiLayoutHitTest {
    float     drag_area_height;
    SDL_FRect logo_btn_rect;
    SDL_FRect minimize_btn_rect;
    SDL_FRect close_btn_rect;
};

class UiLayout {
  public:
    UiLayout() = default;

    void recalculate(float winW, float winH) noexcept;
    void handle_mouse_move(float mouseX, float mouseY) noexcept;
    void handle_mouse_click(float mouseX, float mouseY) noexcept;
    void update(SDL_Event &event) noexcept;
    void render_ui(SDL_Renderer             *renderer,
                   const util::AtlasTexture &assets) noexcept;

    template <typename T>
    [[nodiscard]] SDL_FRect get_btn_dst_rect() const noexcept {
        if constexpr (std::is_same_v<T, MinimizeBtn>) {
            return m_minimize_btn.get_dst_rect();
        } else if constexpr (std::is_same_v<T, CloseBtn>) {
            return m_close_btn.get_dst_rect();
        } else if constexpr (std::is_same_v<T, BluetoothBtn>) {
            return m_bluetooth_btn.get_dst_rect();
        } else if constexpr (std::is_same_v<T, RecordBtn>) {
            return m_record_btn.get_dst_rect();
        } else {
            return SDL_FRect{};
        }
    }

    [[nodiscard]] UiLayoutHitTest get_hit_test_data() const noexcept;

  private:
    UiImage      m_logo{variables::AssetId::kLogo};
    VolumeSlider m_volume_slider;
    SDL_FRect    m_winbar_dst{0.0f, 0.0f, WINDOW_WIDTH, WINDOW_BAR_HEIGHT};
    SDL_FRect m_canvas_dst{0.0f, WINDOW_BAR_HEIGHT, WINDOW_WIDTH, APP_HEIGHT};
    std::string_view m_winbar_color          = "#181818";
    std::string_view m_canvas_color          = "#202020";
    std::string_view m_slider_color          = "#d9d9d9";
    std::string_view m_pointer_hover_color   = "#878787";
    std::string_view m_slider_path_off_color = "#404040";

    MinimizeBtn      m_minimize_btn;
    CloseBtn         m_close_btn;
    BluetoothBtn     m_bluetooth_btn;
    RecordBtn        m_record_btn;
    SpeakerBtn       m_speaker_btn;
};

} // namespace app::ui