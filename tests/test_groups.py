"""Run the production editor state machine against simulated NVS and Mesh replies."""
from pathlib import Path
import os
import subprocess
import tempfile

component = Path(__file__).resolve().parents[1] / "esphome/components/steinel_mesh"
source = (component / "steinel_groups.cpp").read_text()
yaml = (component.parents[1] / "steinel-c3.yaml").read_text()
for i in range(16):
    assert f"recall_scene({i});" in yaml
for entity in ("garage_light", "garage_mode", "garage_sync", "garage_motion", "garage_valid",
               "Mesh Active Scene", "Mesh Scene Recall"):
    assert entity in yaml
code = r'''
#include "group_protocol.h"
#include "schedule.h"
#include <cassert>
#include <map>
#include <string>
#include <atomic>
#include <mutex>
using namespace esphome::steinel_mesh;
using namespace esphome::steinel_mesh::groups;
uint32_t now = 100;
uint32_t millis(){return now;}
uint32_t esp_random(){return ++now;}
Binding legacy;
struct Storage {
  uint32_t key{};template<class T>Storage& make_preference(uint32_t k){key=k;return *this;}
  bool load(Binding* b){*b=legacy;return key==0x53475231;}
} storage,*global_preferences=&storage;
using nvs_handle_t=int;
enum {ESP_OK,NVS_READWRITE,NVS_READONLY,HTTP_POST};
std::map<std::string,std::vector<char>> flash;
int nvs_open(const char*,int,int* h){*h=1;return 0;}
int nvs_commit(int){return 0;}
void nvs_close(int){}
int nvs_set_blob(int,const char* key,const void* p,size_t n){
  auto data=static_cast<const char*>(p);flash[key]={data,data+n};return 0;
}
int nvs_get_blob(int,const char* key,void* p,size_t* n){
  auto& v=flash[key];if(v.size()!=*n)return 1;memcpy(p,v.data(),*n);return 0;
}
struct AsyncWebServerRequest{
 std::map<std::string,std::string> args;
 int method(){return HTTP_POST;}
 std::string arg(const char* k){return args[k];}
};
struct SteinelMesh {
  protocol::Catalog catalog_;
  struct {uint16_t app_key_index=1;} config_;
  Job editor_;
  std::array<Group,16> groups_{};
  std::array<Scene,33> scenes_{};
  bool catalog_valid_=true,keys_bound_pending_{};
  uint32_t keys_bound_at_{},token_{};
  std::atomic<bool> mesh_ready_{true},reboot_pending_{false};
  std::string last_recall_,preview_;
  std::mutex node_mutex_;
  struct State {int composition_version{},supported{};bool was_available=true,composition_checked=true,composition_matches=true;} node_states_[16];
  int status{};
  void send_json_(AsyncWebServerRequest*,int code,const std::string&){status=code;}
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
    source.index("void SteinelMesh::handle_groups_"):source.rindex("}  // namespace")] + r'''
int main(){
  assert(model(SETUP)==0x1204 && model(SCENE_SUB)==0x1203);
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
    bool lost=j.side==1&&j.step==OM;g.group_done_(!lost,lost);
  }
  assert(j.members[1].timeouts==3&&!j.members[0].timeouts);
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
  assert(g.scan_group_());auto finished=now;
  j.members.resize(1);j.step=OUTPUT;g.group_done_(true);assert(j.finished==finished);
  now+=300001;assert(!post(true,true));
}
'''
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "groups"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", component, "-x", "c++", "-", "-o", binary], input=code, text=True, check=True)
    subprocess.run([binary], check=True)
