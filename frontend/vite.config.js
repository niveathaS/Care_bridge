import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const backendTarget = process.env.CAREBRIDGE_API_TARGET || 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  devtools: {
    // Remove this `apply` property to enable devtools for build as well
    apply: 'serve',
  },
  server: { proxy: { "/care": backendTarget, "/patient-assist": backendTarget, "/login": backendTarget, "/health": backendTarget } },
  plugins: [react()],
})
