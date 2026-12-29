import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // `npm run dev` serves the pages on port 5173 and passes API calls to the Python backend
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } } },
})
