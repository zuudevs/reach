#include <drivers/speaker_driver.hpp>

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <cwchar>
#include <cwctype>
#include <functional>
#include <future>
#include <mutex>
#include <new>
#include <queue>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

#include <Windows.h>
#include <audiopolicy.h>
#include <mmdeviceapi.h>
#include <objbase.h>
#include <winsvc.h>

namespace app::driver {

namespace {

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

    if (match_bth_text(copy)) {
        return true;
    }

    if (!copy.empty() && copy.front() == L'@') {
        using IndirectFn = HRESULT(WINAPI *)(PCWSTR, PWSTR, UINT, void **);
        static const auto load_indirect = [] noexcept -> IndirectFn {
            HMODULE mod = GetModuleHandleW(L"shlwapi.dll");
            if (mod == nullptr) {
                mod = LoadLibraryW(L"shlwapi.dll");
            }
            if (mod == nullptr) {
                return nullptr;
            }
            return reinterpret_cast<IndirectFn>(
                GetProcAddress(mod, "SHLoadIndirectString")
            );
        }();

        if (load_indirect != nullptr) {
            wchar_t resolved[512]{};
            if (SUCCEEDED(
                    load_indirect(copy.c_str(), resolved, 512, nullptr)
                ) &&
                match_bth_text(resolved)) {
                return true;
            }
        }
    }

    return false;
}

[[nodiscard]] bool is_bluetooth_service_pid(DWORD pid) noexcept {
    if (pid == 0) {
        return false;
    }
    if (pid == GetCurrentProcessId()) {
        return true;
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

[[nodiscard]] bool
is_bluetooth_audio_session(IAudioSessionControl *control) noexcept {
    if (control == nullptr) {
        return false;
    }

    IAudioSessionControl2 *control2 = nullptr;
    if (FAILED(control->QueryInterface(
            __uuidof(IAudioSessionControl2),
            reinterpret_cast<void **>(&control2)
        )) ||
        control2 == nullptr) {
        return false;
    }

    if (control2->IsSystemSoundsSession() == S_OK) {
        control2->Release();
        return false;
    }

    LPWSTR session_id = nullptr;
    if (SUCCEEDED(control2->GetSessionIdentifier(&session_id)) &&
        contains_bth_keyword(session_id)) {
        control2->Release();
        return true;
    }

    LPWSTR instance_id = nullptr;
    if (SUCCEEDED(control2->GetSessionInstanceIdentifier(&instance_id)) &&
        contains_bth_keyword(instance_id)) {
        control2->Release();
        return true;
    }

    LPWSTR display_name = nullptr;
    if (SUCCEEDED(control2->GetDisplayName(&display_name)) &&
        contains_bth_keyword(display_name)) {
        control2->Release();
        return true;
    }

    DWORD pid = 0;
    if (SUCCEEDED(control2->GetProcessId(&pid)) &&
        is_bluetooth_service_pid(pid)) {
        control2->Release();
        return true;
    }

    control2->Release();
    return false;
}

[[nodiscard]] IMMDevice *
get_default_render_device(IMMDeviceEnumerator *enumerator) noexcept {
    if (enumerator == nullptr) {
        return nullptr;
    }

    IMMDevice *default_dev = nullptr;
    if (FAILED(
            enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &default_dev)
        ) ||
        default_dev == nullptr) {
        return nullptr;
    }

    return default_dev;
}

} // namespace

struct SpeakerDriver::Impl : std::enable_shared_from_this<Impl> {
    class NotificationClient final : public IMMNotificationClient {
    public:
        explicit NotificationClient(std::weak_ptr<Impl> impl) noexcept
            : m_impl(std::move(impl)) {}

