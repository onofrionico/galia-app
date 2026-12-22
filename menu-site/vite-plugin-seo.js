// Plugin de Vite: en el build trae la carta publicada y deja escritos en HTML los datos de Galia
// (página /nosotros, datos estructurados), más llms.txt, sitemap.xml y robots.txt.
// Así Google y los asistentes de IA leen a Galia sin ejecutar JavaScript.
// Si la carta no se puede traer, el build sigue: /nosotros sale sin la lista de productos.
import { readFile } from 'node:fs/promises'
import { loadEnv } from 'vite'
import { SITE_URL, business } from './src/seo/business.js'
import {
  businessJsonLd,
  menuOutline,
  renderInfoHtml,
  renderLlmsTxt,
  renderMenuHtml,
  renderRobotsTxt,
  renderSitemap,
} from './src/seo/render.js'

const SITEMAP_PATHS = ['/nosotros', '/', '/links']

function argentinaToday() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'America/Argentina/Buenos_Aires' })
}

async function fetchMenu({ url, file }) {
  // MENU_SNAPSHOT_FILE: para probar en local con un menu.json guardado.
  if (file) return JSON.parse(await readFile(file, 'utf-8'))
  if (!url) throw new Error('VITE_MENU_URL no está configurada')
  const response = await fetch(url, { signal: AbortSignal.timeout(10000) })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

export default function seoPlugin() {
  let env = {}
  let outline = []
  const today = argentinaToday()

  return {
    name: 'galia-seo',
    configResolved(config) {
      env = loadEnv(config.mode, config.root, '')
    },
    async buildStart() {
      try {
        const menu = await fetchMenu({
          url: env.VITE_MENU_URL || process.env.VITE_MENU_URL,
          file: env.MENU_SNAPSHOT_FILE || process.env.MENU_SNAPSHOT_FILE,
        })
        outline = menuOutline(menu)
      } catch (error) {
        outline = []
        this.warn(`No se pudo traer la carta para /nosotros y llms.txt: ${error.message}`)
      }
    },
    transformIndexHtml(html) {
      return html
        .replace('<!--seo:jsonld-->', businessJsonLd(business, { siteUrl: SITE_URL, today }))
        .replace('<!--seo:info-->', renderInfoHtml(business, { today }))
        .replace('<!--seo:menu-->', renderMenuHtml(outline))
    },
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: 'llms.txt', source: renderLlmsTxt(business, outline, { siteUrl: SITE_URL, today }) })
      this.emitFile({ type: 'asset', fileName: 'sitemap.xml', source: renderSitemap(SITE_URL, SITEMAP_PATHS) })
      this.emitFile({ type: 'asset', fileName: 'robots.txt', source: renderRobotsTxt(SITE_URL) })
    },
  }
}
