#pragma once

#include <cstdint>
#include <drivers/bluetooth_driver.hpp>
#include <drivers/recorder_driver.hpp>
#include <format>
#include <ui/atlas_button.hpp>
#include <widgets/label.hpp>

namespace app::ui {

enum class RecordBtnState : unsigned char {
    kNotRecording,
    kRecording,
    Size,
};

class RecordBtn final : public AtlasButton<RecordBtnState> {
public:
    RecordBtn()
        : AtlasButton<RecordBtnState>(
              RecordBtnState::kNotRecording,
              {variable::AssetId::kNotRecording, variable::AssetId::kRecording},
              [this] {
                  auto &rec = driver::RecorderDriver::get_instance();
                  rec.try_toggle_recording();
                  sync();
              }
          ) {}

    void bind_label(widget::Label &label) noexcept {
        timer_label_ = &label;
        last_sec_    = ~std::uint64_t{};
        sync();
    }

    bool sync() {
        auto &bt  = driver::BluetoothDriver::get_instance();
        auto &rec = driver::RecorderDriver::get_instance();

        const bool bt_connected =
            (bt.get_state() == driver::BluetoothDriverState::kConnected);
        const auto rec_state = rec.get_state();

        if (!bt_connected &&
            rec_state == driver::RecorderDriverState::kRecording) {
            rec.try_stop_recording();
        }

        const auto current_rec = rec.get_state();
        if (current_rec == driver::RecorderDriverState::kRecording) {
            set_state(RecordBtnState::kRecording);
        } else {
            set_state(RecordBtnState::kNotRecording);
        }

        if (timer_label_ != nullptr) {
            const std::uint64_t total_sec =
                (current_rec == driver::RecorderDriverState::kRecording)
                    ? (rec.get_elapsed_ms() / 1000ULL)
                    : 0ULL;

            if (total_sec != last_sec_) {
                last_sec_ = total_sec;

                const std::uint64_t hours   = total_sec / 3600ULL;
                const std::uint64_t minutes = (total_sec % 3600ULL) / 60ULL;
                const std::uint64_t seconds = total_sec % 60ULL;

                timer_label_->set_text(
                    std::format("{:02}:{:02}:{:02}", hours, minutes, seconds)
                );
                return true;
            }
        }

        return false;
    }

    void render(SDL_Renderer *renderer) override {
        AtlasButton<RecordBtnState>::render(renderer);
    }

private:
    widget::Label *timer_label_{nullptr};
    std::uint64_t last_sec_{~std::uint64_t{}};
};

} // namespace app::ui