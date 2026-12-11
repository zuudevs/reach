#pragma once

#include <SDL3/SDL_render.h>
#include <memory>
#include <variables/atlas_data.hpp>

namespace app::util {

struct Sprite {
    SDL_Texture *texture{nullptr};
    SDL_FRect    src_rect{};
};

class AtlasTexture {
  public:
    AtlasTexture()  = default;
    ~AtlasTexture() = default;
    bool load_atlas(SDL_Renderer *renderer, const char *filepath);

    [[nodiscard]] Sprite get(variables::AssetId asset_id) const noexcept;

  private:
    using texture_ptr_t =
        std::unique_ptr<SDL_Texture, decltype(&SDL_DestroyTexture)>;

    texture_ptr_t m_atlas_texture{nullptr, SDL_DestroyTexture};
};

} // namespace app::util