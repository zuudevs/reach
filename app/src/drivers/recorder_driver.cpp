#include <drivers/recorder_driver.hpp>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <cwctype>
#include <filesystem>
#include <format>
#include <fstream>
#include <future>
#include <mutex>
#include <new>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

#include <Windows.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <audiopolicy.h>
#include <mmdeviceapi.h>
#include <objbase.h>
#include <winsvc.h>

namespace app::driver {

namespace {

constexpr std::uint32_t kSampleRate     = 48000;
constexpr std::uint16_t kChannels       = 2;
constexpr std::uint16_t kBitsPerSample  = 16;
constexpr std::uint16_t kBlockAlign     = (kChannels * kBitsPerSample) / 8;
constexpr std::uint32_t kBytesPerSecond = kSampleRate * kBlockAlign;

#pragma pack(push, 1)
struct WavHeader {
    char riff_id[4]{'R', 'I', 'F', 'F'};
    std::uint32_t riff_size{36};
    char wave_id[4]{'W', 'A', 'V', 'E'};
    char fmt_id[4]{'f', 'm', 't', ' '};
    std::uint32_t fmt_size{16};
    std::uint16_t audio_format{1}; // PCM
    std::uint16_t num_channels{kChannels};
    std::uint32_t sample_rate{kSampleRate};
    std::uint32_t byte_rate{kBytesPerSecond};
    std::uint16_t block_align{kBlockAlign};
    std::uint16_t bits_per_sample{kBitsPerSample};
    char data_id[4]{'d', 'a', 't', 'a'};
    std::uint32_t data_size{0};
};
#pragma pack(pop)

[[nodiscard]] bool match_bth_text(std::wstring_view raw) noexcept {
    if (raw.empty()) {
        return false;
    }

    std::wstring text(raw);

    for (wchar_t &ch : text) {
        ch = static_cast<wchar_t>(std::towlower(ch));
    }

    return text.contains(L"a2dp") || text.contains(L"snk") ||
           text.contains(L"bthavctp") ||
           text.contains(L"bluetoothuserservice") ||
           text.contains(L"bluetooth") || text.contains(L"bthenum");
}

[[nodiscard]] bool contains_bth_keyword(LPWSTR raw_str) noexcept {
    if (raw_str == nullptr) {
        return false;
    }

    std::wstring copy(raw_str);

    CoTaskMemFree(raw_str);

    return match_bth_text(copy);
}

[[nodiscard]] bool is_bluetooth_service_pid(DWORD pid) noexcept {
    if (pid == 0 || pid == GetCurrentProcessId()) {
        return false;
    }

    SC_HANDLE scm =
        OpenSCManagerW(nullptr, nullptr, SC_MANAGER_ENUMERATE_SERVICE);

    if (scm == nullptr) {
        return false;
    }

    constexpr DWORD kServiceTypes =
        SERVICE_WIN32 | SERVICE_USER_OWN_PROCESS | SERVICE_USER_SHARE_PROCESS;

    DWORD bytes_needed      = 0;
    DWORD services_returned = 0;
    DWORD resume_handle     = 0;

    EnumServicesStatusExW(
        scm,
        SC_ENUM_PROCESS_INFO,
        kServiceTypes,
        SERVICE_ACTIVE,
        nullptr,
        0,
        &bytes_needed,
        &services_returned,
        &resume_handle,
        nullptr
    );

    if (GetLastError() != ERROR_MORE_DATA || bytes_needed == 0) {
        CloseServiceHandle(scm);
        return false;
    }

    std::vector<BYTE> buffer(bytes_needed);

    if (EnumServicesStatusExW(
            scm,
            SC_ENUM_PROCESS_INFO,
            kServiceTypes,
            SERVICE_ACTIVE,
            buffer.data(),
            bytes_needed,
            &bytes_needed,
            &services_returned,
            &resume_handle,
            nullptr
        ) == 0) {
        CloseServiceHandle(scm);

        return false;
    }

    const auto *services =
        reinterpret_cast<const ENUM_SERVICE_STATUS_PROCESSW *>(buffer.data());

    bool matched = false;

    for (DWORD i = 0; i < services_returned; ++i) {
        if (services[i].ServiceStatusProcess.dwProcessId != pid) {
            continue;
        }

        const wchar_t *name = services[i].lpServiceName;

        if (name == nullptr) {
            continue;
        }

        if (_wcsnicmp(name, L"BluetoothUserService", 20) == 0 ||
            _wcsicmp(name, L"BthAvctpSvc") == 0 ||
            _wcsicmp(name, L"bthserv") == 0 ||
            _wcsicmp(name, L"BthHFSrv") == 0) {
            matched = true;

            break;
        }
    }

    CloseServiceHandle(scm);

    return matched;
}

[[nodiscard]] DWORD find_bluetooth_audio_pid() noexcept {
    IMMDeviceEnumerator *enumerator = nullptr;

    if (FAILED(CoCreateInstance(
            __uuidof(MMDeviceEnumerator),
            nullptr,
            CLSCTX_ALL,
            __uuidof(IMMDeviceEnumerator),
            reinterpret_cast<void **>(&enumerator)
        )) ||
        enumerator == nullptr) {
        return 0;
    }

    IMMDevice *device = nullptr;
    if (FAILED(
            enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &device)
        ) ||
        device == nullptr) {
        enumerator->Release();

        return 0;
    }

