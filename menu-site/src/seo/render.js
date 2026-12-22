// Arma en el build el contenido que se lee sin JavaScript: la página /nosotros, los datos estructurados,
// llms.txt, sitemap.xml y robots.txt. Son funciones puras para poder testearlas.
// La carta de /nosotros va sin precios: los precios cambian seguido y la versión al día está en la carta (/).

export function escapeHtml(text) {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export function formatAddress(address) {
  return `${address.street}, ${address.locality}, ${address.region}`
}

function hoursText(entry) {
  return entry.opens ? `${entry.opens} a ${entry.closes}` : 'Cerrado'
}

// Agrupa los días seguidos con el mismo horario: "Lunes a viernes: 08:00 a 20:00".
export function hoursSummary(hours) {
  const rows = []
  for (const entry of hours) {
    const text = hoursText(entry)
    const last = rows[rows.length - 1]
    if (last && last.text === text) {
      last.to = entry.label
    } else {
      rows.push({ from: entry.label, to: null, text })
    }
  }
  return rows.map((row) => ({
    days: row.to ? `${row.from} a ${row.to.toLowerCase()}` : row.from,
    text: row.text,
  }))
}

export function upcomingSpecialHours(specialHours, today) {
  return (specialHours || []).filter((entry) => entry.date >= today)
}

function formatDate(isoDate) {
  const [year, month, day] = isoDate.split('-')
  return `${Number(day)}/${Number(month)}/${year}`
}

// Carta sin precios: grupos y categorías con los nombres de los productos.
export function menuOutline(menu) {
  if (!menu || !Array.isArray(menu.groups)) return []
  return menu.groups
    .map((group) => ({
      name: group.name,
      categories: (group.categories || [])
        .map((category) => ({
          name: category.name,
          items: (category.items || []).map((item) => item.name).filter(Boolean),
        }))
        .filter((category) => category.items.length > 0),
    }))
    .filter((group) => group.categories.length > 0)
}

export function renderMenuHtml(outline) {
  if (outline.length === 0) return ''
  const groups = outline
    .map((group) => {
      const categories = group.categories
        .map(
          (category) =>
            `<h4 class="mt-5 font-bold">${escapeHtml(category.name)}</h4>\n<ul class="mt-2 grid gap-x-6 gap-y-1.5 text-sm leading-snug sm:grid-cols-2">\n${category.items
              .map((item) => `<li class="border-b border-dotted border-coral pb-1.5">${escapeHtml(item)}</li>`)
              .join('\n')}\n</ul>`,
        )
        .join('\n')
      const title = group.name ? `<h3 class="mt-6 font-display text-2xl uppercase">${escapeHtml(group.name)}</h3>\n` : ''
      return `${title}${categories}`
    })
    .join('\n')
  return `<section aria-labelledby="carta" class="mt-10">
<h2 id="carta" class="font-display text-3xl uppercase">Nuestra carta</h2>
<p class="mt-2 text-sm">Los precios actualizados están en la <a href="/" class="underline">carta online</a>.</p>
${groups}
</section>`
}

export function renderInfoHtml(business, { today }) {
  const hours = hoursSummary(business.hours)
    .map((row) => `<li><span class="font-bold">${escapeHtml(row.days)}:</span> ${escapeHtml(row.text)}</li>`)
    .join('\n')
  const special = upcomingSpecialHours(business.specialHours, today)
  const specialHtml = special.length
    ? `<p class="mt-3 font-bold">Horarios especiales</p>\n<ul class="mt-1 space-y-1">\n${special
        .map(
          (entry) =>
            `<li>${escapeHtml(entry.label)} (${formatDate(entry.date)}): ${escapeHtml(hoursText(entry))}</li>`,
        )
        .join('\n')}\n</ul>`
    : ''
  const features = business.features.map((feature) => `<li>${escapeHtml(feature)}</li>`).join('\n')
  return `<section aria-labelledby="horarios" class="mt-8">
<h2 id="horarios" class="font-display text-3xl uppercase">Horarios</h2>
<ul class="mt-2 space-y-1">
${hours}
</ul>
${specialHtml}
</section>
<section aria-labelledby="donde" class="mt-8">
<h2 id="donde" class="font-display text-3xl uppercase">Dónde estamos</h2>
<p class="mt-2"><a href="${escapeHtml(business.mapsUrl)}" class="underline" target="_blank" rel="noreferrer">${escapeHtml(formatAddress(business.address))}</a></p>
<p class="mt-2">Teléfono: <a href="tel:${escapeHtml(business.phone.replace(/[^+\d]/g, ''))}" class="underline">${escapeHtml(business.phone)}</a> · <a href="https://wa.me/${escapeHtml(business.whatsapp)}" class="underline" target="_blank" rel="noreferrer">WhatsApp</a> · <a href="${escapeHtml(business.instagram)}" class="underline" target="_blank" rel="noreferrer">Instagram @galia.cafe</a></p>
</section>
<section aria-labelledby="que-hay" class="mt-8">
<h2 id="que-hay" class="font-display text-3xl uppercase">Qué vas a encontrar</h2>
<ul class="mt-2 list-disc space-y-1 pl-5">
${features}
</ul>
<p class="mt-3"><a href="${escapeHtml(business.cakesCatalogUrl)}" class="underline" target="_blank" rel="noreferrer">Catálogo de tortas enteras</a> · <a href="${escapeHtml(business.reviewUrl)}" class="underline" target="_blank" rel="noreferrer">Dejanos tu opinión en Google</a></p>
</section>`
}

export function businessJsonLd(business, { siteUrl, today }) {
  const data = {
    '@context': 'https://schema.org',
    '@type': 'CafeOrCoffeeShop',
    name: business.name,
    description: business.description,
    url: `${siteUrl}/nosotros`,
    image: `${siteUrl}/brand/logo.png`,
    telephone: business.phone,
    address: {
      '@type': 'PostalAddress',
      streetAddress: business.address.street,
      addressLocality: business.address.locality,
      addressRegion: business.address.region,
      postalCode: business.address.postalCode,
      addressCountry: business.address.country,
    },
    geo: { '@type': 'GeoCoordinates', ...business.geo },
    hasMenu: `${siteUrl}/`,
    servesCuisine: ['Cafetería', 'Pastelería', 'Opciones sin TACC', 'Opciones keto'],
    sameAs: [business.instagram],
    amenityFeature: [
      { '@type': 'LocationFeatureSpecification', name: 'Espacio de juegos para chicos', value: true },
    ],
    openingHoursSpecification: business.hours
      .filter((entry) => entry.opens)
      .map((entry) => ({
        '@type': 'OpeningHoursSpecification',
        dayOfWeek: entry.day,
        opens: entry.opens,
        closes: entry.closes,
      })),
  }
  const special = upcomingSpecialHours(business.specialHours, today)
  if (special.length) {
    data.specialOpeningHoursSpecification = special.map((entry) => ({
      '@type': 'OpeningHoursSpecification',
      validFrom: entry.date,
      validThrough: entry.date,
      // schema.org: cerrado todo el día se marca con 00:00 a 00:00
      opens: entry.opens || '00:00',
      closes: entry.closes || '00:00',
    }))
  }
  // `<` escapado para que ningún texto pueda cerrar el <script>
  return `<script type="application/ld+json">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>`
}

export function renderLlmsTxt(business, outline, { siteUrl, today }) {
  const lines = [
    `# ${business.name}`,
    '',
    `> ${business.description}`,
    '',
    '## Dónde estamos',
    formatAddress(business.address),
    `Teléfono y WhatsApp: ${business.phone}`,
    `Instagram: ${business.instagram}`,
    '',
    '## Horarios',
    ...hoursSummary(business.hours).map((row) => `- ${row.days}: ${row.text}`),
  ]
  const special = upcomingSpecialHours(business.specialHours, today)
  if (special.length) {
    lines.push(...special.map((entry) => `- ${entry.label} (${formatDate(entry.date)}): ${hoursText(entry)}`))
  }
  lines.push('', '## Qué ofrecemos', ...business.features.map((feature) => `- ${feature}`))
  if (outline.length) {
    lines.push('', '## Carta (sin precios)')
    for (const group of outline) {
      for (const category of group.categories) {
        lines.push(`- ${category.name}: ${category.items.join(', ')}`)
      }
    }
  }
  lines.push(
    '',
    '## Páginas',
    `- Sobre Galia: ${siteUrl}/nosotros`,
    `- Carta con precios: ${siteUrl}/`,
    `- Links: ${siteUrl}/links`,
    '',
  )
  return lines.join('\n')
}

export function renderSitemap(siteUrl, paths) {
  const urls = paths.map((path) => `  <url><loc>${escapeHtml(`${siteUrl}${path}`)}</loc></url>`).join('\n')
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`
}

export function renderRobotsTxt(siteUrl) {
  return `User-agent: *\nAllow: /\n\nSitemap: ${siteUrl}/sitemap.xml\n`
}
