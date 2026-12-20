"""Bridge the startup Mesh catalog to the generated ESPHome native API lists."""

from functools import wraps
from pathlib import Path


def patch_device_info(source: str) -> str:
    loop = "  for (const auto &it : msg.devices) {\n"
    filtered = loop + "    if (it.device_id == 0 && it.name.empty()) continue;\n"
    for method in ("encode_msg", "calc_size_msg"):
        marker = f"DeviceInfoResponse::{method}("
        start = source.index(marker)
        end = source.index("\n}\n", start) + 3
        body = source[start:end]
        if body.count(loop) != 1:
            raise RuntimeError(f"Unsupported native API device discovery: {method}")
        if filtered not in body:
            source = source[:start] + body.replace(loop, filtered, 1) + source[end:]
    return source


def patch_application(source: str) -> str:
    """Extend the generated lists only in this gateway's build directory."""
    if '#include "esphome/components/steinel_mesh/runtime_list.h"' in source:
        return source
    replacements = (
        (
            "#pragma once",
            '#pragma once\n#include "esphome/components/steinel_mesh/runtime_list.h"',
        ),
        (
            """  template<typename D = Device> void register_device(D * /*device*/) {
    static_assert(sizeof(D) == 0, "Devices come from the devices: list in YAML and cannot be added at run time");
  }""",
            """  using MeshDevices = steinel_mesh::RuntimeList<Device, 0, ESPHOME_DEVICE_COUNT>;
  void register_device(Device *device) { MeshDevices::append(nullptr, device); }""",
        ),
        (
            """  AppList<Device, ESPHOME_DEVICE_COUNT> get_devices() const {
    return AppList<Device, ESPHOME_DEVICE_COUNT>(app_lists::APP_DEVICE_LIST);
  }""",
            """  auto get_devices() const { return MeshDevices::view(nullptr); }""",
        ),
        (
            r"""  template<typename U = type, typename... A> void register_##singular(U * /*obj*/, A... /*args*/) { \
    static_assert(sizeof(U) == 0, \
                  "Entities are created by code generation; creating them at run time is not supported"); \
  }""",
            r"""  using Mesh##upper = steinel_mesh::RuntimeList<type, count, STEINEL_EXTRA_##upper>; \
  void register_##singular(type *obj, const char *name, uint32_t key, uint32_t fields) { \
    configure_##singular(obj, name, key, fields); \
    Mesh##upper::append(app_lists::APP_##upper##_LIST, obj); \
  }""",
        ),
        (
            "return AppList<type, count>(app_lists::APP_##upper##_LIST);",
            "return Mesh##upper::view(app_lists::APP_##upper##_LIST);",
        ),
    )
    for before, after in replacements:
        if source.count(before) != 1:
            raise RuntimeError(
                f"Unsupported ESPHome application registry near {before[:40]}"
            )
        source = source.replace(before, after)
    return source


def patch_build(source_path: Path) -> None:
    original = source_path.read_text()
    updated = patch_device_info(original)
    if updated != original:
        source_path.write_text(updated)


def install_build_hook() -> None:
    from esphome.core import CORE

    from esphome import writer

    if getattr(writer.copy_src_tree, "_steinel_devices", False):
        return
    copy_sources = writer.copy_src_tree

    @wraps(copy_sources)
    def copy_src_tree():
        copy_sources()
        patch_build(Path(CORE.relative_src_path("esphome/components/api/api_pb2.cpp")))
        # Digest authentication and status serialization share the HTTP task.
        http = Path(CORE.relative_src_path("esphome/components/web_server_idf/web_server_idf.cpp"))
        source = http.read_text()
        if source.count("config.stack_size = 4512;") != 1:
            raise RuntimeError("Review HTTP task stack size for this ESPHome version")
        http.write_text(source.replace("config.stack_size = 4512;", "config.stack_size = 6048;"))
        application = Path(CORE.relative_src_path("esphome/core/application.h"))
        original = application.read_text()
        updated = patch_application(original)
        if updated != original:
            application.write_text(updated)

    copy_src_tree._steinel_devices = True
    writer.copy_src_tree = copy_src_tree
