#pragma once

#include <concepts>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <utility>
#include <utils/algo.hpp>
#include <vector>
#include <widgets/bound.hpp>
#include <widgets/drawable.hpp>

namespace app::widget {

class Container : public Drawable {
  public:
    using Padding = Bound;

    enum class Direction : std::uint8_t {
        kRow,
        kColumn,
        kCount,
    };

    enum class MainAlign : std::uint8_t {
        kStart,
        kCenter,
        kEnd,
        kSpaceBetween,
        kCount,
    };

    enum class CrossAlign : std::uint8_t {
        kStart,
        kCenter,
        kEnd,
        kStretch,
        kCount,
    };

    struct Config {
        Direction  direction   = Direction::kRow;
        MainAlign  main_align  = MainAlign::kStart;
        CrossAlign cross_align = CrossAlign::kStretch;
        float      gap         = 0.0f;
        Padding    padding     = {};
    };

    Padding                                pad_{};
    std::vector<std::unique_ptr<Drawable>> childs_{};
    float                                  gap_{0.0f};
    Direction                              direction_{Direction::kRow};
    MainAlign                              main_align_{MainAlign::kStart};
    CrossAlign                             cross_align_{CrossAlign::kStretch};

  private:
    mutable std::vector<SDL_FPoint>      measured_sizes_{};

    [[nodiscard]] static constexpr float clampMax(float value,
                                                  float limit) noexcept {
        return value > limit ? limit : value;
    }

  public:
    Container() = default;

    explicit Container(const Config &cfg) noexcept
        : pad_(cfg.padding), gap_(util::max(0.0f, cfg.gap)),
          direction_(cfg.direction), main_align_(cfg.main_align),
          cross_align_(cfg.cross_align) {}

    void add(std::unique_ptr<Drawable> child) {
        childs_.push_back(std::move(child));
    }

    template <std::derived_from<Drawable> T, typename... Args>
    T &emplace(Args &&...args) {
        auto ptr = std::make_unique<T>(std::forward<Args>(args)...);
        T   &ref = *ptr;
        childs_.push_back(std::move(ptr));
        return ref;
    }

    [[nodiscard]] SDL_FPoint
    measure(const SDL_FPoint &available) const override {
        const float safe_gap = util::max(0.0f, gap_);
        const float inner_w  = util::max(0.0f, available.x - pad_.horizontal());
        const float inner_h  = util::max(0.0f, available.y - pad_.vertical());

        std::size_t active_count = 0;
        float       total_main   = 0.0f;
        float       max_cross    = 0.0f;

        if (direction_ == Direction::kColumn) {
            for (const auto &child : childs_) {
                if (!child) {
                    continue;
                }

                const float gap_before = active_count > 0 ? safe_gap : 0.0f;
                const float rem_h =
                    util::max(0.0f, inner_h - total_main - gap_before);
                const SDL_FPoint child_size = child->measure({inner_w, rem_h});

                total_main += gap_before + util::max(0.0f, child_size.y);
                max_cross = util::max(max_cross, util::max(0.0f, child_size.x));
                ++active_count;
            }

            return SDL_FPoint{
                .x = max_cross + pad_.horizontal(),
                .y = total_main + pad_.vertical(),
            };
        }

        for (const auto &child : childs_) {
            if (!child) {
                continue;
            }

            const float gap_before = active_count > 0 ? safe_gap : 0.0f;
            const float rem_w =
                util::max(0.0f, inner_w - total_main - gap_before);
            const SDL_FPoint child_size = child->measure({rem_w, inner_h});

            total_main += gap_before + util::max(0.0f, child_size.x);
            max_cross   = util::max(max_cross, util::max(0.0f, child_size.y));
            ++active_count;
        }

        return SDL_FPoint{
            .x = total_main + pad_.horizontal(),
            .y = max_cross + pad_.vertical(),
        };
    }

