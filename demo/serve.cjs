'use strict';

const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const {URL, URLSearchParams} = require('node:url');

const root = path.resolve(__dirname, '..');
const component = path.join(root, 'esphome/components/steinel_mesh');
const fixture = JSON.parse(fs.readFileSync(path.join(__dirname, 'gateway-fixture.json'), 'utf8'));
function initial() {
  const snapshot = structuredClone(fixture);
  snapshot.status.demo = true;
  snapshot.groups = [
    ['Garage',0xc001,'0770000000000000'],['Garten',0xc002,'0007070700000000'],
    ...Array.from({length:6},()=>['',0,'0000000000000000'])
  ];
  snapshot.scenes = [[0,'Abendlicht',4,6,6],[1,'Gartenweg',5,168,168]];
  snapshot.levels = {4:{1:[1,32768],2:[1,32768]},5:{3:[1,65535],5:[1,65535],7:[1,65535]}};
  snapshot.schedules = [[0,['Abendlicht',1,127,2,0,4,0,1140,100,0,0,0],0,0,0]];
  snapshot.revision = 1;
  return snapshot;
}

function readMesh() {
  const members = state.nodes.flatMap((node,id)=>{
    if (!node.selected) return [];
    const models = (node.functions & 15) | 16;
    const groups = state.groups.filter(g=>g[1] && g[2][id]!=='0').map(g=>g[1]);
    return [{...node,id,elements:[[models,0,models]],setup:1,publication:0,
      on:groups,lc:groups,dim:groups,receiver:[],sensor:-1,current:node.current??0,
      scenes:state.scenes.filter(s=>s[3] & (1<<id)).map(s=>s[2]),
      ms:64,rssi:-53,timeouts:0,loss:0,errors:0,mode:node.mode??0}];
  });
  return {members,groups:state.groups,definitions:state.scenes,revision:state.revision};
}

// Only alter this process's fixture. Never proxy a command to a real gateway.
function changeDemo(path,params,response) {
  const p=Object.fromEntries(params),index=Number(p.index),value=Number(p.value);
  const ok=()=>respond(response,200,{message:'Demo',token:state.revision});
  const reject=()=>respond(response,400,{message:'Read-only in this demo'});
  if (p.preview || p.action==='scan' || p.action==='retry') return ok();
  if (+p.confirm!==state.revision || !Number.isInteger(index) || index<0 || index>31) return reject();
  if (path==='/api/schedules') {
    const values=[p.name,+p.enabled,+p.days,+p.kind,+p.slot,+p.action,+p.solar,+p.minute,
      +p.brightness,p.offset-360,p.lat-90000,p.lon-180000];
    if (!p.remove && (!p.name || !+p.days || !values.slice(1).every(Number.isFinite))) return reject();
    state.schedules=state.schedules.filter(s=>s[0]!==index);
    if (!p.remove) state.schedules.push([index,values,0,0,0]);
  } else if (path==='/api/groups' && state.groups[index]) {
    const group=state.groups[index];
    if (p.action==='save' && p.name && value>=0xc000 && value<=0xfeff && /^[a-f0-9]{16}$/.test(p.roles)) {
      state.groups[index]=[p.name,value,p.roles];
    } else if (p.action==='forget') state.groups[index]=['',0,'0000000000000000'];
    else if (['mode','dim'].includes(p.action) && Number.isInteger(value) && value>=0 && value<=(p.action==='dim'?65535:2)) {
      state.nodes.forEach((n,i)=>{
        if (!n.selected || !(parseInt(group[2][i],16)&4)) return;
        if (p.action==='dim') {n.brightness=value;n.output=Number(value>0);}
        else {n.mode=value;if(value)n.output=Number(value===1);}
      });
    } else return reject();
  } else if (path==='/api/scenes') {
    const scene=state.scenes.find(s=>s[0]===index && s[2]===value);
    const targets=Number(p.targets);
    if (p.action==='create' && p.name && Number.isInteger(value) && value>=4 && value<=65535 &&
        !state.levels[value] && targets && !state.scenes.some(s=>s[0]===index)) {
      state.scenes.push([index,p.name,value,targets,targets]);
      state.levels[value]={};
      state.nodes.forEach((n,i)=>{if(targets & (1<<i)) state.levels[value][i]=[n.output,n.brightness]});
    } else if (scene && p.action==='recall') {
      state.nodes.forEach((n,i)=>{
        const level=state.levels[value][i];
        if (level && n.selected && (targets & (1<<i))) {
          [n.output,n.brightness]=level;n.current=value;
        }
      });
    } else if (scene && p.action==='rename' && p.name) scene[1]=p.name;
    else return reject();
  } else return reject();
  state.revision++;
  return ok();
}

let state = initial();
const port = Number(process.env.STEINEL_DEMO_PORT || 8765);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error('Invalid demo port');

const demoScript = `<script>
(() => {
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, options) => {
    const url = new URL(typeof input === 'string' ? input : input.url, location.href);
    if (url.origin !== location.origin) {
      if (url.href === 'https://api.github.com/repos/winnme/steinel-mesh-gateway/releases/latest')
        return realFetch('/demo/release', {cache: 'no-store'});
      return Promise.reject(Error('External connections are disabled in this local demo.'));
    }
    return realFetch(input, options);
  };
})();
</script>`;

