#pragma once

#include <SDL3/SDL_render.h>
#include <type_traits>
#include <ui/bluetooth_button.hpp>
#include <ui/close_button.hpp>
#include <ui/minimize_button.hpp>
#include <ui/record_button.hpp>
#include <ui/ui_image.hpp>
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
    void render_ui(SDL_Renderer             *renderer,
                   const util::AtlasTexture &assets) noexcept;

    template <typename T>
    [[nodiscard]] SDL_FRect get_btn_dst_rect() const noexcept {
        if constexpr (std::is_same_v<T, MinimizeBtn>) {
            return m_minimize_btn.get_destination();
        } else if constexpr (std::is_same_v<T, CloseBtn>) {
            return m_close_btn.get_destination();
        } else if constexpr (std::is_same_v<T, BluetoothBtn>) {
            return m_bluetooth_btn.get_destination();
        } else if constexpr (std::is_same_v<T, RecordBtn>) {
            return m_record_btn.get_destination();
        } else {
            return SDL_FRect{};
        }
    }

    [[nodiscard]] UiLayoutHitTest get_hit_test_data() const noexcept;

  private:
    UiImage      m_logo{variables::AssetId::kLogo};
    UiImage      m_win_bar{variables::AssetId::kBgCard};
    UiImage      m_canvas{variables::AssetId::kBgDark};

    MinimizeBtn  m_minimize_btn;
    CloseBtn     m_close_btn;
    BluetoothBtn m_bluetooth_btn;
    RecordBtn    m_record_btn;
};

} // namespace app::ui