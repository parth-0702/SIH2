import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const proxy = { '/api': { target: env.VITE_API_TARGET || 'http://127.0.0.1:5001', changeOrigin: true } };
  return {
    plugins: [react(), tailwindcss()],
    server: { proxy },
    preview: { proxy },
    build: { rollupOptions: { output: {
      onlyExplicitManualChunks: true,
      manualChunks: { react: ['react', 'react-dom', 'react/jsx-runtime'], three: ['three'], fiber: ['@react-three/fiber'], motion: ['gsap'], router: ['react-router-dom'] },
    } } },
  };
});
