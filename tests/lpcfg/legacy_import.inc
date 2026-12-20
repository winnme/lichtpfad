// Frozen rc.6 importer. Host-only compatibility oracle for the Manager.
bool decode_hex(const char *text, uint8_t *output, size_t output_size) {
  if (text == nullptr) return false;
  size_t digits = 0;
  for (size_t i = 0; text[i] != '\0'; ++i) if (text[i] != '-') ++digits;
  if (digits != output_size * 2) return false;
  auto nibble = [](char value) -> int {
    if (value >= '0' && value <= '9') return value - '0';
    if (value >= 'a' && value <= 'f') return value - 'a' + 10;
    if (value >= 'A' && value <= 'F') return value - 'A' + 10;
    return -1;
  };
  size_t input = 0;
  for (size_t index = 0; index < output_size; index++) {
    while (text[input] == '-') input++;
    const int high = nibble(text[input++]);
    while (text[input] == '-') input++;
    const int low = nibble(text[input++]);
    if (high < 0 || low < 0) return false;
    output[index] = static_cast<uint8_t>((high << 4) | low);
  }
  while (text[input] == '-') input++;
  return text[input] == '\0';
}

bool parse_hex_value(const char *text, uint16_t &output) {
  if (text == nullptr) return false;
  const size_t length = std::strlen(text);
  if (length == 0 || length > 6) return false;
  const char *start = text;
  if (length > 2 && text[0] == '0' && (text[1] == 'x' || text[1] == 'X')) start += 2;
  if (*start == '\0' || std::strlen(start) > 4) return false;
  uint16_t parsed = 0;
  for (; *start != '\0'; ++start) {
    const char c = *start;
    const int nibble = c >= '0' && c <= '9' ? c - '0' :
                       c >= 'a' && c <= 'f' ? c - 'a' + 10 :
                       c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (nibble < 0) return false;
    parsed = (parsed << 4) | nibble;
  }
  output = parsed;
  return true;
}

bool parse_hex_address(const char *text, uint16_t &output) {
  uint16_t parsed = 0;
  if (!parse_hex_value(text, parsed) || !protocol::unicast(parsed)) return false;
  output = parsed;
  return true;
}

bool parse_hex_address(const std::string &text, uint16_t &output) {
  return parse_hex_address(text.c_str(), output);
}

class FlashJsonReader {
 public:
  FlashJsonReader(const esp_partition_t *partition, size_t length) : partition_(partition), length_(length) {}

  size_t position() const { return this->position_; }
  bool healthy() const { return this->error_ == ESP_OK; }

  bool peek(char &value) {
    if (this->position_ >= this->length_) return false;
    if (this->position_ < this->cache_start_ || this->position_ >= this->cache_start_ + this->cache_size_) {
      this->cache_start_ = this->position_;
      this->cache_size_ = std::min(this->cache_.size(), this->length_ - this->cache_start_);
      this->error_ = esp_partition_read(this->partition_, this->cache_start_, this->cache_.data(), this->cache_size_);
      if (this->error_ != ESP_OK) return false;
      if (this->cache_start_ != 0 && this->cache_start_ % 16384 == 0) esphome::delay(1);
    }
    value = this->cache_[this->position_ - this->cache_start_];
    return true;
  }

  bool get(char &value) {
    if (!this->peek(value)) return false;
    this->position_++;
    return true;
  }

  void skip_whitespace() {
    char value = 0;
    while (this->peek(value) && std::isspace(static_cast<unsigned char>(value))) this->position_++;
  }

  bool consume(char expected) {
    this->skip_whitespace();
    char value = 0;
    return this->get(value) && value == expected;
  }

