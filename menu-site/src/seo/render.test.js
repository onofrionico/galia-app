import { describe, expect, it } from 'vitest'
import { business } from './business.js'
import {
  businessJsonLd,
  escapeHtml,
  hoursSummary,
  menuOutline,
  renderInfoHtml,
  renderLlmsTxt,
  renderMenuHtml,
  renderRobotsTxt,
  renderSitemap,
  upcomingSpecialHours,
} from './render.js'

const menu = {
  version: 2,
  groups: [
    {
      name: 'Keto & Sin TACC',
      categories: [
        { name: 'Sin TACC', items: [{ name: 'Medialuna SIN TACC', variants: [{ price: 4900 }] }, { name: 'Alfajor <nuez>' }] },
        { name: 'Vacía', items: [] },
      ],
    },
    { name: 'Sin productos', categories: [] },
  ],
}

describe('hoursSummary', () => {
  it('agrupa los días seguidos con el mismo horario', () => {
    expect(hoursSummary(business.hours)).toEqual([
      { days: 'Lunes a viernes', text: '08:00 a 20:00' },
      { days: 'Sábado', text: '09:00 a 20:00' },
      { days: 'Domingo', text: 'Cerrado' },
    ])
  })
})

describe('upcomingSpecialHours', () => {
  const special = [{ date: '2026-12-24' }, { date: '2026-12-25' }]
  it('deja solo las fechas de hoy en adelante', () => {
    expect(upcomingSpecialHours(special, '2026-12-25')).toEqual([{ date: '2026-12-25' }])
    expect(upcomingSpecialHours(special, '2027-01-02')).toEqual([])
  })
})

describe('menuOutline', () => {
  it('saca precios y descarta categorías y grupos vacíos', () => {
    expect(menuOutline(menu)).toEqual([
      { name: 'Keto & Sin TACC', categories: [{ name: 'Sin TACC', items: ['Medialuna SIN TACC', 'Alfajor <nuez>'] }] },
    ])
  })

  it('sin carta devuelve una lista vacía', () => {
    expect(menuOutline(null)).toEqual([])
    expect(renderMenuHtml([])).toBe('')
  })
})

describe('renderMenuHtml', () => {
  it('escapa los nombres y no muestra precios', () => {
    const html = renderMenuHtml(menuOutline(menu))
    expect(html).toContain('Keto &amp; Sin TACC')
    expect(html).toContain('Alfajor &lt;nuez&gt;')
    expect(html.match(/<li /g)).toHaveLength(2)
    expect(html).not.toContain('4900')
  })
})

describe('renderInfoHtml', () => {
  it('muestra los horarios especiales que no pasaron', () => {
    const html = renderInfoHtml(business, { today: '2026-12-22' })
    expect(html).toContain('Navidad (25/12/2026): Cerrado')
    expect(html).toContain('Nochebuena (24/12/2026): 08:00 a 14:00')
    expect(html).toContain('Av. Lorenzo Casey 581, Luján')
  })

  it('no muestra horarios especiales vencidos', () => {
    expect(renderInfoHtml(business, { today: '2027-01-05' })).not.toContain('Horarios especiales')
  })
})

describe('businessJsonLd', () => {
  const script = businessJsonLd(business, { siteUrl: 'https://ejemplo.com', today: '2026-12-22' })
  const data = JSON.parse(script.replace(/^<script[^>]*>/, '').replace(/<\/script>$/, ''))

  it('arma un CafeOrCoffeeShop con dirección y horarios', () => {
    expect(data['@type']).toBe('CafeOrCoffeeShop')
    expect(data.address.streetAddress).toBe('Av. Lorenzo Casey 581')
    expect(data.openingHoursSpecification).toHaveLength(6)
    expect(data.hasMenu).toBe('https://ejemplo.com/')
  })

  it('marca cerrado todo el día con 00:00 a 00:00', () => {
    const navidad = data.specialOpeningHoursSpecification.find((entry) => entry.validFrom === '2026-12-25')
    expect(navidad).toMatchObject({ opens: '00:00', closes: '00:00' })
  })

  it('no deja que un texto cierre el script', () => {
    const tricky = businessJsonLd({ ...business, name: '</script>' }, { siteUrl: 'https://ejemplo.com', today: '2026-12-22' })
    expect(tricky.match(/<\/script>/g)).toHaveLength(1)
  })
})

describe('archivos para buscadores', () => {
  it('llms.txt tiene dirección, horarios y carta', () => {
    const text = renderLlmsTxt(business, menuOutline(menu), { siteUrl: 'https://ejemplo.com', today: '2027-01-05' })
    expect(text).toContain('# Galia Café')
    expect(text).toContain('- Lunes a viernes: 08:00 a 20:00')
    expect(text).toContain('- Sin TACC: Medialuna SIN TACC, Alfajor <nuez>')
    expect(text).not.toContain('Navidad')
  })

  it('sitemap y robots apuntan al sitio', () => {
    expect(renderSitemap('https://ejemplo.com', ['/nosotros'])).toContain('<loc>https://ejemplo.com/nosotros</loc>')
    expect(renderRobotsTxt('https://ejemplo.com')).toContain('Sitemap: https://ejemplo.com/sitemap.xml')
  })

  it('escapeHtml escapa comillas', () => {
    expect(escapeHtml(`"a" & 'b'`)).toBe('&quot;a&quot; &amp; &#39;b&#39;')
  })
})