    IAudioSessionManager2 *manager = nullptr;
    if (FAILED(device->Activate(
            __uuidof(IAudioSessionManager2),
            CLSCTX_ALL,
            nullptr,
            reinterpret_cast<void **>(&manager)
        )) ||
        manager == nullptr) {
        device->Release();
        enumerator->Release();

        return 0;
    }

    IAudioSessionEnumerator *session_enum = nullptr;
    if (FAILED(manager->GetSessionEnumerator(&session_enum)) ||
        session_enum == nullptr) {
        manager->Release();
        device->Release();
        enumerator->Release();

        return 0;
    }

    int count = 0;

    session_enum->GetCount(&count);

    DWORD active_pid   = 0;
    DWORD fallback_pid = 0;

    for (int i = 0; i < count; ++i) {
        IAudioSessionControl *control = nullptr;

        if (FAILED(session_enum->GetSession(i, &control)) ||
            control == nullptr) {
            continue;
        }

        AudioSessionState state = AudioSessionStateInactive;

        if (FAILED(control->GetState(&state)) ||
            state == AudioSessionStateExpired) {
            control->Release();
            continue;
        }

        IAudioSessionControl2 *control2 = nullptr;

        if (FAILED(control->QueryInterface(
                __uuidof(IAudioSessionControl2),
                reinterpret_cast<void **>(&control2)
            )) ||
            control2 == nullptr) {
            control->Release();

            continue;
        }

        if (control2->IsSystemSoundsSession() != S_OK) {
            DWORD pid = 0;
            if (SUCCEEDED(control2->GetProcessId(&pid)) && pid != 0) {
                bool is_bth = is_bluetooth_service_pid(pid);

                if (!is_bth) {
                    LPWSTR sid = nullptr;

                    if (SUCCEEDED(control2->GetSessionIdentifier(&sid)) &&
                        contains_bth_keyword(sid)) {
                        is_bth = true;
                    }
                }

                if (!is_bth) {
                    LPWSTR name = nullptr;

                    if (SUCCEEDED(control2->GetDisplayName(&name)) &&
                        contains_bth_keyword(name)) {
                        is_bth = true;
                    }
                }

                if (is_bth) {
                    if (state == AudioSessionStateActive) {
                        active_pid = pid;

                        control2->Release();
                        control->Release();

                        break;
                    }

                    if (fallback_pid == 0) {
                        fallback_pid = pid;
                    }
                }
            }
        }

        control2->Release();
        control->Release();
    }

    session_enum->Release();
    manager->Release();
    device->Release();
    enumerator->Release();