function page() {
  const html = fs.readFileSync(path.join(component, 'steinel_page.html'), 'utf8');
  const translations = fs.readFileSync(path.join(component, 'steinel_i18n.js'), 'utf8');
  return html.replace('<!-- STEINEL_I18N -->', demoScript + '<script>\n' + translations + '\n</script>');
}

function respond(response, status, value, type = 'application/json; charset=utf-8') {
  response.writeHead(status, {
    'Content-Type': type,
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
  });
  response.end(type.startsWith('application/json') ? JSON.stringify(value) : value);
}

async function readBody(request) {
  let body = '';
  for await (const chunk of request) {
    body += chunk.toString('utf8');
    if (body.length > 8192) throw Error('Request too large');
  }
  return new URLSearchParams(body);
}

const commands = {mode: [128, 2], output: [1, 1], brightness: [2, 65535],
  automatic: [4, 1], threshold: [8, 16777214], run_time: [16, 16777214]};

const server = http.createServer(async (request, response) => {
  const port = server.address().port;
  try {
    if (request.headers.host !== `127.0.0.1:${port}` && request.headers.host !== `localhost:${port}`)
      return respond(response, 403, {message: 'Loopback access only'});
    if (request.headers.origin && ![`http://127.0.0.1:${port}`, `http://localhost:${port}`].includes(request.headers.origin))
      return respond(response, 403, {message: 'Cross-origin request rejected'});
    const url = new URL(request.url, `http://127.0.0.1:${port}`);
    if (request.method === 'GET') {
      if (url.pathname === '/') return respond(response, 200, page(), 'text/html; charset=utf-8');
      if (url.pathname === '/steinel/status') return respond(response, 200, state.status);
      if (url.pathname === '/api/groups' || url.pathname === '/api/scenes')
        return respond(response,200,url.searchParams.has('recovery')?{backups:[]}:readMesh());
      if (url.pathname === '/api/health') return respond(response,200,{heap:107448,fragmentationPct:12,queue:0,capacity:16});
      if (url.pathname === '/api/events') return respond(response,200,{events:[]});
      if (url.pathname === '/api/schedules') return respond(response,200,{items:state.schedules,synced:1});
      if (url.pathname === '/api/backup') return respond(response,403,{message:'Read-only in this demo'});
      if (url.pathname === '/api/nodes') return respond(response, 200, {nodes: state.nodes});
      if (url.pathname === '/demo/release') return respond(response, 200, {tag_name: 'v'+state.status.gateway_version});
      if (url.pathname === '/api/diagnostics') return respond(response, 409, {message: 'Device reports require real hardware and are not collected in this demo.'});
      return respond(response, 404, {message: 'Not found'});
    }
    if (request.method !== 'POST') return respond(response, 405, {message: 'Method not allowed'});
    if (url.pathname === '/demo/reset') {
      state = initial();
      return respond(response, 200, {message: 'Demo reset'});
    }
    const params = await readBody(request);
    if (['/api/groups','/api/scenes','/api/schedules'].includes(url.pathname))
      return changeDemo(url.pathname,params,response);
    if (url.pathname === '/steinel/node') {
      const address = Number(params.get('address')), command = params.get('command');
      const value = params.get('value') === null ? NaN : Number(params.get('value'));
      const node = state.nodes.find(item => item.address === address);
      const spec = commands[command];
      if (!node || !spec || !Number.isInteger(value) || value < 0 || value > spec[1] || !(node.functions & spec[0]))
        return respond(response, 400, {message: 'Invalid demo command'});
      if (!node.selected || !state.status.enabled) return respond(response, 409, {message: 'Select and enable the device first'});
      node[command] = value;
      if (command === 'mode') {
        node.automatic = value === 0 ? 1 : 0;
        node.output = value === 1 ? 1 : value === 2 ? 0 : node.output;
      }
      if (command === 'brightness') node.output = value > 0 ? 1 : 0;
      return respond(response, 200, {message: 'Device command applied'});
    }
    if (url.pathname === '/steinel/selection') {
      const selected = new Set((params.get('addresses') || '').split(',').filter(Boolean).map(Number));
      if ([...selected].some(address => !state.nodes.some(node => node.address === address)))
        return respond(response, 400, {message: 'Unknown demo address'});
      state.nodes.forEach(node => node.selected = selected.has(node.address));
      state.status.enabled = selected.size > 0;
      state.status.mesh_ready = state.status.enabled;
      return respond(response, 200, {message: 'Device selection saved'});
    }
    if (url.pathname === '/steinel/enable' || url.pathname === '/steinel/disable') {
      state.status.enabled = url.pathname.endsWith('/enable');
      state.status.mesh_ready = state.status.enabled;
      return respond(response, 200, {message: state.status.enabled ? 'Mesh enabled' : 'Mesh disabled'});
    }
    if (url.pathname === '/steinel/refresh') return respond(response, 200, {message: 'Device readings refreshed'});
    return respond(response, 403, {message: 'Import, device reports, passwords, Wi-Fi, reset and firmware operations require real hardware. Disabled in demo.'});
  } catch (error) {
    if (!response.headersSent) respond(response, 400, {message: error.message});
  }
});
module.exports = server;
if (require.main === module) server.listen(port, '127.0.0.1', () => console.log(`Steinel Mesh demo: http://127.0.0.1:${port}/`));
