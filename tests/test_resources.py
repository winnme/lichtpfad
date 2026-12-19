"""Compile the production health, response and routing helpers with IDF stubs."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

component = Path(__file__).resolve().parents[1] / "esphome/components/steinel_mesh"
web = (component / "steinel_web.cpp").read_text()


def section(start, end):
    return web[web.index(start):web.index(end, web.index(start))]


code = r'''
#include "group_protocol.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <mutex>
#include <string>
#include <string_view>
using namespace esphome::steinel_mesh;
struct httpd_req_t { std::string uri, status, body; };
enum {HTTP_GET,HTTP_POST};
struct AsyncWebServerRequest {
  int verb=HTTP_GET;
  int method(){return verb;}
  httpd_req_t raw;
  operator httpd_req_t*(){return &raw;}
};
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
  groups::Job editor_;
  std::atomic<unsigned> allocation_failures_{2},loop_stack_{900},cloud_stack_{700},mesh_timeouts_{3};
  unsigned node_queue_count_{4};
  static void send_json_(AsyncWebServerRequest*,int,std::string_view);
  void handle_metrics_(AsyncWebServerRequest*,int);
};
''' + section("void SteinelMesh::send_json_", "bool SteinelMesh::authenticate_") + section(
    "static std::string_view route_path", "bool SteinelMesh::canHandle"
) + section("void SteinelMesh::handle_metrics_", "void SteinelMesh::handleRequest") + r'''
int main(){
  SteinelMesh gateway;
  AsyncWebServerRequest r;
  char decoded[32];
  r.raw.uri="/%61pi/health?"+std::string(4096,'x');
  assert(route_path(&r,decoded)=="/api/health");
  assert(find_route(&r)==Route::API_HEALTH);
  r.raw.uri="/api/v2/model";
  assert(find_route(&r)==Route::API_MODEL);
  r.verb=HTTP_POST;
  assert(find_route(&r)==Route::API_MODEL);
  r.raw.uri="/api/v2/commission";
  assert(find_route(&r)==Route::API_COMMISSION);
  r.verb=HTTP_GET;
  assert(find_route(&r)==Route::API_COMMISSION);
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
    print("Resource metrics, encoded routes and HTTP error status codes passed")