  bool read_string(char *output, size_t capacity) {
    this->skip_whitespace();
    char value = 0;
    if (!this->get(value) || value != '"') return false;
    size_t written = 0;
    const auto emit = [&](char byte) {
      if (output != nullptr && capacity > 0 && written + 1 < capacity) output[written] = byte;
      written++;
    };
    const auto read_hex4 = [&](uint16_t &codepoint) {
      codepoint = 0;
      for (uint8_t index = 0; index < 4; index++) {
        char hex = 0;
        if (!this->get(hex)) return false;
        const int nibble = hex >= '0' && hex <= '9' ? hex - '0' :
                           hex >= 'a' && hex <= 'f' ? hex - 'a' + 10 :
                           hex >= 'A' && hex <= 'F' ? hex - 'A' + 10 : -1;
        if (nibble < 0) return false;
        codepoint = uint16_t((codepoint << 4) | nibble);
      }
      return true;
    };
    if (output != nullptr && capacity > 0) output[0] = '\0';
    while (this->get(value)) {
      if (value == '"') {
        if (output != nullptr && capacity > 0) {
          size_t end = std::min(written, capacity - 1);
          // Truncate names only at UTF-8 codepoint boundaries.
          if (written >= capacity) {
            size_t start = end;
            while (start > 0 && (static_cast<uint8_t>(output[start - 1]) & 0xC0) == 0x80) --start;
            if (start > 0) {
              --start;
              const uint8_t lead = output[start];
              const size_t bytes = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
              if (end - start < bytes) end = start;
            }
          }
          output[end] = '\0';
        }
        return true;
      }
      if (static_cast<unsigned char>(value) < 0x20) return false;
      if (value == '\\') {
        if (!this->get(value)) return false;
        switch (value) {
          case '"': case '\\': case '/': break;
          case 'b': value = '\b'; break;
          case 'f': value = '\f'; break;
          case 'n': value = '\n'; break;
          case 'r': value = '\r'; break;
          case 't': value = '\t'; break;
          case 'u': {
            uint16_t first = 0;
            if (!read_hex4(first) || first == 0) return false;
            uint32_t codepoint = first;
            if (first >= 0xD800 && first <= 0xDBFF) {
              char slash = 0, u = 0; uint16_t second = 0;
              if (!this->get(slash) || !this->get(u) || slash != '\\' || u != 'u' ||
                  !read_hex4(second) || second < 0xDC00 || second > 0xDFFF) return false;
              codepoint = 0x10000 + ((first - 0xD800) << 10) + second - 0xDC00;
            } else if (first >= 0xDC00 && first <= 0xDFFF) return false;
            if (codepoint < 0x80) emit(char(codepoint));
            else if (codepoint < 0x800) { emit(char(0xC0 | (codepoint >> 6))); emit(char(0x80 | (codepoint & 63))); }
            else if (codepoint < 0x10000) {
              emit(char(0xE0 | (codepoint >> 12))); emit(char(0x80 | ((codepoint >> 6) & 63))); emit(char(0x80 | (codepoint & 63)));
            } else {
              emit(char(0xF0 | (codepoint >> 18))); emit(char(0x80 | ((codepoint >> 12) & 63)));
              emit(char(0x80 | ((codepoint >> 6) & 63))); emit(char(0x80 | (codepoint & 63)));
            }
            continue;
          }
          default: return false;
        }
      }
      emit(value);
    }
    return false;
  }

  bool read_uint(uint32_t &output) {
    this->skip_whitespace();
    char value = 0;
    if (!this->peek(value) || value < '0' || value > '9') return false;
    const bool leading_zero = value == '0';
    uint64_t parsed = 0;
    do {
      this->position_++;
      parsed = parsed * 10U + static_cast<uint8_t>(value - '0');
      if (parsed > UINT32_MAX) return false;
      if (leading_zero && this->peek(value) && value >= '0' && value <= '9') return false;
    } while (this->peek(value) && value >= '0' && value <= '9');
    output = static_cast<uint32_t>(parsed);
    return true;
  }

  bool skip_value(uint8_t depth = 0) {
    if (depth > 24) return false;
    this->skip_whitespace();
    char value = 0;
    if (!this->peek(value)) return false;
    if (value == '"') return this->read_string(nullptr, 0);
    if (value == '{') {
      this->position_++;
      this->skip_whitespace();
      if (this->peek(value) && value == '}') { this->position_++; return true; }
      while (true) {
        if (!this->read_string(nullptr, 0) || !this->consume(':') || !this->skip_value(depth + 1)) return false;
        this->skip_whitespace();
        if (!this->get(value)) return false;
        if (value == '}') return true;
        if (value != ',') return false;
      }
    }
    if (value == '[') {
      this->position_++;
      this->skip_whitespace();
      if (this->peek(value) && value == ']') { this->position_++; return true; }
      while (true) {
        if (!this->skip_value(depth + 1)) return false;
        this->skip_whitespace();
        if (!this->get(value)) return false;
        if (value == ']') return true;
        if (value != ',') return false;
      }
    }
    if (value == 't' || value == 'f' || value == 'n') {
      const char *literal = value == 't' ? "true" : value == 'f' ? "false" : "null";
      for (; *literal; ++literal) if (!this->get(value) || value != *literal) return false;
      return true;
    }
    if (value == '-') { ++this->position_; if (!this->peek(value)) return false; }
    if (value == '0') ++this->position_;
    else if (value >= '1' && value <= '9') {
      do { ++this->position_; } while (this->peek(value) && value >= '0' && value <= '9');
    } else return false;
    if (this->peek(value) && value == '.') {
      ++this->position_;
      if (!this->peek(value) || value < '0' || value > '9') return false;
      do { ++this->position_; } while (this->peek(value) && value >= '0' && value <= '9');
    }
    if (this->peek(value) && (value == 'e' || value == 'E')) {
      ++this->position_;
      if (this->peek(value) && (value == '+' || value == '-')) ++this->position_;
      if (!this->peek(value) || value < '0' || value > '9') return false;
      do { ++this->position_; } while (this->peek(value) && value >= '0' && value <= '9');
    }
    return true;
  }

