import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:5001';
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
  return {
    plugins: [react(), tailwindcss()],
    server: { host: '0.0.0.0', port: 5174, strictPort: true, proxy },
    preview: { proxy },
    build: { rollupOptions: { output: {
      onlyExplicitManualChunks: true,
      manualChunks: { react: ['react', 'react-dom', 'react/jsx-runtime'], three: ['three'], fiber: ['@react-three/fiber'], motion: ['gsap'], router: ['react-router-dom'] },
    } } },
  };
});
