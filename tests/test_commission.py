"""Drive the firmware commission state machine with fake ESP-IDF events."""

import os
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
component = root / "esphome/components/steinel_mesh"
source = (component / "steinel_commission.cpp").read_text()
header = (component / "steinel_mesh.h").read_text()
test = (
    r"""
#include "mesh_protocol.h"
#include <cassert>
#include <atomic>
#include <cstdio>
#include <mutex>
namespace esphome::steinel_mesh {
using esp_ble_mesh_bd_addr_t=uint8_t[6];
using esp_ble_mesh_addr_type_t=int;
using esp_ble_mesh_cfg_client_cb_event_t=int;
enum {ESP_BLE_MESH_KEY_DEV=0xfffe,ESP_BLE_MESH_MODEL_OP_COMPOSITION_DATA_GET=1,
ESP_BLE_MESH_MODEL_OP_NODE_RESET,ESP_BLE_MESH_MODEL_OP_NODE_RESET_STATUS,ESP_BLE_MESH_MODEL_OP_APP_KEY_ADD,ESP_BLE_MESH_MODEL_OP_MODEL_APP_BIND,
ESP_BLE_MESH_CFG_CLIENT_GET_STATE_EVT,ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT};
struct Model {uint16_t keys[1];} model;
struct esp_ble_mesh_client_common_param_t {
  Model* model;uint32_t opcode;struct {uint16_t net_idx,app_idx,addr;int send_ttl;uint32_t recv_op;} ctx;int msg_timeout;
};
struct esp_ble_mesh_cfg_client_get_state_t {};
struct esp_ble_mesh_cfg_client_set_state_t {
  struct {uint16_t net_idx,app_idx;uint8_t app_key[16];} app_key_add;
  struct {uint16_t element_addr,app_idx,model_id,company_id;} model_app_bind;
};
struct Buffer {uint8_t*data;size_t len;};
struct esp_ble_mesh_cfg_client_cb_param_t {
  esp_ble_mesh_client_common_param_t*params;int error_code;
  struct {
    struct {Buffer *composition_data; int page;} comp_data_status;
    struct {int status,net_idx,app_idx;} appkey_status;
    struct {int status,element_addr,model_id,company_id,app_idx;} model_app_status;
  } status_cb;
};
struct Node {uint16_t unicast_addr;uint8_t element_num,dev_uuid[16],dev_key[16];} device{256,1,{1},{5}};
int deletes{};int esp_ble_mesh_provisioner_delete_node_with_addr(int addr){assert(addr==256);++deletes;return 0;}
Node* esp_ble_mesh_provisioner_get_node_with_addr(int){return &device;}
esp_ble_mesh_client_common_param_t last{};
template<class T>int esp_ble_mesh_config_client_set_state(esp_ble_mesh_client_common_param_t*p,T*){last=*p;return 0;}
template<class T>int esp_ble_mesh_config_client_get_state(esp_ble_mesh_client_common_param_t*p,T*){last=*p;return 0;}
struct Preferences {bool sync(){return true;}bool save(void*){return true;}} prefs,*global_preferences=&prefs;
uint32_t tick,lock_time;
struct TimedMutex : std::mutex {
  bool try_lock(){
    if(!std::mutex::try_lock()) return false;
    tick=lock_time;
    return true;
  }
};
uint32_t millis(){return tick;}
struct SteinelMesh {
"""
    + header[
        header.index("  struct Commission {") : header.index("  void commission_api_")
    ].replace("std::mutex commission_mutex_", "TimedMutex commission_mutex_")
    + r"""
  enum class AccessOperation {NONE,COMMISSION};
  std::atomic<AccessOperation> access_operation_{AccessOperation::NONE};
  std::atomic<uint32_t> access_deadline_{};
  std::atomic<bool> reboot_pending_{false};uint32_t reboot_at_{};
  struct {uint16_t app_key_index{},net_key_index{};std::array<uint8_t,16> app_key{};} config_;
  protocol::Catalog catalog_{},saved{};
  Preferences allocation_preference_,removal_preference_;
  bool save_catalog_(const protocol::Catalog &c){saved=c;return protocol::valid_catalog(c);}
  Model* node_model_(int){return &model;}
  bool begin_access_operation_(AccessOperation a,uint32_t){access_operation_=a;return true;}
  bool record_access_send_result_(AccessOperation,uint32_t,int result){return !result;}
  void complete_access_operation_(uint32_t,bool){access_operation_=AccessOperation::NONE;}
  void advance_commission_();
  void commission_reply_(int,esp_ble_mesh_cfg_client_cb_param_t*);
};
"""
    + source[source.index("uint16_t binding_flag") : source.index("}  // namespace")]
    + source[source.index("void SteinelMesh::advance_commission_") :].replace(
        "std::unique_lock<std::mutex>", "std::unique_lock<TimedMutex>"
    )
    + r"""
using namespace esphome::steinel_mesh;
int main(){
  SteinelMesh g;
  using C=SteinelMesh::Commission;
  g.commission_.reset(new C{});
  auto &c=*g.commission_;
  auto advance=[&](uint32_t at){lock_time=at; g.advance_commission_();};
  for(auto phase : {C::LINK,C::WAIT_DELETE}){
    c.step=phase;
    tick=99;
    c.sent=tick+1;
    advance(100);
    assert(c.step==phase);
    c.sent=UINT32_MAX-40;
    uint32_t limit=phase==C::LINK ? 90000 : 10000;
    advance(limit-41);
    assert(c.step==phase);
    advance(limit-40);
    assert(c.step==C::ERROR && !deletes);
  }
  c.sent=0;
  assert(c.allocation.reserve({1}));
  c.step=C::PAGE;
  advance(1);
  uint8_t bytes[]={0x63,5,1,0,0,0,0,0,0,0,0,0,2,1,0xf,0x13,0x10,0x13,0x63,5,1,0x10};
  Buffer buf{bytes,sizeof(bytes)};
  esp_ble_mesh_cfg_client_cb_param_t reply{};
  reply.params=&last;
  reply.status_cb.comp_data_status.composition_data=&buf;
  last.ctx.addr=257;
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_GET_STATE_EVT,&reply);
  assert(c.step==C::PAGE);
  last.ctx.addr=256;
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_GET_STATE_EVT,&reply);
  assert(c.step==C::KEY);
  advance(2);
  assert(last.opcode==ESP_BLE_MESH_MODEL_OP_APP_KEY_ADD);
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
  for(unsigned i=0;i<3;i++){
    advance(3+i);
    assert(c.step==C::BIND && last.opcode==ESP_BLE_MESH_MODEL_OP_MODEL_APP_BIND);
    g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
    assert(c.cursor==i);
    reply.status_cb.model_app_status={0,256,c.model,c.company,0};
    g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
    assert(c.cursor==i+1);
  }
  advance(6);
  advance(7);
  assert(g.reboot_pending_ && g.saved.count==1 && !c.allocation.address);
  assert(g.saved.nodes[0].elements[0].capabilities==(protocol::LC|protocol::LC_SETUP|protocol::VENDOR_LC));
  assert(g.saved.nodes[0].device_key[0]==5);
  g.reboot_pending_=false;
  c.step=C::PAGE;
  c.sent=123;
  advance(140);
  assert(c.step==C::ERROR);
  g.catalog_=g.saved;
  c.node=g.saved.nodes[0];
  c.sent=0;
  c.step=C::RESET_NODE;
  advance(200);
  assert(last.opcode==ESP_BLE_MESH_MODEL_OP_NODE_RESET && g.access_deadline_==4450);
  last.ctx.addr=257;
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
  assert(c.step==C::RESET_NODE);
  last.ctx.addr=256;
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
  assert(c.step==C::ERROR && !deletes && g.saved.count==1);
  c.step=C::RESET_NODE;
  advance(201);
  last.ctx.recv_op=ESP_BLE_MESH_MODEL_OP_NODE_RESET_STATUS;
  g.commission_reply_(ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT,&reply);
  assert(c.step==C::JOURNAL);
  advance(202);
  assert(c.step==C::WAIT_DELETE && deletes==1 && g.saved.count==1);
  c.step=C::FORGET;
  c.sent=0;
  advance(203);
  assert(g.reboot_pending_ && !g.saved.count && c.allocation.next==512);
}
"""
)
with tempfile.TemporaryDirectory() as d:
    binary = Path(d) / "commission"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            str(component),
            "-x",
            "c++",
            "-",
            "-o",
            str(binary),
        ],
        input=test,
        text=True,
        check=True,
    )
    subprocess.run([binary], check=True)
