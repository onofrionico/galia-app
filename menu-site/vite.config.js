import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import seo from './vite-plugin-seo.js'

export default defineConfig({
  plugins: [react(), seo()],
  server: { port: 5174 },
  build: {
    rollupOptions: {
      // La carta (/), la página de links que reemplaza al Linktree (/links) y Mis cafecitos (/cafecitos) la cena Magnolia (/magnolia) y su carta de la noche (/magnolia/carta)
      input: {
        main: resolve(__dirname, 'index.html'),
        links: resolve(__dirname, 'links.html'),
        cafecitos: resolve(__dirname, 'cafecitos.html'),
        magnolia: resolve(__dirname, 'magnolia.html'),
        magnoliaCarta: resolve(__dirname, 'magnolia-carta.html'),
        // Página de Galia que se lee sin JavaScript (para Google y los asistentes de IA)
        nosotros: resolve(__dirname, 'nosotros.html'),
      },
    },
  },
  test: { environment: 'node' },
})
