import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/health': 'http://localhost:8000',
      '/store': 'http://localhost:8000',
      '/routing': 'http://localhost:8000',
      '/search': 'http://localhost:8000',
      '/naming': 'http://localhost:8000',
      '/signing': 'http://localhost:8000',
      '/foundry': 'http://localhost:8000',
      '/events': 'http://localhost:8000',
      '/observability': 'http://localhost:8000',
      '/agentgym': 'http://localhost:8000',
      '/federation': 'http://localhost:8000',
    },
  },
  preview: {
    port: 3000,
    proxy: {
      '/health': 'http://localhost:8000',
      '/store': 'http://localhost:8000',
      '/routing': 'http://localhost:8000',
      '/search': 'http://localhost:8000',
      '/naming': 'http://localhost:8000',
      '/signing': 'http://localhost:8000',
      '/foundry': 'http://localhost:8000',
      '/events': 'http://localhost:8000',
      '/observability': 'http://localhost:8000',
      '/agentgym': 'http://localhost:8000',
      '/federation': 'http://localhost:8000',
    },
  },
})
