#include <drivers/bluetooth_driver.hpp>

#include <atomic>
#include <condition_variable>
#include <functional>
#include <future>
#include <mutex>
#include <queue>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include <winrt/Windows.Devices.Bluetooth.h>
#include <winrt/Windows.Devices.Enumeration.h>
#include <winrt/Windows.Devices.Radios.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Media.Audio.h>

namespace app::driver {

struct BluetoothDriver::Impl : std::enable_shared_from_this<Impl> {
    struct AudioSinkEntry {
        winrt::Windows::Media::Audio::AudioPlaybackConnection conn{nullptr};
        winrt::event_token                                    state_token{};
    };

    std::atomic<BluetoothDriverState> m_state{BluetoothDriverState::kDisabled};

    std::mutex                        m_data_mutex;
    winrt::Windows::Devices::Radios::Radio              m_radio{nullptr};
    bool                                                m_radio_on{false};
    std::unordered_set<std::wstring>                    m_connected_ids;
    std::unordered_map<std::wstring, AudioSinkEntry>    m_audio_sinks;

    winrt::event_token                                  m_radio_token{};
    winrt::Windows::Devices::Enumeration::DeviceWatcher m_classic_watcher{
        nullptr};
    winrt::event_token m_classic_added_token{};
    winrt::event_token m_classic_updated_token{};
    winrt::event_token m_classic_removed_token{};

    winrt::Windows::Devices::Enumeration::DeviceWatcher m_ble_watcher{nullptr};
    winrt::event_token                                  m_ble_added_token{};
    winrt::event_token                                  m_ble_updated_token{};
    winrt::event_token                                  m_ble_removed_token{};

    winrt::Windows::Devices::Enumeration::DeviceWatcher m_audio_sink_watcher{
        nullptr};
    winrt::event_token                m_audio_sink_added_token{};
    winrt::event_token                m_audio_sink_removed_token{};

    std::mutex                        m_queue_mutex;
    std::condition_variable           m_queue_cv;
    std::queue<std::function<void()>> m_tasks;
    bool                              m_stopping{false};
    std::thread                       m_worker;
    StateCallback                     m_on_state_changed;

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

    void post_refresh() noexcept {
        post_task([self = shared_from_this()]() { self->refresh_on_worker(); });
    }

    bool set_enabled(bool enable) noexcept {
        try {
            auto promise = std::make_shared<std::promise<bool>>();
            auto future  = promise->get_future();

            {
                std::lock_guard lock(m_queue_mutex);
                if (m_stopping) {
                    return false;
                }
                m_tasks.push([self = shared_from_this(), enable, promise]() {
                    promise->set_value(self->set_enabled_on_worker(enable));
                });
            }
            m_queue_cv.notify_one();

            return future.get();
        } catch (...) {
            return false;
        }
    }

