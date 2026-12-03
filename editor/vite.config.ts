import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// Bygger till ../tools/editor_dist, som byggeditor.py serverar och som checkas in (ClaudeVM behöver inte Node).
// Under utveckling (npm run dev) skickas /api, /prev, /tex, /modell m.fl., även under /k/<namn>/, vidare till byggeditor.py.
const server = process.env.BYGGEDITOR ?? 'http://127.0.0.1:8080';
const proxied = ['/api', '/prev', '/tex', '/modell', '/bg', '/img', '/fimg', '/verktyg',
  // kartans anrop under /k/<namn>/ (sidan själv kommer från Vite)
  '^/k/[^/]+/(api|prev|tex|modell|bg|img|fimg|karta|verktyg|omradesval\\.html|kontrollkarta)'];

export default defineConfig({
  plugins: [svelte()],
  base: './',
  build: { outDir: '../tools/editor_dist', emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  server: { proxy: Object.fromEntries(proxied.map(p => [p, server])) },
  test: { include: ['test/**/*.test.ts'] },
});
