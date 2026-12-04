import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  base: '/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    allowedHosts: true,
    proxy: {
      '/services': 'http://127.0.0.1:8001',
      '/slo': 'http://127.0.0.1:8001',
      '/observations': 'http://127.0.0.1:8001',
      '/incidents': 'http://127.0.0.1:8001',
      '/scenarios': 'http://127.0.0.1:8001',
      '/revisions': 'http://127.0.0.1:8001',
      '/history': 'http://127.0.0.1:8001',
      '/agent': 'http://127.0.0.1:8001',
      '/calibration': 'http://127.0.0.1:8001',
      '/corrections': 'http://127.0.0.1:8001',
      '/meta': 'http://127.0.0.1:8001',
      '/healthz': 'http://127.0.0.1:8001',
      '/readyz': 'http://127.0.0.1:8001',
      '/metrics': 'http://127.0.0.1:8001',
    },
  },
  preview: {
    host: '0.0.0.0',
    port: 4173,
    allowedHosts: true,
  },
});
