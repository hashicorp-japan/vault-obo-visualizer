import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    // Local dev (macOS) binds loopback by default. On a public host
    // (e.g. Amazon Linux 2023) start with WEB_HOST=0.0.0.0 to expose the GUI.
    // Vite allows localhost + all IP addresses by default, so public-IP access
    // works out of the box; a DNS hostname would need `allowedHosts`.
    host: process.env.WEB_HOST || '127.0.0.1',
    port: Number(process.env.WEB_PORT) || 5173,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './vitest.setup.js',
  },
})
