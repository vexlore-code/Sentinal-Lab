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
    proxy: {
      '/services': 'http://localhost:8001',
      '/slo': 'http://localhost:8001',
      '/observations': 'http://localhost:8001',
      '/incidents': 'http://localhost:8001',
      '/scenarios': 'http://localhost:8001',
      '/revisions': 'http://localhost:8001',
      '/history': 'http://localhost:8001',
      '/agent': 'http://localhost:8001',
      '/calibration': 'http://localhost:8001',
      '/corrections': 'http://localhost:8001',
      '/meta': 'http://localhost:8001',
      '/healthz': 'http://localhost:8001',
      '/readyz': 'http://localhost:8001',
      '/metrics': 'http://localhost:8001',
    },
  },
});