        HRESULT STDMETHODCALLTYPE
        QueryInterface(REFIID riid, void **ppvObject) override {
            if (ppvObject == nullptr) {
                return E_POINTER;
            }
            if (riid == __uuidof(IUnknown) ||
                riid == __uuidof(IMMNotificationClient)) {
                *ppvObject = static_cast<IMMNotificationClient *>(this);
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

        HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(
            LPCWSTR /*pwstrDeviceId*/,
            DWORD /*dwNewState*/
        ) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind_endpoint();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE
        OnDeviceAdded(LPCWSTR /*pwstrDeviceId*/) override {
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE
        OnDeviceRemoved(LPCWSTR /*pwstrDeviceId*/) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind_endpoint();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(
            EDataFlow flow,
            ERole role,
            LPCWSTR /*pwstrDefaultDeviceId*/
        ) override {
            if (flow == eRender && role == eConsole) {
                if (auto self = m_impl.lock()) {
                    self->post_rebind_endpoint();
                }
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnPropertyValueChanged(
            LPCWSTR /*pwstrDeviceId*/,
            const PROPERTYKEY /*key*/
        ) override {
            return S_OK;
        }

    private:
        std::weak_ptr<Impl> m_impl;
        std::atomic<ULONG> m_ref_count{1};
    };

    class SessionNotification final : public IAudioSessionNotification {
    public:
        explicit SessionNotification(std::weak_ptr<Impl> impl) noexcept
            : m_impl(std::move(impl)) {}

        HRESULT STDMETHODCALLTYPE
        QueryInterface(REFIID riid, void **ppvObject) override {
            if (ppvObject == nullptr) {
                return E_POINTER;
            }
            if (riid == __uuidof(IUnknown) ||
                riid == __uuidof(IAudioSessionNotification)) {
                *ppvObject = static_cast<IAudioSessionNotification *>(this);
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

        HRESULT STDMETHODCALLTYPE
        OnSessionCreated(IAudioSessionControl * /*NewSession*/) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind_session();
            }
            return S_OK;
        }

    private:
        std::weak_ptr<Impl> m_impl;
        std::atomic<ULONG> m_ref_count{1};
    };

    class SessionEvents final : public IAudioSessionEvents {
    public:
        explicit SessionEvents(std::weak_ptr<Impl> impl) noexcept
            : m_impl(std::move(impl)) {}

        HRESULT STDMETHODCALLTYPE
        QueryInterface(REFIID riid, void **ppvObject) override {
            if (ppvObject == nullptr) {
                return E_POINTER;
            }
            if (riid == __uuidof(IUnknown) ||
                riid == __uuidof(IAudioSessionEvents)) {
                *ppvObject = static_cast<IAudioSessionEvents *>(this);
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

        HRESULT STDMETHODCALLTYPE OnDisplayNameChanged(
            LPCWSTR /*NewDisplayName*/,
            LPCGUID /*EventContext*/
        ) override {
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnIconPathChanged(
            LPCWSTR /*NewIconPath*/,
            LPCGUID /*EventContext*/
        ) override {
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnSimpleVolumeChanged(
            float NewVolume,
            BOOL NewMute,
            LPCGUID /*EventContext*/
        ) override {
            if (auto self = m_impl.lock()) {
                self->m_volume.store(
                    std::clamp(NewVolume, 0.0F, 1.0F),
                    std::memory_order_relaxed
                );
                self->m_state.store(
                    NewMute == TRUE ? SpeakerDriverState::kMuted
                                    : SpeakerDriverState::kActive,
                    std::memory_order_relaxed
                );
                self->post_sync();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnChannelVolumeChanged(
            DWORD /*ChannelCount*/,
            float /*NewChannelVolumeArray*/[],
            DWORD /*ChangedChannel*/,
            LPCGUID /*EventContext*/
        ) override {
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnGroupingParamChanged(
            LPCGUID /*NewGroupingParam*/,
            LPCGUID /*EventContext*/
        ) override {
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE
        OnStateChanged(AudioSessionState NewState) override {
            if (auto self = m_impl.lock()) {
                if (NewState == AudioSessionStateExpired ||
                    NewState == AudioSessionStateActive) {
                    self->post_rebind_session();
                } else {
                    self->post_sync();
                }
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnSessionDisconnected(
            AudioSessionDisconnectReason /*DisconnectReason*/
        ) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind_session();
            }
            return S_OK;
        }

    private:
        std::weak_ptr<Impl> m_impl;
        std::atomic<ULONG> m_ref_count{1};
    };

    std::atomic<SpeakerDriverState> m_state{SpeakerDriverState::kUnavailable};
    std::atomic<float> m_volume{0.0F};

    IMMDeviceEnumerator *m_enumerator{nullptr};
    IAudioSessionManager2 *m_session_manager{nullptr};
    IAudioSessionControl *m_session_control{nullptr};
    ISimpleAudioVolume *m_simple_volume{nullptr};
    NotificationClient *m_notify_client{nullptr};
    SessionNotification *m_session_notification{nullptr};
    SessionEvents *m_session_events{nullptr};
    std::wstring m_bound_device_id;

    std::mutex m_queue_mutex;
    std::condition_variable m_queue_cv;
    std::queue<std::function<void()>> m_tasks;
    bool m_stopping{false};
    std::thread m_worker;

    void start() {
        auto ready  = std::make_shared<std::promise<void>>();
        auto future = ready->get_future();

        m_worker = std::thread([self  = shared_from_this(),
                                ready = std::move(ready)] mutable {
            self->worker_loop(std::move(ready));
        });

        future.wait();
    }

    void shutdown() noexcept {
        {
            std::lock_guard lock(m_queue_mutex);
            m_stopping = true;
        }
        m_queue_cv.notify_all();

        if (m_worker.joinable()) {
            m_worker.join();
        }
    }

    void post_rebind_endpoint() noexcept {
        post_task([self = shared_from_this()] {
            self->rebind_endpoint_on_worker();
        });
    }

    void post_rebind_session() noexcept {
        post_task([self = shared_from_this()] {
            self->rebind_session_on_worker();
        });
    }

    void post_sync() noexcept {
        post_task([self = shared_from_this()] { self->sync_on_worker(); });
    }

    bool set_mute(bool mute) noexcept {
        return invoke_sync([this, mute] { return set_mute_on_worker(mute); });
    }

    bool toggle_mute() noexcept {
        return invoke_sync([this] { return toggle_mute_on_worker(); });
    }

    bool set_volume(float volume) noexcept {
        return invoke_sync([this, volume] {
            return set_volume_on_worker(volume);
        });
    }

private:
    void post_task(std::function<void()> fn) noexcept {
        try {
            {
                std::lock_guard lock(m_queue_mutex);
                if (m_stopping) {
                    return;
                }
                m_tasks.push(std::move(fn));
            }
            m_queue_cv.notify_one();
        } catch (...) {
        }
    }

    template <typename Fn> bool invoke_sync(Fn &&fn) noexcept {
        try {
            auto promise = std::make_shared<std::promise<bool>>();
            auto future  = promise->get_future();

            {
                std::lock_guard lock(m_queue_mutex);
                if (m_stopping) {
                    return false;
                }
                m_tasks.push([self = shared_from_this(),
                              fn   = std::forward<Fn>(fn),
                              promise] mutable { promise->set_value(fn()); });
            }
            m_queue_cv.notify_one();

            return future.get();
        } catch (...) {
            return false;
        }
    }

    void
    worker_loop(const std::shared_ptr<std::promise<void>> &ready) noexcept {
        const HRESULT hr_com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        const bool should_uninit = (hr_com == S_OK || hr_com == S_FALSE);

        if (SUCCEEDED(hr_com) || hr_com == RPC_E_CHANGED_MODE) {
            init_com();
        }
        ready->set_value();

        for (;;) {
            std::function<void()> task;
            {
                std::unique_lock lock(m_queue_mutex);
                m_queue_cv.wait(lock, [this] {
                    return m_stopping || !m_tasks.empty();
                });

                if (m_stopping && m_tasks.empty()) {
                    break;
                }

                task = std::move(m_tasks.front());
                m_tasks.pop();
            }

            if (task) {
                try {
                    task();
                } catch (...) {
                }
            }
        }

        cleanup_com();

        if (should_uninit) {
            CoUninitialize();
        }
    }

    void init_com() noexcept {
        HRESULT hr = CoCreateInstance(
            __uuidof(MMDeviceEnumerator),
            nullptr,
            CLSCTX_ALL,
            __uuidof(IMMDeviceEnumerator),
            reinterpret_cast<void **>(&m_enumerator)
        );

        if (FAILED(hr) || m_enumerator == nullptr) {
            m_enumerator = nullptr;
            return;
        }

        m_notify_client =
            new (std::nothrow) NotificationClient(weak_from_this());
        if (m_notify_client != nullptr) {
            if (FAILED(m_enumerator->RegisterEndpointNotificationCallback(
                    m_notify_client
                ))) {
                m_notify_client->Release();
                m_notify_client = nullptr;
            }
        }

        rebind_endpoint_on_worker();
    }

    void unbind_session() noexcept {
        if (m_session_control != nullptr) {
            if (m_session_events != nullptr) {
                m_session_control->UnregisterAudioSessionNotification(
                    m_session_events
                );
            }
            m_session_control->Release();
            m_session_control = nullptr;
        }

        if (m_simple_volume != nullptr) {
            m_simple_volume->Release();
            m_simple_volume = nullptr;
        }
    }

    void unbind_endpoint() noexcept {
        unbind_session();
        m_bound_device_id.clear();

        if (m_session_manager != nullptr) {
            if (m_session_notification != nullptr) {
                m_session_manager->UnregisterSessionNotification(
                    m_session_notification
                );
            }
            m_session_manager->Release();
            m_session_manager = nullptr;
        }
    }

    void cleanup_com() noexcept {
        unbind_endpoint();

        if (m_session_events != nullptr) {
            m_session_events->Release();
            m_session_events = nullptr;
        }

        if (m_session_notification != nullptr) {
            m_session_notification->Release();
            m_session_notification = nullptr;
        }

        if (m_enumerator != nullptr) {
            if (m_notify_client != nullptr) {
                m_enumerator->UnregisterEndpointNotificationCallback(
                    m_notify_client
                );
            }
            m_enumerator->Release();
            m_enumerator = nullptr;
        }

        if (m_notify_client != nullptr) {
            m_notify_client->Release();
            m_notify_client = nullptr;
        }
    }

    void rebind_endpoint_on_worker() noexcept {
        if (m_enumerator == nullptr) {
            unbind_endpoint();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        IMMDevice *device = get_default_render_device(m_enumerator);
        if (device == nullptr) {
            unbind_endpoint();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        LPWSTR raw_id = nullptr;
        std::wstring new_id;
        if (SUCCEEDED(device->GetId(&raw_id)) && raw_id != nullptr) {
            new_id = raw_id;
            CoTaskMemFree(raw_id);
        }

        if (!new_id.empty() && new_id == m_bound_device_id &&
            m_session_manager != nullptr) {
            device->Release();
            rebind_session_on_worker();
            return;
        }

        unbind_endpoint();

        IAudioSessionManager2 *manager = nullptr;
        const HRESULT hr               = device->Activate(
            __uuidof(IAudioSessionManager2),
            CLSCTX_ALL,
            nullptr,
            reinterpret_cast<void **>(&manager)
        );
        device->Release();

        if (FAILED(hr) || manager == nullptr) {
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        m_session_manager = manager;
        m_bound_device_id = std::move(new_id);

        if (m_session_notification == nullptr) {
            m_session_notification =
                new (std::nothrow) SessionNotification(weak_from_this());
        }

        if (m_session_notification != nullptr) {
            m_session_manager->RegisterSessionNotification(
                m_session_notification
            );
        }

        rebind_session_on_worker();
    }

    void rebind_session_on_worker() noexcept {
        if (m_session_manager == nullptr) {
            rebind_endpoint_on_worker();
            return;
        }

        if (m_session_control != nullptr && m_simple_volume != nullptr) {
            AudioSessionState cur_state = AudioSessionStateInactive;
            if (SUCCEEDED(m_session_control->GetState(&cur_state)) &&
                cur_state == AudioSessionStateActive) {
                sync_on_worker();
                return;
            }
        }

        IAudioSessionEnumerator *session_enum = nullptr;
        if (FAILED(m_session_manager->GetSessionEnumerator(&session_enum)) ||
            session_enum == nullptr) {
            unbind_session();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        int session_count = 0;
        session_enum->GetCount(&session_count);

        IAudioSessionControl *active_match   = nullptr;
        IAudioSessionControl *inactive_match = nullptr;

        for (int i = 0; i < session_count; ++i) {
            IAudioSessionControl *control = nullptr;
            if (FAILED(session_enum->GetSession(i, &control)) ||
                control == nullptr) {
                continue;
            }

            AudioSessionState state = AudioSessionStateInactive;
            if (FAILED(control->GetState(&state)) ||
                state == AudioSessionStateExpired ||
                !is_bluetooth_audio_session(control)) {
                control->Release();
                continue;
            }

            if (state == AudioSessionStateActive) {
                active_match = control;
                break;
            }

            if (inactive_match == nullptr) {
                inactive_match = control;
            } else {
                control->Release();
            }
        }

        session_enum->Release();

        IAudioSessionControl *matched_control = nullptr;
        if (active_match != nullptr) {
            matched_control = active_match;
            if (inactive_match != nullptr) {
                inactive_match->Release();
            }
        } else {
            matched_control = inactive_match;
        }

        if (matched_control == nullptr) {
            unbind_session();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        if (matched_control == m_session_control &&
            m_simple_volume != nullptr) {
            matched_control->Release();
            sync_on_worker();
            return;
        }

        unbind_session();

        ISimpleAudioVolume *simple_vol = nullptr;
        if (FAILED(matched_control->QueryInterface(
                __uuidof(ISimpleAudioVolume),
                reinterpret_cast<void **>(&simple_vol)
            )) ||
            simple_vol == nullptr) {
            matched_control->Release();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        m_session_control = matched_control;
        m_simple_volume   = simple_vol;

        if (m_session_events == nullptr) {
            m_session_events =
                new (std::nothrow) SessionEvents(weak_from_this());
        }

        if (m_session_events != nullptr) {
            m_session_control->RegisterAudioSessionNotification(
                m_session_events
            );
        }

        sync_on_worker();
    }

    void sync_on_worker() noexcept {
        if (m_simple_volume == nullptr) {
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        BOOL is_muted = FALSE;
        float volume  = 0.0F;

        const HRESULT hr_mute = m_simple_volume->GetMute(&is_muted);
        const HRESULT hr_vol  = m_simple_volume->GetMasterVolume(&volume);

        if (FAILED(hr_mute) && FAILED(hr_vol)) {
            unbind_session();
            m_volume.store(0.0F, std::memory_order_relaxed);
            m_state.store(
                SpeakerDriverState::kUnavailable,
                std::memory_order_relaxed
            );
            return;
        }

        if (SUCCEEDED(hr_vol)) {
            m_volume.store(
                std::clamp(volume, 0.0F, 1.0F),
                std::memory_order_relaxed
            );
        }

        if (SUCCEEDED(hr_mute)) {
            m_state.store(
                is_muted == TRUE ? SpeakerDriverState::kMuted
                                 : SpeakerDriverState::kActive,
                std::memory_order_relaxed
            );
        }
    }

    bool set_mute_on_worker(bool mute) noexcept {
        if (m_simple_volume == nullptr) {
            return false;
        }
        if (FAILED(m_simple_volume->SetMute(mute ? TRUE : FALSE, nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }

    bool toggle_mute_on_worker() noexcept {
        if (m_simple_volume == nullptr) {
            return false;
        }
        BOOL is_muted = FALSE;
        if (FAILED(m_simple_volume->GetMute(&is_muted))) {
            return false;
        }
        if (FAILED(m_simple_volume
                       ->SetMute(is_muted == TRUE ? FALSE : TRUE, nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }

    bool set_volume_on_worker(float volume) noexcept {
        if (m_simple_volume == nullptr) {
            return false;
        }
        const float clamped = std::clamp(volume, 0.0F, 1.0F);
        if (FAILED(m_simple_volume->SetMasterVolume(clamped, nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }
};

SpeakerDriver::SpeakerDriver()
    : m_impl(std::make_shared<Impl>()) {
    m_impl->start();
}

SpeakerDriver::~SpeakerDriver() {
    if (m_impl) {
        m_impl->shutdown();
    }
}

SpeakerDriverState SpeakerDriver::get_state() const noexcept {
    return m_impl->m_state.load(std::memory_order_relaxed);
}

float SpeakerDriver::get_volume() const noexcept {
    return m_impl->m_volume.load(std::memory_order_relaxed);
}

void SpeakerDriver::refresh_state() noexcept {
    m_impl->post_rebind_session();
}

bool SpeakerDriver::try_mute_speaker() noexcept {
    return m_impl->set_mute(true);
}

bool SpeakerDriver::try_unmute_speaker() noexcept {
    return m_impl->set_mute(false);
}

bool SpeakerDriver::try_toggle_mute() noexcept {
    return m_impl->toggle_mute();
}

bool SpeakerDriver::try_set_volume(float volume) noexcept {
    return m_impl->set_volume(volume);
}

} // namespace app::driver