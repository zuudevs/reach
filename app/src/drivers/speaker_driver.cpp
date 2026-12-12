#include <drivers/speaker_driver.hpp>

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <future>
#include <mutex>
#include <new>
#include <queue>
#include <string>
#include <thread>
#include <utility>

#include <Windows.h>
#include <endpointvolume.h>
#include <mmdeviceapi.h>
#include <objbase.h>

namespace app::driver {

namespace {

constexpr PROPERTYKEY kPkeyDeviceEnumeratorName = {
    {0xa45c254e,
     0xdf1c,
     0x4efd,
     {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}},
    24};

int get_bluetooth_priority(IMMDevice *device) noexcept {
    if (device == nullptr) {
        return 0;
    }

    IPropertyStore *props = nullptr;
    if (FAILED(device->OpenPropertyStore(STGM_READ, &props)) ||
        props == nullptr) {
        return 0;
    }

    PROPVARIANT var;
    PropVariantInit(&var);

    int priority = 0;
    if (SUCCEEDED(props->GetValue(kPkeyDeviceEnumeratorName, &var)) &&
        var.vt == VT_LPWSTR && var.pwszVal != nullptr) {
        if (_wcsicmp(var.pwszVal, L"BTHENUM") == 0 ||
            _wcsicmp(var.pwszVal, L"BTHLE") == 0 ||
            _wcsicmp(var.pwszVal, L"BTHLEDevice") == 0) {
            priority = 2;
        } else if (_wcsicmp(var.pwszVal, L"BTHHFENUM") == 0) {
            priority = 1;
        }
    }

    PropVariantClear(&var);
    props->Release();
    return priority;
}

IMMDevice *find_bluetooth_device(IMMDeviceEnumerator *enumerator) noexcept {
    if (enumerator == nullptr) {
        return nullptr;
    }

    IMMDevice *default_dev = nullptr;
    if (SUCCEEDED(enumerator->GetDefaultAudioEndpoint(eRender, eConsole,
                                                      &default_dev)) &&
        default_dev != nullptr) {
        if (get_bluetooth_priority(default_dev) > 0) {
            return default_dev;
        }
        default_dev->Release();
    }

    IMMDeviceCollection *collection = nullptr;
    if (FAILED(enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE,
                                              &collection)) ||
        collection == nullptr) {
        return nullptr;
    }

    IMMDevice *best_dev      = nullptr;
    int        best_priority = 0;
    UINT       count         = 0;

    if (SUCCEEDED(collection->GetCount(&count))) {
        for (UINT i = 0; i < count; ++i) {
            IMMDevice *dev = nullptr;
            if (FAILED(collection->Item(i, &dev)) || dev == nullptr) {
                continue;
            }

            const int priority = get_bluetooth_priority(dev);
            if (priority > best_priority) {
                if (best_dev != nullptr) {
                    best_dev->Release();
                }
                best_dev      = dev;
                best_priority = priority;
            } else {
                dev->Release();
            }
        }
    }

    collection->Release();
    return best_dev;
}

} // namespace

struct SpeakerDriver::Impl : std::enable_shared_from_this<Impl> {
    class NotificationClient final : public IMMNotificationClient {
      public:
        explicit NotificationClient(std::weak_ptr<Impl> impl) noexcept
            : m_impl(std::move(impl)) {}

        HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid,
                                                 void **ppvObject) override {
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

        HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(LPCWSTR,
                                                       DWORD) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnDeviceAdded(LPCWSTR) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnDeviceRemoved(LPCWSTR) override {
            if (auto self = m_impl.lock()) {
                self->post_rebind();
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(EDataFlow flow,
                                                         ERole     role,
                                                         LPCWSTR) override {
            if (flow == eRender && role == eConsole) {
                if (auto self = m_impl.lock()) {
                    self->post_rebind();
                }
            }
            return S_OK;
        }

        HRESULT STDMETHODCALLTYPE
        OnPropertyValueChanged(LPCWSTR, const PROPERTYKEY) override {
            return S_OK;
        }

      private:
        std::weak_ptr<Impl> m_impl;
        std::atomic<ULONG>  m_ref_count{1};
    };

    class VolumeCallback final : public IAudioEndpointVolumeCallback {
      public:
        explicit VolumeCallback(std::weak_ptr<Impl> impl) noexcept
            : m_impl(std::move(impl)) {}

        HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid,
                                                 void **ppvObject) override {
            if (ppvObject == nullptr) {
                return E_POINTER;
            }
            if (riid == __uuidof(IUnknown) ||
                riid == __uuidof(IAudioEndpointVolumeCallback)) {
                *ppvObject = static_cast<IAudioEndpointVolumeCallback *>(this);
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
        OnNotify(PAUDIO_VOLUME_NOTIFICATION_DATA) override {
            if (auto self = m_impl.lock()) {
                self->post_sync();
            }
            return S_OK;
        }

      private:
        std::weak_ptr<Impl> m_impl;
        std::atomic<ULONG>  m_ref_count{1};
    };

    std::atomic<SpeakerDriverState>   m_state{SpeakerDriverState::kUnavailable};
    std::atomic<float>                m_volume{0.0f};

    IMMDeviceEnumerator              *m_enumerator{nullptr};
    IAudioEndpointVolume             *m_endpoint_volume{nullptr};
    NotificationClient               *m_notify_client{nullptr};
    VolumeCallback                   *m_volume_callback{nullptr};
    std::wstring                      m_bound_device_id;

    std::mutex                        m_queue_mutex;
    std::condition_variable           m_queue_cv;
    std::queue<std::function<void()>> m_tasks;
    bool                              m_stopping{false};
    std::thread                       m_worker;

    void                              start() {
        auto ready  = std::make_shared<std::promise<void>>();
        auto future = ready->get_future();

        m_worker    = std::thread(
            [self = shared_from_this(), ready = std::move(ready)]() mutable {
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

    void post_rebind() noexcept {
        post_task([self = shared_from_this()]() { self->rebind_on_worker(); });
    }

    void post_sync() noexcept {
        post_task([self = shared_from_this()]() { self->sync_on_worker(); });
    }

    bool set_mute(bool mute) noexcept {
        return invoke_sync([this, mute]() { return set_mute_on_worker(mute); });
    }

    bool toggle_mute() noexcept {
        return invoke_sync([this]() { return toggle_mute_on_worker(); });
    }

    bool set_volume(float volume) noexcept {
        return invoke_sync(
            [this, volume]() { return set_volume_on_worker(volume); });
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
                              promise]() mutable { promise->set_value(fn()); });
            }
            m_queue_cv.notify_one();

            return future.get();
        } catch (...) {
            return false;
        }
    }

    void worker_loop(std::shared_ptr<std::promise<void>> ready) noexcept {
        const HRESULT hr_com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        const bool    should_uninit = (hr_com == S_OK || hr_com == S_FALSE);

        if (SUCCEEDED(hr_com) || hr_com == RPC_E_CHANGED_MODE) {
            init_com();
        }
        ready->set_value();

        for (;;) {
            std::function<void()> task;
            {
                std::unique_lock lock(m_queue_mutex);
                m_queue_cv.wait(
                    lock, [this]() { return m_stopping || !m_tasks.empty(); });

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
        HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr,
                                      CLSCTX_ALL, __uuidof(IMMDeviceEnumerator),
                                      reinterpret_cast<void **>(&m_enumerator));

        if (FAILED(hr) || m_enumerator == nullptr) {
            m_enumerator = nullptr;
            return;
        }

        m_notify_client =
            new (std::nothrow) NotificationClient(weak_from_this());
        if (m_notify_client != nullptr) {
            if (FAILED(m_enumerator->RegisterEndpointNotificationCallback(
                    m_notify_client))) {
                m_notify_client->Release();
                m_notify_client = nullptr;
            }
        }

        rebind_on_worker();
    }

    void unbind_endpoint() noexcept {
        m_bound_device_id.clear();

        if (m_endpoint_volume != nullptr) {
            if (m_volume_callback != nullptr) {
                m_endpoint_volume->UnregisterControlChangeNotify(
                    m_volume_callback);
            }
            m_endpoint_volume->Release();
            m_endpoint_volume = nullptr;
        }
    }

    void cleanup_com() noexcept {
        unbind_endpoint();

        if (m_volume_callback != nullptr) {
            m_volume_callback->Release();
            m_volume_callback = nullptr;
        }

        if (m_enumerator != nullptr) {
            if (m_notify_client != nullptr) {
                m_enumerator->UnregisterEndpointNotificationCallback(
                    m_notify_client);
            }
            m_enumerator->Release();
            m_enumerator = nullptr;
        }

        if (m_notify_client != nullptr) {
            m_notify_client->Release();
            m_notify_client = nullptr;
        }
    }

    void rebind_on_worker() noexcept {
        if (m_enumerator == nullptr) {
            unbind_endpoint();
            m_volume.store(0.0f, std::memory_order_relaxed);
            m_state.store(SpeakerDriverState::kUnavailable,
                          std::memory_order_relaxed);
            return;
        }

        IMMDevice *device = find_bluetooth_device(m_enumerator);
        if (device == nullptr) {
            unbind_endpoint();
            m_volume.store(0.0f, std::memory_order_relaxed);
            m_state.store(SpeakerDriverState::kUnavailable,
                          std::memory_order_relaxed);
            return;
        }

        LPWSTR       raw_id = nullptr;
        std::wstring new_id;
        if (SUCCEEDED(device->GetId(&raw_id)) && raw_id != nullptr) {
            new_id = raw_id;
            CoTaskMemFree(raw_id);
        }

        if (!new_id.empty() && new_id == m_bound_device_id &&
            m_endpoint_volume != nullptr) {
            device->Release();
            sync_on_worker();
            return;
        }

        unbind_endpoint();

        IAudioEndpointVolume *endpoint = nullptr;
        const HRESULT         hr =
            device->Activate(__uuidof(IAudioEndpointVolume), CLSCTX_ALL,
                             nullptr, reinterpret_cast<void **>(&endpoint));
        device->Release();

        if (FAILED(hr) || endpoint == nullptr) {
            m_volume.store(0.0f, std::memory_order_relaxed);
            m_state.store(SpeakerDriverState::kUnavailable,
                          std::memory_order_relaxed);
            return;
        }

        m_endpoint_volume = endpoint;
        m_bound_device_id = std::move(new_id);

        if (m_volume_callback == nullptr) {
            m_volume_callback =
                new (std::nothrow) VolumeCallback(weak_from_this());
        }

        if (m_volume_callback != nullptr) {
            m_endpoint_volume->RegisterControlChangeNotify(m_volume_callback);
        }

        sync_on_worker();
    }

    void sync_on_worker() noexcept {
        if (m_endpoint_volume == nullptr) {
            m_volume.store(0.0f, std::memory_order_relaxed);
            m_state.store(SpeakerDriverState::kUnavailable,
                          std::memory_order_relaxed);
            return;
        }

        BOOL          is_muted = FALSE;
        float         volume   = 0.0f;

        const HRESULT hr_mute  = m_endpoint_volume->GetMute(&is_muted);
        const HRESULT hr_vol =
            m_endpoint_volume->GetMasterVolumeLevelScalar(&volume);

        if (FAILED(hr_mute) && FAILED(hr_vol)) {
            m_volume.store(0.0f, std::memory_order_relaxed);
            m_state.store(SpeakerDriverState::kUnavailable,
                          std::memory_order_relaxed);
            return;
        }

        if (SUCCEEDED(hr_vol)) {
            m_volume.store(std::clamp(volume, 0.0f, 1.0f),
                           std::memory_order_relaxed);
        }

        if (SUCCEEDED(hr_mute)) {
            m_state.store(is_muted == TRUE ? SpeakerDriverState::kMuted
                                           : SpeakerDriverState::kActive,
                          std::memory_order_relaxed);
        }
    }

    bool set_mute_on_worker(bool mute) noexcept {
        if (m_endpoint_volume == nullptr) {
            return false;
        }
        if (FAILED(m_endpoint_volume->SetMute(mute ? TRUE : FALSE, nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }

    bool toggle_mute_on_worker() noexcept {
        if (m_endpoint_volume == nullptr) {
            return false;
        }
        BOOL is_muted = FALSE;
        if (FAILED(m_endpoint_volume->GetMute(&is_muted))) {
            return false;
        }
        if (FAILED(m_endpoint_volume->SetMute(is_muted == TRUE ? FALSE : TRUE,
                                              nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }

    bool set_volume_on_worker(float volume) noexcept {
        if (m_endpoint_volume == nullptr) {
            return false;
        }
        const float clamped = std::clamp(volume, 0.0f, 1.0f);
        if (FAILED(m_endpoint_volume->SetMasterVolumeLevelScalar(clamped,
                                                                 nullptr))) {
            return false;
        }
        sync_on_worker();
        return true;
    }
};

SpeakerDriver::SpeakerDriver() : m_impl(std::make_shared<Impl>()) {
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
    m_impl->post_rebind();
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