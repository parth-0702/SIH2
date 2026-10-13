import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const proxy = {
    '/api': {
      target: env.VITE_API_TARGET || 'http://127.0.0.1:5001',
      changeOrigin: true,
      configure: (proxy: any) => {
        proxy.on('error', (_err: any, _req: any, res: any) => {
          if (res && !res.headersSent && typeof res.writeHead === 'function') {
            res.writeHead(503, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: 'Backend server is unavailable. Please verify that the Flask backend is running on port 5001.' }));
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
