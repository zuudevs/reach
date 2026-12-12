#include <ui/ui_layout.hpp>
#include <utils/color_hex.hpp>

namespace app::ui {

void UiLayout::recalculate(float winW, float winH) noexcept {
    constexpr float pad          = 12.0f;
    constexpr float gap          = 8.0f;
    constexpr float iconSize     = 48.0f;
    constexpr float startCanvasY = WINDOW_BAR_HEIGHT;

    m_logo.dst_rect              = {pad, 0.0f, iconSize, iconSize};

    m_close_btn.set_dst_rect({winW - iconSize, 0.0f, iconSize, iconSize});

    {
        const auto rect = m_close_btn.get_dst_rect();
        m_minimize_btn.set_dst_rect(
            {rect.x - iconSize, 0.0f, iconSize, iconSize});
    }

    m_bluetooth_btn.set_dst_rect({pad, WINDOW_BAR_HEIGHT, iconSize, iconSize});

    {
        const auto rect = m_bluetooth_btn.get_dst_rect();
        m_record_btn.set_dst_rect(
            {rect.x + rect.w + gap, WINDOW_BAR_HEIGHT, iconSize, iconSize});

        m_speaker_btn.set_dst_rect({pad, rect.y + rect.h, iconSize, iconSize});
    }

    constexpr auto pointerIconSize = 12.0f;
    constexpr auto pathIconWeigth  = 4.0f;
    {
        const auto  rect    = m_speaker_btn.get_dst_rect();
        const float sliderX = rect.x + rect.w + gap;
        const float sliderW = winW - pad - sliderX;

        m_volume_slider.set_dst_rect({sliderX, rect.y, sliderW, iconSize});
        m_volume_slider.bind_path_hit_box(
            SDL_FPoint{iconSize / 2.0f, (iconSize - pathIconWeigth) / 2.0f},
            SDL_FPoint{sliderW - iconSize, pathIconWeigth});
        m_volume_slider.bind_pointer_hit_box(
            SDL_FPoint{(iconSize - pointerIconSize) / 2.0f,
                       (iconSize - pointerIconSize) / 2.0f},
            SDL_FPoint{pointerIconSize, pointerIconSize});
    }
}

void UiLayout::handle_mouse_move(float mouseX, float mouseY) noexcept {
    if (m_volume_slider.is_dragging()) {
        m_volume_slider.handle_on_hover(mouseX, mouseY);
        return;
    }

    SDL_FPoint pt{mouseX, mouseY};

    if (SDL_PointInRectFloat(&pt, &m_close_btn.get_dst_rect())) {
        if (m_minimize_btn.get_state() == MinimizeBtnState::kHover) {
            m_minimize_btn.set_state(MinimizeBtnState::kIdle);
        }

        m_close_btn.set_state(CloseBtnState::kHover);
        m_volume_slider.handle_on_hover(mouseX, mouseY);
        return;
    }

    m_close_btn.set_state(CloseBtnState::kIdle);

    if (SDL_PointInRectFloat(&pt, &m_minimize_btn.get_dst_rect())) {
        m_minimize_btn.set_state(MinimizeBtnState::kHover);
        m_volume_slider.handle_on_hover(mouseX, mouseY);
        return;
    }

    m_minimize_btn.set_state(MinimizeBtnState::kIdle);

    if (m_speaker_btn.get_state() != SpeakerBtnState::kDisabled) {
        m_volume_slider.handle_on_click(mouseX, mouseY);
    }
}

void UiLayout::handle_mouse_click(float mouseX, float mouseY) noexcept {
    SDL_FPoint pt{mouseX, mouseY};

    if (SDL_PointInRectFloat(&pt, &m_bluetooth_btn.get_dst_rect())) {
        m_bluetooth_btn.toggle();
    }

    if (SDL_PointInRectFloat(&pt, &m_record_btn.get_dst_rect())) {
        m_record_btn.toggle();
    }

    if (SDL_PointInRectFloat(&pt, &m_speaker_btn.get_dst_rect())) {
        if (m_speaker_btn.get_state() != SpeakerBtnState::kDisabled) {
            m_speaker_btn.set_state(SpeakerBtnState::kDisabled);
        } else {
            auto val = m_volume_slider.get_slider_val();
            auto state =
                val > 50 ? SpeakerBtnState::kHigh : SpeakerBtnState::kLow;
            m_speaker_btn.set_state(state);
        }
    }

    if (m_speaker_btn.get_state() != SpeakerBtnState::kDisabled) {
        m_volume_slider.handle_on_click(mouseX, mouseY);
    }
}

void UiLayout::update(SDL_Event &event) noexcept {
    if (event.type == SDL_EVENT_MOUSE_BUTTON_UP) {
        m_volume_slider.handle_on_release();
    }

    if (m_speaker_btn.get_state() != SpeakerBtnState::kDisabled) {
        auto val = m_volume_slider.get_slider_val();
        m_speaker_btn.set_state(val > 50 ? SpeakerBtnState::kHigh
                                         : SpeakerBtnState::kLow);
    }
}

void UiLayout::render_ui(SDL_Renderer             *renderer,
                         const util::AtlasTexture &assets) noexcept {
    const auto driver_state = static_cast<BluetoothBtnState>(
        driver::BluetoothDriver::GetInstance().get_state());

    if (m_bluetooth_btn.get_state() != driver_state) {
        m_bluetooth_btn.set_state(driver_state);
    }

    auto draw_rect = [&](std::string_view color, const SDL_FRect *dst_rect) {
        auto [r, g, b, a] = util::rgb(color);
        SDL_SetRenderDrawColor(renderer, r, g, b, a);
        SDL_RenderFillRect(renderer, dst_rect);
    };

    draw_rect(m_winbar_color, &m_winbar_dst);
    draw_rect(m_canvas_color, &m_canvas_dst);
    {
        auto        r       = m_volume_slider.get_path_dst();
        const float total_w = r.w;

        SDL_FRect   pointer_dst{};

        if (m_speaker_btn.get_state() == SpeakerBtnState::kDisabled) {
            pointer_dst = m_volume_slider.get_min_pointer_dst();
        } else {
            pointer_dst = m_volume_slider.get_current_pointer_dst();
        }

        const float pointer_center_x = pointer_dst.x + (pointer_dst.w * 0.5f);

        r.w                          = pointer_center_x - r.x;
        draw_rect(m_slider_color, &r);

        r.x += r.w;
        r.w  = total_w - r.w;
        draw_rect(m_slider_path_off_color, &r);
    }

    auto draw = [&](variables::AssetId id, const SDL_FRect &dst) {
        const auto sprite = assets.get(id);
        SDL_RenderTexture(renderer, sprite.texture, &sprite.src_rect, &dst);
    };

    draw(m_logo.asset_id, m_logo.dst_rect);
    draw(m_close_btn.current_asset_id(), m_close_btn.get_dst_rect());
    draw(m_minimize_btn.current_asset_id(), m_minimize_btn.get_dst_rect());
    draw(m_bluetooth_btn.current_asset_id(), m_bluetooth_btn.get_dst_rect());
    draw(m_record_btn.current_asset_id(), m_record_btn.get_dst_rect());
    draw(m_speaker_btn.current_asset_id(), m_speaker_btn.get_dst_rect());
    draw(variables::AssetId::kSliderStartEdge,
         m_volume_slider.get_start_path_edge_dst());
    draw(variables::AssetId::kSliderEndEdge,
         m_volume_slider.get_end_path_edge_dst());
    if (m_speaker_btn.get_state() == SpeakerBtnState::kDisabled) {
        draw(m_volume_slider.get_pointer_asset_id(),
             m_volume_slider.get_min_pointer_dst());
    } else {
        draw(m_volume_slider.get_pointer_asset_id(),
             m_volume_slider.get_current_pointer_dst());
    }
}

UiLayoutHitTest UiLayout::get_hit_test_data() const noexcept {
    return UiLayoutHitTest{.drag_area_height  = m_winbar_dst.h,
                           .logo_btn_rect     = m_logo.dst_rect,
                           .minimize_btn_rect = m_minimize_btn.get_dst_rect(),
                           .close_btn_rect    = m_close_btn.get_dst_rect()};
}

} // namespace app::ui