    void set_callback(StateCallback cb) noexcept {
        std::lock_guard lock(m_data_mutex);
        m_on_state_changed = std::move(cb);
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

    void worker_loop(std::shared_ptr<std::promise<void>> ready) noexcept {
        bool com_initialized = false;
        try {
            winrt::init_apartment(winrt::apartment_type::multi_threaded);
            com_initialized = true;
        } catch (...) {
        }

        init_winrt();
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

        cleanup_winrt();

        if (com_initialized) {
            winrt::uninit_apartment();
        }
    }

    void init_winrt() noexcept {
        try {
            using namespace winrt::Windows::Devices::Radios;
            using namespace winrt::Windows::Devices::Bluetooth;
            using namespace winrt::Windows::Devices::Enumeration;
            using namespace winrt::Windows::Media::Audio;

            Radio::RequestAccessAsync().get();

            auto radios = Radio::GetRadiosAsync().get();
            for (const auto &radio : radios) {
                if (radio.Kind() == RadioKind::Bluetooth) {
                    std::weak_ptr<Impl> weak_self = weak_from_this();
                    auto                token     = radio.StateChanged(
                        [weak_self](
                            Radio const &sender,
                            winrt::Windows::Foundation::IInspectable const &) {
                            if (auto self = weak_self.lock()) {
                                self->on_radio_state_changed(sender.State());
                            }
                        });

                    std::lock_guard lock(m_data_mutex);
                    m_radio       = radio;
                    m_radio_token = token;
                    m_radio_on    = (radio.State() == RadioState::On);
                    break;
                }
            }

            auto setup_conn_watcher = [this](winrt::hstring const &selector,
                                             DeviceWatcher        &out_watcher,
                                             winrt::event_token   &out_added,
                                             winrt::event_token   &out_updated,
                                             winrt::event_token   &out_removed,
                                             bool open_sinks_on_connect) {
                auto watcher = DeviceInformation::CreateWatcher(selector);
                std::weak_ptr<Impl> weak_self = weak_from_this();

                auto                added_tok = watcher.Added(
                    [weak_self, open_sinks_on_connect](
                        DeviceWatcher const &, DeviceInformation const &info) {
                        if (auto self = weak_self.lock()) {
                            const auto id = info.Id();
                            self->on_device_added(
                                std::wstring(id.c_str(), id.size()));
                            if (open_sinks_on_connect) {
                                self->post_task([self]() {
                                    self->open_closed_sinks_on_worker();
                                });
                            }
                        }
                    });

                auto updated_tok =
                    watcher.Updated([weak_self, open_sinks_on_connect](
                                        DeviceWatcher const &,
                                        DeviceInformationUpdate const &info) {
                        if (auto self = weak_self.lock()) {
                            const auto id = info.Id();
                            self->on_device_added(
                                std::wstring(id.c_str(), id.size()));
                            if (open_sinks_on_connect) {
                                self->post_task([self]() {
                                    self->open_closed_sinks_on_worker();
                                });
                            }
                        }
                    });

                auto removed_tok = watcher.Removed(
                    [weak_self](DeviceWatcher const &,
                                DeviceInformationUpdate const &info) {
                        if (auto self = weak_self.lock()) {
                            const auto id = info.Id();
                            self->on_device_removed(
                                std::wstring(id.c_str(), id.size()));
                        }
                    });

                {
                    std::lock_guard lock(m_data_mutex);
                    out_watcher = watcher;
                    out_added   = added_tok;
                    out_updated = updated_tok;
                    out_removed = removed_tok;
                }

                watcher.Start();
            };

            setup_conn_watcher(
                BluetoothDevice::GetDeviceSelectorFromConnectionStatus(
                    BluetoothConnectionStatus::Connected),
                m_classic_watcher, m_classic_added_token,
                m_classic_updated_token, m_classic_removed_token, true);

            setup_conn_watcher(
                BluetoothLEDevice::GetDeviceSelectorFromConnectionStatus(
                    BluetoothConnectionStatus::Connected),
                m_ble_watcher, m_ble_added_token, m_ble_updated_token,
                m_ble_removed_token, false);

            {
                auto sink_watcher = DeviceInformation::CreateWatcher(
                    AudioPlaybackConnection::GetDeviceSelector());
                std::weak_ptr<Impl> weak_self = weak_from_this();

                auto                added_tok = sink_watcher.Added(
                    [weak_self](DeviceWatcher const &,
                                DeviceInformation const &info) {
                        if (auto self = weak_self.lock()) {
                            const auto   id = info.Id();
                            std::wstring wid(id.c_str(), id.size());
                            self->post_task([self, wid = std::move(wid)]() {
                                self->register_audio_sink_on_worker(wid);
                            });
                        }
                    });

                auto removed_tok = sink_watcher.Removed(
                    [weak_self](DeviceWatcher const &,
                                DeviceInformationUpdate const &info) {
                        if (auto self = weak_self.lock()) {
                            const auto   id = info.Id();
                            std::wstring wid(id.c_str(), id.size());
                            self->post_task([self, wid = std::move(wid)]() {
                                self->unregister_audio_sink_on_worker(wid);
                            });
                        }
                    });

                {
                    std::lock_guard lock(m_data_mutex);
                    m_audio_sink_watcher       = sink_watcher;
                    m_audio_sink_added_token   = added_tok;
                    m_audio_sink_removed_token = removed_tok;
                }

                sink_watcher.Start();
            }

            std::lock_guard lock(m_data_mutex);
            update_state_locked();
        } catch (...) {
        }
    }

    void register_audio_sink_on_worker(const std::wstring &id) noexcept {
        try {
            using namespace winrt::Windows::Media::Audio;

            {
                std::lock_guard lock(m_data_mutex);
                if (m_audio_sinks.contains(id)) {
                    return;
                }
            }

            auto conn =
                AudioPlaybackConnection::TryCreateFromId(winrt::hstring(id));
            if (!conn) {
                return;
            }

            std::weak_ptr<Impl> weak_self = weak_from_this();
            auto                token     = conn.StateChanged(
                [weak_self,
                 id](AudioPlaybackConnection const &sender,
                     winrt::Windows::Foundation::IInspectable const &) {
                    if (auto self = weak_self.lock()) {
                        const std::wstring sink_key = L"sink:" + id;
                        if (sender.State() ==
                            AudioPlaybackConnectionState::Opened) {
                            self->on_device_added(sink_key);
                        } else {
                            self->on_device_removed(sink_key);
                        }
                    }
                });

            conn.StartAsync().get();
            conn.OpenAsync().get();

            const bool is_opened =
                (conn.State() == AudioPlaybackConnectionState::Opened);

            {
                std::lock_guard lock(m_data_mutex);
                m_audio_sinks.emplace(
                    id, AudioSinkEntry{.conn = conn, .state_token = token});
                if (is_opened) {
                    m_connected_ids.insert(L"sink:" + id);
                }
                update_state_locked();
            }
        } catch (...) {
        }
    }

    void unregister_audio_sink_on_worker(const std::wstring &id) noexcept {
        AudioSinkEntry entry{};
        {
            std::lock_guard lock(m_data_mutex);
            auto            it = m_audio_sinks.find(id);
            if (it != m_audio_sinks.end()) {
                entry = std::move(it->second);
                m_audio_sinks.erase(it);
            }
            m_connected_ids.erase(L"sink:" + id);
            update_state_locked();
        }

        try {
            if (entry.conn) {
                entry.conn.StateChanged(entry.state_token);
                entry.conn.Close();
            }
        } catch (...) {
        }
    }

    void open_closed_sinks_on_worker() noexcept {
        std::vector<winrt::Windows::Media::Audio::AudioPlaybackConnection>
            conns;
        {
            std::lock_guard lock(m_data_mutex);
            if (!m_radio_on) {
                return;
            }
            conns.reserve(m_audio_sinks.size());
            for (const auto &[_, entry] : m_audio_sinks) {
                if (entry.conn) {
                    conns.push_back(entry.conn);
                }
            }
        }

        for (const auto &conn : conns) {
            try {
                if (conn.State() != winrt::Windows::Media::Audio::
                                        AudioPlaybackConnectionState::Opened) {
                    conn.OpenAsync().get();
                }
            } catch (...) {
            }
        }
    }

    void cleanup_winrt() noexcept {
        using namespace winrt::Windows::Devices::Radios;
        using namespace winrt::Windows::Devices::Enumeration;

        Radio              radio{nullptr};
        winrt::event_token radio_tok{};

        DeviceWatcher      classic_watcher{nullptr};
        winrt::event_token classic_added{};
        winrt::event_token classic_updated{};
        winrt::event_token classic_removed{};

        DeviceWatcher      ble_watcher{nullptr};
        winrt::event_token ble_added{};
        winrt::event_token ble_updated{};
        winrt::event_token ble_removed{};

        DeviceWatcher      sink_watcher{nullptr};
        winrt::event_token sink_added{};
        winrt::event_token sink_removed{};

        std::unordered_map<std::wstring, AudioSinkEntry> sinks;

        {
            std::lock_guard lock(m_data_mutex);
            radio     = std::exchange(m_radio, nullptr);
            radio_tok = std::exchange(m_radio_token, winrt::event_token{});

            classic_watcher = std::exchange(m_classic_watcher, nullptr);
            classic_added =
                std::exchange(m_classic_added_token, winrt::event_token{});
            classic_updated =
                std::exchange(m_classic_updated_token, winrt::event_token{});
            classic_removed =
                std::exchange(m_classic_removed_token, winrt::event_token{});

            ble_watcher = std::exchange(m_ble_watcher, nullptr);
            ble_added = std::exchange(m_ble_added_token, winrt::event_token{});
            ble_updated =
                std::exchange(m_ble_updated_token, winrt::event_token{});
            ble_removed =
                std::exchange(m_ble_removed_token, winrt::event_token{});

            sink_watcher = std::exchange(m_audio_sink_watcher, nullptr);
            sink_added =
                std::exchange(m_audio_sink_added_token, winrt::event_token{});
            sink_removed =
                std::exchange(m_audio_sink_removed_token, winrt::event_token{});

            sinks = std::move(m_audio_sinks);
        }

        for (auto &[_, entry] : sinks) {
            try {
                if (entry.conn) {
                    entry.conn.StateChanged(entry.state_token);
                    entry.conn.Close();
                }
            } catch (...) {
            }
        }

        try {
            if (radio) {
                radio.StateChanged(radio_tok);
            }
        } catch (...) {
        }

        auto stop_watcher = [](DeviceWatcher &w, winrt::event_token added,
                               winrt::event_token updated,
                               winrt::event_token removed) {
            if (!w) {
                return;
            }
            try {
                w.Added(added);
                if (updated.value != 0) {
                    w.Updated(updated);
                }
                w.Removed(removed);
                const auto status = w.Status();
                if (status == DeviceWatcherStatus::Started ||
                    status == DeviceWatcherStatus::EnumerationCompleted) {
                    w.Stop();
                }
            } catch (...) {
            }
        };

        stop_watcher(classic_watcher, classic_added, classic_updated,
                     classic_removed);
        stop_watcher(ble_watcher, ble_added, ble_updated, ble_removed);
        stop_watcher(sink_watcher, sink_added, winrt::event_token{},
                     sink_removed);
    }

    void refresh_on_worker() noexcept {
        try {
            using namespace winrt::Windows::Devices::Radios;

            Radio radio{nullptr};
            {
                std::lock_guard lock(m_data_mutex);
                radio = m_radio;
            }

            bool is_on = false;
            if (radio) {
                is_on = (radio.State() == RadioState::On);
            } else {
                auto radios = Radio::GetRadiosAsync().get();
                for (const auto &r : radios) {
                    if (r.Kind() == RadioKind::Bluetooth) {
                        is_on = (r.State() == RadioState::On);
                        break;
                    }
                }
            }

            {
                std::lock_guard lock(m_data_mutex);
                m_radio_on = is_on;
                update_state_locked();
            }

            if (is_on) {
                open_closed_sinks_on_worker();
            }
        } catch (...) {
        }
    }

    bool set_enabled_on_worker(bool enable) noexcept {
        try {
            using namespace winrt::Windows::Devices::Radios;

            if (Radio::RequestAccessAsync().get() !=
                RadioAccessStatus::Allowed) {
                return false;
            }

            Radio radio{nullptr};
            {
                std::lock_guard lock(m_data_mutex);
                radio = m_radio;
            }

            if (!radio) {
                auto radios = Radio::GetRadiosAsync().get();
                for (const auto &r : radios) {
                    if (r.Kind() == RadioKind::Bluetooth) {
                        std::weak_ptr<Impl> weak_self = weak_from_this();
                        auto                token     = r.StateChanged(
                            [weak_self](
                                Radio const &sender,
                                winrt::Windows::Foundation::IInspectable const
                                    &) {
                                if (auto self = weak_self.lock()) {
                                    self->on_radio_state_changed(
                                        sender.State());
                                }
                            });

                        std::lock_guard lock(m_data_mutex);
                        m_radio       = r;
                        m_radio_token = token;
                        radio         = r;
                        break;
                    }
                }
            }

            if (!radio) {
                return false;
            }

            const auto target = enable ? RadioState::On : RadioState::Off;
            const auto status = radio.SetStateAsync(target).get();
            if (status == RadioAccessStatus::Allowed) {
                std::lock_guard lock(m_data_mutex);
                m_radio_on = (radio.State() == RadioState::On);
                update_state_locked();
                return true;
            }
        } catch (...) {
        }
        return false;
    }

    void on_radio_state_changed(
        winrt::Windows::Devices::Radios::RadioState state) noexcept {
        std::lock_guard lock(m_data_mutex);
        m_radio_on = (state == winrt::Windows::Devices::Radios::RadioState::On);
        if (!m_radio_on) {
            m_connected_ids.clear();
        }
        update_state_locked();
    }

    void on_device_added(std::wstring id) noexcept {
        std::lock_guard lock(m_data_mutex);
        m_connected_ids.insert(std::move(id));
        update_state_locked();
    }

    void on_device_removed(const std::wstring &id) noexcept {
        std::lock_guard lock(m_data_mutex);
        m_connected_ids.erase(id);
        update_state_locked();
    }

    void update_state_locked() noexcept {
        BluetoothDriverState next_state = BluetoothDriverState::kDisabled;
        if (!m_radio_on) {
            next_state = BluetoothDriverState::kDisabled;
        } else if (!m_connected_ids.empty()) {
            next_state = BluetoothDriverState::kConnected;
        } else {
            next_state = BluetoothDriverState::kEnabled;
        }

        const auto prev_state =
            m_state.exchange(next_state, std::memory_order_relaxed);

        if (prev_state != next_state && m_on_state_changed) {
            try {
                m_on_state_changed(next_state);
            } catch (...) {
            }
        }
    }
};

BluetoothDriver::BluetoothDriver() : m_impl(std::make_shared<Impl>()) {
    m_impl->start();
}

BluetoothDriver::~BluetoothDriver() {
    if (m_impl) {
        m_impl->shutdown();
    }
}

BluetoothDriverState BluetoothDriver::get_state() const noexcept {
    return m_impl->m_state.load(std::memory_order_relaxed);
}

void BluetoothDriver::set_on_state_changed(StateCallback cb) noexcept {
    m_impl->set_callback(std::move(cb));
}

void BluetoothDriver::refresh_state() noexcept {
    m_impl->post_refresh();
}

bool BluetoothDriver::try_enable() noexcept {
    return m_impl->set_enabled(true);
}

bool BluetoothDriver::try_disable() noexcept {
    return m_impl->set_enabled(false);
}

} // namespace app::driver