    return active_pid != 0 ? active_pid : fallback_pid;
}

class ActivationCompletionHandler final
    : public IActivateAudioInterfaceCompletionHandler,
      public IAgileObject {
public:
    ActivationCompletionHandler()  = default;
    ~ActivationCompletionHandler() = default;

    HRESULT STDMETHODCALLTYPE
    QueryInterface(REFIID riid, void **ppvObject) override {
        if (ppvObject == nullptr) {
            return E_POINTER;
        }
        if (riid == __uuidof(IUnknown) ||
            riid == __uuidof(IActivateAudioInterfaceCompletionHandler)) {
            *ppvObject =
                static_cast<IActivateAudioInterfaceCompletionHandler *>(this);
            AddRef();
            return S_OK;
        }
        if (riid == __uuidof(IAgileObject)) {
            *ppvObject = static_cast<IAgileObject *>(this);
            AddRef();
            return S_OK;
        }
        *ppvObject = nullptr;
        return E_NOINTERFACE;
    }

    ULONG STDMETHODCALLTYPE AddRef() override {
        return m_ref_count.fetch_add(1, std::memory_order_relaxed) + 1;
    }

    ULONG STDMETHODCALLTYPE Release() override {
        const ULONG count =
            m_ref_count.fetch_sub(1, std::memory_order_acq_rel) - 1;

        if (count == 0) {
            delete this;
        }

        return count;
    }

    HRESULT STDMETHODCALLTYPE ActivateCompleted(
        IActivateAudioInterfaceAsyncOperation *operation
    ) override {
        HRESULT hr_activate = E_FAIL;
        IUnknown *punk      = nullptr;

        if (operation != nullptr &&
            SUCCEEDED(operation->GetActivateResult(&hr_activate, &punk)) &&
            SUCCEEDED(hr_activate) && punk != nullptr) {
            punk->QueryInterface(
                __uuidof(IAudioClient),
                reinterpret_cast<void **>(&m_client)
            );
            punk->Release();
        }

        m_done.set_value(m_client != nullptr);
        return S_OK;
    }

    [[nodiscard]] IAudioClient *wait_and_take_client() {
        if (!m_done.get_future().get()) {
            return nullptr;
        }
        return std::exchange(m_client, nullptr);
    }

private:
    std::atomic<ULONG> m_ref_count{1};
    std::promise<bool> m_done;
    IAudioClient *m_client{nullptr};
};

[[nodiscard]] IAudioClient *activate_process_loopback(DWORD target_pid) {
    if (target_pid == 0) {
        return nullptr;
    }

    AUDIOCLIENT_ACTIVATION_PARAMS params{};
    params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    params.ProcessLoopbackParams.TargetProcessId = target_pid;
    params.ProcessLoopbackParams.ProcessLoopbackMode =
        PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;

    PROPVARIANT prop{};
    prop.vt             = VT_BLOB;
    prop.blob.cbSize    = sizeof(params);
    prop.blob.pBlobData = reinterpret_cast<BYTE *>(&params);

    auto *handler = new (std::nothrow) ActivationCompletionHandler();
    if (handler == nullptr) {
        return nullptr;
    }

    IActivateAudioInterfaceAsyncOperation *async_op = nullptr;
    const HRESULT hr = ActivateAudioInterfaceAsync(
        VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,
        __uuidof(IAudioClient),
        &prop,
        handler,
        &async_op
    );

    if (FAILED(hr)) {
        handler->Release();

        return nullptr;
    }

    IAudioClient *client = handler->wait_and_take_client();
    if (async_op != nullptr) {
        async_op->Release();
    }

    handler->Release();

    return client;
}

[[nodiscard]] std::filesystem::path
build_output_filepath(const std::filesystem::path &output_dir) {
    std::filesystem::path dir = output_dir;
    if (dir.empty()) {
        std::error_code ec;

        dir = std::filesystem::current_path(ec) / "recordings";
    }

    std::error_code ec;
    std::filesystem::create_directories(dir, ec);

    const auto now      = std::chrono::system_clock::now();
    const auto local_tp = std::chrono::zoned_time{
        std::chrono::current_zone(),
        std::chrono::floor<std::chrono::seconds>(now)
    };

    const std::string filename =
        std::format("reach_bt_{:%Y%m%d_%H%M%S}.wav", local_tp);

    return dir / filename;
}

} // namespace

