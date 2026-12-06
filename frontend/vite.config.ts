import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_');
  const apiProxy = {
    '/api': {
      target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
      changeOrigin: true,
    },
  };

  return {
    plugins: [react()],
    server: {
      host: true,
      port: 5173,
      strictPort: true,
      proxy: apiProxy,
    },
    preview: {
      host: true,
      port: 4173,
      strictPort: true,
      proxy: apiProxy,
    },
    resolve: {
      alias: {
        '@': '/src',
      },
    },
  };
});
