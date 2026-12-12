#pragma once

#include <drivers/bluetooth_driver.hpp>
#include <ui/ui_button.hpp>

namespace app::ui {

enum class BluetoothBtnState : unsigned char {
    kDisabled,
    kEnabled,
    kConnected,
    Size,
};

class BluetoothBtn final : public UiButton<BluetoothBtnState> {
  public:
    BluetoothBtn() noexcept
        : UiButton<BluetoothBtnState>(variables::AssetId::kBluetoothDisabled,
                                      BluetoothBtnState::kDisabled),
          m_enabled_asset_id(variables::AssetId::kBluetoothEnabled),
          m_connected_asset_id(variables::AssetId::kBluetoothConnected) {
        auto bt_state = driver::BluetoothDriver::GetInstance().get_state();

        switch (bt_state) {
        case driver::BluetoothDriverState::kConnected:
            m_state = BluetoothBtnState::kConnected;
            break;
        case driver::BluetoothDriverState::kEnabled:
            m_state = BluetoothBtnState::kEnabled;
            break;
        case driver::BluetoothDriverState::kDisabled:
            m_state = BluetoothBtnState::kDisabled;
            break;
        default:
            break;
        }
    }

    void toggle() noexcept {
        auto      &driver       = driver::BluetoothDriver::GetInstance();
        const auto driver_state = driver.get_state();

        const bool changed =
            (driver_state == driver::BluetoothDriverState::kDisabled)
                ? driver.try_enable()
                : driver.try_disable();

        if (changed) {
            switch (driver.get_state()) {
            case driver::BluetoothDriverState::kConnected:
                m_state = BluetoothBtnState::kConnected;
                break;
            case driver::BluetoothDriverState::kEnabled:
                m_state = BluetoothBtnState::kEnabled;
                break;
            case driver::BluetoothDriverState::kDisabled:
                m_state = BluetoothBtnState::kDisabled;
                break;
            default:
                break;
            }
        }
    }

    variables::AssetId current_asset_id() const noexcept override {
        switch (m_state) {
        case BluetoothBtnState::kDisabled:
            return m_default_asset_id;
        case BluetoothBtnState::kEnabled:
            return m_enabled_asset_id;
        case BluetoothBtnState::kConnected:
            return m_connected_asset_id;
        default:
            return variables::AssetId::Size;
        }
    }

    void set_state(BluetoothBtnState state) noexcept override {
        m_state = state;
    }

    void set_dst_rect(SDL_FRect dst_rect) noexcept override {
        m_dst_rect = dst_rect;
    }

  private:
    variables::AssetId m_enabled_asset_id;
    variables::AssetId m_connected_asset_id;
};

} // namespace app::ui