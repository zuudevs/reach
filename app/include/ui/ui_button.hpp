#pragma once

#include <type_traits>
#include <variables/atlas_data.hpp>

namespace app::ui {

template <typename Ty>
concept StateType = requires(std::is_scoped_enum<Ty>) { Ty::Size; };

template <StateType STy> class UiButton {
  protected:
    variables::AssetId m_default_asset_id;
    SDL_FRect          m_dst_rect{};
    STy                m_state;

    UiButton(variables::AssetId default_asset_id, STy initial_state)
        : m_default_asset_id(default_asset_id), m_state(initial_state) {}

    virtual variables::AssetId current_asset_id() const noexcept         = 0;
    virtual void               set_state(STy state) noexcept             = 0;
    virtual void               set_dst_rect(SDL_FRect dst_rect) noexcept = 0;

  public:
    [[nodiscard]] inline const SDL_FRect &get_destination() const noexcept {
        return m_dst_rect;
    }
    [[nodiscard]] inline const STy get_state() const noexcept {
        return m_state;
    }
};

} // namespace app::ui