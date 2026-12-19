'use strict';

const assert = require('node:assert/strict');
const server = require('../demo/serve.cjs');

server.listen(0, '127.0.0.1', async () => {
  const base = 'http://127.0.0.1:' + server.address().port;
  const get = async path => (await fetch(base + path)).json();
  const post = (path, fields) => fetch(base + path, {method:'POST', body:new URLSearchParams(fields)});
  async function apply(path, fields) {
    const {token} = await (await post(path, {...fields, preview:1})).json();
    assert.ok(token);
    const result = await post(path, {...fields, confirm:token});
    assert.equal(result.status, 200);
    assert.equal((await post(path, {...fields, confirm:token})).status, 400);
  }
  try {
    assert.equal((await get('/steinel/status')).demo, true);
    const original = await get('/api/groups');
    const before = original.members[1].brightness;
    await apply('/api/groups', {index:0, action:'dim', value:300});
    const dimmed = await get('/api/groups');
    assert.equal(dimmed.members[1].brightness, 300);
    assert.equal(dimmed.members[3].brightness, original.members[3].brightness);
    await apply('/api/scenes', {index:3, action:'create', value:8, name:'Test', targets:2});
    await apply('/api/groups', {index:0, action:'dim', value:800});
    await apply('/api/scenes', {index:3, action:'recall', value:8, targets:2});
    assert.equal((await get('/api/nodes')).nodes[1].brightness, 300);
    await apply('/api/schedules', {index:0, remove:1});
    assert.deepEqual((await get('/api/schedules')).items, []);
    assert.equal((await post('/steinel/update', {})).status, 403);
    await post('/demo/reset', {});
    assert.equal((await get('/api/nodes')).nodes[1].brightness, before);
    assert.equal((await get('/api/schedules')).items.length, 1);
    console.log('Demo groups, scene recall, schedules, confirmations and reset passed.');
  } finally {
    server.close();
  }
});
