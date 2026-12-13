#pragma once

#include <SDL3/SDL_render.h>
#include <utils/atlas_texture.hpp>
#include <widgets/drawable.hpp>
#include <widgets/image.hpp>

namespace app::ui {

class LogoImage : public widget::Drawable {
  public:
    static constexpr SDL_FRect kDstIcon = {0.0f, 0.0f, 48.0f, 48.0f};

    LogoImage()                         = default;
    ~LogoImage() override               = default;

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        if (available.x <= 0.0f || available.y <= 0.0f) {
            return SDL_FPoint{0.0f, 0.0f};
        }

        const float max_side =
            (available.x < available.y) ? available.x : available.y;
        const float side = (kDstIcon.w < max_side) ? kDstIcon.w : max_side;
        return SDL_FPoint{side, side};
    }

    void layout(const SDL_FRect &available) override {
        Drawable::layout(available);

        const float side =
            (available.w < available.h) ? available.w : available.h;
        if (side <= 0.0f) {
            image_.dst_ = SDL_FRect{available.x, available.y, 0.0f, 0.0f};
            return;
        }

        image_.dst_ = SDL_FRect{
            .x = available.x + (available.w - side) * 0.5f,
            .y = available.y + (available.h - side) * 0.5f,
            .w = side,
            .h = side,
        };
    }

    void render(SDL_Renderer *renderer) override {
        const auto sprite =
            util::AtlasTexture::GetInstance().get(variable::AssetId::kLogo);
        if (!sprite.texture) {
            return;
        }

        image_.set_texture(sprite.texture);
        image_.render(renderer, &sprite.src);
    }

  private:
    widget::Image image_{};
};

} // namespace app::ui