 private:
  const esp_partition_t *partition_;
  size_t length_;
  size_t position_{0};
  size_t cache_start_{static_cast<size_t>(-1)};
  size_t cache_size_{0};
  std::array<char, 512> cache_{};
  esp_err_t error_{ESP_OK};
};

template<typename Handler> bool read_object(FlashJsonReader &reader, Handler handler) {
  if (!reader.consume('{')) return false;
  reader.skip_whitespace();
  char delimiter = 0;
  if (reader.peek(delimiter) && delimiter == '}') { reader.get(delimiter); return true; }
  while (true) {
    char key[48]{};
    if (!reader.read_string(key, sizeof(key)) || !reader.consume(':') || !handler(key)) return false;
    reader.skip_whitespace();
    if (!reader.get(delimiter)) return false;
    if (delimiter == '}') return true;
    if (delimiter != ',') return false;
  }
}

template<typename Handler> bool read_array(FlashJsonReader &reader, Handler handler) {
  if (!reader.consume('[')) return false;
  reader.skip_whitespace();
  char delimiter = 0;
  if (reader.peek(delimiter) && delimiter == ']') { reader.get(delimiter); return true; }
  size_t index = 0;
  while (true) {
    if (!handler(index++)) return false;
    reader.skip_whitespace();
    if (!reader.get(delimiter)) return false;
    if (delimiter == ']') return true;
    if (delimiter != ',') return false;
  }
}

struct BackupNode {
  protocol::Node details{};
  uint16_t address{0};
  uint16_t element_count{0};
  uint16_t bound_app_key{0};
  bool address_valid{false};
  bool bind_valid{false};
  bool device_key_valid{false};
  bool model_1000{false};
  bool model_1203{false};
  bool model_1206{false};
  bool model_130f{false};
  bool model_1100{false};
  uint16_t lc_element_index{0};
  uint16_t sensor_element_index{0};
  std::array<uint8_t, 16> device_key{};
  char name[48]{};
};

struct BackupAppKey {
  uint16_t index{0};
  uint16_t net_index{0};
  bool index_valid{false};
  bool net_index_valid{false};
  bool key_valid{false};
  std::array<uint8_t, 16> key{};
};

struct BackupNetKey {
  uint16_t index{0};
  bool index_valid{false};
  bool key_valid{false};
  std::array<uint8_t, 16> key{};
};

struct BackupNodeInfo {
  uint16_t address{0};
  uint16_t scene{6};
  bool address_valid{false};
};

struct BackupSummary {
  protocol::SceneReservations reserved{};
  static constexpr size_t MAX_NODES = 64;
  static constexpr size_t MAX_KEYS = 16;
  std::array<BackupNode, MAX_NODES> nodes{};
  std::array<BackupAppKey, MAX_KEYS> app_keys{};
  std::array<BackupNetKey, MAX_KEYS> net_keys{};
  std::array<BackupNodeInfo, MAX_NODES> node_infos{};
  size_t node_count{0};
  size_t app_key_count{0};
  size_t net_key_count{0};
  size_t node_info_count{0};
  uint16_t low_address{0};
  uint16_t high_address{0};
  bool unicast_range_valid{false};
  bool mesh_uuid_valid{false};
  std::array<uint8_t, 16> mesh_uuid{};
  char mesh_name[48]{};
};

bool read_bindings(FlashJsonReader &reader, uint16_t selected_key, uint16_t &binding, bool &valid) {
  return read_array(reader, [&](size_t) {
    uint32_t parsed = 0;
    if (!reader.read_uint(parsed) || parsed > 0x0FFF) return false;
    if (selected_key == protocol::UNKNOWN_BINDING ? !valid : parsed == selected_key) {
      binding = static_cast<uint16_t>(parsed);
      valid = true;
    }
    return true;
  });
}

