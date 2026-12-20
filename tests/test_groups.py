"""Run the production editor state machine against simulated NVS and Mesh replies."""
from pathlib import Path
import os
import json
import subprocess
import tempfile

component = Path(__file__).resolve().parents[1] / "esphome/components/steinel_mesh"
source = (component / "steinel_groups.cpp").read_text()
backup = (component / "steinel_backup.cpp").read_text()
schedules = (component / "steinel_schedules.cpp").read_text()
yaml = (component.parents[1] / "lichtpfad-c3.yaml").read_text()
for i in range(16):
    assert f"recall_scene({i});" in yaml
for entity in ("garage_light", "garage_mode", "garage_sync", "garage_motion", "garage_valid",
               "Mesh Active Scene", "Mesh Scene Recall"):
    assert entity in yaml
code = r'''
#include "group_protocol.h"
#include "archive.h"
#include <memory>
#include <cassert>
#include <map>
#include <thread>
#include <iostream>
#include <string>
#include <atomic>
#include <mutex>
using namespace esphome::steinel_mesh;
using namespace esphome::steinel_mesh::groups;
uint32_t now = 100;
uint32_t millis(){return now;}
uint32_t esp_random(){return ++now;}
bool low_memory=false;
void* operator new(size_t size,const std::nothrow_t&) noexcept {
  return low_memory ? nullptr : ::operator new(size);
}
Binding legacy;
struct Storage {
  uint32_t key{};template<class T>Storage& make_preference(uint32_t k){key=k;return *this;}
  bool load(Binding* b){*b=legacy;return key==0x53475231;}
} storage,*global_preferences=&storage;
using nvs_handle_t=int;
enum {ESP_OK,ESP_ERR_NVS_NOT_FOUND,NVS_READWRITE,NVS_READONLY,HTTP_POST};
std::map<std::string,std::vector<char>> flash;
int nvs_open(const char*,int,int* h){*h=1;return 0;}
int nvs_commit(int){return 0;}
void nvs_close(int){}
int writes=0,fail_after=-1;bool corrupt_next=false;
int nvs_set_blob(int,const char* key,const void* p,size_t n){
  if(fail_after==0)return 2;
  if(fail_after>0)--fail_after;
  ++writes;
  auto data=static_cast<const char*>(p);flash[key]={data,data+n};
  if(corrupt_next){flash[key].back()^=1;corrupt_next=false;}
  return 0;
}
int nvs_get_blob(int,const char* key,void* p,size_t* n){
  if(!flash.count(key))return ESP_ERR_NVS_NOT_FOUND;
  auto& v=flash[key];if(v.size()!=*n)return -1;memcpy(p,v.data(),*n);return 0;
}
int nvs_get_u32(int h,const char* key,uint32_t* v){
  size_t n=sizeof(*v);return nvs_get_blob(h,key,v,&n);
}
int nvs_set_u32(int h,const char* key,uint32_t v){return nvs_set_blob(h,key,&v,sizeof(v));}
#include "editor_store.h"
struct httpd_req_t {std::string body;int limit=10000;};
int httpd_resp_send_chunk(httpd_req_t* r,const char* data,size_t n){
  if (--r->limit < 0) return 1;
  if(data)r->body.append(data,n);
  return 0;
}
void httpd_resp_set_type(httpd_req_t*,const char*){}
void httpd_resp_set_hdr(httpd_req_t*,const char*,const char*){}
#include "status_json.h"
struct AsyncWebServerRequest{
 httpd_req_t raw;
 operator httpd_req_t*(){return &raw;}
 int verb=HTTP_POST;
 std::map<std::string,std::string> args;
 int method(){return verb;}
 std::string arg(const char* k){return args[k];}
};
struct SteinelMesh {
  protocol::Catalog catalog_;
  struct {uint16_t app_key_index=1;} config_;
  Job editor_;
  std::atomic<bool> synced_{false},cloud_busy_{false};
  bool waiting_schedule_{};
  uint32_t tick_{},last_minute_{},reboot_at_{},sent{};
  std::array<Schedule,32> schedules_{};
  std::array<uint32_t,32> due_{};
  enum class NodeCommand {AUTO,BRIGHTNESS,ONOFF};
  bool queue_node_command(uint16_t,NodeCommand,uint32_t){++sent;return true;}
  void handle_backup_(AsyncWebServerRequest*);
  void handle_schedules_(AsyncWebServerRequest*);
  void schedules_tick_(uint32_t);
  std::string schedule_status();
  bool group_control(uint8_t,int,uint16_t);
  std::array<Group,16> groups_{};
  std::array<Scene,33> scenes_{};
  bool catalog_valid_=true,keys_bound_pending_{};
  uint32_t keys_bound_at_{},token_{};
  std::atomic<bool> mesh_ready_{true},reboot_pending_{false};
  std::string last_recall_,preview_;
  std::mutex node_mutex_;
  struct State {std::shared_ptr<protocol::ModelPage> models;uint32_t composition_at{};int composition_version{},supported{};bool was_available=true,composition_checked=true,composition_matches=true;} node_states_[16];
  int status{},record_error_{};
  void send_json_(AsyncWebServerRequest* r,int code,const std::string& data){status=code;r->raw.body=data;}
  bool save_catalog_(protocol::Catalog&){return true;}
  template<class T>bool record_(uint32_t,T&,bool);
  bool backup_(uint16_t,int,Step,Backup&,bool);
  void load_group_();
  bool scan_group_();
  void finish_editor_();
  void advance_target_();
  void group_done_(bool,bool=false);
  bool group_mode_(int);
  bool run_scene_(uint8_t,Action,uint16_t);
  void handle_groups_(AsyncWebServerRequest*,bool);
};
''' + source[source.index("namespace {"):source.index("bool SteinelMesh::advance_group_")] + source[
    source.index("bool SteinelMesh::group_mode_"):source.index("bool SteinelMesh::recall_scene")] + source[
    source.index("void SteinelMesh::handle_groups_"):source.rindex("}  // namespace")] + backup[
    backup.index("void SteinelMesh::handle_backup_"):backup.rindex("}  // namespace")] + r'''
time_t fake_epoch=1792886400;
bool local_clock(time_t t,tm& wall){return localtime_r(&t,&wall);}
''' + schedules[schedules.index("constexpr uint32_t KEY"):schedules.rindex("}  // namespace")].replace(
    "}  // namespace", "").replace("::time(nullptr)", "fake_epoch") + r'''
int main(){
  assert(model(SETUP)==0x1204 && model(SCENE_SUB)==0x1203);
  assert(model(TIME_BIND)==0x1200 && model(TIME_SETUP_BIND)==0x1201);
  assert(model(SCHEDULER_BIND)==0x1206 && model(SCHEDULER_SETUP_BIND)==0x1207);
  assert(model(LC_SETUP_BIND)==0x1310 && model(VENDOR_LC_BIND)==0x1001 && model(VENDOR_SENSOR_BIND)==0x1003);
  {
    protocol::Node node{}; node.element_count=2;
    Member member{};
    uint8_t count=0;
    uint8_t bytes[]={0x63,5,0,0,0,0,0,0,0,0, 0,0,0,0, 0,0,1,3, 0x10,0x13, 0x63,5,1,0x10, 0x63,5,3,0x10, 0x61,5,1,0x10};
    assert(protocol::composition(bytes,sizeof(bytes),member.caps,count,true,true)&&count==2);
    assert(element(node,member,VENDOR_LC_BIND)==-1);
    member.identity=true;
    for(auto step:{LC_SETUP_BIND,VENDOR_LC_BIND,VENDOR_SENSOR_BIND})assert(element(node,member,step)==1);
    // Exercise the production list callback against mismatched or truncated responses.
    Job j{};
    j.step=VENDOR_LC_BIND;j.destination=7;j.model=0x1001;j.element=1;
    auto& m=member;
    struct {uint16_t app_key_index=3;} config_;
    struct {std::shared_ptr<protocol::ModelPage> models;uint32_t composition_at{};} node_states_[1];
    auto& cached=node_states_[0].models;
    cached=protocol::ModelPage::copy(bytes,sizeof(bytes));
    uint8_t indexes[]={3,0};
    struct Buf {uint8_t *data;size_t len;} keys{indexes,sizeof(indexes)};
    struct Reply {uint16_t element_addr,model_id,company_id,status;Buf *app_idx;};
    struct {Reply model_app_list;} c{{7,0x1001,0x0563,0,&keys}};
    auto receive=[&](){
      bool ok=false;
''' + source[source.index("        auto& v = c.model_app_list;"):source.index("      } else if (j.step == PUB ||")] + r'''
      return ok;
    };
    c.model_app_list.company_id=0x0562;receive();
    c.model_app_list.company_id=0x0563;c.model_app_list.element_addr=6;receive();
    c.model_app_list.element_addr=7;c.model_app_list.model_id=0x1003;receive();
    c.model_app_list.model_id=0x1001;keys.len=1;assert(!receive());
    assert(cached->binding(1,0x0563,0x1001,3)==-1);
    keys.len=2;assert(receive() && cached->binding(1,0x0563,0x1001,3)==1);
    indexes[0]=4;assert(receive() && cached->binding(1,0x0563,0x1001,3)==0);
    j.step=LC_SETUP_BIND;j.model=0x1310;
    c.model_app_list={7,0x1310,0xffff,0,&keys};
    indexes[0]=3;assert(receive() && cached->binding(1,0xffff,0x1310,3)==1);
    bytes[20]=0x61;
    assert(protocol::composition(bytes,sizeof(bytes),member.caps,count,true,true));
    assert(element(node,member,VENDOR_LC_BIND)==-1);
  }
  Link l;
  l.observe(false,900,10);
  assert(l.deadline()==2200);
  for(int i=0;i<10;i++)l.observe(true,0,20);
  assert(l.deadline()==4000&&l.failures==10);
  l.observe(false,100,30);
  assert(l.deadline()==1800&&l.seen==30);
  SteinelMesh g;
  auto& j=g.editor_;
  auto& c=g.catalog_;
  c.count=16;
  for(int i=0;i<16;++i){
    auto& n=c.nodes[i];n.selected=true;n.address=1+i*3;n.uuid[0]=i;
    n.element_count=1;n.elements[0].capabilities=protocol::ONOFF|protocol::SCENE;
  }
  legacy.app=1;legacy.group=0xc012;legacy.backups=5;
  for(int i=0;i<2;++i){legacy.address[i]=c.nodes[i].address;legacy.ids[i]=c.nodes[i].uuid;}
  legacy.original[0]={0xc001,1,true,7,3,2};
  g.load_group_();
  assert(g.groups_[0].lights()==3 && j.members.size()==16);
  Backup b;
  assert(g.backup_(0xc012,0,PUB,b,false)&&b.original.same(legacy.original[0]));
  assert(g.backup_(0xc012,0,ON_SUB,b,false)&&b.direction==1);
  assert(!g.backup_(0xc012,0,LC_SUB,b,false));
  while(j.busy()){
    assert(now<50000);if(j.step==MOTION)j.probe=1;
    now+=100;
    bool lost=(j.side==1&&j.step==OM)||(j.side==2&&j.step>=PUB);g.group_done_(!lost,lost);
  }
  assert(j.members[1].timeouts==3&&!j.members[0].timeouts);
  assert(j.members[2].timeouts==OUTPUT-PUB+1+3);
  assert(!j.members[3].timeouts);
  Operation scan;
  scan.step=LC;
  assert(scan.scanning());
  scan.verify=true;
  assert(!scan.scanning());
  scan.verify=false;scan.change=PUB;
  assert(!scan.scanning());
  scan.change=END;scan.polling=true;
  assert(!scan.scanning());
  assert(!protocol::matching_reply(6,1,2,0,2,1,2,0,true));
  const uint8_t keys[]{0x23,0x61,0x45,0x89,7};
  for(int key:{0x123,0x456,0x789})assert(app_bound(keys,5,key));
  assert(!app_bound(keys,4,0x123)&&!app_bound(keys,5,0x124));
  for(auto& m:j.members){m.identity=true;m.setup=1;m.scenes.count=0;m.on=1;}
  AsyncWebServerRequest r;
  auto post=[&](bool scene,bool preview){
    r.args["revision"]=std::to_string(j.revision);
    r.args["preview"]=preview?"1":"0";r.args["confirm"]=std::to_string(g.token_);
    g.handle_groups_(&r,scene);return g.status==200;
  };
  r.args={{"index","1"},{"action","save"},{"value","49170"},{"roles","4444444444444444"},{"name","Zone"}};
  assert(!post(false,true)); // duplicate group
  r.args["value"]="49171";
  assert(post(false,true));r.args["name"]="changed";assert(!post(false,false));
  assert(post(false,true)&&post(false,false)&&g.groups_[1].lights()==65535);
  assert(g.groups_[0].lights()==3);
  auto& a=j.members[0];auto& d=j.members[1];
  // Dim must reject a single missing reading, even in a 16-member group.
  r.args={{"index","1"},{"action","dim"},{"value","30000"}};
  for(auto& m:j.members)m.level=100;
  j.members.back().level=-1;
  assert(!post(false,true));j.members.back().level=100;
  assert(post(false,true)&&post(false,false));
  for(auto& m:j.members){
    assert(j.step==EXECUTE);g.group_done_(true);m.level=30000;
    g.group_done_(true);m.on=1;g.group_done_(true);
  }
  assert(!j.failed&&!j.busy());
  for(auto m:{&a,&d}){
    m->lc_sub.values[0]=m->on_sub.values[0]=0xc012;
    m->lc_sub.count=m->on_sub.count=1;m->mode=0;m->om=1;
  }
  r.args={{"index","0"},{"action","mode"},{"value","1"}};
  assert(post(false,true)&&post(false,false));
  g.group_done_(true);g.group_done_(true);assert(j.verify);
  for(auto m:{&a,&d}){
    m->mode=0;m->om=1;m->on=m==&a;
    for(int k=0;k<4;k++)g.group_done_(true);
  }
  assert(!j.busy()&&j.failed&&a.result==1&&d.result==0);
  r.args={{"index","0"},{"action","remove"},{"node","0"},{"model","4"}};
  assert(post(false,true)&&post(false,false));g.group_done_(true);
  assert(j.step==CHANGE&&j.remove);g.group_done_(true);a.on_sub.count=0;g.group_done_(true);
  assert(!j.failed&&g.groups_[0].lights()==3);
  r.args["action"]="restore";assert(post(false,true)&&post(false,false));g.group_done_(true);
  assert(j.step==CHANGE&&!j.remove);g.group_done_(true);a.on_sub.count=1;g.group_done_(true);
  assert(!j.failed&&a.on_sub.has(0xc012));
  a.pub_known=true;a.pub=legacy.original[0];a.sensor=0;
  r.args={{"index","0"},{"action","apply"},{"node","0"},{"model","2"}};
  assert(!post(false,true));r.args["replace"]="49153";
  assert(post(false,true)&&post(false,false));g.group_done_(true);assert(j.step==CHANGE);
  g.group_done_(false,true);assert(j.step==PUB);
  a.pub=j.after;g.group_done_(true);assert(!j.failed&&c.nodes[0].elements[0].sensor_group==0xc012);
  r.args["action"]="restore";r.args["replace"]="49170";
  assert(post(false,true)&&post(false,false));g.group_done_(true);g.group_done_(true);a.pub=j.after;
  g.group_done_(true);assert(!j.failed&&a.pub.same(legacy.original[0]));
  r.args={{"index","1"},{"action","forget"}};
  assert(post(false,true)&&post(false,false)&&!j.busy()&&!g.groups_[1].address);
  r.args={{"index","0"},{"action","create"},{"targets","3"},{"value","1"},{"name","Desk"}};
  for(int i=1;i<=3;i++){r.args["value"]=std::to_string(i);assert(!post(true,true));}
  r.args["value"]="5";d.setup=0;assert(!post(true,true));d.setup=1;
  d.full=true;assert(!post(true,true));d.full=false;
  d.scenes.count=1;d.scenes.values[0]=5;assert(!post(true,true));d.scenes.count=0;
  assert(post(true,true)&&post(true,false));
  for(auto m:{&a,&d}){
    assert(j.step==SETUP);g.group_done_(true);assert(j.step==REGISTER);g.group_done_(true);
    assert(j.step==LEVEL);g.group_done_(true);assert(j.step==OUTPUT);g.group_done_(true);
    assert(j.step==EXECUTE);g.group_done_(m==&a,m==&d);
    assert(j.step==REGISTER);m->scenes.count=1;m->scenes.values[0]=5;g.group_done_(true);
  }
  assert(!j.busy()&&j.failed&&g.scenes_[0].owned==1&&!allowed(OVERWRITE,g.scenes_[0],d));
  SteinelMesh reboot;reboot.catalog_=c;reboot.load_group_();
  assert(reboot.editor_.journal.failed==2&&!reboot.editor_.journal.pending);
  Identity old(c,1), reordered=old;
  std::swap(reordered.ids[1],reordered.ids[5]);
  assert(mapped(old,reordered,1)==5);
  reordered.network[0]++;
  assert(mapped(old,reordered,1)==-1);
  assert(reboot.scenes_[0].owned==1&&!reboot.groups_[1].address);
  assert(g.run_scene_(0,OVERWRITE,1));a.setup=0;g.group_done_(true);
  assert(j.failed&&!j.busy());a.setup=1;
  assert(g.run_scene_(0,RECALL,1));g.group_done_(true);g.group_done_(true);
  assert(j.step==SCENE);a.current=5;a.target=0;g.group_done_(true);g.group_done_(true);
  a.on=1;g.group_done_(true);assert(!j.busy()&&!j.failed);
  assert(!g.run_scene_(0,DELETE_SCENE,2)&&g.run_scene_(0,DELETE_SCENE,1));
  g.group_done_(true);g.group_done_(true);g.group_done_(true);a.scenes.count=0;g.group_done_(true);
  assert(!j.failed&&!g.scenes_[0].owned&&g.scenes_[0].targets==2);
  auto& prior=g.node_states_[0].models;
  prior=std::make_shared<protocol::ModelPage>();prior->key=1;
  prior->evidence[0]=1;prior->evidence[1]=-1;
  auto http=prior;
  assert(g.scan_group_());auto finished=now;
  assert(http->evidence[0]==1 && prior->evidence[0]==0 && prior->evidence[1]==-1);
  j.members.resize(1);j.step=OUTPUT;g.group_done_(true);assert(j.finished==finished);
  prior->evidence[0]=1;j.members[0].bindings[LC_SETUP_BIND-TIME_BIND]=1;
  r.args={{"action","retry"},{"revision",std::to_string(j.revision)}};
  g.handle_groups_(&r,false);
  assert(j.resume && j.members[0].known(LC_SETUP_BIND) && prior->evidence[0]==1);
  j.step=OUTPUT;g.group_done_(true);
  now+=300001;assert(!post(true,true));
  // Restore metadata into a fresh slot. Imported ownership is never trusted.
  c.nodes[0].uuid[0]=42;
  Backup original{{0xc003,1,true,7,0,0},0,1};
  assert(g.backup_(0xc005,1,PUB,original,true));
  std::swap(c.nodes[1],c.nodes[4]);
  Backup moved;
  assert(g.backup_(0xc005,4,PUB,moved,false)&&moved.original.same(original.original));
  assert(!g.backup_(0xc005,1,PUB,moved,false));
  Backup other{};assert(g.backup_(0xc005,1,PUB,other,true));
  assert(g.backup_(0xc005,4,PUB,moved,false)&&moved.direction==1);
  std::swap(c.nodes[1],c.nodes[4]);
  Archive ar;
  ar.header(Identity(c,1),20);
  Scene imported{"Lamp",55,1,1};
  ar.scene(imported);
  r.args={{"page","20"},{"preview","1"},{"data",ar.bytes},{"crc","0"}};
  g.handle_backup_(&r);assert(g.status==400);
  r.args["crc"]=std::to_string(Archive::checksum(ar.bytes));
  g.handle_backup_(&r);assert(g.status==200&&!g.scenes_[4].number);
  r.args["preview"]="0";r.args["confirm"]=std::to_string(g.token_);
  g.handle_backup_(&r);assert(g.status==200&&!g.scenes_[4].owned&&g.scenes_[4].number==55);
  g.handle_backup_(&r);assert(g.status==409);
  c.mesh_uuid[0]++;
  r.args["preview"]="1";g.handle_backup_(&r);assert(g.status==409);
  c.mesh_uuid[0]--;
  setenv("TZ","Europe/Berlin",1);tzset();
  r.args={{"index","31"},{"preview","1"},{"name","Morning"},{"enabled","1"},{"days","127"},
    {"kind","0"},{"slot","1"},{"action","1"},{"minute","150"},{"solar","0"},
    {"lat","90000"},{"lon","180000"},{"offset","360"},{"brightness","100"}};
  g.handle_schedules_(&r);assert(g.status==200&&!g.schedules_[31].enabled);
  r.args["preview"]="0";r.args["confirm"]=std::to_string(g.token_);
  r.args["slot"]="2";g.handle_schedules_(&r);assert(g.status==409);
  r.args["preview"]="1";g.handle_schedules_(&r);
  r.args["preview"]="0";r.args["confirm"]=std::to_string(g.token_);
  g.handle_schedules_(&r);assert(g.status==200&&g.schedules_[31].enabled);
  g.schedules_tick_(1000);assert(!g.sent&&!g.due_[31]);
  g.synced_=true;g.schedules_tick_(2000);assert(g.due_[31]==fake_epoch+1800);
  fake_epoch+=1800;g.schedules_tick_(3000);assert(g.sent==1);
  SteinelMesh restarted;restarted.catalog_=c;restarted.synced_=true;
  assert(restarted.record_(0x5423001f,restarted.schedules_[31],false));
  restarted.schedules_tick_(1000);fake_epoch+=3600;restarted.schedules_tick_(2000);
  assert(!restarted.sent && restarted.schedules_[31].last==fake_epoch-3600);
  auto copy=g.schedules_[31];
  Archive encoded;encoded.header(Identity(c,1),79);encoded.schedule(copy);
  Archive decoded{encoded.bytes,true};decoded.header(Identity(c,1),79);decoded.schedule(copy);
  assert(decoded.complete()&&!copy.enabled&&copy.slot==2);
  // Legacy reads do not write. Interrupt each stage before publishing a new generation.
  flash.clear();
  struct OldGroup { Identity id; Group data; } oldGroup{Identity(c,1),{}};
  oldGroup.data.address=0xc111;
  auto bytes=reinterpret_cast<char*>(&oldGroup);
  flash["47220000"]={bytes,bytes+sizeof(oldGroup)};
  Group loaded;
  int initial=writes;
  assert(g.record_(GROUP_KEY,loaded,false)&&loaded.address==0xc111&&writes==initial);
  loaded.address=0xc222;
  for(int stage=0;stage<3;++stage){
    auto before=flash;
    fail_after=stage;
    assert(!g.record_(GROUP_KEY,loaded,true));
    fail_after=-1;
    Group previous;
    assert(g.record_(GROUP_KEY,previous,false)&&previous.address==0xc111);
    flash=before;
  }
  assert(g.record_(GROUP_KEY,loaded,true));
  initial=writes;
  assert(g.record_(GROUP_KEY,loaded,true)&&writes==initial);
  loaded.address=0xc333;
  corrupt_next=true;
  assert(!g.record_(GROUP_KEY,loaded,true));
  Group previous;
  assert(g.record_(GROUP_KEY,previous,false)&&previous.address==0xc222);
  assert(g.record_(GROUP_KEY,loaded,true));
  flash.at("b47220000").back()^=1;
  assert(g.record_(GROUP_KEY,previous,false)&&previous.address==0xc222);
  // Interrupted repair must leave the verified predecessor readable.
  fail_after=2;
  assert(!g.record_(GROUP_KEY,loaded,true));
  fail_after=-1;
  assert(g.record_(GROUP_KEY,previous,false)&&previous.address==0xc222);
  flash.clear();
  struct OldBackup { Identity id; Backup data; } oldBackup{Identity(c,1),{{0xc201,1,false,7,0,0},0,1}};
  bytes=reinterpret_cast<char*>(&oldBackup);
  flash["62c10012"]={bytes,bytes+sizeof(oldBackup)};
  Backup migrated;
  assert(g.backup_(0xc100,1,PUB,migrated,false)&&migrated.original.address==0xc201);
  migrated.original.address=0xc202;
  assert(g.backup_(0xc100,1,PUB,migrated,true));
  assert(g.backup_(0xc100,1,PUB,migrated,false)&&migrated.original.address==0xc202);
  flash.at("a62c10010").back()^=1;
  assert(!g.backup_(0xc100,1,PUB,migrated,false)&&g.record_error_==507);
  flash.clear();
  SteinelMesh full;
  full.catalog_=c;
  full.editor_.members.resize(16);
  for(int i=0;i<16;++i){
    auto& m=full.editor_.members[i];m.node=i;
    for(auto list:{&m.on_sub,&m.lc_sub,&m.dim_sub,&m.scene_sub,&m.scenes}){
      list->count=16;list->values.fill(49152+i);
    }
    auto& zone=full.groups_[i];
    snprintf(zone.name,33,"Group %d",i);zone.address=0xc100+i;
    memset(zone.roles,4,sizeof(zone.roles));
    for(int node=0;node<16;++node)for(int step=PUB;step<=SCENE_SUB;++step){
      Backup item{{uint16_t(0xc200+i),1,false,7,0,0},0,1};
      assert(full.backup_(zone.address,node,Step(step),item,true));
    }
  }
  for(int i=0;i<32;++i){
    auto& scene=full.scenes_[i];
    snprintf(scene.name,33,"Scene %d",i);scene.number=i+10;scene.targets=65535;
    auto& schedule=full.schedules_[i];
    snprintf(schedule.name,33,"Timer %d",i);schedule.days=127;schedule.slot=i%16;
  }
  auto fetch=[&](SteinelMesh& gateway,int page){
    AsyncWebServerRequest get; get.verb=99;get.args["page"]=std::to_string(page);
    gateway.handle_backup_(&get);return get.raw.body;
  };
  std::array<std::string,81> pages;
  for(int i=0;i<=80;++i)pages[i]=fetch(full,i);
  AsyncWebServerRequest first,second,closed;
  first.verb=second.verb=closed.verb=99;closed.raw.limit=1;
  low_memory=true;
  full.handle_groups_(&first,false);
  assert(full.status==503&&full.node_mutex_.try_lock());
  full.node_mutex_.unlock();
  first.raw={};
  low_memory=false;
  std::thread parallel([&]{full.handle_groups_(&first,false);});
  full.handle_groups_(&second,true);parallel.join();
  assert(first.raw.body==second.raw.body&&first.raw.body.size()>13320);
  full.handle_groups_(&closed,false);
  assert(closed.raw.body.size()==256&&closed.raw.limit==-1);
  std::cout << first.raw.body << '\n';
  flash.clear();
  SteinelMesh restored;restored.catalog_=c;
  std::map<int,std::string> records;
  for(auto& page:pages){
    size_t pos=0;
    while((pos=page.find("[",pos))!=std::string::npos){
      if(page[++pos]=='[')continue;
      int key=std::stoi(page.substr(pos));
      pos=page.find('"',pos)+1;
      auto end=page.find('"',pos);
      records[key]=page.substr(pos,end-pos);
      assert(Archive::checksum(records[key])==std::stoul(page.substr(end+2)));
      pos=end;
    }
  }
  assert(records.size()==1361);
  for(auto& [key,data]:records){
    AsyncWebServerRequest post;
    post.args={{"page",std::to_string(key)},{"data",data},{"crc",std::to_string(Archive::checksum(data))},{"preview","1"}};
    restored.handle_backup_(&post);assert(restored.status==200);
    post.args["preview"]="0";post.args["confirm"]=std::to_string(restored.token_);
    restored.handle_backup_(&post);assert(restored.status==200);
  }
  for(int i=0;i<=80;++i)assert(fetch(restored,i)==pages[i]);
  assert(!restored.sent&&!restored.editor_.busy());
  size_t entries=0, catalogs=0;
  for(auto& [name,data]:flash){
    if(name[0]=='i')++catalogs;
    entries+=name[0]=='v'?1:2+(data.size()+31)/32;
    if(name[0]=='a'&&!flash.count("b"+name.substr(1)))entries+=2+(data.size()+31)/32;
  }
  assert(catalogs==1&&entries<111*126);
  std::cerr<<"Maximum archive round trip: "<<records.size()<<" records, "<<entries<<" estimated NVS entries including both slots\n";

}
'''
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "groups"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", component, "-x", "c++", "-", "-o", binary], input=code, text=True, check=True)
    result = json.loads(subprocess.check_output([binary]))
    assert len(result["groups"]) == len(result["members"]) == 16
    assert len(result["definitions"]) == 32
