#pragma once

#include <type_traits>

#define INSTALL_ENUM_OPERATOR(EnumType)                                   \
    constexpr EnumType operator|(EnumType lhs, EnumType rhs) noexcept {   \
        return static_cast<EnumType>(                                     \
            static_cast<std::underlying_type_t<EnumType>>(lhs) |          \
            static_cast<std::underlying_type_t<EnumType>>(rhs)            \
        );                                                                \
    }                                                                     \
    constexpr EnumType operator&(EnumType lhs, EnumType rhs) noexcept {   \
        return static_cast<EnumType>(                                     \
            static_cast<std::underlying_type_t<EnumType>>(lhs) &          \
            static_cast<std::underlying_type_t<EnumType>>(rhs)            \
        );                                                                \
    }                                                                     \
    constexpr EnumType operator^(EnumType lhs, EnumType rhs) noexcept {   \
        return static_cast<EnumType>(                                     \
            static_cast<std::underlying_type_t<EnumType>>(lhs) ^          \
            static_cast<std::underlying_type_t<EnumType>>(rhs)            \
        );                                                                \
    }                                                                     \
    constexpr EnumType operator~(EnumType val) noexcept {                 \
        return static_cast<EnumType>(                                     \
            static_cast<std::underlying_type_t<EnumType>>(                \
                ~static_cast<std::underlying_type_t<EnumType>>(val)       \
            )                                                             \
        );                                                                \
    }                                                                     \
    constexpr EnumType operator|=(EnumType &lhs, EnumType rhs) noexcept { \
        lhs = lhs | rhs;                                                  \
        return lhs;                                                       \
    }                                                                     \
    constexpr EnumType operator&=(EnumType &lhs, EnumType rhs) noexcept { \
        lhs = lhs & rhs;                                                  \
        return lhs;                                                       \
    }                                                                     \
    constexpr EnumType operator^=(EnumType &lhs, EnumType rhs) noexcept { \
        lhs = lhs ^ rhs;                                                  \
        return lhs;                                                       \
    }
