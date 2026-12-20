"""Compile the production health, response and routing helpers with IDF stubs."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

component = Path(__file__).resolve().parents[1] / "esphome/components/steinel_mesh"
web = (component / "steinel_web.cpp").read_text()
mesh = (component / "steinel_mesh.cpp").read_text()
assert "add_handler_without_auth(new GatewayGuard(this))" in mesh
guard = mesh[mesh.index("class GatewayGuard"):mesh.index("void SteinelMesh::setup()")]


def section(start, end):
    return web[web.index(start):web.index(end, web.index(start))]


code = r'''
#include "group_protocol.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <mutex>
#include <functional>
#ifdef REAL_SFU
#include <openssl/evp.h>
#include <fstream>
#include <vector>
using psa_hash_operation_t=EVP_MD_CTX *;
constexpr auto PSA_HASH_OPERATION_INIT=nullptr;
constexpr int PSA_SUCCESS=0, PSA_ALG_SHA_256=1;
int psa_hash_setup(EVP_MD_CTX **ctx,int){
  *ctx=EVP_MD_CTX_new();
  return *ctx && EVP_DigestInit_ex(*ctx,EVP_sha256(),nullptr)==1 ? 0 : -1;
}
int psa_hash_update(EVP_MD_CTX **ctx,uint8_t *part,size_t n){
  return EVP_DigestUpdate(*ctx,part,n)==1?0:-1;
}
void psa_hash_abort(EVP_MD_CTX **ctx){EVP_MD_CTX_free(*ctx);*ctx=nullptr;}
int psa_hash_verify(EVP_MD_CTX **ctx,const uint8_t *ref,size_t n){
  unsigned char digest[EVP_MAX_MD_SIZE]; unsigned len=0;
  return EVP_DigestFinal_ex(*ctx,digest,&len)==1 && len==n && !memcmp(ref,digest,n)?0:-1;
}
#else
using psa_hash_operation_t = size_t;
constexpr int PSA_HASH_OPERATION_INIT=0, PSA_SUCCESS=0, PSA_ALG_SHA_256=1;
int psa_hash_setup(size_t *size,int){*size=0;return 0;}
int psa_hash_update(size_t *size,uint8_t *,size_t n){*size+=n;return 0;}
void psa_hash_abort(size_t *size){*size=0;}
bool valid_digest=true;
int psa_hash_verify(size_t *size,const uint8_t *,size_t n){
  return valid_digest && *size==251928 && n==32 ? 0 : -1;
}
#endif
#include <string>
#include <string_view>
using namespace esphome::steinel_mesh;
struct httpd_req_t { std::string uri, status, body; };
enum {HTTP_GET,HTTP_POST};
struct AsyncWebServerRequest {
  int verb=HTTP_GET;
  bool authorized=true, same_origin=true;
  void send(int code){raw.status=std::to_string(code);}
  std::string manager;
  bool authenticate(const char *user,const char *password){
    return authorized || (std::string_view(user)=="lp-manager" && manager==password);
  }
  std::string arg(const char *){return "12";}
  std::function<void()> finish;
  void onDisconnect(std::function<void()> f){finish=f;}
  int method(){return verb;}
  httpd_req_t raw;
  operator httpd_req_t*(){return &raw;}
};
struct Handler {
  int requests=0, chunks=0;
  virtual void handleRequest(AsyncWebServerRequest*){++requests;}
  virtual void handleBody(AsyncWebServerRequest*,uint8_t*,size_t,size_t,size_t){++chunks;}
};
namespace web_server_base::internal {
struct GuardMiddlewareHandler : Handler {
  Handler *next_;
  explicit GuardMiddlewareHandler(Handler *next):next_(next){}
  bool check_origin_(AsyncWebServerRequest *req){return req->same_origin;}
};
}
''' + guard + r'''
void httpd_resp_set_status(httpd_req_t* req,const char* status){req->status=status;}
void httpd_resp_set_hdr(httpd_req_t*,const char*,const char*){}
void httpd_resp_set_type(httpd_req_t*,const char*){}
void httpd_resp_send(httpd_req_t* req,const char* data,size_t n){req->body.assign(data,n);}
enum {MALLOC_CAP_INTERNAL=1,MALLOC_CAP_8BIT=2,ESP_OK=0,NODE_QUEUE_SIZE=8};
unsigned heap_caps_get_free_size(int caps){assert(caps==3);return 10000;}
unsigned heap_caps_get_minimum_free_size(int){return 3800;}
unsigned heap_caps_get_largest_free_block(int){return 7500;}
struct nvs_stats_t {unsigned used_entries=7404,free_entries=6200;};
int nvs_get_stats(void*,nvs_stats_t*){return ESP_OK;}
unsigned millis(){return 123;}
unsigned uxTaskGetStackHighWaterMark(void*){return 1200;}
int esp_reset_reason(){return 1;}
int parse_hex(const char* hex,int,uint8_t* v,int){
  if(std::string_view(hex,2)!="61") return 0;
  *v='a';return 2;
}
struct SteinelMesh {
  std::mutex node_mutex_;
  bool using_factory_admin_password_=false,catalog_valid_=true;
  std::string web_username_,web_password_;
  struct {size_t count=1;struct {uint16_t address=12;} nodes[1];} catalog_;
  struct {bool composition_matches=true;int company=1379,product=6999;char firmware[17]="1.9.0";} node_states_[1];
  bool parse_u32_(const char *v,uint32_t lo,uint32_t hi,uint32_t &out){
    return protocol::decimal_u32(v,strlen(v),lo,hi,out);
  }
  bool authorized_(AsyncWebServerRequest *request) const;
  std::string manager_access(int change=-1);
  void lamp_chunk_(AsyncWebServerRequest *,uint8_t *,size_t,size_t,size_t);
  void lamp_package_(AsyncWebServerRequest *);
  groups::Job editor_;
  std::atomic<unsigned> allocation_failures_{2},loop_stack_{900},cloud_stack_{700},mesh_timeouts_{3};
  unsigned node_queue_count_{4};
  static void send_json_(AsyncWebServerRequest*,int,std::string_view);
  void handle_metrics_(AsyncWebServerRequest*,int);
};
using nvs_handle_t=int;
constexpr int NVS_READONLY=0,NVS_READWRITE=1,ESP_ERR_NVS_NOT_FOUND=2;
std::array<uint8_t,32> saved{};
int writes=0;
int nvs_open(const char*,int,int*){return ESP_OK;}
void nvs_close(int){}
int nvs_commit(int){return ESP_OK;}
int nvs_set_blob(int,const char*,const void* data,size_t n){memcpy(saved.data(),data,n);writes++;return ESP_OK;}
int nvs_get_blob(int,const char*,void* data,size_t* n){memcpy(data,saved.data(),*n);return writes?ESP_OK:ESP_ERR_NVS_NOT_FOUND;}
void esp_fill_random(void* data,size_t n){memset(data,writes+1,n);}
void format_hex_to(char* out,const std::array<uint8_t,32>& key){for(int i=0;i<32;i++)sprintf(out+i*2,"%02x",key[i]);}
#define USE_API_NOISE
namespace api {
struct Server {bool paired=false; bool has_psk(){return paired;} Server& get_noise_ctx(){return *this;}} server;
auto global_api_server=&server;
}
''' + section("void SteinelMesh::send_json_", "bool SteinelMesh::authenticate_") + section(
    "static std::string_view route_path", "bool SteinelMesh::canHandle"
) + section("static constexpr size_t SPOT_SIZE", "// Keep JSON temporaries"
) + section("void SteinelMesh::handle_metrics_", "void SteinelMesh::handleRequest") + r'''
int main(){
  SteinelMesh gateway;
  assert(gateway.manager_access().empty() && writes==0);
  api::server.paired=true;
  auto secret=gateway.manager_access();
  assert(secret.size()==64 && gateway.manager_access()==secret && writes==1);
  assert(gateway.manager_access(0).empty() && gateway.manager_access().empty() && writes==2);
  assert(gateway.manager_access(1)!=secret && writes==3);
  AsyncWebServerRequest r;
  Handler downstream;
  GatewayGuard guard(&downstream);
  r.same_origin=false;
  guard.handleBody(&r,nullptr,0,0,0);
  guard.handleRequest(&r);
  assert(r.raw.status=="403" && !downstream.requests && !downstream.chunks);
  r.same_origin=true;
  guard.handleBody(&r,nullptr,0,0,0);
  guard.handleRequest(&r);
  assert(downstream.requests==1 && downstream.chunks==1);
  r.authorized=false;
  r.manager=gateway.manager_access();
  for(auto path:{"/api/v2/devices","/api/health","/api/schedules","/api/groups","/api/scenes","/api/backup","/api/v2/release"}){
    r.raw.uri=path;
    assert(gateway.authorized_(&r));
  }
  r.verb=HTTP_POST;
  for(auto path:{"/steinel/password","/steinel/api-setup","/steinel/factory-reset","/api/backup","/steinel/update"}){
    r.raw.uri=path;
    assert(!gateway.authorized_(&r));
  }
  r.raw.uri="/steinel/api-setup";
  assert(find_route(&r)==Route::API_SETUP);
  r.verb=HTTP_GET;
  assert(find_route(&r)==Route::UNKNOWN);
  r.raw.uri="/api/v2/devices";
  gateway.manager_access(0);
  assert(!gateway.authorized_(&r));
  r.authorized=true;
  char decoded[32];
  r.raw.uri="/%61pi/health?"+std::string(4096,'x');
  assert(route_path(&r,decoded)=="/api/health");
  assert(find_route(&r)==Route::API_HEALTH);
  for(auto action:{"info","export","status","changes","areas","import","validate","commit","discard"}){
    r.raw.uri=std::string("/api/v2/config/")+action;
    bool read=std::string_view(action)=="info" || std::string_view(action)=="export" ||
              std::string_view(action)=="status" || std::string_view(action)=="changes";
    r.verb=read?HTTP_GET:HTTP_POST;
    assert(find_route(&r)==Route::CONFIG_V2);
    r.verb=read?HTTP_POST:HTTP_GET;
    assert(find_route(&r)==Route::UNKNOWN);
  }
  r.verb=HTTP_GET;
  r.raw.uri="/api/v2/model";
  assert(find_route(&r)==Route::API_MODEL);
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::API_MODEL);
  r.raw.uri="/api/v2/commission";
  assert(find_route(&r)==Route::API_COMMISSION);
  r.verb=HTTP_GET;
  assert(find_route(&r)==Route::API_COMMISSION);
  r.raw.uri="/api/v2/firmware?address=12";
  assert(find_route(&r)==Route::LAMP_PACKAGE);
  gateway.lamp_package_(&r);
  assert(r.raw.body.find("validation_only")!=std::string::npos);
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::LAMP_PACKAGE);
#ifdef REAL_SFU
  std::ifstream input(getenv("SFU"),std::ios::binary);
  std::vector<uint8_t> file(std::istreambuf_iterator<char>(input),{});
  assert(file.size()==SPOT_SIZE);
  for(unsigned test=0;test<4;++test){
    if(test==1 || test==2) file[421]^=1;
    const size_t step=test==0?517:1024;
    for(size_t i=0;i<file.size();i+=step){
      gateway.lamp_chunk_(&r,file.data()+i,std::min(step,file.size()-i),i,file.size());
      if(test==2)break;
    }
    gateway.lamp_package_(&r);
    if(test==1 || test==2) assert(r.raw.status=="400 Bad Request");
    else assert(r.raw.status=="200 OK" && r.raw.body.find("upgrade_unproven")!=std::string::npos);
    r.finish();
    assert(!lamp_request && !lamp_hash);
  }
#else
  auto chunk=[&](size_t index,size_t len){gateway.lamp_chunk_(&r,nullptr,len,index,SPOT_SIZE);};
  r.authorized=false;
  chunk(0,42);
  assert(!lamp_request);
  r.authorized=true;
  chunk(0,42);
  r.finish();
  assert(!lamp_request && lamp_hash==0);
  chunk(0,42);
  chunk(43,SPOT_SIZE-42);
  gateway.lamp_package_(&r);
  assert(r.raw.status=="400 Bad Request");
  r.finish();
  for(int mode=0;mode<4;++mode){
    valid_digest=mode!=0;
    gateway.node_states_[0].composition_matches=mode!=1;
    if(mode==3) strcpy(gateway.node_states_[0].firmware,"1.7.0");
    chunk(0,1024);
    chunk(1024,SPOT_SIZE-1024);
    gateway.lamp_package_(&r);
    if(mode==0) assert(r.raw.status=="400 Bad Request");
    if(mode==1) assert(r.raw.status=="409 Conflict");
    if(mode>=2) {
      assert(r.raw.body.find(mode==2?"upgrade_unproven":"compatibility_unknown")!=std::string::npos);
      assert(r.raw.body.find("\"install\":false")!=std::string::npos);
    }
    r.finish();
  }
#endif
  r.verb=HTTP_GET;
  r.raw.uri="/api/v2/devices";
  assert(find_route(&r)==Route::API_NODES);
  r.raw.uri="/api/v2/properties/read";
  assert(find_route(&r)==Route::UNKNOWN);
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::API_READ);
  r.raw.uri="/api/v2/properties";
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::UNKNOWN);
  r.raw.uri="/steinel/update";
  assert(find_route(&r)==Route::STEINEL_UPDATE);
  r.verb=HTTP_GET;
  assert(find_route(&r)==Route::UNKNOWN);
  r.raw.uri="/api/groups?x=1";
  assert(find_route(&r)==Route::API_GROUPS);
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::API_GROUPS);
  r.verb=42;
  assert(find_route(&r)==Route::UNKNOWN);
  assert(route_path(&r,decoded)=="/api/groups");
  r.raw.uri="/%61"+std::string(60,'a');
  assert(route_path(&r,decoded).empty());
  gateway.send_json_(&r,202,"{}");
  assert(r.raw.status=="202 Accepted");
  gateway.send_json_(&r,403,"{}");
  assert(r.raw.status=="403 Forbidden");
  gateway.send_json_(&r,429,"{}");
  assert(r.raw.status=="429 Too Many Requests");
  gateway.send_json_(&r,503,"{}");
  assert(r.raw.status=="503 Service Unavailable"&&r.raw.body=="{}");
  gateway.send_json_(&r,507,"{}");
  assert(r.raw.status=="507 Insufficient Storage");
  gateway.handle_metrics_(&r,0);
  assert(r.raw.status=="200 OK");
  puts(r.raw.body.c_str());
}
'''
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / "resources"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", component, "-x", "c++", "-", "-o", binary], input=code, text=True, check=True)
    health = json.loads(subprocess.check_output([binary]))
    assert health == dict(uptimeMs=123, heap=10000, largest=7500, fragmentationPct=25,
                          nvsFree=6200, nvsUsed=7404, heapFreeMin=3800, allocationFailures=2,
                          loopStackFreeMin=900, cloudStackFreeMin=700, queue=4, capacity=8,
                          timeouts=3, httpStackFreeMin=1200, resetReason=1)
    if os.environ.get("SFU"):
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-DREAL_SFU", "-I", component, "-x", "c++", "-", "-o", binary, "-lcrypto"],
                       input=code, text=True, check=True)
        subprocess.check_output([binary])
        print("Gateway SFU host test passed with SHA-256, corruption, interruption and retry")
    print("Resource metrics, encoded routes and HTTP error status codes passed")
