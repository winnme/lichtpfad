"""Authenticated dispatch is tested separately. Exercise the production job admission path."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

component = Path(__file__).resolve().parents[1] / "esphome/components/steinel_mesh"
web = (component / "steinel_web.cpp").read_text()
production = web[
    web.index("void SteinelMesh::property_api_") : web.index(
        "void SteinelMesh::handle_nodes_"
    )
]
models = (component / "steinel_models.cpp").read_text()
mesh = (component / "steinel_mesh.cpp").read_text()


def dispatch_checks(source, name, stop):
    """Run the actual pre-send path with the radio blocked and a timed lock."""
    start = source.index(f"void SteinelMesh::advance_{name}_")
    checks = source[start : source.index(stop, start)]
    # Omit ESP-IDF locals only used by the send path.
    checks = re.sub(
        r"^  (?:esp_ble_mesh_msg_ctx_t|uint8_t|uint32_t|Job) .*;\n",
        "",
        checks,
        flags=re.MULTILINE,
    )
    return (
        checks.replace("std::lock_guard<std::mutex>", "std::lock_guard<TimedMutex>")
        + "  }\n}\n"
    )


property_checks = dispatch_checks(mesh, "property", "    opcode = job.writing ?")
model_checks = dispatch_checks(models, "model", "    if (node_queue_count_")
models = models[
    models.index("namespace {") : models.index("void SteinelMesh::advance_model_")
]
models = re.sub(r"ESP_BLE_MESH_MODEL_OP_[A-Z_]+", "1", models)
code = (
    r"""
#include "model_job.h"
#include "vendor_catalog.h"
#include <cassert>
#include <atomic>
#include <map>
#include <mutex>
#include <string>
using namespace esphome::steinel_mesh;
enum {HTTP_POST=1};
struct AsyncWebServerRequest{
 int method(){return HTTP_POST;}
 std::map<std::string,std::string> args{};
 std::string arg(const char*k){return args[k];}
 int status{};
};
uint32_t tick=100;
uint32_t millis(){return tick;}
uint32_t lock_time;
struct TimedMutex : std::mutex {
 void lock(){std::mutex::lock();tick=lock_time;}
};
uint32_t esp_random(){return 42;}
struct SteinelMesh{
 TimedMutex node_mutex_;
 enum class AccessOperation{NONE,PROPERTY,MODEL};
 std::atomic<AccessOperation> access_operation_{AccessOperation::NONE};
 void advance_property_();
 void advance_model_();
 struct {uint16_t app_key_index=3,flags=0;} config_;
 protocol::Catalog catalog_;
 protocol::PropertyRead property_read_;
 protocol::ModelJob model_job_;
 std::atomic<unsigned> model_ready_{15};
 static constexpr int FLAG_LOCAL=16;
 void model_api_(AsyncWebServerRequest*);
 bool model_available_(const protocol::ModelJob&,bool,uint32_t);
 bool catalog_valid_=true;
 std::atomic<bool> mesh_ready_{true},vendor_ready_{true},reboot_pending_{false};
 struct State{
   bool composition_matches=true;
   uint32_t last_seen=50,stale_after=30000;
   std::shared_ptr<protocol::ModelPage> models=std::make_shared<protocol::ModelPage>();
 }node_states_[1];
 static void send_json_(AsyncWebServerRequest*r,int code,std::string_view){r->status=code;}
 static bool parse_u32_(std::string value,uint32_t low,uint32_t high,uint32_t &out){
   return protocol::decimal_u32(value.data(),value.size(),low,high,out);
 }
 void property_api_(AsyncWebServerRequest*,bool,bool=false);
};
"""
    + models
    + production
    + property_checks
    + model_checks
    + r"""
