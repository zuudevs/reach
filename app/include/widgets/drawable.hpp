#pragma once

#include <SDL3/SDL_events.h>
#include <SDL3/SDL_rect.h>
#include <SDL3/SDL_render.h>

namespace app::widget {

class Drawable {
protected:
    SDL_FRect bounds_{};

public:
    Drawable()          = default;
    virtual ~Drawable() = default;

    [[nodiscard]] virtual SDL_FPoint
    measure(const SDL_FPoint &available) const {
        (void)available;
        return SDL_FPoint{0.0F, 0.0F};
    }

    virtual void layout(const SDL_FRect &available) { bounds_ = available; }
    virtual void dispatch(SDL_Event *event) { (void)event; }
    virtual void render(SDL_Renderer *renderer) = 0;

    [[nodiscard]] const SDL_FRect &get_bounds() const noexcept {
        return bounds_;
    }
};

} // namespace app::widget