#pragma once

#include <SDL3/SDL_render.h>
#include <utils/atlas_texture.hpp>
#include <variables/atlas_data.hpp>
#include <widgets/drawable.hpp>
#include <widgets/image.hpp>

namespace app::ui {

class AtlasIcon : public widget::Drawable {
public:
    explicit AtlasIcon(
        variable::AssetId id,
        SDL_FPoint target_size = {48.0F, 48.0F}
    ) noexcept
        : id_(id)
        , target_size_(target_size) {}

    void set_asset(variable::AssetId id) noexcept { id_ = id; }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        if (available.x <= 0.0F || available.y <= 0.0F ||
            target_size_.x <= 0.0F || target_size_.y <= 0.0F) {
            return SDL_FPoint{0.0F, 0.0F};
        }

        const float aspect = target_size_.x / target_size_.y;
        float w = target_size_.x < available.x ? target_size_.x : available.x;
        float h = w / aspect;

        if (h > available.y) {
            h = available.y;
            w = h * aspect;
        }
        return SDL_FPoint{w, h};
    }

    void layout(const SDL_FRect &available) override {
        Drawable::layout(available);
        if (available.w <= 0.0F || available.h <= 0.0F ||
            target_size_.y <= 0.0F) {
            image_.dst_ = SDL_FRect{available.x, available.y, 0.0F, 0.0F};
            return;
        }

        const float aspect = target_size_.x / target_size_.y;
        float w            = available.w;
        float h            = w / aspect;
        if (h > available.h) {
            h = available.h;
            w = h * aspect;
        }

        image_.dst_ = SDL_FRect{
            .x = available.x + ((available.w - w) * 0.5F),
            .y = available.y + ((available.h - h) * 0.5F),
            .w = w,
            .h = h,
        };
    }

    void render(SDL_Renderer *renderer) override {
        const auto sprite = util::AtlasTexture::get_instance().get(id_);
        if (sprite.texture == nullptr) {
            return;
        }
        image_.set_texture(sprite.texture);
        image_.render(renderer, &sprite.src);
    }

private:
    variable::AssetId id_;
    SDL_FPoint target_size_;
    widget::Image image_;
};

} // namespace app::ui