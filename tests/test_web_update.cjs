const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM, VirtualConsole} = require('jsdom');

const root = path.resolve(__dirname, '..');
const component = path.join(root, 'esphome/components/steinel_mesh');
const html = fs.readFileSync(path.join(component, 'steinel_page.html'), 'utf8').replace(
  '<!-- STEINEL_I18N -->', '<script>' + fs.readFileSync(path.join(component, 'steinel_i18n.js'), 'utf8') + '</script>');
const web = fs.readFileSync(path.join(component, 'steinel_web.cpp'), 'utf8');
const packager = fs.readFileSync(path.join(root, 'scripts/10_prepare_release.sh'), 'utf8');
const repository = 'winnme/lichtpfad';
const api = `https://api.github.com/repos/${repository}/releases/latest`;
assert.ok(fs.readFileSync(path.join(root, 'demo/serve.cjs'), 'utf8').includes(api));
assert.ok(fs.readFileSync(path.join(root, 'repository.yaml'), 'utf8').includes(`url: https://github.com/${repository}\n`));
const downloadPrefix = web.match(/RELEASE_DOWNLOAD_PREFIX\s*=\s*"([^"]+)"/)[1];
const boards = fs.readFileSync(path.join(root,'scripts/boards.txt'),'utf8').trim().split(/\r?\n/).map(line => {
  const [board, , id, , flash] = line.split(/\s+/);
  return {prefix:`lichtpfad-esp32-${board}-gateway-v`, chip:Number(id), slot:(Number(flash)*0x100000-0x80000)/2};
});
const prefixes = Array.from(web.matchAll(/RELEASE_ASSET_PREFIX\s*=\s*"([^"]+)"/g), match => match[1]);
assert.deepEqual(prefixes, boards.map(b => b.prefix));
const [assetPrefix, wroomPrefix] = prefixes;
assert.equal(downloadPrefix, `https://github.com/${repository}/releases/download/v`);
assert.ok(packager.includes('BASE_NAME="lichtpfad-esp32-$board-gateway-v$VERSION"'));
assert.ok(!packager.includes('LEGACY_NAME'));
assert.equal((packager.match(/^  cp /gm) || []).length, 2);
for (const file of ['README.md', 'README_PL.md', 'README_DE.md', 'README_FR.md']) {
  const text = fs.readFileSync(path.join(root, file), 'utf8');
  assert.ok(text.includes(`https://github.com/${repository}/releases/latest`), file);
}
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function boot(release, installedVersion = '1.9.2', prefix = assetPrefix) {
  const errors = [], calls = [];
  const console = new VirtualConsole();
  console.on('jsdomError', error => errors.push(error));
  const dom = new JSDOM(html, {url:'http://gateway.test/', runScripts:'dangerously', virtualConsole:console,
    beforeParse(window) {
      window.setInterval = () => 0;
      window.confirm = () => true;
      window.fetch = async (url, options = {}) => {
        calls.push({url, options});
        let data;
        if (url === '/steinel/status') data = {configured:true, enabled:true, mesh_ready:true,
          firmware_chip_id:boards.find(b => b.prefix === prefix)?.chip,
          ota_slot_size:boards.find(b => b.prefix === prefix)?.slot, gateway_version:installedVersion, release_asset_prefix:prefix, networks:[], local_address:'7000'};
        else if (url === '/api/nodes') data = {nodes:[]};
        else if (url === api) data = release;
        else if (url === '/steinel/update') data = {message:'Update scheduled'};
        else throw Error('Unexpected request: ' + url);
        return {ok:true, status:200, json:async () => structuredClone(data)};
      };
    }});
  await wait(60);
  return {dom, calls, errors, document:dom.window.document};
}