struct RecorderDriver::Impl : std::enable_shared_from_this<Impl> {
    std::atomic<RecorderDriverState> m_state{
        RecorderDriverState::kNotRecording
    };
    std::atomic<std::uint64_t> m_elapsed_ms{0};
    std::atomic<bool> m_stop_requested{false};

    mutable std::mutex m_mutex;
    std::filesystem::path m_last_output_path;
    std::thread m_worker;

    void shutdown() noexcept { stop_recording(); }

    bool start_recording(const std::filesystem::path &output_dir) {
        std::lock_guard lock(m_mutex);

        if (m_state.load(std::memory_order_acquire) ==
            RecorderDriverState::kRecording) {
            return false;
        }

        if (m_worker.joinable()) {
            m_worker.join();
        }

        const std::filesystem::path filepath =
            build_output_filepath(output_dir);

        auto ready  = std::make_shared<std::promise<bool>>();
        auto future = ready->get_future();

        m_stop_requested.store(false, std::memory_order_relaxed);
        m_elapsed_ms.store(0, std::memory_order_relaxed);

        m_worker = std::thread([self = shared_from_this(),
                                filepath,
                                ready = std::move(ready)] mutable {
            self->record_worker(filepath, std::move(ready));
        });

        const bool started = future.get();
        if (started) {
            m_last_output_path = filepath;
        } else if (m_worker.joinable()) {
            m_worker.join();
        }

        return started;
    }

