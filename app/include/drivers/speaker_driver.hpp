#pragma once

#include <cstdint>
#include <memory>

namespace app::driver {

enum class SpeakerDriverState : std::uint8_t {
    kUnavailable,
    kMuted,
    kActive,
    Size,
};

class SpeakerDriver {
  public:
    SpeakerDriver();
    ~SpeakerDriver();

    SpeakerDriver(const SpeakerDriver &)                            = delete;
    SpeakerDriver &operator=(const SpeakerDriver &)                 = delete;
    SpeakerDriver(SpeakerDriver &&)                                 = delete;
    SpeakerDriver                      &operator=(SpeakerDriver &&) = delete;

    [[nodiscard]] static SpeakerDriver &GetInstance() noexcept {
        static SpeakerDriver speaker_driver;
        return speaker_driver;
    }

    [[nodiscard]] SpeakerDriverState get_state() const noexcept;
    [[nodiscard]] float              get_volume() const noexcept;

    void                             refresh_state() noexcept;
    bool                             try_mute_speaker() noexcept;
    bool                             try_unmute_speaker() noexcept;
    bool                             try_toggle_mute() noexcept;
    bool                             try_set_volume(float volume) noexcept;

  private:
    struct Impl;
    std::shared_ptr<Impl> m_impl;
};

} // namespace app::driver