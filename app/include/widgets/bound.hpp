#pragma once

namespace app::widget {

struct Bound {
    float left   = 0.0F;
    float top    = 0.0F;
    float right  = 0.0F;
    float bottom = 0.0F;

    [[nodiscard]] constexpr float horizontal() const noexcept {
        return left + right;
    }

    [[nodiscard]] constexpr float vertical() const noexcept {
        return top + bottom;
    }
};

} // namespace app::widget