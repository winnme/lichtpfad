#pragma once
#include <cmath>
#include <cstdint>
#include <ctime>
#include <initializer_list>

namespace esphome::steinel_mesh {
struct Schedule {
  char name[33]{};
  uint8_t enabled{}, days{}, kind{}, slot{}, action{}, solar{};
  uint16_t minute{}, brightness{};
  int16_t offset{};
  int32_t latitude{}, longitude{};  // thousandths of a degree
  uint32_t last{};
  int8_t result{};
  bool valid() const {
    return name[0] && enabled <= 1 && days && days <= 127 && kind <= 2 && slot < (kind == 2 ? 32 : 16) &&
           action <= 4 && (kind == 2) == (action == 4) && minute < 1440 && brightness <= 100 &&
           (action != 3 || brightness) && solar <= 2 && offset >= -360 && offset <= 360 &&
           latitude >= -89999 && latitude <= 89999 && longitude >= -180000 && longitude <= 180000;
  }
  // Fractional-year equation of time and solar declination at noon.
  int solar_minute(int day) const {
    constexpr double rad = 3.141592653589793 / 180;
    double g = 360 * rad * day / 365;
    double eq = 229.18 * (0.000075 + 0.001868 * cos(g) - 0.032077 * sin(g) - 0.014615 * cos(2 * g) -
                          0.040849 * sin(2 * g));
    double dec = 0.006918 - 0.399912 * cos(g) + 0.070257 * sin(g) - 0.006758 * cos(2 * g) +
                 0.000907 * sin(2 * g) - 0.002697 * cos(3 * g) + 0.00148 * sin(3 * g);
    double lat = latitude * rad / 1000;
    double h = cos(90.833 * rad) / (cos(lat) * cos(dec)) - tan(lat) * tan(dec);
    if (fabs(h) > 1) return -9999;
    return lround(720 - longitude * 0.004 - eq + (solar == 1 ? -4 : 4) * acos(h) / rad) + offset;
  }
  template <class Local>
  uint32_t next(uint32_t after, Local local) const {
    if (!enabled || !valid() || after < 1704067200) return 0;
    for (int d = -1; d <= 9; ++d) {
      time_t midnight = time_t(after / 86400) * 86400 + d * 86400;
      tm date{};
      gmtime_r(&midnight, &date);
      if (!(days & (1 << ((date.tm_wday + 6) % 7)))) continue;
      time_t at = 0;
      if (solar) {
        int mins = solar_minute(date.tm_yday);
        if (mins == -9999) continue;
        at = midnight + mins * 60;
      } else {
        // Check both Berlin offsets. The first occurrence wins on fall-back.
        for (int hours : {2, 1}) {
          time_t candidate = midnight + minute * 60 - hours * 3600;
          tm wall{};
          if (local(candidate, wall) && wall.tm_yday == date.tm_yday &&
              wall.tm_hour * 60 + wall.tm_min == minute) {
            at = candidate;
            break;
          }
        }
      }
      if (at > after && at > last) return at;
    }
    return 0;
  }
};
}  // namespace esphome::steinel_mesh
