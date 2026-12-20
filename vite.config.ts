import { build, defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { waitForApi } from './scripts/api-readiness';

const publicEnv = ['VITE_API_', 'VITE_SUBMISSION_', 'VITE_ENABLE_DEMO_', 'VITE_COMPETITION_'];
const buildOptions = { rollupOptions: { output: {
  onlyExplicitManualChunks: true,
  manualChunks: { react: ['react', 'react-dom', 'react/jsx-runtime'], three: ['three'], fiber: ['@react-three/fiber'], motion: ['gsap'], router: ['react-router-dom'] },
} } };

function offlineManifest(): Plugin {
  return {
    name: 'offline-capture-assets',
    apply: 'build',
    generateBundle(_, bundle) {
      this.emitFile({
        type: 'asset',
        fileName: 'capture-assets.json',
        source: JSON.stringify({
          shell: '/index.html',
          assets: [
            ...Object.keys(bundle).filter(name => /\.(js|css)$/.test(name)),
            ...['en', 'hi', 'te'].flatMap(lang =>
              ['normal', 'routine', 'uncertain', 'urgent', ...Array.from({length: 5}, (_, i) => 'quality-' + i)]
                .map(clip => 'alerts/' + lang + '/' + clip + '.mp3')),
          ],
        }),
      });
    },
  };
}

function offlineDevSnapshot(mode: string): Plugin {
  return {
    name: 'offline-capture-dev-snapshot',
    configureServer(server) {
      let revision = 0;
      let builtRevision = -1;
      server.watcher.on('all', (_event, file) => {
        if (/[\\/]src[\\/]|[\\/]shared[\\/]|[\\/]docs[\\/]|index\.html$/i.test(file)) revision++;
      });
      const files = new Map<string, string | Uint8Array>();
      let building: Promise<void> | undefined;
      async function snapshot() {
        const started = revision;
        const result = await build({
          configFile: false, envPrefix: publicEnv,
          root: server.config.root,
          mode,
          publicDir: false,
          plugins: [react(), tailwindcss(), offlineManifest()],
          build: {...buildOptions, write: false},
        });
        if (!('output' in result)) throw new Error('Expected a single offline capture bundle.');
        for (const item of result.output) {
          files.set('/' + item.fileName, item.type === 'chunk' ? item.code : item.source);
        }
        const shell = files.get('/index.html');
        const manifest = files.get('/capture-assets.json');
        if (!shell || typeof manifest !== 'string') throw new Error('Offline capture files were not generated.');
        files.set('/capture-shell.html', shell);
        files.set('/capture-assets.json', JSON.stringify({...JSON.parse(manifest), shell: '/capture-shell.html'}));
        builtRevision = started;
      }
      server.middlewares.use(async (request, response, next) => {
        const path = (request as typeof request & {url?: string}).url?.split('?')[0] ?? '';
        if (path === '/capture-assets.json' && revision !== builtRevision) {
          try {
            building ??= snapshot().finally(() => { building = undefined; });
            await building;
          } catch (error) {
            server.config.logger.error(String(error));
            response.statusCode = 503;
            response.end();
            return;
          }
        }
        if (path !== '/index.html' && files.has(path)) {
          const mime = path.endsWith('.html') ? 'text/html' : path.endsWith('.css') ? 'text/css'
            : path.endsWith('.json') ? 'application/json' : 'text/javascript';
          response.setHeader('Content-Type', mime);
          response.setHeader('Cache-Control', 'no-store');
          response.end(files.get(path));
        } else next();
      });
    },
  };
}

export default defineConfig(({ mode, command, isPreview }) => {
  const env = loadEnv(mode, '.', '');
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:5001';
  const backendEnv = loadEnv(mode, 'services/backend', '');
  const databaseUri = backendEnv.MONGODB_URI || env.MONGODB_URI || '';
  const localMongo = /^mongodb:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?(?:\/|\?|$)/i.test(databaseUri);
  const loopback = /^https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?(?:\/|$)/i;
  const localApi = loopback.test(apiTarget) && loopback.test(env.VITE_API_BASE_URL || apiTarget);
  const localDevelopment = command === 'serve' && localApi && !backendEnv.RENDER && !env.RENDER
    && !['production', 'prod'].includes((backendEnv.ENVIRONMENT || env.ENVIRONMENT || '').toLowerCase());
  const localDemo = localDevelopment && localMongo;
  const localCredentials = localDemo ? loadEnv(mode, '.netra', 'DEMO_') : {};
  function demoRoles() {
    const sharedCredentials = localDemo ? {} : loadEnv(mode, '.netra/shared-demo', 'DEMO_');
    // Team-Demo's seeder ignores the backend .env and uses the local demo credentials.
    const demoPassword = (key: string) => localDemo && env.PYTHON_DOTENV_DISABLED === '1'
      ? localCredentials[key] || ''
      : sharedCredentials[key] || backendEnv[key] || env[key] || localCredentials[key] || '';
    return {
      health_worker: demoPassword('DEMO_WORKER_PASSWORD'),
      doctor: demoPassword('DEMO_DOCTOR_PASSWORD'),
      admin: demoPassword('DEMO_ADMIN_PASSWORD'),
    };
  }
  const demoEnv = isPreview ? loadEnv('development', '.', '') : env;
  let accounts: Record<string, string> = {};
  try {
    const parsed = JSON.parse(demoEnv.VITE_DEMO_PASSWORDS || '{}');
    if (parsed && typeof parsed === 'object') {
      accounts = Object.fromEntries(Object.entries(parsed).filter((entry): entry is [string, string] =>
        typeof entry[1] === 'string' && /^[a-z0-9_-]+\.(hw|doc|admin)$/i.test(entry[0])));
    }
  } catch { /* Leave manual entry enabled for malformed local settings. */ }
  if (demoEnv.VITE_DEMO_ADMIN_PASSWORD) accounts['demo.admin'] = demoEnv.VITE_DEMO_ADMIN_PASSWORD;
  const demoPlugin: Plugin = {
    name: 'loopback-demo-accounts',
    configureServer(server) { installAutofill(server.middlewares); },
    configurePreviewServer(server) { installAutofill(server.middlewares); },
  };
  function installAutofill(middlewares: import('vite').Connect.Server) {
    middlewares.use('/__netra/demo-accounts', (request, res) => {
      const req = request as typeof request & {
        headers: Record<string, string | undefined>; method: string; socket: {remoteAddress?: string};
      };
      res.setHeader('Cache-Control', 'no-store');
      const peer = req.socket.remoteAddress;
      if (!localDevelopment || req.method !== 'GET' || req.headers['x-netra-demo'] !== '1' ||
          req.headers['sec-fetch-site'] !== 'same-origin' ||
          !['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(peer || '') ||
          !/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i.test(req.headers.host || '')) {
        res.statusCode = 403;
        res.end();
        return;
      }
      res.setHeader('Content-Type', 'application/json');
      res.end(JSON.stringify({roles: demoRoles(), accounts: localDemo ? {} : accounts}));
    });
  }
  const proxy = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      configure: (proxy: any) => {
        // Only fires on genuine proxy→backend connection failures (ECONNREFUSED, reset, etc.).
        // HTTP 4xx/5xx from Flask are forwarded as-is and must not use this message.
        proxy.on('error', (err: any, req: any, res: any) => {
          if (res && !res.headersSent && typeof res.writeHead === 'function') {
            const path = typeof req?.url === 'string' ? req.url : '/api';
            const detail = err?.code || err?.message || 'connection error';
            res.writeHead(503, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({
              error: `Backend server is unavailable (no response from ${apiTarget}${path}). ${detail}`,
            }));
          }
        });
      },
    },
  };
  const waitForBackend: Plugin = {
    name: 'wait-for-backend',
    async configureServer(server) {
      server.config.logger.info(`Waiting for backend at ${apiTarget}…`);
      await waitForApi(apiTarget);
      server.config.logger.info('Backend ready.');
    },
  };
  return {
    envPrefix: publicEnv,
    optimizeDeps: {entries: ['index.html']},
    plugins: [demoPlugin, env.NETRA_WAIT_FOR_API === '1' ? waitForBackend : undefined, react(), tailwindcss(), offlineManifest(), offlineDevSnapshot(mode)],
    server: {
      // Flutter locks transient build and test files on Windows.
      watch: { ignored: ['**/patient_app/**', '**/.team/**', '**/.venv/**', '**/tmp/**', '**/data/**'] },
      fs: { deny: ['.env', '.env.*', '**/.env*', '**/.netra/**', '**/*.{key,crt,pem}', '**/.git/**'] },
      host: localDevelopment && (localDemo || Object.values(demoRoles()).some(Boolean) || Object.keys(accounts).length) ? '127.0.0.1' : '0.0.0.0',
      port: 5174,
      strictPort: true,
      proxy,
    },
    preview: { proxy },
    build: buildOptions,
  };
});
