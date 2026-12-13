#pragma once

#include <type_traits>

namespace app::util {

namespace {

template <typename ATy>
    requires(std::is_arithmetic_v<ATy>)
constexpr ATy max(ATy lhs, ATy rhs) noexcept {
    return lhs > rhs ? lhs : rhs;
}

template <typename ATy>
    requires(std::is_arithmetic_v<ATy>)
constexpr ATy min(ATy lhs, ATy rhs) noexcept {
    return lhs < rhs ? lhs : rhs;
}

template <typename ATy>
    requires(std::is_arithmetic_v<ATy>)
constexpr ATy clamp(ATy val, ATy min, ATy max) noexcept {
    return val < min ? min : val > max ? max : val;
}

} // namespace

} // namespace app::util