int main(){
 SteinelMesh g;
 g.catalog_.count=1;
 auto &node=g.catalog_.nodes[0];
 node.address=100;node.element_count=1;node.selected=true;
 auto &e=node.elements[0];
 e.app_key=3;
 auto &models=g.node_states_[0].models;
 auto &page=*models;
 uint8_t bytes[]={0,0,1,1,0x10,0x13,0x63,5,1,0x10};
 memcpy(page.bytes+10,bytes,sizeof(bytes));page.length=10+sizeof(bytes);
 AsyncWebServerRequest r;
 r.args={{"address","100"},{"property","7"}};
 auto submit=[&](bool write=false){g.property_api_(&r,true,write);return r.status;};
 assert(submit()==409);
 assert(!protocol::ModelPage::record(models,1,0x0563,0x1001,3,true));
 assert(!protocol::ModelPage::record(models,0,0x4567,0x1001,3,true));
 assert(protocol::ModelPage::record(models,0,0x0563,0x1001,2,true));
 assert(submit()==409);
 e.capabilities=protocol::VENDOR_LC|protocol::LC_SETUP;
 assert(protocol::ModelPage::record(models,0,0x0563,0x1001,3,false));
 assert(submit()==409);
 auto snapshot=models;
 assert(protocol::ModelPage::record(models,0,0x0563,0x1001,3,true));
 assert(snapshot->binding(0,0x0563,0x1001,3)==0);
 assert(models->binding(0,0x0563,0x1001,3)==1);
 assert(models->binding(0,0x0563,0x1001,4)==-1);
 e.capabilities=0;
 e.app_key=protocol::UNKNOWN_BINDING;
 r.args["property"]="36";
 assert(submit()==400);
 r.args["property"]="7";
 assert(submit()==202&&submit()==429);
 auto &job=g.property_read_;
 auto saved=job;
 lock_time=tick--;
 g.advance_property_();
 assert(job.state==protocol::PropertyRead::QUEUED);
 job.started=UINT32_MAX-40;
 lock_time=9958;
 g.advance_property_();
 assert(job.state==protocol::PropertyRead::QUEUED);
 ++lock_time;
 g.advance_property_();
 assert(job.state==protocol::PropertyRead::TIMEOUT);
 job=saved;tick=100;
 job.state=protocol::PropertyRead::VALUE;
 assert(submit(true)==400);
 tick=6000;
 r.args["model"]="1310";r.args["property"]="46";
 assert(protocol::ModelPage::record(models,0,0xffff,0x1310,3,true));
 assert(submit()==202&&job.standard);
 job.state=protocol::PropertyRead::VALUE;
 job.length=2;job.bytes[0]=10;
 r.args["confirm"]="43";r.args["value"]="20";
 assert(submit(true)==400);
 r.args["before"]="11";
 assert(submit(true)==409);
 r.args["before"]="10";
 assert(submit(true)==409);
 e.capabilities=protocol::LC_SETUP;
 e.app_key=3;
 assert(submit(true)==202 && job.writing && job.desired==20);
 assert(submit(true)==409);

 auto model=[&](){g.model_api_(&r);return r.status;};
 r.args={{"action","read"},{"address","100"},{"model","ctl"}};
 assert(model()==409);
 e.capabilities=protocol::COLOR_CTL;
 assert(model()==409);
 models->bytes[14]=3;
 g.model_ready_=0;
 assert(model()==409);
 g.model_ready_=1;
 assert(model()==202 && model()==429);
 auto &j=g.model_job_;
 auto saved_model=j;
 g.node_states_[0].last_seen=lock_time=tick--;
 g.advance_model_();
 assert(j.phase==Job::READ);
 j.since=g.node_states_[0].last_seen=UINT32_MAX-40;
 lock_time=11959;
 g.advance_model_();
 assert(j.phase==Job::READ);
 ++lock_time;
 g.advance_model_();
 assert(j.phase==Job::FAILED);
 j=saved_model;tick=6000;g.node_states_[0].last_seen=50;
 j.observe(tick,{100,3200});
 r.args={{"action","apply"},{"address","100"},{"model","ctl"},{"confirm","42"},{"v0","150"},{"v1","2900"}};
 assert(model()==409);
 r.args["confirm"]="43";
 assert(model()==202 && j.phase==Job::SET);
 j.observe(tick,j.desired);
 j.observe(tick,j.desired);
 assert(j.phase==Job::CONFIRMED && model()==409);
 tick+=2000;
 models->bytes[14]=6;models->bytes[15]=0x12;
 models->bytes[12]=2;models->bytes[13]=0;
 models->bytes[16]=7;models->bytes[17]=0x12;models->length=18;
 e.capabilities=protocol::SCHEDULER|protocol::SCHEDULER_SETUP;
 g.model_ready_=8;
 r.args={{"action","read"},{"address","100"},{"model","slot"},{"slot","4"}};
 assert(model()==202);
 j.observe(tick,{4});
 r.args["action"]="apply";
 r.args["confirm"]="43";
 for(int i=0;i<11;++i) r.args["v"+std::to_string(i)]="0";
 r.args["v0"]="4";r.args["v8"]="15";
 assert(model()==409);
 g.config_.flags=16;
 assert(model()==202);
}
"""
)
with tempfile.TemporaryDirectory() as d:
    binary = Path(d) / "jobs"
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
        input=code,
        text=True,
        check=True,
    )
    subprocess.run([binary], check=True)
