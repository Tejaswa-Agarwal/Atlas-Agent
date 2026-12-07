import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';

export default defineConfig({
  base: '/dashboard/next/',
  plugins: [react(), tailwind()],
  build: { outDir: '../app/dashboard/next', emptyOutDir: true, assetsInlineLimit: 0 },
});
