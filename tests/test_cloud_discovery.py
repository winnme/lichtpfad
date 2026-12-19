"""Exercise network selection with the exact ArduinoJson headers from the IDF build."""

import os
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = root / "esphome/components/steinel_mesh"
include = (
    root
    / "esphome/.esphome/build/nightmatiq-gateway/managed_components/bblanchon__arduinojson/src"
)
web = (src / "steinel_web.cpp").read_text()
header = (src / "steinel_mesh.h").read_text()


def block(text, start, end):
    offset = text.index(start)
    return text[offset : text.index(end, offset)]


program = (
    r"""
#include <ArduinoJson.h>
#include <algorithm>
#include <cassert>
#include <cctype>
#include <mutex>
#include <string>
#include <vector>
struct SteinelMesh {
"""
    + block(header, "  struct NetworkChoice {", "  enum class AccessOperation")
    + r"""
  std::mutex state_mutex_;
  std::vector<NetworkChoice> networks_;
  bool is_safe_uuid_(const std::string &value);
  bool parse(std::string input, std::string &error) {
    struct { char *memory; size_t length; } body{input.data(), input.size()};
"""
    + block(web, "  JsonDocument root;", "bool SteinelMesh::parse_backup_")
    + "};\n"
    + block(
        web, "bool SteinelMesh::is_safe_uuid_", "void SteinelMesh::handle_discover_"
    )
    + r"""
int main() {
  SteinelMesh gateway;
  std::string error;
  assert(!gateway.parse("{",error));
  assert(!gateway.parse(R"({"networks":{"changed":{}}})",error));
  assert(!gateway.parse(R"({"networks":{"changed":[null,{"id":"invalid","nodes":2}]}})",error));
  assert(gateway.parse(R"({"networks":{"changed":[
    {"id":"0123456789abcdef0123456789abcdef","nodes":1,"name":"Garten","lastUpdate":"today"},
    {"id":"0123456789abcdef0123456789abcdef","nodes":0},
    {"id":"0123456789abcdef0123456789abcdef","nodes":-1},
    {"id":"1123456789abcdef0123456789abcdef","nodes":70000}
  ]}})",error));
  assert(gateway.networks_.size()==2);
  assert(gateway.networks_[0].name=="Garten" && gateway.networks_[0].last_update=="today");
  assert(gateway.networks_[1].name.empty() && gateway.networks_[1].nodes==UINT16_MAX);
  assert(!gateway.parse("{}",error) && gateway.networks_.size()==2);
}
"""
)

with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "cloud"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++20",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            str(include),
            "-x",
            "c++",
            "-",
            "-o",
            str(binary),
        ],
        input=program,
        text=True,
        check=True,
    )
    subprocess.run([binary], check=True)
print("ESPHome cloud discovery passed with the built ArduinoJson dependency")