(async () => {
  const version = '2.0.0';
  const asset = {name:`${assetPrefix}${version}-ota.bin`, size:1555000,
    digest:'sha256:' + 'ab'.repeat(32),
    browser_download_url:`${downloadPrefix}${version}/${assetPrefix}${version}-ota.bin`};
  const release = {tag_name:`v${version}`, assets:[asset]};
  const assets = boards.map(({prefix}) => ({...asset, name:asset.name.replace(assetPrefix,prefix),
    browser_download_url:asset.browser_download_url.replace(assetPrefix,prefix)}));
  for (const {prefix,chip,slot} of boards) {
    const {dom,document,calls,errors} = await boot({...release,assets}, '1.9.2', prefix);
    let confirmations = 0;
    dom.window.confirm = () => { confirmations++; return false; };
    const header = new DataView(new ArrayBuffer(36));
    header.setUint8(0,0xe9);
    header.setUint32(32,0xabcd5432,true);
    const file = {name:'firmware.ota.bin',size:slot,slice:() => ({arrayBuffer:async () => header.buffer})};
    Object.defineProperty(document.getElementById('firmware'),'files',{value:[file]});
    const upload = document.getElementById('otaUpdate');
    header.setUint16(12,chip+1,true);
    await upload.onclick();
    header.setUint16(12,chip,true);
    file.size++;
    await upload.onclick();
    file.size--;
    header.setUint32(32,0,true);
    await upload.onclick();
    assert.equal(confirmations,0,prefix);
    header.setUint32(32,0xabcd5432,true);
    await upload.onclick();
    assert.equal(confirmations,1,prefix);
    dom.window.confirm = () => true;
    document.getElementById('installAvailableUpdate').click();
    await wait(20);
    assert.equal(calls.find(c => c.url === '/steinel/update').options.body.get('url'),
      asset.browser_download_url.replace(assetPrefix,prefix));
    assert.deepEqual(errors,[]);
    dom.window.close();
  }
  let t = await boot(release);
  assert.ok(t.calls.some(call => call.url === api));
  const install = t.document.getElementById('installAvailableUpdate');
  assert.equal(install.classList.contains('hidden'), false);
  assert.equal(t.document.getElementById('latestGatewayVersion').textContent, version);
  install.click();
  await wait(20);
  const request = t.calls.find(call => call.url === '/steinel/update');
  assert.ok(request);
  assert.equal(request.options.body.get('version'), version);
  assert.equal(request.options.body.get('url'), asset.browser_download_url);
  assert.equal(request.options.body.get('sha256'), asset.digest.slice(7));
  assert.equal(request.options.body.get('size'), String(asset.size));
  assert.equal(t.errors.length, 0);
  t.dom.window.close();

  const wroomAsset = {...asset, name:asset.name.replace(assetPrefix,wroomPrefix),
    browser_download_url:asset.browser_download_url.replace(assetPrefix,wroomPrefix)};
  t = await boot({...release,assets:[asset,wroomAsset]}, '1.9.2', wroomPrefix);
  t.document.getElementById('installAvailableUpdate').click();
  await wait(20);
  assert.equal(t.calls.find(call => call.url === '/steinel/update').options.body.get('url'), wroomAsset.browser_download_url);
  t.dom.window.close();
  t = await boot(release, '1.9.2', '');
  assert.ok(t.document.getElementById('installAvailableUpdate').classList.contains('hidden'));
  assert.equal(t.errors.length, 0);
  t.dom.window.close();
  for (const invalid of [
    wroomAsset,
    {...asset, digest:''},
    {...asset, size:0},
    {...asset, size:boards[0].slot+1},
    {...asset, name:`${assetPrefix}${version}-factory.bin`},
  ]) {
    t = await boot({...release, assets:[invalid]});
    assert.equal(t.document.getElementById('installAvailableUpdate').classList.contains('hidden'), true);
    assert.equal(t.calls.some(call => call.url === '/steinel/update'), false);
    assert.equal(t.errors.length, 0);
    t.dom.window.close();
  }
  t = await boot({...release, tag_name:'v1.9.2'});
  assert.equal(t.document.getElementById('installAvailableUpdate').classList.contains('hidden'), true);
  assert.match(t.document.getElementById('otaStatus').textContent, /up to date/);
  t.dom.window.close();
  for (const [installed, latest, offered] of [
    ['2.0.1-rc.1', '2.0.0', false],
    ['2.0.1-rc.1', '2.0.1', true],
    ['2.0.1-rc.12', '2.0.1', true],
    ['2.0.1-rc.1', '2.0.2', true],
    ['2.0.1', '2.0.1', false],
    ['2.0.2-rc.1', '2.0.1', false],
    ['2.0.2-rc.1', '2.0.2', true],
  ]) {
    const nextAsset = {...asset, name:`${assetPrefix}${latest}-ota.bin`,
      browser_download_url:`${downloadPrefix}${latest}/${assetPrefix}${latest}-ota.bin`};
    t = await boot({tag_name:`v${latest}`, assets:[nextAsset]}, installed);
    const button = t.document.getElementById('installAvailableUpdate');
    assert.equal(!button.classList.contains('hidden'), offered, `${installed} → ${latest}`);
    if (offered) {
      button.click(); await wait(20);
      const update = t.calls.find(call => call.url === '/steinel/update');
      assert.ok(update, `${installed} → ${latest}`);
      assert.equal(update.options.body.get('version'), latest);
      assert.equal(update.options.body.get('url'), nextAsset.browser_download_url);
    } else assert.equal(t.calls.some(call => call.url === '/steinel/update'), false);
    assert.equal(t.errors.length, 0); t.dom.window.close();
  }
  console.log('Firmware updates: repository, packaging, RC → stable, downgrade prevention and invalid assets passed.');
})().catch(error => {console.error(error); process.exitCode = 1;});
