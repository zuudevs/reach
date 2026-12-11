#pragma once

#include <SDL3/SDL_rect.h>
#include <variables/atlas_data.hpp>

namespace app::ui {

struct UiImage {
    variables::AssetId asset_id;
    SDL_FRect          dst_rect{};
};

} // namespace app::ui