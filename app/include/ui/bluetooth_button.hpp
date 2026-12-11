#pragma once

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
	: UiButton<BluetoothBtnState>(
		variables::AssetId::kBluetoothOff, 
		BluetoothBtnState::kDisabled),
	m_enabled_asset_id(variables::AssetId::kBluetoothOn),
	m_connected_asset_id(variables::AssetId::kBluetoothConnected) {}

	void toggle() noexcept {
		auto current = static_cast<std::underlying_type_t<BluetoothBtnState>>(m_state);
		const auto size = static_cast<std::underlying_type_t<BluetoothBtnState>>(
			BluetoothBtnState::Size
		);
		current = (current + 1) % size;
		m_state = static_cast<BluetoothBtnState>(current);
	}

  variables::AssetId current_asset_id() const noexcept override {
		switch (m_state) {
			case BluetoothBtnState::kDisabled: return m_default_asset_id;
			case BluetoothBtnState::kEnabled: return m_enabled_asset_id;
			case BluetoothBtnState::kConnected: return m_connected_asset_id;
			default: return variables::AssetId::Size;
		}
	}

	void set_destination(SDL_FRect dst_rect) noexcept override {
		m_dst_rect = dst_rect;
	}

private:
  variables::AssetId m_enabled_asset_id;
  variables::AssetId m_connected_asset_id;

  void set_state(BluetoothBtnState state) noexcept override { m_state = state; }
};

} // namespace app::ui