import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:net';
import { devServices, teamDemoServices } from '../scripts/dev.mjs';
import { createServer as createHttpServer } from 'node:http';
import { waitForApi } from '../scripts/api-readiness.ts';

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
    assert.equal(web.env.NETRA_WAIT_FOR_API, '1');
    const demo = await teamDemoServices(taken);
    const [model, backend, frontend] = demo.services;
    const webPort = new URL(demo.webUrl).port;
    assert.equal(new Set([...taken, +model.env.PORT, +backend.env.PORT, +webPort]).size, 6);
    assert.ok(model.command.endsWith('--port ' + model.env.PORT));
    assert.ok(frontend.command.endsWith('--port ' + webPort));
    assert.equal(backend.env.PUBLIC_APP_URL, demo.webUrl);
    assert.equal(backend.env.CORS_ORIGINS, demo.webUrl + ',http://localhost:' + webPort);
    assert.equal(backend.env.ML_SERVICE_URL, 'http://127.0.0.1:' + model.env.PORT);
    assert.equal(frontend.env.VITE_API_BASE_URL, 'http://127.0.0.1:' + backend.env.PORT);
    assert.ok(blockers.every(server => server.listening));
  });
}

test('waits for the backend health endpoint before opening the web server', async t => {
  let requests = 0;
  const server = createHttpServer((req, res) => {
    assert.equal(req.url, '/healthz');
    if (++requests < 3) {
      res.writeHead(503).end();
    } else {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ status: 'ok', service: 'netrascreen-backend' }));
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => server.close());
  await waitForApi(`http://127.0.0.1:${server.address().port}`, 2000, 20);
  assert.equal(requests, 3);
});
