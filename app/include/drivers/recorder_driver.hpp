#pragma once

#include <cstdint>
#include <filesystem>
#include <memory>

namespace app::driver {

enum class RecorderDriverState : std::uint8_t {
    kNotRecording = 0,
    kRecording,
    kUnavailable,
	Size
};

class RecorderDriver {
  public:
    RecorderDriver(const RecorderDriver &)            = delete;
    RecorderDriver &operator=(const RecorderDriver &) = delete;
    RecorderDriver(RecorderDriver &&)                 = delete;
    RecorderDriver &operator=(RecorderDriver &&)      = delete;

    [[nodiscard]] static RecorderDriver &GetInstance() noexcept {
        static RecorderDriver instance;
        return instance;
    }

    [[nodiscard]] RecorderDriverState   get_state() const noexcept;
    [[nodiscard]] std::uint64_t         get_elapsed_ms() const noexcept;
    [[nodiscard]] std::filesystem::path get_last_output_path() const;

    bool try_start_recording(const std::filesystem::path &output_dir = {});
    bool try_stop_recording() noexcept;
    bool try_toggle_recording(const std::filesystem::path &output_dir = {});

  private:
    RecorderDriver();
    ~RecorderDriver();

    struct Impl;
    std::shared_ptr<Impl> m_impl;
};

} // namespace app::driver