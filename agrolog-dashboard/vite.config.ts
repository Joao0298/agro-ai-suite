import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiKey = env.GEMINI_API_KEY || env.VITE_GEMINI_API_KEY || env.API_KEY || '';
  const gatewayUrl = env.VITE_GATEWAY_URL || 'http://127.0.0.1:8000';
  return {
    plugins: [react()],
    define: {
      'process.env.API_KEY': JSON.stringify(apiKey),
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
