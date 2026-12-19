import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:net';
import { devServices } from '../scripts/dev.mjs';

for (const host of ['127.0.0.1', '0.0.0.0']) {
  test('dev preserves occupied ports on ' + host, async t => {
    const blockers = [];
    t.after(() => blockers.forEach(server => server.close()));
    for (let i = 0; i < 3; i++) {
      const server = createServer(socket => socket.destroy());
      await new Promise((resolve, reject) => server.once('error', reject).listen(0, host, resolve));
      blockers.push(server);
    }
    const taken = blockers.map(server => server.address().port);
    const { services: [ml, api, web], webUrl } = await devServices(taken);
    const chosen = [+ml.env.PORT, +api.env.PORT, +new URL(webUrl).port];
    assert.equal(new Set([...taken, ...chosen]).size, 6);
    assert.equal(new URL(api.env.ML_SERVICE_URL).port, ml.env.PORT);
    assert.equal(new URL(web.env.VITE_API_TARGET).port, api.env.PORT);
    assert.ok(blockers.every(server => server.listening));
  });
}
