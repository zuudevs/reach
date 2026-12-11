#include <ui/ui_layout.hpp>

namespace app::ui {

void UiLayout::recalculate(float winW, float winH) noexcept {
    constexpr float pad          = 12.0f;
    constexpr float gap          = 8.0f;
    constexpr float iconSize     = 48.0f;
    constexpr float startCanvasY = WINDOW_BAR_HEIGHT;

    m_win_bar.dst_rect = {0.0f, 0.0f, WINDOW_WIDTH, WINDOW_BAR_HEIGHT};
    m_canvas.dst_rect  = {0.0f, WINDOW_BAR_HEIGHT, WINDOW_WIDTH,
                          WINDOW_BAR_HEIGHT - APP_HEIGHT};
    m_logo.dst_rect    = {pad, 0.0f, iconSize, iconSize};

    m_close_btn.set_dst_rect({winW - iconSize, 0.0f, iconSize, iconSize});

    {
        const auto close_dst_rect = m_close_btn.get_destination();
        m_minimize_btn.set_dst_rect(
            {close_dst_rect.x - iconSize, 0.0f, iconSize, iconSize});
    }

    m_bluetooth_btn.set_dst_rect({pad, WINDOW_BAR_HEIGHT, iconSize, iconSize});

    {
        const auto bluetooth_dst_rect = m_bluetooth_btn.get_destination();
        m_record_btn.set_dst_rect(
            {bluetooth_dst_rect.x + bluetooth_dst_rect.w + gap,
             WINDOW_BAR_HEIGHT, iconSize, iconSize});
    }
}

void UiLayout::handle_mouse_move(float mouseX, float mouseY) noexcept {
    SDL_FPoint pt{mouseX, mouseY};

    if (SDL_PointInRectFloat(&pt, &m_close_btn.get_destination())) {
        if (m_minimize_btn.get_state() == MinimizeBtnState::kHover) {
            m_minimize_btn.set_state(MinimizeBtnState::kIdle);
        }

        m_close_btn.set_state(CloseBtnState::kHover);
        return;
    }

    m_close_btn.set_state(CloseBtnState::kIdle);

    if (SDL_PointInRectFloat(&pt, &m_minimize_btn.get_destination())) {
        m_minimize_btn.set_state(MinimizeBtnState::kHover);
        return;
    }

    m_minimize_btn.set_state(MinimizeBtnState::kIdle);
}

void UiLayout::handle_mouse_click(float mouseX, float mouseY) noexcept {
    SDL_FPoint pt{mouseX, mouseY};

    if (SDL_PointInRectFloat(&pt, &m_bluetooth_btn.get_destination())) {
        m_bluetooth_btn.toggle();
    }

    if (SDL_PointInRectFloat(&pt, &m_record_btn.get_destination())) {
        m_record_btn.toggle();
    }
}

void UiLayout::render_ui(SDL_Renderer             *renderer,
                         const util::AtlasTexture &assets) noexcept {
    const auto driver_state = static_cast<BluetoothBtnState>(
        driver::BluetoothDriver::GetInstance().get_state());

    if (m_bluetooth_btn.get_state() != driver_state) {
        m_bluetooth_btn.set_state(driver_state);
    }

    auto draw = [&](variables::AssetId id, const SDL_FRect &dst) {
        const auto sprite = assets.get(id);
        SDL_RenderTexture(renderer, sprite.texture, &sprite.src_rect, &dst);
    };

    draw(m_win_bar.asset_id, m_win_bar.dst_rect);
    draw(m_canvas.asset_id, m_canvas.dst_rect);
    draw(m_logo.asset_id, m_logo.dst_rect);
    draw(m_close_btn.current_asset_id(), m_close_btn.get_destination());
    draw(m_minimize_btn.current_asset_id(), m_minimize_btn.get_destination());
    draw(m_bluetooth_btn.current_asset_id(), m_bluetooth_btn.get_destination());
    draw(m_record_btn.current_asset_id(), m_record_btn.get_destination());
}

UiLayoutHitTest UiLayout::get_hit_test_data() const noexcept {
    return UiLayoutHitTest{.drag_area_height = m_win_bar.dst_rect.h,
                           .logo_btn_rect    = m_logo.dst_rect,
                           .minimize_btn_rect =
                               m_minimize_btn.get_destination(),
                           .close_btn_rect = m_close_btn.get_destination()};
}

} // namespace app::ui