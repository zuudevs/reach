#pragma once

#include <SDL3/SDL_pixels.h>
#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>
#include <string_view>
#include <utils/color_hex.hpp>

namespace app::widget {

class Box {
  public:
    SDL_FRect     dst_{};
    unsigned char r_{};
    unsigned char g_{};
    unsigned char b_{};
    unsigned char a_{};

    Box() = default;

    Box(SDL_FRect dst, SDL_Color color = SDL_Color{}) noexcept
        : dst_(dst), r_(color.r), g_(color.g), b_(color.b), a_(color.a) {}

    Box(SDL_FRect dst, std::string_view color_hex) noexcept : dst_(dst) {
        auto [r, g, b, a] = util::rgb(color_hex);
        r_                = r;
        g_                = g;
        b_                = b;
        a_                = a;
    }

    void render(SDL_Renderer *renderer) {
        unsigned char r{}, g{}, b{}, a{};

        SDL_GetRenderDrawColor(renderer, &r, &g, &b, &a);
        SDL_SetRenderDrawColor(renderer, r_, g_, b_, a_);
        SDL_RenderFillRect(renderer, &dst_);
        SDL_SetRenderDrawColor(renderer, r, g, b, a);
    }

    void set_color(SDL_Color color) noexcept {
        r_ = color.r;
        g_ = color.g;
        b_ = color.b;
        a_ = color.a;
    }

    void set_color(std::string_view color_hex) noexcept {
        auto [r, g, b, a] = util::rgb(color_hex);
        r_                = r;
        g_                = g;
        b_                = b;
        a_                = a;
    }
};

} // namespace app::widget