bool read_model(FlashJsonReader &reader, size_t element_index, BackupNode &node, uint16_t selected_key) {
  char model_id[16]{};
  uint16_t binding = 0;
  bool binding_valid = false;
  uint16_t publish_address = 0;
  if (!read_object(reader, [&](const char *key) {
        if (std::strcmp(key, "modelId") == 0) return reader.read_string(model_id, sizeof(model_id));
        if (std::strcmp(key, "bind") == 0) return read_bindings(reader, selected_key, binding, binding_valid);
        if (std::strcmp(key, "publish") == 0) {
          char first = 0;
          reader.skip_whitespace();
          if (!reader.peek(first)) return false;
          if (first != '{') return reader.skip_value();
          return read_object(reader, [&](const char *field) {
            if (std::strcmp(field, "address") != 0) return reader.skip_value();
            char address[12]{};
            return reader.read_string(address, sizeof(address)) && parse_hex_value(address, publish_address);
          });
        }
        return reader.skip_value();
      })) return false;
  uint16_t model = 0;
  if (binding_valid && element_index < protocol::MAX_ELEMENTS && std::strlen(model_id) == 8 &&
      !std::strncmp(model_id, "0563", 4) && parse_hex_value(model_id + 4, model)) {
    auto &element = node.details.elements[element_index];
    if (model == 0x1001 || model == 0x1003) {
      element.capabilities |= model == 0x1001 ? protocol::VENDOR_LC : protocol::VENDOR_SENSOR;
      if (element.app_key == protocol::UNKNOWN_BINDING) element.app_key = binding;
    }
  }
  if (std::strlen(model_id) == 4 && parse_hex_value(model_id, model) &&
      element_index < protocol::MAX_ELEMENTS) {
    const uint16_t cap = protocol::binding_capability(model);
    auto &element = node.details.elements[element_index];
    if (binding_valid) element.capabilities |= cap;
    else if (cap == protocol::LC_SETUP) element.capabilities |= protocol::LC_SETUP_UNBOUND;
    if (cap != 0 && binding_valid) {
      if (element.app_key == protocol::UNKNOWN_BINDING) element.app_key = binding;
      else if (element.app_key != binding) element.app_key = 0xFFFE;
      if ((cap & (protocol::ONOFF | protocol::LIGHTNESS | protocol::LC | protocol::SENSOR)) &&
          (!node.bind_valid || binding < node.bound_app_key)) {
        node.bound_app_key = binding; node.bind_valid = true;
      }
    }
    if (cap == protocol::SENSOR && binding_valid && protocol::group(publish_address)) element.sensor_group = publish_address;
  }
  if (element_index == 0) {
    node.model_1000 |= std::strcmp(model_id, "1000") == 0;
    node.model_1203 |= std::strcmp(model_id, "1203") == 0;
    node.model_1206 |= std::strcmp(model_id, "1206") == 0;
  }
  if (std::strcmp(model_id, "130F") == 0 || std::strcmp(model_id, "130f") == 0) {
    node.model_130f = true;
    node.lc_element_index = static_cast<uint16_t>(element_index);
  }
  if (std::strcmp(model_id, "1100") == 0) {
    node.model_1100 = true;
    node.sensor_element_index = static_cast<uint16_t>(element_index);
  }
  return true;
}

bool read_element(FlashJsonReader &reader, size_t element_index, BackupNode &node, uint16_t selected_key) {
  return read_object(reader, [&](const char *key) {
    if (std::strcmp(key, "models") != 0) return reader.skip_value();
    return read_array(reader, [&](size_t) { return read_model(reader, element_index, node, selected_key); });
  });
}

bool read_node(FlashJsonReader &reader, BackupNode &node, uint16_t selected_key) {
  char device_key[48]{};
  bool device_key_seen = false;
  const bool ok = read_object(reader, [&](const char *key) {
    if (std::strcmp(key, "UUID") == 0 || std::strcmp(key, "uuid") == 0) {
      char text[48]{};
      return reader.read_string(text, sizeof(text)) && decode_hex(text, node.details.uuid.data(), 16);
    }
    if (std::strcmp(key, "cid") == 0 || std::strcmp(key, "pid") == 0) {
      char text[12]{};
      uint16_t value = 0;
      if (!reader.read_string(text, sizeof(text)) || !parse_hex_value(text, value)) return false;
      if (std::strcmp(key, "cid") == 0) node.details.company_id = value;
      else node.details.product_id = value;
      return true;
    }
    if (std::strcmp(key, "name") == 0) return reader.read_string(node.name, sizeof(node.name));
    if (std::strcmp(key, "deviceKey") == 0) {
      device_key_seen = true;
      return reader.read_string(device_key, sizeof(device_key));
    }
    if (std::strcmp(key, "unicastAddress") == 0) {
      char address[12]{};
      if (!reader.read_string(address, sizeof(address))) return false;
      node.address_valid = parse_hex_address(address, node.address);
      return true;
    }
    if (std::strcmp(key, "elements") == 0) {
      return read_array(reader, [&](size_t index) {
        node.element_count = static_cast<uint16_t>(std::min<size_t>(index + 1, UINT16_MAX));
        return read_element(reader, index, node, selected_key);
      });
    }
    return reader.skip_value();
  });
  node.device_key_valid = ok && device_key_seen &&
                          decode_hex(device_key, node.device_key.data(), node.device_key.size());
  node.details.address = node.address;
  node.details.element_count = static_cast<uint8_t>(std::min<uint16_t>(node.element_count, UINT8_MAX));
  node.details.device_key = node.device_key;
  std::memcpy(node.details.name, node.name, sizeof(node.name));
  node.details.nightmatiq = node.details.product_id == 0x1DCE || std::strstr(node.name, "IS Digi NM") != nullptr;
  return ok;
}

