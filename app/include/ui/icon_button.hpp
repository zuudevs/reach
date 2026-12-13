#pragma once

#include <ui/atlas_button.hpp>

namespace app::ui {

enum class HoverBtnState : std::uint8_t {
    kIdle,
    kHover,
    Size,
};

class IconButton final : public AtlasButton<HoverBtnState> {
public:
    IconButton(
        variable::AssetId idle_asset,
        variable::AssetId hover_asset,
        ClickCallback on_click = nullptr,
        float size             = kDefaultSize
    ) noexcept
        : AtlasButton<HoverBtnState>(
              HoverBtnState::kIdle,
              {idle_asset, hover_asset},
              std::move(on_click),
              size
          ) {
        set_on_hover([this](bool hovered) {
            set_state(hovered ? HoverBtnState::kHover : HoverBtnState::kIdle);
        });
    }
};

} // namespace app::ui