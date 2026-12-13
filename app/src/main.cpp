#include <SDL3/SDL.h>
#include <SDL3/SDL_iostream.h>
#include <SDL3/SDL_surface.h>
#include <SDL3/SDL_video.h>
#include <SDL3_image/SDL_image.h>
#include <SDL3_ttf/SDL_ttf.h>
#include <drivers/bluetooth_driver.hpp>
#include <drivers/recorder_driver.hpp>
#include <drivers/speaker_driver.hpp>
#include <memory>
#include <print>
#include <ui/bluetooth_button.hpp>
#include <ui/record_button.hpp>
#include <ui/speaker_button.hpp>
#include <ui/volume_slider.hpp>
#include <ui/window_bar.hpp>
#include <utils/atlas_texture.hpp>
#include <utils/font_pool.hpp>
#include <variables/font_maps.hpp>
#include <widgets/container.hpp>
#include <widgets/label.hpp>

using namespace app;

int main() {
    SDL_Window *window{nullptr};
    SDL_Renderer *renderer{nullptr};

    SDL_SetAppMetadata(APP_NAME, APP_VERSION, APP_TITLE);

    if (!SDL_Init(SDL_INIT_VIDEO)) {
        std::println(stderr, "Error: {}", SDL_GetError());
        return 1;
    }

    if (!TTF_Init()) {
        std::println(stderr, "Error: {}", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    float current_w = static_cast<float>(WINDOW_WIDTH);
    float current_h = static_cast<float>(WINDOW_BAR_HEIGHT + APP_HEIGHT);

    if (!SDL_CreateWindowAndRenderer(
            APP_NAME,
            WINDOW_WIDTH,
            static_cast<int>(current_h),
            SDL_WINDOW_BORDERLESS | SDL_WINDOW_HIGH_PIXEL_DENSITY,
            &window,
            &renderer
        )) {
        std::println(stderr, "Error: {}", SDL_GetError());
        TTF_Quit();
        SDL_Quit();
        return 1;
    }

    {
        constexpr int kTargetIconSize = 64;
        SDL_IOStream *io =
            SDL_IOFromFile("../assets/images/materials.svg", "r");
        SDL_Surface *atlas_surface =
            (io != nullptr) ? IMG_LoadSVG_IO(io) : nullptr;
        if (io != nullptr) {
            SDL_CloseIO(io);
        }

        if (atlas_surface != nullptr) {
            const auto r = variable::kAtlasRects[static_cast<std::size_t>(
                variable::AssetId::kLogo
            )];

            SDL_Rect src_rect{
                .x = static_cast<int>(r.x + 12),
                .y = static_cast<int>(r.y + 12),
                .w = static_cast<int>(r.w - 24),
                .h = static_cast<int>(r.h - 24),
            };

            SDL_Surface *icon_surface = SDL_CreateSurface(
                kTargetIconSize,
                kTargetIconSize,
                atlas_surface->format
            );

            if (icon_surface != nullptr) {
                SDL_ClearSurface(icon_surface, 0.0F, 0.0F, 0.0F, 0.0F);
                SDL_BlitSurfaceScaled(
                    atlas_surface,
                    &src_rect,
                    icon_surface,
                    nullptr,
                    SDL_SCALEMODE_LINEAR
                );
                SDL_SetWindowIcon(window, icon_surface);
                SDL_DestroySurface(icon_surface);
            }
            SDL_DestroySurface(atlas_surface);
        }
    }

    SDL_SetRenderLogicalPresentation(
        renderer,
        WINDOW_WIDTH,
        static_cast<int>(current_h),
        SDL_LOGICAL_PRESENTATION_STRETCH
    );

    auto &font_pool = util::FontPool::get_instance();

    if (!font_pool.load_font(variable::FontId::kNotoSansRegular, 24.0F)) {
        std::println(stderr, "Error: {}", SDL_GetError());
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        TTF_Quit();
        SDL_Quit();
        return 1;
    }

    auto &atlas_texture = util::AtlasTexture::get_instance();
    if (!atlas_texture.load_atlas(renderer, "../assets/images/materials.svg")) {
        std::println(stderr, "Error: {}", SDL_GetError());
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        TTF_Quit();
        SDL_Quit();
        return 1;
    }

    auto &bt_driver       = driver::BluetoothDriver::get_instance();
    auto &speaker_driver  = driver::SpeakerDriver::get_instance();
    auto &recorder_driver = driver::RecorderDriver::get_instance();

    bt_driver.set_on_state_changed(
        [&speaker_driver, &recorder_driver](driver::BluetoothDriverState st) {
            speaker_driver.refresh_state();
            if (st != driver::BluetoothDriverState::kConnected) {
                recorder_driver.try_stop_recording();
            }
        }
    );

    auto root = std::make_unique<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kColumn,
        .main_align  = widget::Container::MainAlign::kStart,
        .cross_align = widget::Container::CrossAlign::kStretch,
        .gap         = 0.0F,
        .padding     = {}
    });

    auto &window_bar = root->emplace<ui::WindowBar>(current_w);
    window_bar.attach_hit_test(window);

    auto &body = root->emplace<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kColumn,
        .main_align  = widget::Container::MainAlign::kStart,
        .cross_align = widget::Container::CrossAlign::kStretch,
        .padding     = widget::Container::Padding{.left = 8.0F, .right = 8.0F},
    });

    auto &row1 = body.emplace<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kRow,
        .main_align  = widget::Container::MainAlign::kSpaceBetween,
        .cross_align = widget::Container::CrossAlign::kCenter,
    });

    auto &lgroup = row1.emplace<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kRow,
        .main_align  = widget::Container::MainAlign::kStart,
        .cross_align = widget::Container::CrossAlign::kStart,
        .gap         = 8.0F,
    });

    lgroup.emplace<ui::BluetoothBtn>();
    auto &rec_btn = lgroup.emplace<ui::RecordBtn>();

    auto &rgroup = row1.emplace<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kRow,
        .main_align  = widget::Container::MainAlign::kEnd,
        .cross_align = widget::Container::CrossAlign::kCenter,
    });

    auto &timer_label = rgroup.emplace<widget::Label>(
        font_pool.get(variable::FontId::kNotoSansRegular, 24.0F),
        "00:00:00",
        "#d9d9d9"
    );

    rec_btn.bind_label(timer_label);

    auto &row2 = body.emplace<widget::Container>(widget::Container::Config{
        .direction   = widget::Container::Direction::kRow,
        .main_align  = widget::Container::MainAlign::kStart,
        .cross_align = widget::Container::CrossAlign::kCenter,
        .gap         = 8.0F,
    });

    auto &speaker_btn   = row2.emplace<ui::SpeakerBtn>();
    auto &volume_slider = row2.emplace<ui::VolumeSlider>(
        ui::VolumeSlider::Colors{"#d9d9d9", "#404040"}
    );
    speaker_btn.bind_slider(volume_slider);

    root->layout(SDL_FRect{0.0F, 0.0F, current_w, current_h});

    bool is_running{true};

    while (is_running) {
        SDL_Event event{};

        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_EVENT_QUIT) {
                is_running = false;
            } else if (event.type == SDL_EVENT_WINDOW_RESIZED) {
                current_w = static_cast<float>(event.window.data1);
                current_h = static_cast<float>(event.window.data2);
                root->layout(SDL_FRect{0.0F, 0.0F, current_w, current_h});
            }

            SDL_ConvertEventToRenderCoordinates(renderer, &event);
            root->dispatch(&event);
        }

        if (rec_btn.sync()) {
            root->layout(SDL_FRect{0.0F, 0.0F, current_w, current_h});
        }

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderClear(renderer);

        root->render(renderer);

        SDL_RenderPresent(renderer);
        SDL_Delay(16);
    }

    recorder_driver.try_stop_recording();
    bt_driver.set_on_state_changed(nullptr);
    window_bar.detach_hit_test(window);
    root.reset();

    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    TTF_Quit();
    SDL_Quit();

    return 0;
}