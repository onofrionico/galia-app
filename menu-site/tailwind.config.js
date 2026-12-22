/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './links.html', './cafecitos.html', './magnolia.html', './magnolia-carta.html', './nosotros.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#F5F1EA',
        plum: { DEFAULT: '#5C2E46', dark: '#43203A', light: '#8A5A72' },
        lime: '#C5D94A',
        coral: '#E0866A',
        // Paleta oficial del sistema de diseño Galia (landing de la cena Magnolia).
        mg: { plum: '#673b4c', cream: '#edece4', sand: '#e1ded0', sand2: '#d1cdba', terracotta: '#dd8c76', lime: '#cbd159', mustard: '#c9ad5f', night: '#3f2430', nightbar: '#2e1a23', muted: 'rgba(103,59,76,0.8)' },
      },
      fontFamily: {
        display: ['Anton', 'Impact', 'sans-serif'],
        body: ['"DM Sans"', 'system-ui', 'sans-serif'],
        poppins: ['Poppins', 'system-ui', 'sans-serif'],
        headline: ['"Git Sans"', 'Anton', '"Arial Narrow"', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
