import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-static';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [sveltekit({ adapter: adapter() })],
  server: {
    port: 43871,
    fs: { deny: ['**/backend/**', '.env', '.env.*', '*.{crt,pem}', '**/.git/**'] },
    proxy: { '/api': 'http://127.0.0.1:43872' }
  }
});
