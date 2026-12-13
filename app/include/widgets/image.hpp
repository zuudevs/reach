#pragma once

#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>

namespace app::widget {

class Image {
  public:
    SDL_FRect dst_{};

    Image() noexcept = default;
    Image(SDL_Texture *texture, const SDL_FRect &dst) noexcept
        : texture_(texture), dst_(dst) {}

    void set_texture(SDL_Texture *texture) noexcept { texture_ = texture; }

    [[nodiscard]] SDL_Texture *get_texture() const noexcept { return texture_; }

    void render(SDL_Renderer *renderer, const SDL_FRect *src = nullptr) const {
        if (!renderer || !texture_ || dst_.w <= 0.0f || dst_.h <= 0.0f) {
            return;
        }
        SDL_RenderTexture(renderer, texture_, src, &dst_);
    }

  private:
    SDL_Texture *texture_{nullptr};
};

} // namespace app::widget