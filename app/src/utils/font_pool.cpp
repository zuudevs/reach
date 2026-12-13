#include <SDL3/SDL_error.h>
#include <SDL3_ttf/SDL_ttf.h>
#include <print>
#include <utils/font_pool.hpp>

namespace app::util {

bool FontPool::load_font(variable::FontId id, float font_size) {
    const auto idx = static_cast<std::size_t>(id);
    constexpr std::size_t kPathSize =
        sizeof(variable::kFontPaths) / sizeof(const char *);
    if (idx >= kPathSize) {
        return false;
    }

    for (const auto &entry : fonts_) {
        if (entry.id == id && entry.font_size == font_size && entry.font_ptr) {
            return true;
        }
    }

    TTF_Font *raw_font = TTF_OpenFont(variable::kFontPaths[idx], font_size);
    if (raw_font == nullptr) {
        std::println(stderr, "TTF_OpenFont failed: {}", SDL_GetError());
        return false;
    }

    fonts_.push_back(
        FontEntry{
            .id        = id,
            .font_size = font_size,
            .font_ptr  = font_ptr_t{raw_font, &TTF_CloseFont},
        }
    );
    return true;
}

TTF_Font *FontPool::get(variable::FontId id, float font_size) noexcept {
    for (const auto &entry : fonts_) {
        if (entry.id == id && entry.font_size == font_size) {
            return entry.font_ptr.get();
        }
    }

    const auto idx = static_cast<std::size_t>(id);
    constexpr std::size_t kPathSize =
        sizeof(variable::kFontPaths) / sizeof(const char *);
    if (idx >= kPathSize) {
        return nullptr;
    }

    TTF_Font *raw_font = TTF_OpenFont(variable::kFontPaths[idx], font_size);
    if (raw_font == nullptr) {
        std::println(stderr, "TTF_OpenFont failed: {}", SDL_GetError());
        return nullptr;
    }

    try {
        fonts_.push_back(
            FontEntry{
                .id        = id,
                .font_size = font_size,
                .font_ptr  = font_ptr_t{raw_font, &TTF_CloseFont},
            }
        );
        return fonts_.back().font_ptr.get();
    } catch (...) {
        TTF_CloseFont(raw_font);
        return nullptr;
    }
}

} // namespace app::util