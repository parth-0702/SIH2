import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig({ plugins: [react(), tailwindcss()], server: { proxy: { '/ml': { target: 'http://127.0.0.1:5002', rewrite: path => path.replace(/^\/ml/, '') } } }, preview: { proxy: { '/ml': { target: 'http://127.0.0.1:5002', rewrite: path => path.replace(/^\/ml/, '') } } }, build: { rollupOptions: { output: { onlyExplicitManualChunks: true, manualChunks: { react: ['react', 'react-dom', 'react/jsx-runtime'], three: ['three'], fiber: ['@react-three/fiber'], motion: ['gsap'] } } } } });
