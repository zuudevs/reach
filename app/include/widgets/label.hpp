#pragma once

#include <SDL3/SDL_pixels.h>
#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>
#include <SDL3/SDL_surface.h>
#include <SDL3_ttf/SDL_ttf.h>
#include <string>
#include <string_view>
#include <utility>
#include <utils/color_hex.hpp>
#include <widgets/drawable.hpp>

namespace app::widget {

class Label : public Drawable {
public:
    Label(const Label &)            = delete;
    Label &operator=(const Label &) = delete;

    Label(TTF_Font *font, std::string text, SDL_Color color) noexcept
        : font_(font)
        , text_(std::move(text))
        , color_(color) {}

    Label(TTF_Font *font, std::string text, std::string_view color_hex) noexcept
        : font_(font)
        , text_(std::move(text))
        , color_{255, 255, 255, 255} {
        if (color_hex.size() <= 7) {
            const auto [r, g, b, a] = util::rgb(color_hex);

            color_ = SDL_Color{r, g, b, a};
        } else if (color_hex.size() <= 9) {
            const auto [r, g, b, a] = util::rgba(color_hex);

            color_ = SDL_Color{r, g, b, a};
        }
    }

    ~Label() override { destroy_texture(); }

    Label(Label &&other) noexcept
        : Drawable(other)
        , font_(std::exchange(other.font_, nullptr))
        , text_(std::move(other.text_))
        , color_(other.color_)
        , texture_(std::exchange(other.texture_, nullptr))
        , dst_(other.dst_)
        , is_dirty_(other.is_dirty_) {}

    Label &operator=(Label &&other) noexcept {
        if (this != &other) {
            destroy_texture();

            bounds_   = other.bounds_;
            font_     = std::exchange(other.font_, nullptr);
            text_     = std::move(other.text_);
            color_    = other.color_;
            texture_  = std::exchange(other.texture_, nullptr);
            dst_      = other.dst_;
            is_dirty_ = other.is_dirty_;
        }

        return *this;
    }

    void set_text(std::string_view new_text) {
        if (text_ == new_text) {
            return;
        }

        text_.assign(new_text);

        is_dirty_ = true;
    }

    void set_color(SDL_Color color) noexcept {
        if (color_.r == color.r && color_.g == color.g && color_.b == color.b &&
            color_.a == color.a) {
            return;
        }

        color_    = color;
        is_dirty_ = true;
    }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        if ((font_ == nullptr) || text_.empty()) {
            return SDL_FPoint{0.0F, 0.0F};
        }

        int w = 0;
        int h = 0;

        if (!TTF_GetStringSize(font_, text_.data(), text_.size(), &w, &h)) {
            return SDL_FPoint{0.0F, 0.0F};
        }

        float fw = static_cast<float>(w);
        float fh = static_cast<float>(h);

        if (available.x > 0.0F && fw > available.x) {
            fw = available.x;
        }

        if (available.y > 0.0F && fh > available.y) {
            fh = available.y;
        }

        return SDL_FPoint{fw, fh};
    }

    void layout(const SDL_FRect &available) override {
        Drawable::layout(available);

        const SDL_FPoint sz = measure(SDL_FPoint{available.w, available.h});

        dst_ = SDL_FRect{
            .x = available.x,
            .y = available.y + ((available.h - sz.y) * 0.5F),
            .w = sz.x,
            .h = sz.y,
        };
    }

    void render(SDL_Renderer *renderer) override {
        if ((renderer == nullptr) || (font_ == nullptr) || text_.empty() ||
            dst_.w <= 0.0F || dst_.h <= 0.0F) {
            return;
        }

        if (is_dirty_ || (texture_ == nullptr)) {
            rebuild_texture(renderer);
        }

        if (texture_ != nullptr) {
            const float tex_w = static_cast<float>(texture_->w);
            const float tex_h = static_cast<float>(texture_->h);

            const SDL_FRect src{
                .x = 0.0F,
                .y = 0.0F,
                .w = dst_.w < tex_w ? dst_.w : tex_w,
                .h = dst_.h < tex_h ? dst_.h : tex_h,
            };

            SDL_RenderTexture(renderer, texture_, &src, &dst_);
        }
    }

private:
    TTF_Font *font_{nullptr};
    std::string text_;
    SDL_Color color_{255, 255, 255, 255};
    SDL_Texture *texture_{nullptr};
    SDL_FRect dst_{};
    bool is_dirty_{true};

    void destroy_texture() noexcept {
        if (texture_ != nullptr) {
            SDL_DestroyTexture(texture_);

            texture_ = nullptr;
        }
    }

    void rebuild_texture(SDL_Renderer *renderer) {
        destroy_texture();

        SDL_Surface *surface =
            TTF_RenderText_Blended(font_, text_.data(), text_.size(), color_);

        if (surface == nullptr) {
            return;
        }

        texture_ = SDL_CreateTextureFromSurface(renderer, surface);

        SDL_DestroySurface(surface);

        is_dirty_ = false;
    }
};

} // namespace app::widget