    bool stop_recording() noexcept {
        std::thread worker_to_join;
        {
            std::lock_guard lock(m_mutex);
            m_stop_requested.store(true, std::memory_order_release);
            if (m_worker.joinable()) {
                worker_to_join = std::move(m_worker);
            }
        }

        if (worker_to_join.joinable()) {
            worker_to_join.join();
            return true;
        }
        return false;
    }

private:
    void record_worker(
        const std::filesystem::path &filepath,
        const std::shared_ptr<std::promise<bool>> &ready
    ) noexcept {
        const HRESULT hr_com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        const bool should_uninit = (hr_com == S_OK || hr_com == S_FALSE);

        if (FAILED(hr_com) && hr_com != RPC_E_CHANGED_MODE) {
            m_state.store(
                RecorderDriverState::kUnavailable,
                std::memory_order_release
            );
            ready->set_value(false);
            return;
        }

        const DWORD bth_pid = find_bluetooth_audio_pid();
        if (bth_pid == 0) {
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        IAudioClient *audio_client = activate_process_loopback(bth_pid);
        if (audio_client == nullptr) {
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        WAVEFORMATEX wfx{};
        wfx.wFormatTag      = WAVE_FORMAT_PCM;
        wfx.nChannels       = kChannels;
        wfx.nSamplesPerSec  = kSampleRate;
        wfx.nAvgBytesPerSec = kBytesPerSecond;
        wfx.nBlockAlign     = kBlockAlign;
        wfx.wBitsPerSample  = kBitsPerSample;
        wfx.cbSize          = 0;

        constexpr DWORD kStreamFlags = AUDCLNT_STREAMFLAGS_LOOPBACK |
                                       AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM |
                                       AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY;

        constexpr REFERENCE_TIME kBufferDuration = 200000; // 20 ms

        if (FAILED(audio_client->Initialize(
                AUDCLNT_SHAREMODE_SHARED,
                kStreamFlags,
                kBufferDuration,
                0,
                &wfx,
                nullptr
            ))) {
            audio_client->Release();
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        IAudioCaptureClient *capture_client = nullptr;
        if (FAILED(audio_client->GetService(
                __uuidof(IAudioCaptureClient),
                reinterpret_cast<void **>(&capture_client)
            )) ||
            capture_client == nullptr) {
            audio_client->Release();
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        std::ofstream out(filepath, std::ios::binary | std::ios::trunc);
        if (!out.is_open()) {
            capture_client->Release();
            audio_client->Release();
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        WavHeader header{};
        out.write(reinterpret_cast<const char *>(&header), sizeof(header));

        if (FAILED(audio_client->Start())) {
            out.close();
            capture_client->Release();
            audio_client->Release();
            m_state.store(
                RecorderDriverState::kNotRecording,
                std::memory_order_release
            );
            ready->set_value(false);
            if (should_uninit) {
                CoUninitialize();
            }
            return;
        }

        m_state.store(
            RecorderDriverState::kRecording,
            std::memory_order_release
        );
        ready->set_value(true);

        std::uint64_t total_bytes_written = 0;
        std::vector<char> silence_buf;

        while (!m_stop_requested.load(std::memory_order_acquire)) {
            UINT32 packet_frames = 0;
            if (FAILED(capture_client->GetNextPacketSize(&packet_frames))) {
                break;
            }

            if (packet_frames == 0) {
                Sleep(10);
                continue;
            }

            while (packet_frames > 0 &&
                   !m_stop_requested.load(std::memory_order_acquire)) {
                BYTE *data        = nullptr;
                UINT32 num_frames = 0;
                DWORD flags       = 0;

                const HRESULT hr_buf = capture_client->GetBuffer(
                    &data,
                    &num_frames,
                    &flags,
                    nullptr,
                    nullptr
                );
                if (FAILED(hr_buf)) {
                    m_stop_requested.store(true, std::memory_order_release);
                    break;
                }

                const std::size_t byte_count =
                    static_cast<std::size_t>(num_frames) * kBlockAlign;

                if (byte_count > 0) {
                    if ((flags & AUDCLNT_BUFFERFLAGS_SILENT) != 0 ||
                        data == nullptr) {
                        if (silence_buf.size() < byte_count) {
                            silence_buf.resize(byte_count, 0);
                        }
                        out.write(
                            silence_buf.data(),
                            static_cast<std::streamsize>(byte_count)
                        );
                    } else {
                        out.write(
                            reinterpret_cast<const char *>(data),
                            static_cast<std::streamsize>(byte_count)
                        );
                    }

                    total_bytes_written += byte_count;
                    const std::uint64_t elapsed_ms =
                        (total_bytes_written * 1000ULL) / kBytesPerSecond;
                    m_elapsed_ms.store(elapsed_ms, std::memory_order_relaxed);
                }

                capture_client->ReleaseBuffer(num_frames);

                if (FAILED(capture_client->GetNextPacketSize(&packet_frames))) {
                    m_stop_requested.store(true, std::memory_order_release);
                    break;
                }
            }
        }

        audio_client->Stop();

        const auto capped_data_size = static_cast<std::uint32_t>(
            total_bytes_written > 0xFFFF0000ULL ? 0xFFFF0000ULL
                                                : total_bytes_written
        );
        header.data_size = capped_data_size;
        header.riff_size = 36U + capped_data_size;

        out.seekp(0, std::ios::beg);
        out.write(reinterpret_cast<const char *>(&header), sizeof(header));
        out.flush();
        out.close();

        capture_client->Release();
        audio_client->Release();

        m_state.store(
            RecorderDriverState::kNotRecording,
            std::memory_order_release
        );

        if (should_uninit) {
            CoUninitialize();
        }
    }
};

RecorderDriver::RecorderDriver()
    : m_impl(std::make_shared<Impl>()) {}

RecorderDriver::~RecorderDriver() {
    if (m_impl) {
        m_impl->shutdown();
    }
}

RecorderDriverState RecorderDriver::get_state() const noexcept {
    return m_impl->m_state.load(std::memory_order_acquire);
}

std::uint64_t RecorderDriver::get_elapsed_ms() const noexcept {
    return m_impl->m_elapsed_ms.load(std::memory_order_relaxed);
}

std::filesystem::path RecorderDriver::get_last_output_path() const {
    std::lock_guard lock(m_impl->m_mutex);
    return m_impl->m_last_output_path;
}

bool RecorderDriver::try_start_recording(
    const std::filesystem::path &output_dir
) {
    return m_impl->start_recording(output_dir);
}

bool RecorderDriver::try_stop_recording() noexcept {
    return m_impl->stop_recording();
}

bool RecorderDriver::try_toggle_recording(
    const std::filesystem::path &output_dir
) {
    if (get_state() == RecorderDriverState::kRecording) {
        return try_stop_recording();
    }
    return try_start_recording(output_dir);
}

} // namespace app::driver