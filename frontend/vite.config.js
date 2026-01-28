import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vite.dev/config/
export default defineConfig({
  // Allow env files in repo root (parent folder) too.
  envDir: path.resolve(__dirname, '..'),
  plugins: [react()],
})
