// Datos de Galia para la página /nosotros, los datos estructurados (schema.org), llms.txt y el sitemap.
// Es lo que leen Google y los asistentes de IA: tiene que coincidir con la ficha de Google Maps.
// Si cambia un horario o el teléfono, cambialo acá y en la ficha de Google, igual en los dos lados.

export const SITE_URL = 'https://galia-carta.onrender.com'

export const business = {
  name: 'Galia Café',
  tagline: 'Café y pastelería en Luján',
  description:
    'Cafetería y pastelería en Luján, provincia de Buenos Aires. Desayunos, meriendas y almuerzos, con opciones keto y sin TACC y un espacio de juegos para los más chicos.',
  address: {
    street: 'Av. Lorenzo Casey 581',
    locality: 'Luján',
    region: 'Provincia de Buenos Aires',
    postalCode: 'B6700',
    country: 'AR',
  },
  geo: { latitude: -34.5792602, longitude: -59.1058575 },
  phone: '+54 2323 34-4221',
  whatsapp: '5492323344221',
  instagram: 'https://www.instagram.com/galia.cafe',
  mapsUrl: 'https://www.google.com/maps/search/?api=1&query=Galia+Caf%C3%A9%2C+Av.+Lorenzo+Casey+581%2C+Luj%C3%A1n',
  reviewUrl: 'https://g.page/r/CXmXx7Zs_lSEEAI/review',
  cakesCatalogUrl: 'https://drive.google.com/file/d/10iQng_Xn7pA7-3ugjNQYUsg7Da92AazV/view?usp=sharing',
  // Días en inglés porque así los pide schema.org. `null` = cerrado.
  hours: [
    { day: 'Monday', label: 'Lunes', opens: '08:00', closes: '20:00' },
    { day: 'Tuesday', label: 'Martes', opens: '08:00', closes: '20:00' },
    { day: 'Wednesday', label: 'Miércoles', opens: '08:00', closes: '20:00' },
    { day: 'Thursday', label: 'Jueves', opens: '08:00', closes: '20:00' },
    { day: 'Friday', label: 'Viernes', opens: '08:00', closes: '20:00' },
    { day: 'Saturday', label: 'Sábado', opens: '09:00', closes: '20:00' },
    { day: 'Sunday', label: 'Domingo', opens: null, closes: null },
  ],
  // Feriados y fechas especiales (AAAA-MM-DD). Solo se publican las que todavía no pasaron al momento del build.
  specialHours: [
    { date: '2026-12-24', label: 'Nochebuena', opens: '08:00', closes: '14:00' },
    { date: '2026-12-25', label: 'Navidad', opens: null, closes: null },
  ],
  features: [
    'Espacio de juegos para los más chicos',
    'Opciones keto y sin TACC',
    'Desayunos, meriendas y almuerzos',
    'Tortas enteras por encargo',
    'Pedidos por PedidosYa',
  ],
}
