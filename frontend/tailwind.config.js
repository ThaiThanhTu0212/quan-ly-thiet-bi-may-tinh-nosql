const colors = require('tailwindcss/colors');

function themedPalette(name, shades) {
  return Object.fromEntries(shades.map(shade => {
    const rgb = colors[name][shade].slice(1).match(/../g).map(hex => parseInt(hex, 16)).join(' ');
    return [shade, `rgb(var(--palette-${name}-${shade}, ${rgb}) / <alpha-value>)`];
  }));
}

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        slate: themedPalette('slate', [100, 200, 300, 400, 500, 600, 700, 800, 900, 950]),
        sky: themedPalette('sky', [100, 200, 300, 400, 500, 600, 800, 900, 950]),
        rose: themedPalette('rose', [300, 400, 800, 900, 950]),
        emerald: themedPalette('emerald', [300, 400, 800, 900, 950]),
        amber: themedPalette('amber', [200, 300, 400, 800, 900, 950]),
        brand: {
          50: '#f0f9ff',
          100: '#e0f2fe',
          500: '#0ea5e9',
          600: '#0284c7',
          700: '#0369a1',
          accent: '#6366f1',
          neon: '#10b981',
          danger: '#ef4444'
        }
      }
    },
  },
  plugins: [],
}
