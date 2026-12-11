#pragma once

#include <ui/ui_button.hpp>

namespace app::ui {

enum class MinimizeBtnState : unsigned char {
    kIdle,
    kHover,
    Size,
};

class MinimizeBtn final : public UiButton<MinimizeBtnState> {
  public:
    MinimizeBtn()
        : UiButton<MinimizeBtnState>(variables::AssetId::kMinimize,
                                     MinimizeBtnState::kIdle),
          m_hover_asset_id(variables::AssetId::kMinimizeHover) {}

    variables::AssetId current_asset_id() const noexcept override {
        switch (m_state) {
        case MinimizeBtnState::kIdle:
            return m_default_asset_id;
        case MinimizeBtnState::kHover:
            return m_hover_asset_id;
        default:
            return variables::AssetId::Size;
        }
    }

    void set_state(MinimizeBtnState state) noexcept override {
        m_state = state;
    }

    void set_dst_rect(SDL_FRect dst_rect) noexcept override {
        m_dst_rect = dst_rect;
    }

  private:
    variables::AssetId m_hover_asset_id;
};

} // namespace app::ui