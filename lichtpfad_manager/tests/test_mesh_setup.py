"""LPM1 commissioning and interrupted startup without physical radios."""

import copy
import subprocess
from pathlib import Path

import pytest

import mesh_setup

ROOT = Path(__file__).resolve().parents[2]


def installation():
    return {
        "meshName": "Example",
        "meshUUID": "01" * 16,
        "provisioners": [
            {"allocatedUnicastRange": [{"lowAddress": "0001", "highAddress": "01FF"}]}
        ],
        "networkExclusions": [{"addresses": ["0123"], "ivIndex": 9}],
        "netKeys": [{"index": 1, "key": "02" * 16}],
        "appKeys": [
            {"index": 3, "boundNetKey": 1, "key": "03" * 16},
            {"index": 2, "boundNetKey": 1, "key": "04" * 16},
        ],
        "nodes": [
            {
                "UUID": "05" * 16,
                "unicastAddress": "0004",
                "deviceKey": "06" * 16,
                "name": "Å" * 40,
                "elements": [
                    {
                        "models": [
                            {"modelId": "1000", "bind": [2, 3]},
                            {"modelId": "1310", "bind": [3]},
                        ]
                    },
                    {
                        "models": [
                            {
                                "modelId": "1100",
                                "bind": [2],
                                "publish": {"address": "C001"},
                            }
                        ]
                    },
                ],
            }
        ],
        "steinel": {
            "nodeInfos": [{"nodeAddress": 4, "defaultSceneNumber": 17}],
            "reservedSceneNumbers": [{"sceneNumber": 19}],
        },
    }


def test_invalid_setup_rejected():
    data = installation()
    for sender in (0, 4, 5, 0x123, 0x200, 0x8000, True):
        with pytest.raises(ValueError):
            mesh_setup.encode(data, sender)
    for patch in (
        {"excluded": True},
        {"deviceKey": "00" * 16},
        {"elements": []},
        {"elements": [{"models": []}] * 9},
    ):
        with pytest.raises(ValueError):
            mesh_setup.encode(data | {"nodes": [data["nodes"][0] | patch]}, 0x111)
    for patch in (
        {"unicastAddress": "0005"},
        {"unicastAddress": "0020", "UUID": "05" * 16},
    ):
        invalid = copy.deepcopy(data)
        invalid["nodes"].append(invalid["nodes"][0] | patch)
        with pytest.raises(ValueError):
            mesh_setup.encode(invalid, 0x111)
    data["netKeys"][0]["phase"] = 2
    with pytest.raises(ValueError):
        mesh_setup.encode(data, 0x111)


def test_manager_to_firmware_bootstrap(tmp_path):
    component = ROOT / "esphome/components/steinel_mesh"
    imports = (component / "steinel_mesh.h").read_text()
    source = (component / "steinel_web.cpp").read_text()
    program = (
        r"""
#include "lpcfg_mesh.h"
#include <cassert>
#include <iostream>
using namespace esphome::steinel_mesh;
int esp_random(){return 42;}
struct Storage {
  int calls{}, fail_at{};
  bool sync(){return ++calls!=fail_at;}
} storage;
auto *global_preferences=&storage;
template<class T> struct Preference {
  T value{};
  bool save(const T *v){if(!storage.sync())return false;value=*v;return true;}
};
struct SteinelMesh {
"""
        + imports[
            imports.index("  static constexpr uint32_t CONFIG_MAGIC") : imports.index(
                "  struct StoredAddressConfirmation"
            )
        ]
        + r"""
Preference<bool> import_guard_preference_;
Preference<StoredConfig> config_preference_;
Preference<StoredAddressPolicy> address_policy_preference_;
Preference<StoredDeviceKey> device_key_preference_;
Preference<protocol::Catalog> catalog_preference_;
bool persist_bootstrap_(const bootstrap::Plan &);
};
"""
        + source[
            source.index("bool SteinelMesh::persist_bootstrap_") : source.index(
                "bool SteinelMesh::load_config_"
            )
        ]
        + r"""
int main() {
  std::string input((std::istreambuf_iterator<char>(std::cin)),{});
  std::array<uint8_t,16> id{1};
  bootstrap::Plan plan;
  auto bytes = reinterpret_cast<const uint8_t*>(input.data());
  for (size_t n=0;n<input.size();++n) assert(!bootstrap::decode(bytes,n,id,plan));
  assert(bootstrap::decode(bytes,input.size(),id,plan));
  assert(plan.iv==9 && plan.sender==0x111 && plan.app_index==2 && plan.net_index==1);
  assert(plan.catalog.protected_scene(19) && plan.catalog.nodes[0].scene==17);
  assert(plan.catalog.nodes[0].elements[1].sensor_group==0xC001);
  assert(plan.catalog.nodes[0].elements[0].capabilities==(1|2048));
  for (int fail=1;fail<=9;++fail) {
    storage={0,fail};
    SteinelMesh g;
    assert(!g.persist_bootstrap_(plan));
    assert(g.import_guard_preference_.value || fail==1 || fail==9);
    storage={};
    assert(g.persist_bootstrap_(plan));
    const auto &c=g.config_preference_.value;
    assert(c.flags==g.FLAG_DEVICE_CATALOG && c.sensor_address==5 && c.local_address==0x111);
    assert(c.mesh_uuid==id && c.app_key==plan.app_key && c.net_key==plan.net_key);
    assert(!g.import_guard_preference_.value && !g.catalog_preference_.value.nodes[0].selected);
  }
  input[8]=4; input[9]=0;
  assert(!bootstrap::decode(bytes,input.size(),id,plan));
}
"""
    )
    executable = tmp_path / "boot"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            component,
            "-x",
            "c++",
            "-",
            "-o",
            executable,
        ],
        input=program.encode(),
        check=True,
    )
    subprocess.run(
        [executable], input=mesh_setup.encode(installation(), 0x111), check=True
    )


def test_sender_reservation_is_exclusive(tmp_path):
    import gateway_config as gw

    path = tmp_path / "sender"
    gw.reserve_sender(path, "a" * 64)
    with pytest.raises(gw.HTTPException) as exc:
        gw.reserve_sender(path, "b" * 64)
    assert exc.value.status_code == 409
    assert path.read_text() == "a" * 64 and path.stat().st_mode & 0o777 == 0o600
