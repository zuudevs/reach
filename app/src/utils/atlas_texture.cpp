#include <SDL3_image/SDL_image.h>
#include <utils/atlas_texture.hpp>

namespace app::util {

bool AtlasTexture::load_atlas(SDL_Renderer *renderer, const char *filepath) {
    SDL_Texture *tex = IMG_LoadTexture(renderer, filepath);
    if (!tex) {
        SDL_Log("Gagal load atlas %s: %s", filepath, SDL_GetError());
        return false;
    }

    SDL_SetTextureScaleMode(tex, SDL_SCALEMODE_LINEAR);
    m_atlas_texture.reset(tex);
    return true;
}

Sprite AtlasTexture::get(variables::AssetId asset_id) const noexcept {
    return Sprite{
        .texture  = m_atlas_texture.get(),
        .src_rect = variables::kAtlasRects[static_cast<std::size_t>(asset_id)]};
}

} // namespace app::util