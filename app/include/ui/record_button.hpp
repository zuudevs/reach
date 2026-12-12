#pragma once

#include <ui/ui_button.hpp>

namespace app::ui {

enum class RecordBtnState : unsigned char {
    kNotRecording,
    kRecording,
    Size,
};

class RecordBtn final : public UiButton<RecordBtnState> {
  public:
    RecordBtn()
        : UiButton<RecordBtnState>(variables::AssetId::kNotRecording,
                                   RecordBtnState::kNotRecording),
          m_recording_asset_id(variables::AssetId::kRecording) {}

    variables::AssetId current_asset_id() const noexcept override {
        switch (m_state) {
        case RecordBtnState::kNotRecording:
            return m_default_asset_id;
        case RecordBtnState::kRecording:
            return m_recording_asset_id;
        default:
            return variables::AssetId::Size;
        }
    }

    void toggle() {
        auto current =
            static_cast<std::underlying_type_t<RecordBtnState>>(m_state);
        const auto size = static_cast<std::underlying_type_t<RecordBtnState>>(
            RecordBtnState::Size);
        current = (current + 1) % size;
        m_state = static_cast<RecordBtnState>(current);
    }

    void set_dst_rect(SDL_FRect dst_rect) noexcept override {
        m_dst_rect = dst_rect;
    }

  private:
    variables::AssetId m_recording_asset_id;

    void set_state(RecordBtnState state) noexcept override { m_state = state; }
};

} // namespace app::ui