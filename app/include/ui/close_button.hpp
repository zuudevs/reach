#pragma once

#include <ui/ui_button.hpp>

namespace app::ui {

enum class CloseBtnState : unsigned char {
    kIdle,
    kHover,
    Size,
};

class CloseBtn final : public UiButton<CloseBtnState> {
  public:
    CloseBtn()
        : UiButton<CloseBtnState>(variables::AssetId::kClose,
                                  CloseBtnState::kIdle),
          m_hover_asset_id(variables::AssetId::kCloseHover) {}

    variables::AssetId current_asset_id() const noexcept override {
        switch (m_state) {
        case CloseBtnState::kIdle:
            return m_default_asset_id;
        case CloseBtnState::kHover:
            return m_hover_asset_id;
        default:
            return variables::AssetId::Size;
        }
    }

    void set_state(CloseBtnState state) noexcept override { m_state = state; }

    void set_dst_rect(SDL_FRect dst_rect) noexcept override {
        m_dst_rect = dst_rect;
    }

  private:
    variables::AssetId m_hover_asset_id;
};

} // namespace app::ui