bool read_app_key(FlashJsonReader &reader, BackupAppKey &app) {
  char key_text[48]{};
  bool key_seen = false;
  const bool ok = read_object(reader, [&](const char *key) {
    uint32_t parsed = 0;
    if (std::strcmp(key, "index") == 0) {
      if (!reader.read_uint(parsed) || parsed > 0x0FFF) return false;
      app.index = static_cast<uint16_t>(parsed); app.index_valid = true; return true;
    }
    if (std::strcmp(key, "boundNetKey") == 0) {
      if (!reader.read_uint(parsed) || parsed > 0x0FFF) return false;
      app.net_index = static_cast<uint16_t>(parsed); app.net_index_valid = true; return true;
    }
    if (std::strcmp(key, "key") == 0) { key_seen = true; return reader.read_string(key_text, sizeof(key_text)); }
    return reader.skip_value();
  });
  app.key_valid = ok && key_seen && decode_hex(key_text, app.key.data(), app.key.size());
  return ok;
}

bool read_net_key(FlashJsonReader &reader, BackupNetKey &net) {
  char key_text[48]{};
  bool key_seen = false;
  const bool ok = read_object(reader, [&](const char *key) {
    uint32_t parsed = 0;
    if (std::strcmp(key, "index") == 0) {
      if (!reader.read_uint(parsed) || parsed > 0x0FFF) return false;
      net.index = static_cast<uint16_t>(parsed); net.index_valid = true; return true;
    }
    if (std::strcmp(key, "key") == 0) { key_seen = true; return reader.read_string(key_text, sizeof(key_text)); }
    return reader.skip_value();
  });
  net.key_valid = ok && key_seen && decode_hex(key_text, net.key.data(), net.key.size());
  return ok;
}

bool optional_null(FlashJsonReader &reader) {
  reader.skip_whitespace();
  char first{};
  return reader.peek(first) && first == 'n' && reader.skip_value();
}

bool read_node_info(FlashJsonReader &reader, BackupNodeInfo &info) {
  return read_object(reader, [&](const char *key) {
    uint32_t parsed = 0;
    if (std::strcmp(key, "nodeAddress") == 0) {
      if (!reader.read_uint(parsed) || parsed == 0 || parsed > 0x7FFF) return false;
      info.address = static_cast<uint16_t>(parsed); info.address_valid = true; return true;
    }
    if (std::strcmp(key, "defaultSceneNumber") == 0) {
      if (optional_null(reader)) return true;
      if (!reader.read_uint(parsed)) return false;
      if (parsed > 0 && parsed <= UINT16_MAX) info.scene = static_cast<uint16_t>(parsed);
      return true;
    }
    return reader.skip_value();
  });
}

bool read_steinel(FlashJsonReader &reader, BackupSummary &summary) {
  if (optional_null(reader)) return true;
  return read_object(reader, [&](const char *key) {
    if (optional_null(reader)) return true;
    if (!std::strcmp(key, "profiles") || !std::strcmp(key, "groupInfos") ||
        !std::strcmp(key, "reservedSceneNumbers")) {
      return read_array(reader, [&](size_t) {
        auto reserve = [&]() {
          uint32_t number{};
          return optional_null(reader) ||
                 (reader.read_uint(number) && number <= UINT16_MAX && summary.reserved.add(number));
        };
        char first{};
        reader.skip_whitespace();
        if (!reader.peek(first)) return false;
        if (first != '{') return reserve();
        return read_object(reader, [&](const char *field) {
          if (!std::strcmp(field, "sceneNumber") || !std::strcmp(field, "defaultSceneNumber") ||
              !std::strcmp(field, "sensorNightmaticSceneNumber")) return reserve();
          return reader.skip_value();
        });
      });
    }
    if (std::strcmp(key, "nodeInfos") != 0) return reader.skip_value();
    return read_array(reader, [&](size_t) {
      if (summary.node_info_count >= summary.node_infos.size()) return false;
      return read_node_info(reader, summary.node_infos[summary.node_info_count++]);
    });
  });
}

