#pragma once
#ifdef ESP_PLATFORM
#include "esp_http_server.h"
#endif
#include <cinttypes>
#include <string_view>
namespace esphome::steinel_mesh {
// Stream status through a fixed buffer to bound Mesh-mode heap usage.
class StatusJsonWriter {
 public:
  explicit StatusJsonWriter(httpd_req_t *request) : request_(request) {}

  bool append(std::string_view value) {
    while (this->ok_ && !value.empty()) {
      const size_t available = sizeof(this->buffer_) - this->length_;
      if (available == 0 && !this->flush_())
        break;
      const size_t count = std::min(value.size(), sizeof(this->buffer_) - this->length_);
      std::memcpy(this->buffer_ + this->length_, value.data(), count);
      this->length_ += count;
      value.remove_prefix(count);
    }
    return this->ok_;
  }

  bool escaped(const char *value) {
    if (value == nullptr)
      return this->ok_;
    while (*value != '\0' && this->ok_) {
      const unsigned char byte = static_cast<unsigned char>(*value++);
      if ((byte == '"' || byte == '\\') && !this->append("\\"))
        break;
      if (byte >= 0x20) {
        const char character = static_cast<char>(byte);
        this->append(std::string_view(&character, 1));
      }
    }
    return this->ok_;
  }

  bool number(const char *name, uint32_t value) {
    if (!this->append(name))
      return false;
    char formatted[16];
    const int length = std::snprintf(formatted, sizeof(formatted), "%" PRIu32, value);
    return length > 0 && static_cast<size_t>(length) < sizeof(formatted) &&
           this->append(std::string_view(formatted, static_cast<size_t>(length)));
  }

  bool signed_number(const char *name, int32_t value) {
    if (!this->append(name))
      return false;
    char formatted[16];
    const int length = std::snprintf(formatted, sizeof(formatted), "%" PRId32, value);
    return length > 0 && static_cast<size_t>(length) < sizeof(formatted) &&
           this->append(std::string_view(formatted, static_cast<size_t>(length)));
  }

  void operator+=(std::string_view value) { append(value); }
  void operator+=(char value) { append({&value, 1}); }
  bool finish() {
    if (!this->flush_())
      return false;
    this->ok_ = httpd_resp_send_chunk(this->request_, nullptr, 0) == ESP_OK;
    return this->ok_;
  }

 private:
  bool flush_() {
    if (!this->ok_ || this->length_ == 0)
      return this->ok_;
    this->ok_ = httpd_resp_send_chunk(this->request_, this->buffer_, this->length_) == ESP_OK;
    this->length_ = 0;
    return this->ok_;
  }

  httpd_req_t *request_;
  char buffer_[256]{};
  size_t length_{0};
  bool ok_{true};
};

}
