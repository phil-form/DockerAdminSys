import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  // En développement (npm run dev), /api est relayé vers le back lancé en local.
  // En production (image Docker), c'est nginx qui joue ce rôle (voir nginx.conf).
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:3000',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
