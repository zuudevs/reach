#pragma once

#include <SDL3/SDL_rect.h>
#include <type_traits>
#include <widgets/drawable.hpp>

namespace app::widget {

template <typename Ty>
concept StateType = std::is_scoped_enum_v<Ty> && requires { Ty::Size; };

template <StateType STy> class Button : public Drawable {
  protected:
    SDL_FRect dst_{};
    STy       state_;

    explicit Button(STy initial_state) noexcept : state_(initial_state) {}

    virtual void set_state(STy state) noexcept          = 0;
    virtual void set_dst(const SDL_FRect &dst) noexcept = 0;

  public:
    ~Button() override = default;

    [[nodiscard]] const SDL_FRect &get_dst() const noexcept { return dst_; }
    [[nodiscard]] STy              get_state() const noexcept { return state_; }

    [[nodiscard]] bool             is_triggered(float mouse_x,
                                                float mouse_y) const noexcept {
        const SDL_FPoint pt{mouse_x, mouse_y};
        return SDL_PointInRectFloat(&pt, &dst_);
    }
};

} // namespace app::widget