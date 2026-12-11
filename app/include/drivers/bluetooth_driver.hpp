#pragma once

#include <cstdint>
#include <memory>

namespace app::driver {

enum class BluetoothDriverState : std::uint8_t {
    kDisabled,
    kEnabled,
    kConnected,
    Size,
};

class BluetoothDriver {
  public:
    ~BluetoothDriver();

    BluetoothDriver(const BluetoothDriver &)                         = delete;
    BluetoothDriver &operator=(const BluetoothDriver &)              = delete;
    BluetoothDriver(BluetoothDriver &&)                              = delete;
    BluetoothDriver                   &operator=(BluetoothDriver &&) = delete;

    [[nodiscard]] BluetoothDriverState get_state() const noexcept;
    [[nodiscard]] static BluetoothDriver &GetInstance() noexcept {
        static BluetoothDriver bt_driver;
        return bt_driver;
    }

    void refresh_state() noexcept;
    bool try_enable() noexcept;
    bool try_disable() noexcept;

  private:
    struct Impl;
    std::shared_ptr<Impl> m_impl;

    BluetoothDriver();
};

} // namespace app::driver