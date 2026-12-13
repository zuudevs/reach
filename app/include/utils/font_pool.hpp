#pragma once

#include <SDL3_ttf/SDL_ttf.h>
#include <memory>
#include <variables/font_maps.hpp>
#include <vector>

namespace app::util {

class FontPool {
  public:
    ~FontPool()                           = default;

    FontPool(const FontPool &)            = delete;
    FontPool &operator=(const FontPool &) = delete;
    FontPool(FontPool &&)                 = delete;
    FontPool &operator=(FontPool &&)      = delete;

    bool      load_font(variable::FontId id, float font_size = 12.0f);
    [[nodiscard]] TTF_Font        *get(variable::FontId id,
                                       float            font_size = 12.0f) noexcept;

    [[nodiscard]] static FontPool &GetInstance() noexcept {
        static FontPool font_pool;
        return font_pool;
    }

  private:
    using font_ptr_t = std::unique_ptr<TTF_Font, decltype(&TTF_CloseFont)>;

    struct FontEntry {
        variable::FontId id{};
        float            font_size{};
        font_ptr_t       font_ptr{nullptr, &TTF_CloseFont};
    };

    std::vector<FontEntry> fonts_{};

    FontPool() = default;
};

} // namespace app::util