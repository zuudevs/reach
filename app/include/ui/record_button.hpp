#pragma once

#include "atlas_button.hpp"
namespace app::ui {

enum class RecordBtnState : unsigned char {
    kNotRecording,
    kRecording,
    Size,
};

class RecordBtn final : public AtlasButton<RecordBtnState> {
  public:
    RecordBtn()
        : AtlasButton<RecordBtnState>(
              RecordBtnState::kNotRecording,
              {variable::AssetId::kNotRecording, variable::AssetId::kRecording},
              [this]() { this->toggle(); }) {}

    void toggle() {
        auto current =
            static_cast<std::underlying_type_t<RecordBtnState>>(state_);
        const auto size = static_cast<std::underlying_type_t<RecordBtnState>>(
            RecordBtnState::Size);
        current = (current + 1) % size;
        state_  = static_cast<RecordBtnState>(current);
    }

    void render(SDL_Renderer *renderer) override {
        AtlasButton<RecordBtnState>::render(renderer);
    }
};

} // namespace app::ui