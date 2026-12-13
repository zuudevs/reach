#pragma once

#include <SDL3/SDL_render.h>
#include <cstdint>
#include <drivers/bluetooth_driver.hpp>
#include <drivers/speaker_driver.hpp>
#include <ui/atlas_button.hpp>
#include <ui/volume_slider.hpp>

namespace app::ui {

enum class SpeakerBtnState : std::uint8_t {
    kDisabled,
    kLow,
    kHigh,
    Size,
};

class SpeakerBtn final : public AtlasButton<SpeakerBtnState> {
public:
    static constexpr float kHighThreshold = 0.5F;

    explicit SpeakerBtn(VolumeSlider *slider = nullptr) noexcept
        : AtlasButton<SpeakerBtnState>(
              SpeakerBtnState::kDisabled,
              {
                  variable::AssetId::kSpeakerDisabled,
                  variable::AssetId::kSpeakerLow,
                  variable::AssetId::kSpeakerHigh,
              },
              [this] { this->toggle_mute(); }
          )
        , bt_driver_(driver::BluetoothDriver::get_instance())
        , speaker_driver_(driver::SpeakerDriver::get_instance()) {
        if (slider != nullptr) {
            bind_slider(*slider);
        }

        sync_state();
    }

    SpeakerBtn(const SpeakerBtn &)            = delete;
    SpeakerBtn &operator=(const SpeakerBtn &) = delete;
    SpeakerBtn(SpeakerBtn &&)                 = delete;
    SpeakerBtn &operator=(SpeakerBtn &&)      = delete;

    void bind_slider(VolumeSlider &slider) noexcept {
        slider_ = &slider;
        slider_->set_on_change([this](float new_val) {
            on_slider_changed(new_val);
        });
        sync_state();
    }

    [[nodiscard]] bool is_available() const noexcept {
        return bt_driver_.get_state() ==
                   driver::BluetoothDriverState::kConnected &&
               speaker_driver_.get_state() !=
                   driver::SpeakerDriverState::kUnavailable;
    }

    void toggle_mute() noexcept {
        if (!is_available()) {
            set_state(SpeakerBtnState::kDisabled);
            if (slider_ != nullptr) {
                slider_->set_disabled(true);
            }
            return;
        }

        if (state_ != SpeakerBtnState::kDisabled) {
            last_active_state_ = state_;
            if (speaker_driver_.try_mute_speaker()) {
                set_state(SpeakerBtnState::kDisabled);
                if (slider_ != nullptr) {
                    slider_->set_disabled(true);
                }
            }
        } else if (speaker_driver_.try_unmute_speaker()) {
            const float val = (slider_ != nullptr)
                                  ? slider_->get_slider_val()
                                  : speaker_driver_.get_volume();

            if (speaker_driver_.try_set_volume(val)) {
                last_active_state_ = state_from_volume(val);

                set_state(last_active_state_);

                if (slider_ != nullptr) {
                    slider_->set_disabled(false);
                }
            }
        }
    }

    void sync_state() noexcept {
        if (!is_available()) {
            set_state(SpeakerBtnState::kDisabled);

            if (slider_ != nullptr) {
                slider_->set_disabled(true);
            }

            return;
        }

        const auto spk_state = speaker_driver_.get_state();
        if (spk_state == driver::SpeakerDriverState::kMuted) {
            if ((slider_ == nullptr) || !slider_->is_dragging()) {
                const float drv_vol = speaker_driver_.get_volume();
                last_active_state_  = state_from_volume(drv_vol);

                if (slider_ != nullptr) {
                    slider_->set_slider_val(drv_vol);
                }
            }

            set_state(SpeakerBtnState::kDisabled);

            if (slider_ != nullptr) {
                slider_->set_disabled(true);
            }

            return;
        }

        if (slider_ != nullptr) {
            slider_->set_disabled(false);
        }

        const float vol = ((slider_ != nullptr) && slider_->is_dragging())
                              ? slider_->get_slider_val()
                              : speaker_driver_.get_volume();

        if ((slider_ != nullptr) && !slider_->is_dragging()) {
            slider_->set_slider_val(vol);
        }

        last_active_state_ = state_from_volume(vol);

        set_state(last_active_state_);
    }

    void render(SDL_Renderer *renderer) override {
        sync_state();
        AtlasButton<SpeakerBtnState>::render(renderer);
    }

private:
    driver::BluetoothDriver &bt_driver_;
    driver::SpeakerDriver &speaker_driver_;
    VolumeSlider *slider_{nullptr};
    SpeakerBtnState last_active_state_{SpeakerBtnState::kLow};

    [[nodiscard]] static constexpr SpeakerBtnState
    state_from_volume(float vol) noexcept {
        return vol > kHighThreshold ? SpeakerBtnState::kHigh
                                    : SpeakerBtnState::kLow;
    }

    void on_slider_changed(float new_val) noexcept {
        if (state_ == SpeakerBtnState::kDisabled) {
            return;
        }

        speaker_driver_.try_set_volume(new_val);
        last_active_state_ = state_from_volume(new_val);

        set_state(last_active_state_);
    }
};

} // namespace app::ui