    void layout(const SDL_FRect &available) override {
        Drawable::layout(available);

        const float safe_gap = util::max(0.0f, gap_);
        const float inner_x  = bounds_.x + pad_.left;
        const float inner_y  = bounds_.y + pad_.top;
        const float inner_w  = util::max(0.0f, bounds_.w - pad_.horizontal());
        const float inner_h  = util::max(0.0f, bounds_.h - pad_.vertical());

        measured_sizes_.resize(childs_.size());

        std::size_t active_count = 0;
        float       content_main = 0.0f;

        if (direction_ == Direction::kColumn) {
            for (std::size_t i = 0; i < childs_.size(); ++i) {
                if (!childs_[i]) {
                    measured_sizes_[i] = SDL_FPoint{0.0f, 0.0f};
                    continue;
                }

                const float gap_before = active_count > 0 ? safe_gap : 0.0f;
                const float rem_h =
                    util::max(0.0f, inner_h - content_main - gap_before);
                const SDL_FPoint sz = childs_[i]->measure({inner_w, rem_h});

                measured_sizes_[i]  = SDL_FPoint{
                    .x = util::max(0.0f, sz.x),
                    .y = util::max(0.0f, sz.y),
                };
                content_main += measured_sizes_[i].y;
                ++active_count;
            }

            if (active_count == 0) {
                return;
            }

            const float base_total_gap =
                active_count > 1
                    ? safe_gap * static_cast<float>(active_count - 1)
                    : 0.0f;
            const float slack_y =
                util::max(0.0f, inner_h - (content_main + base_total_gap));

            float cursor_y      = inner_y;
            float effective_gap = safe_gap;

            if (main_align_ == MainAlign::kCenter) {
                cursor_y += slack_y * 0.5f;
            } else if (main_align_ == MainAlign::kEnd) {
                cursor_y += slack_y;
            } else if (main_align_ == MainAlign::kSpaceBetween &&
                       active_count > 1) {
                effective_gap += slack_y / static_cast<float>(active_count - 1);
            }

            for (std::size_t i = 0; i < childs_.size(); ++i) {
                if (!childs_[i]) {
                    continue;
                }

                const float ch = measured_sizes_[i].y;
                float       cw = inner_w;
                float       cx = inner_x;

                if (cross_align_ != CrossAlign::kStretch) {
                    cw = clampMax(measured_sizes_[i].x, inner_w);
                    if (cross_align_ == CrossAlign::kCenter) {
                        cx += (inner_w - cw) * 0.5f;
                    } else if (cross_align_ == CrossAlign::kEnd) {
                        cx += inner_w - cw;
                    }
                }

                childs_[i]->layout(SDL_FRect{
                    .x = cx,
                    .y = cursor_y,
                    .w = cw,
                    .h = ch,
                });

                cursor_y += ch + effective_gap;
            }
            return;
        }

        for (std::size_t i = 0; i < childs_.size(); ++i) {
            if (!childs_[i]) {
                measured_sizes_[i] = SDL_FPoint{0.0f, 0.0f};
                continue;
            }

            const float gap_before = active_count > 0 ? safe_gap : 0.0f;
            const float rem_w =
                util::max(0.0f, inner_w - content_main - gap_before);
            const SDL_FPoint sz = childs_[i]->measure({rem_w, inner_h});

            measured_sizes_[i]  = SDL_FPoint{
                .x = util::max(0.0f, sz.x),
                .y = util::max(0.0f, sz.y),
            };
            content_main += measured_sizes_[i].x;
            ++active_count;
        }

        if (active_count == 0) {
            return;
        }

        const float base_total_gap =
            active_count > 1 ? safe_gap * static_cast<float>(active_count - 1)
                             : 0.0f;
        const float slack_x =
            util::max(0.0f, inner_w - (content_main + base_total_gap));

        float cursor_x      = inner_x;
        float effective_gap = safe_gap;

        if (main_align_ == MainAlign::kCenter) {
            cursor_x += slack_x * 0.5f;
        } else if (main_align_ == MainAlign::kEnd) {
            cursor_x += slack_x;
        } else if (main_align_ == MainAlign::kSpaceBetween &&
                   active_count > 1) {
            effective_gap += slack_x / static_cast<float>(active_count - 1);
        }

        for (std::size_t i = 0; i < childs_.size(); ++i) {
            if (!childs_[i]) {
                continue;
            }

            const float cw = measured_sizes_[i].x;
            float       ch = inner_h;
            float       cy = inner_y;

            if (cross_align_ != CrossAlign::kStretch) {
                ch = clampMax(measured_sizes_[i].y, inner_h);
                if (cross_align_ == CrossAlign::kCenter) {
                    cy += (inner_h - ch) * 0.5f;
                } else if (cross_align_ == CrossAlign::kEnd) {
                    cy += inner_h - ch;
                }
            }

            childs_[i]->layout(SDL_FRect{
                .x = cursor_x,
                .y = cy,
                .w = cw,
                .h = ch,
            });

            cursor_x += cw + effective_gap;
        }
    }

    void render(SDL_Renderer *renderer) override {
        for (auto &child : childs_) {
            if (child) {
                child->render(renderer);
            }
        }
    }

    void dispatch(SDL_Event *event) override {
        for (auto &child : childs_) {
            if (child) {
                child->dispatch(event);
            }
        }
    }
};

} // namespace app::widget