bool read_unicast_range(FlashJsonReader &reader, BackupSummary &summary) {
  bool low_seen = false;
  bool high_seen = false;
  const bool ok = read_object(reader, [&](const char *key) {
    if (std::strcmp(key, "lowAddress") != 0 && std::strcmp(key, "highAddress") != 0)
      return reader.skip_value();
    char address[12]{};
    if (!reader.read_string(address, sizeof(address))) return false;
    uint16_t parsed = 0;
    if (!parse_hex_address(address, parsed)) return false;
    if (std::strcmp(key, "lowAddress") == 0) {
      summary.low_address = parsed;
      low_seen = true;
    } else {
      summary.high_address = parsed;
      high_seen = true;
    }
    return true;
  });
  summary.unicast_range_valid = ok && low_seen && high_seen &&
                                summary.low_address > 0 &&
                                summary.low_address <= summary.high_address &&
                                summary.high_address < 0x8000;
  return ok;
}

bool read_provisioner(FlashJsonReader &reader, BackupSummary &summary) {
  return read_object(reader, [&](const char *key) {
    if (std::strcmp(key, "allocatedUnicastRange") != 0) return reader.skip_value();
    return read_array(reader, [&](size_t index) {
      if (index == 0) return read_unicast_range(reader, summary);
      return reader.skip_value();
    });
  });
}

bool read_backup(FlashJsonReader &reader, BackupSummary &summary, uint16_t selected_key = protocol::UNKNOWN_BINDING) {
  return read_object(reader, [&](const char *key) {
    if (std::strcmp(key, "meshUUID") == 0) {
      char uuid[48]{};
      if (!reader.read_string(uuid, sizeof(uuid))) return false;
      summary.mesh_uuid_valid = decode_hex(uuid, summary.mesh_uuid.data(), summary.mesh_uuid.size());
      return true;
    }
    if (std::strcmp(key, "meshName") == 0) return reader.read_string(summary.mesh_name, sizeof(summary.mesh_name));
    if (std::strcmp(key, "nodes") == 0) {
      return read_array(reader, [&](size_t) {
        if (summary.node_count >= summary.nodes.size()) return false;
        return read_node(reader, summary.nodes[summary.node_count++], selected_key);
      });
    }
    if (std::strcmp(key, "appKeys") == 0) {
      return read_array(reader, [&](size_t) {
        if (summary.app_key_count >= summary.app_keys.size()) return false;
        return read_app_key(reader, summary.app_keys[summary.app_key_count++]);
      });
    }
    if (std::strcmp(key, "netKeys") == 0) {
      return read_array(reader, [&](size_t) {
        if (summary.net_key_count >= summary.net_keys.size()) return false;
        return read_net_key(reader, summary.net_keys[summary.net_key_count++]);
      });
    }
    if (std::strcmp(key, "steinel") == 0) return read_steinel(reader, summary);
    if (std::strcmp(key, "provisioners") == 0) {
      return read_array(reader, [&](size_t index) {
        if (index == 0) return read_provisioner(reader, summary);
        return reader.skip_value();
      });
    }
    return reader.skip_value();
  });
}

}  // namespace

