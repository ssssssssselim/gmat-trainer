import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev server proxies API calls to the FastAPI server on port 8765.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://127.0.0.1:8765', '/content': 'http://127.0.0.1:8765', '/photos': 'http://127.0.0.1:8765', '/phone': 'http://127.0.0.1:8765' },
  },
})
