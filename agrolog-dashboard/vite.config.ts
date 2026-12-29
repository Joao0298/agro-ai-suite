import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const gatewayUrl = env.VITE_GATEWAY_URL || 'http://127.0.0.1:8000';
  return {
    plugins: [react()],
    build: {
      chunkSizeWarningLimit: 600,
      rollupOptions: {
        output: {
          manualChunks: {
            'charts-vendor': ['recharts'],
          },
        },
      },
    },
    server: {
      port: 3000,
      proxy: {
        '/api': gatewayUrl,
        '/skills': gatewayUrl,
        '/orchestrate': gatewayUrl,
        '/approvals': gatewayUrl,
        '/health': gatewayUrl,
      },
    },
  };
});