bool SteinelMesh::parse_backup_(const BackupBody &body, uint32_t requested_iv_index,
                                   uint16_t requested_node_address, StoredConfig &config,
                                   std::array<uint8_t, 16> &device_key,
                                   StoredAddressPolicy &address_policy, protocol::Catalog &output_catalog,
                                   std::string &error) {
  if (body.partition == nullptr || body.length == 0) {
    error = "Network backup workspace is not available";
    return false;
  }
  auto *summary = new (std::nothrow) BackupSummary{};
  if (summary == nullptr) { error = "Not enough memory for backup metadata"; return false; }
  FlashJsonReader reader(body.partition, body.length);
  const bool parsed_backup = read_backup(reader, *summary);
  reader.skip_whitespace();
  char trailing = 0;
  if (!parsed_backup || !reader.healthy() || reader.peek(trailing)) {
    error = "Backup JSON parse failed near byte " + std::to_string(reader.position());
    delete summary;
    return false;
  }
  config = StoredConfig{};
  if (!summary->mesh_uuid_valid) {
    error = "Backup has no valid Mesh UUID";
    delete summary;
    return false;
  }
  config.mesh_uuid = summary->mesh_uuid;
  if (requested_iv_index == 0) {
    uint32_t cached_iv_index = 0;
    if (this->load_cached_iv_index_(config.mesh_uuid, cached_iv_index)) {
      config.iv_index = cached_iv_index;
      ESP_LOGI(WEB_TAG, "Using cached authenticated IV Index %" PRIu32 " for this Steinel network",
               cached_iv_index);
    }
  }

  // Keep only the small key lists while reusing the metadata allocation.
  const auto app_keys = summary->app_keys;
  const auto net_keys = summary->net_keys;
  const size_t app_key_count = summary->app_key_count;
  const size_t net_key_count = summary->net_key_count;
  uint16_t best_score = 0;
  uint16_t best_anchor = 0;
  const auto filter_models = [&](uint16_t key) {
    new (summary) BackupSummary{};
    reader = FlashJsonReader(body.partition, body.length);
    const bool parsed = read_backup(reader, *summary, key);
    reader.skip_whitespace();
    return parsed && reader.healthy() && !reader.peek(trailing) &&
           summary->mesh_uuid_valid && summary->mesh_uuid == config.mesh_uuid;
  };
  for (size_t i = 0; i < app_key_count; ++i) {
    const auto &app = app_keys[i];
    if (!app.index_valid || !app.net_index_valid || !app.key_valid) continue;
    const BackupNetKey *net = nullptr;
    for (size_t j = 0; j < net_key_count; ++j)
      if (net_keys[j].index_valid && net_keys[j].key_valid && net_keys[j].index == app.net_index) {
        net = &net_keys[j]; break;
      }
    if (net == nullptr) continue;
    if (!filter_models(app.index)) {
      error = "Backup model binding validation failed"; delete summary; return false;
    }
    uint16_t anchor = 0;
    uint16_t score = 0;
    for (size_t j = 0; j < summary->node_count; ++j) {
      const auto &node = summary->nodes[j];
      if (!node.address_valid || !node.device_key_valid || node.element_count == 0 ||
          node.element_count > protocol::MAX_ELEMENTS) continue;
      uint16_t controls = 0;
      for (const auto &element : node.details.elements)
        controls |= element.capabilities & (protocol::ONOFF | protocol::LIGHTNESS | protocol::LC | protocol::SENSOR);
      if (controls == 0) continue;
      if ((requested_node_address == 0 || requested_node_address == node.address) &&
          (anchor == 0 || node.address < anchor)) anchor = node.address;
      score += 16;
      for (; controls; controls >>= 1) score += controls & 1;
    }
    if (anchor == 0 || score == 0 ||
        (best_score != 0 && (score < best_score || (score == best_score && app.index >= config.app_key_index)))) continue;
    best_score = score;
    best_anchor = anchor;
    config.app_key_index = app.index; config.net_key_index = app.net_index;
    config.app_key = app.key; config.net_key = net->key;
  }
  if (best_score == 0) {
    error = "No supported device functions have a usable AppKey/NetKey pair";
    delete summary; return false;
  }
  if (!filter_models(config.app_key_index)) {
    error = "Backup model binding validation failed"; delete summary; return false;
  }

  const BackupNode *selected = nullptr;
  for (size_t i = 0; i < summary->node_count; ++i)
    if (summary->nodes[i].address == best_anchor) { selected = &summary->nodes[i]; break; }
  if (selected == nullptr) { error = "Selected device is absent from the backup"; delete summary; return false; }
  device_key = selected->device_key;
  config.onoff_address = selected->address;
  config.lc_address = static_cast<uint16_t>(selected->address + selected->lc_element_index);
  config.sensor_address = static_cast<uint16_t>(selected->address + selected->sensor_element_index);
  if (config.iv_index == 0) config.iv_index = requested_iv_index;
  config.scene_number = 6;
  std::snprintf(config.network_name, sizeof(config.network_name), "%s", summary->mesh_name);
  std::snprintf(config.node_name, sizeof(config.node_name), "%s", selected->name);
  for (size_t i = 0; i < summary->node_info_count; ++i)
    if (summary->node_infos[i].address_valid && summary->node_infos[i].address == config.onoff_address)
      config.scene_number = summary->node_infos[i].scene;

  // The caller already owns an unpublished, freshly initialized staging catalog.
  auto *catalog = &output_catalog;
  catalog->mesh_uuid = summary->mesh_uuid;
  catalog->reserved = summary->reserved;
  for (size_t i = 0; i < summary->node_count; ++i) {
    const auto &source = summary->nodes[i];
    if (!source.address_valid || !source.device_key_valid) continue;
    if (source.element_count == 0 || source.element_count > protocol::MAX_ELEMENTS) {
      error = "A device exceeds the supported element limit (8)"; break;
    }
    if (catalog->count == catalog->nodes.size()) { error = "Network exceeds the device limit (16)"; break; }
    auto &node = catalog->nodes[catalog->count++];
    node = source.details;
    for (size_t j = 0; j < summary->node_info_count; ++j)
      if (summary->node_infos[j].address == node.address) node.scene = summary->node_infos[j].scene;
    // Keep elements with incompatible AppKey bindings visible but not controllable.
    for (auto &element : node.elements)
      if (element.app_key != config.app_key_index) {
        element.capabilities &= protocol::LC_SETUP_UNBOUND; element.sensor_group = 0;
      }
    node.nightmatiq = node.nightmatiq && protocol::element_with(node, protocol::ONOFF) == 0 &&
                     protocol::element_with(node, protocol::LC) == 1 &&
                     protocol::element_with(node, protocol::SENSOR) == 2 &&
                     protocol::element_with(node, protocol::SCENE) == 0;
    if (this->catalog_valid_ && this->catalog_.mesh_uuid == catalog->mesh_uuid) {
      for (size_t j = 0; j < this->catalog_.count; ++j)
        if (protocol::same_node(node, this->catalog_.nodes[j])) node.selected = this->catalog_.nodes[j].selected;
    } else if (this->configured_ && this->config_.mesh_uuid == catalog->mesh_uuid &&
             node.address == this->config_.onoff_address)
      node.selected = true;
    if (protocol::element_with(node, protocol::ONOFF | protocol::LIGHTNESS | protocol::LC | protocol::SENSOR) < 0)
      node.selected = false;
  }
  if (error.empty() && !protocol::valid_catalog(*catalog)) error = "Duplicate or overlapping device addresses";
  if (!error.empty()) { delete summary; return false; }

  if (!summary->unicast_range_valid) {
    error = "Backup has no valid provisioner unicast range";
    delete summary;
    return false;
  }

  uint32_t highest_occupied = static_cast<uint32_t>(summary->low_address) - 1;
  for (size_t index = 0; index < summary->node_count; index++) {
    const BackupNode &node = summary->nodes[index];
    if (!node.address_valid) continue;
    const uint32_t node_last = std::min<uint32_t>(
        static_cast<uint32_t>(node.address) + std::max<uint16_t>(1, node.element_count) - 1,
        0x7FFF);
    if (node.address <= summary->high_address && node_last >= summary->low_address)
      highest_occupied = std::max<uint32_t>(highest_occupied,
                                            std::min<uint32_t>(node_last, summary->high_address));
  }
  const uint16_t pool_high = summary->high_address;
  const uint16_t bounded_pool_low =
      pool_high >= ADDRESS_POOL_TARGET_SIZE
          ? static_cast<uint16_t>(pool_high - ADDRESS_POOL_TARGET_SIZE + 1)
          : summary->low_address;
  const uint32_t first_free = highest_occupied + 1;
  const uint16_t pool_low = static_cast<uint16_t>(
      std::max<uint32_t>(summary->low_address,
                         std::max<uint32_t>(bounded_pool_low, first_free)));
  if (pool_low > pool_high) {
    error = "Provisioner range has no safe local Mesh address pool";
    delete summary;
    return false;
  }

  address_policy = StoredAddressPolicy{};
  address_policy.pool_low = pool_low;
  address_policy.pool_high = pool_high;
  address_policy.mesh_uuid = summary->mesh_uuid;
  address_policy.installation_nonce = esp_random();
  if (address_policy.installation_nonce == 0) address_policy.installation_nonce = 1;
  const bool continuing_policy =
      this->address_policy_valid_ && this->address_policy_.mesh_uuid == summary->mesh_uuid;
  if (continuing_policy) {
    const uint16_t previous = this->address_policy_.current_address;
    config.local_address = previous <= pool_low || previous > pool_high
                               ? pool_high
                               : static_cast<uint16_t>(previous - 1);
  } else {
    uint8_t mac[6]{};
    if (esp_read_mac(mac, ESP_MAC_WIFI_STA) != ESP_OK) {
      error = "Could not read the ESP32 hardware identity";
      delete summary;
      return false;
    }
    uint32_t hash = 2166136261U;
    const auto mix = [&hash](uint8_t value) {
      hash ^= value;
      hash *= 16777619U;
    };
    for (uint8_t value : summary->mesh_uuid) mix(value);
    for (uint8_t value : mac) mix(value);
    for (uint8_t shift = 0; shift < 32; shift += 8)
      mix(static_cast<uint8_t>(address_policy.installation_nonce >> shift));
    const uint32_t pool_size = static_cast<uint32_t>(pool_high) - pool_low + 1;
    config.local_address = static_cast<uint16_t>(pool_low + (hash % pool_size));
  }
  address_policy.initial_address = config.local_address;
  address_policy.current_address = config.local_address;
  delete summary;
  if (config.local_address == 0 || config.local_address >= 0x8000) {
    error = "No free local Mesh address";
    return false;
  }
  return true;
}
