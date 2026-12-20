import { createConnection, createServer } from 'node:net';
import { pathToFileURL } from 'node:url';
import { concurrently } from 'concurrently';

// Hold the first two ports during selection so API and ML cannot collide.
async function reserve(port, host) {
  const server = createServer();
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen({ port, host, exclusive: true }, () => resolve(server));
  });
}

// Windows may allow a loopback bind alongside an existing wildcard listener.
function listening(port) {
  return new Promise(resolve => {
    const socket = createConnection({ port, host: '127.0.0.1' });
    const finish = busy => { socket.destroy(); resolve(busy); };
    socket.once('connect', () => finish(true));
    socket.once('error', () => finish(false));
    socket.setTimeout(1200, () => finish(false));
  });
}

export async function devServices(defaults = [5002, 5001, 5174]) {
  const held = [];
  try {
    const busy = await Promise.all(defaults.map(listening));
    for (const [i, preferred] of defaults.entries()) {
      const host = i === 2 ? '0.0.0.0' : '127.0.0.1';
      try {
        held.push(await reserve(busy[i] ? 0 : preferred, host));
      } catch (err) {
        if (!['EADDRINUSE', 'EACCES'].includes(err.code)) throw err;
        held.push(await reserve(0, host));
      }
    }
    const [ml, api, web] = held.map(s => s.address().port);
    const local = port => 'http://127.0.0.1:' + port;
    const services = [
      { name: 'ML', prefixColor: 'magenta',
        command: 'services\\ml\\.venv\\Scripts\\python.exe -m uvicorn --app-dir services/ml app:app --host 127.0.0.1 --port ' + ml,
        env: { PORT: String(ml), ML_PORT: String(ml) } },
      { name: 'API', prefixColor: 'cyan', command: 'npm run backend',
        env: { PORT: String(api), ML_SERVICE_URL: local(ml), NETRA_DEV_RELOAD: '1' } },
      { name: 'Web', prefixColor: 'green', command: 'npm run web -- --port ' + web,
        // Keep browser requests same-origin and proxy them to this API instance.
        env: { VITE_API_BASE_URL: '', VITE_API_TARGET: local(api), NETRA_WAIT_FOR_API: '1' } },
    ];
    return { services, webUrl: local(web) };
  } finally {
    await Promise.all(held.map(server => new Promise(resolve => server.close(resolve))));
  }
}

// The Windows demo installs both Python services in one environment.
export async function teamDemoServices(defaults) {
  const { services, webUrl } = await devServices(defaults);
  const [ml, api, web] = services;
  const python = '.team\\.venv\\Scripts\\python.exe';
  ml.command = python + ' -m uvicorn --app-dir services/ml app:app --host 127.0.0.1 --port ' + ml.env.PORT;
  api.command = python + ' services/backend/app.py';
  delete api.env.NETRA_DEV_RELOAD;
  api.env.PUBLIC_APP_URL = webUrl;
  api.env.CORS_ORIGINS = webUrl + ',' + webUrl.replace('127.0.0.1', 'localhost');
  web.command = 'node_modules\\.bin\\vite.cmd --host 127.0.0.1 --port ' + new URL(webUrl).port;
  web.env.VITE_API_BASE_URL = web.env.VITE_API_TARGET;
  return { services, webUrl };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { services, webUrl } = await (process.argv.includes('--team-demo') ? teamDemoServices() : devServices());
  console.log('Netra-Screen web URL  ' + webUrl);
  console.log('API ' + services[2].env.VITE_API_TARGET + '   ML ' + services[1].env.ML_SERVICE_URL);
  const { result } = concurrently(services, { killOthersOn: ['failure', 'success'] });
  await result.catch(() => { process.exitCode = 1; });
}
