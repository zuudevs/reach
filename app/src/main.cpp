#include <SDL3/SDL.h>
#include <SDL3_ttf/SDL_ttf.h>
#include <print>
#include <ui/ui_layout.hpp>

using namespace app;

SDL_HitTestResult SDLCALL WindowHitTestCallback(SDL_Window      *window,
                                                const SDL_Point *area,
                                                void            *data) {
    auto       ctx = static_cast<ui::UiLayout *>(data)->get_hit_test_data();
    SDL_FPoint pt{static_cast<float>(area->x), static_cast<float>(area->y)};

    if (SDL_PointInRectFloat(&pt, &ctx.logo_btn_rect)) {
        return SDL_HITTEST_NORMAL;
    }

    if (SDL_PointInRectFloat(&pt, &ctx.minimize_btn_rect)) {
        return SDL_HITTEST_NORMAL;
    }

    if (SDL_PointInRectFloat(&pt, &ctx.close_btn_rect)) {
        return SDL_HITTEST_NORMAL;
    }

    if (pt.y >= 0.0f && pt.y <= ctx.drag_area_height) {
        return SDL_HITTEST_DRAGGABLE;
    }

    return SDL_HITTEST_NORMAL;
}

int main() {
    SDL_Window   *window{nullptr};
    SDL_Renderer *renderer{nullptr};

    SDL_SetAppMetadata(APP_NAME, APP_VERSION, APP_TITLE);

    if (!SDL_Init(SDL_INIT_VIDEO)) {
        std::println(stderr, "Error: {}", SDL_GetError());
        return 1;
    }

    if (!TTF_Init()) {
        std::println(stderr, "Error: {}", SDL_GetError());
        return 1;
    }

    if (!SDL_CreateWindowAndRenderer(APP_NAME, WINDOW_WIDTH, APP_HEIGHT,
                                     SDL_WINDOW_BORDERLESS |
                                         SDL_WINDOW_HIGH_PIXEL_DENSITY,
                                     &window, &renderer)) {
        std::println(stderr, "Error: {}", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    ui::UiLayout ui_layout;

    ui_layout.recalculate(WINDOW_WIDTH, APP_HEIGHT);
    SDL_SetWindowHitTest(window, WindowHitTestCallback, &ui_layout);

    util::AtlasTexture atlas_texture;

    if (!atlas_texture.load_atlas(renderer, "../assets/images/materials.svg")) {
        std::println(stderr, "Error: {}", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    bool is_running{true};

    while (is_running) {
        SDL_Event event;

        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_EVENT_WINDOW_RESIZED) {
                int w{}, h{};
                SDL_GetWindowSize(window, &w, &h);
                ui_layout.recalculate(w, h);
            }

            if (event.type == SDL_EVENT_QUIT) {
                is_running = false;
            }

            if (event.type == SDL_EVENT_MOUSE_MOTION) {
                ui_layout.handle_mouse_move(event.motion.x, event.motion.y);
            }

            if (event.type == SDL_EVENT_MOUSE_BUTTON_DOWN) {
                auto pos = SDL_FPoint{event.button.x, event.button.y};
                ui_layout.handle_mouse_click(pos.x, pos.y);

                {
                    auto close_dst_rect =
                        ui_layout.get_btn_dst_rect<ui::CloseBtn>();
                    if (SDL_PointInRectFloat(&pos, &close_dst_rect)) {
                        is_running = false;
                    }
                }
                {
                    auto minimize_dst_rect =
                        ui_layout.get_btn_dst_rect<ui::MinimizeBtn>();
                    if (SDL_PointInRectFloat(&pos, &minimize_dst_rect)) {
                        SDL_MinimizeWindow(window);
                    }
                }
            }
        }

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);

        SDL_RenderClear(renderer);
        ui_layout.render_ui(renderer, atlas_texture);

        SDL_RenderPresent(renderer);
        SDL_Delay(16);
    }

    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    TTF_Quit();
    SDL_Quit();

    return 0;
}