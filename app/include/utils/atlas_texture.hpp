#pragma once

#include <SDL3/SDL_render.h>
#include <memory>
#include <variables/atlas_data.hpp>

namespace app::util {

struct Sprite {
    SDL_Texture *texture{nullptr};
    SDL_FRect    src{};
};

class AtlasTexture {
  public:
    ~AtlasTexture() = default;
    bool load_atlas(SDL_Renderer *renderer, const char *filepath);

    [[nodiscard]] Sprite get(variable::AssetId asset_id) const noexcept;

    [[nodiscard]] static inline AtlasTexture &GetInstance() noexcept {
        static AtlasTexture atlas_texture;
        return atlas_texture;
    }

  private:
    using texture_ptr_t =
        std::unique_ptr<SDL_Texture, decltype(&SDL_DestroyTexture)>;

    AtlasTexture() = default;

    texture_ptr_t m_atlas_texture{nullptr, SDL_DestroyTexture};
};

} // namespace app::util