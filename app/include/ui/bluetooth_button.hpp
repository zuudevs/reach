#pragma once

#include <SDL3/SDL_render.h>
#include <drivers/bluetooth_driver.hpp>
#include <ui/atlas_button.hpp>

namespace app::ui {

enum class BluetoothBtnState : unsigned char {
    kDisabled,
    kEnabled,
    kConnected,
    Size,
};

class BluetoothBtn final : public AtlasButton<BluetoothBtnState> {
  public:
    BluetoothBtn() noexcept
        : AtlasButton<BluetoothBtnState>(
              BluetoothBtnState::kDisabled,
              {
                  variable::AssetId::kBluetoothDisabled,
                  variable::AssetId::kBluetoothEnabled,
                  variable::AssetId::kBluetoothConnected,
              },
              [this]() { toggle(); }),
          driver_(driver::BluetoothDriver::GetInstance()) {
        sync_state();
    }

    BluetoothBtn(const BluetoothBtn &)            = delete;
    BluetoothBtn &operator=(const BluetoothBtn &) = delete;
    BluetoothBtn(BluetoothBtn &&)                 = delete;
    BluetoothBtn &operator=(BluetoothBtn &&)      = delete;

    void          toggle() noexcept {
        const auto state   = driver_.get_state();
        const bool changed = (state == driver::BluetoothDriverState::kDisabled)
                                 ? driver_.try_enable()
                                 : driver_.try_disable();

        if (changed) {
            sync_state();
        }
    }

    void sync_state() noexcept { set_state(map_state(driver_.get_state())); }

    void render(SDL_Renderer *renderer) override {
        sync_state();
        AtlasButton<BluetoothBtnState>::render(renderer);
    }

  private:
    driver::BluetoothDriver &driver_;

    [[nodiscard]] static constexpr BluetoothBtnState
    map_state(driver::BluetoothDriverState state) noexcept {
        switch (state) {
        case driver::BluetoothDriverState::kConnected:
            return BluetoothBtnState::kConnected;
        case driver::BluetoothDriverState::kEnabled:
            return BluetoothBtnState::kEnabled;
        case driver::BluetoothDriverState::kDisabled:
        default:
            return BluetoothBtnState::kDisabled;
        }
    }
};

} // namespace app::ui