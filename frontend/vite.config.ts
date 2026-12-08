import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { svelteTesting } from '@testing-library/svelte/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [
    sveltekit({
      compilerOptions: {
        // Force runes mode for the project, except for libraries. Can be removed in svelte 6.
        runes: ({ filename }) =>
          filename.split(/[/\\]/).includes('node_modules') ? undefined : true
      },
      // Static single-page app: FastAPI serves ./build and falls back to index.html.
      adapter: adapter({ pages: 'build', assets: 'build', fallback: 'index.html' })
    }),
    svelteTesting()
  ],
  server: {
    // `npm run dev` proxies API calls to the FastAPI dev server.
    proxy: { '/api': 'http://127.0.0.1:8000' }
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts'],
    setupFiles: ['./vitest-setup.ts']
  }
});
