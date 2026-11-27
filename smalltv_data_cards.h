#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <string_view>

#include "esphome/components/display/display.h"

namespace smalltv {

// Stable screen IDs. The scheduler keeps the weather group contiguous.
enum Screen : int8_t { NONE = -1, CURRENT, FORECAST, OUTDOOR_AIR, CLOCK, DATA_1, DATA_2, DATA_3, SCREEN_COUNT };

inline constexpr int DATA_CARD_COUNT = 4;

inline int card_slot(int screen) {
  if (screen == OUTDOOR_AIR)
    return 0;
  if (screen >= DATA_1 && screen <= DATA_3)
    return screen - DATA_1 + 1;
  return -1;
}

inline uint32_t enable_bit(Screen screen) {
  // Keep the original flash bits so updating preserves the three existing switches.
  constexpr uint32_t bits[] = {1u, 4u, 8u, 2u, 16u, 32u, 64u};
  return bits[screen];
}

inline void set_screen_enabled(uint32_t &mask, Screen screen, bool enabled) {
  const uint32_t bit = enable_bit(screen);
  mask = enabled ? mask | bit : mask & ~bit;
}

inline bool is_utf8_continuation(char byte) {
  return (static_cast<uint8_t>(byte) & 0xC0) == 0x80;
}

// The source need not be NUL terminated; keep a whole UTF-8 prefix and one line.
template<size_t Capacity> class FixedText {
 public:
  const char *c_str() const { return data_.data(); }
  bool empty() const { return data_[0] == '\0'; }

  bool assign(std::string_view text) {
    const size_t end = text.substr(0, Capacity).find_first_of(std::string_view("\0\r\n", 3));
    if (end != std::string_view::npos)
      text = text.substr(0, end);
    auto length = text.size();
    const bool shortened = length >= Capacity;
    if (shortened) {
      length = Capacity - 4;
      while (length > 0 && is_utf8_continuation(text[length]))
        --length;
    }
    const auto old = std::string_view(data_.data());
    if (old.size() == length + (shortened ? 3 : 0) && old.substr(0, length) == text.substr(0, length) &&
        (!shortened || old.substr(length) == "..."))
      return false;

    if (length)
      std::memcpy(data_.data(), text.data(), length);
    if (shortened)
      std::memcpy(data_.data() + length, "...", 4);
    else
      data_[length] = '\0';
    return true;
  }

 private:
  static_assert(Capacity >= 4);
  std::array<char, Capacity> data_{};
};

struct CardRow {
  FixedText<28> label;
  FixedText<48> value;
};

struct DataCard {
  FixedText<48> title;
  FixedText<48> subtitle;
  std::array<CardRow, 3> rows;
  uint32_t updated_at = 0;
  bool dirty = false;
  bool weather_group = false;
  bool available = false;

  bool fresh(uint32_t now) {
    if (available && now - updated_at >= 300000u)
      available = false;
    return available;
  }

  void update(uint32_t now, bool group, std::string_view new_title, std::string_view new_subtitle,
              const std::array<std::string_view, 3> &labels, const std::array<std::string_view, 3> &values) {
    dirty |= title.assign(new_title);
    available = !title.empty();
    weather_group = group && available;
    if (available) {
      dirty |= subtitle.assign(new_subtitle);
      for (size_t i = 0; i < rows.size(); ++i) {
        dirty |= rows[i].label.assign(labels[i]);
        dirty |= rows[i].value.assign(values[i]);
      }
    }
    updated_at = now;
  }
};

inline std::array<DataCard, DATA_CARD_COUNT> cards;

inline std::array<Screen, SCREEN_COUNT> rotation_order(uint8_t groups) {
  std::array<Screen, SCREEN_COUNT> order{CLOCK, CURRENT, FORECAST, OUTDOOR_AIR};
  size_t pos = 4;
  for (int i = 1; i < DATA_CARD_COUNT; ++i) {
    if (groups & (1u << i))
      order[pos++] = static_cast<Screen>(DATA_1 + i - 1);
  }
  for (int i = 1; i < DATA_CARD_COUNT; ++i) {
    if (!(groups & (1u << i)))
      order[pos++] = static_cast<Screen>(DATA_1 + i - 1);
  }
  return order;
}

inline int print_fitted(esphome::display::Display &display, esphome::display::BaseFont *font, int x, int y,
                        esphome::Color color, esphome::display::TextAlign align, const char *text, int max_width) {
  int width, x_offset, baseline, height;
  font->measure(text, &width, &x_offset, &baseline, &height);
  if (width <= max_width) {
    display.print(x, y, font, color, align, text);
    return width;
  }

  // Card fields are bounded to 47 bytes. Keep whole glyphs and indicate truncation.
  char shortened[48];
  auto end = std::min(std::strlen(text), sizeof(shortened) - 4);
  for (;;) {
    while (end > 0 && is_utf8_continuation(text[end]))
      --end;
    std::memcpy(shortened, text, end);
    std::memcpy(shortened + end, "...", 4);
    font->measure(shortened, &width, &x_offset, &baseline, &height);
    if (width <= max_width || end == 0)
      break;
    --end;
  }
  display.print(x, y, font, color, align, shortened);
  return width;
}

inline void draw_card(esphome::display::Display &display, esphome::display::BaseFont *font, const DataCard &card) {
  using esphome::Color;
  using esphome::display::TextAlign;
  constexpr Color accent(80, 220, 255);
  constexpr Color muted(160, 185, 205);
  constexpr Color divider(55, 76, 94);
  const bool has_subtitle = !card.subtitle.empty();
  print_fitted(display, font, 120, has_subtitle ? 24 : 38, accent, TextAlign::TOP_CENTER, card.title.c_str(), 196);
  if (has_subtitle)
    print_fitted(display, font, 120, 53, muted, TextAlign::TOP_CENTER, card.subtitle.c_str(), 196);
  display.horizontal_line(22, 86, 196, divider);

  const int visible = std::count_if(card.rows.begin(), card.rows.end(), [](const auto &row) { return !row.label.empty(); });
  if (visible == 0) {
    display.print(120, 137, font, muted, TextAlign::TOP_CENTER, "Sin datos");
    return;
  }
  int y = 137 - (visible - 1) * 19;
  for (const auto &row : card.rows) {
    if (row.label.empty())
      continue;
    const int label_width = print_fitted(display, font, 22, y, muted, TextAlign::TOP_LEFT, row.label.c_str(), 96);
    print_fitted(display, font, 218, y, Color::WHITE, TextAlign::TOP_RIGHT,
                 row.value.empty() ? "--" : row.value.c_str(), 186 - label_width);
    y += 38;
  }
}

}  // namespace smalltv
