#pragma once

#include <ui/ui_button.hpp>

namespace app::ui {

enum class SpeakerBtnState : unsigned char {
    kDisabled,
    kLow,
    kHigh,
    Size,
};

class SpeakerBtn final : public UiButton<SpeakerBtnState> {
  public:
    SpeakerBtn()
        : UiButton<SpeakerBtnState>(variables::AssetId::kSpeakerDisabled,
                                    SpeakerBtnState::kDisabled),
          m_low_asset_id(variables::AssetId::kSpeakerLow),
          m_high_asset_id(variables::AssetId::kSpeakerHigh) {}

    variables::AssetId current_asset_id() const noexcept override {
        switch (m_state) {
        case SpeakerBtnState::kDisabled:
            return variables::AssetId::kSpeakerDisabled;
        case SpeakerBtnState::kLow:
            return variables::AssetId::kSpeakerLow;
        case SpeakerBtnState::kHigh:
            return variables::AssetId::kSpeakerHigh;
        default:
            return variables::AssetId::Size;
        }
    }

    void set_state(SpeakerBtnState state) noexcept override { m_state = state; }

    void set_dst_rect(SDL_FRect dst_rect) noexcept override {
        m_dst_rect = dst_rect;
    }

  private:
    variables::AssetId m_low_asset_id;
    variables::AssetId m_high_asset_id;
};

} // namespace app::ui