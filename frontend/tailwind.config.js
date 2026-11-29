/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        yf: {
          // Background layers — Yahoo uses near-black
          bg:        '#0d0d0f',
          surface:   '#1a1a1c',
          raised:    '#2c2c2e',
          border:    'rgba(255,255,255,0.08)',
          // Text
          text:      '#ffffff',
          secondary: '#aeaeb2',
          tertiary:  '#636366',
          // Brand
          purple:    '#6001d2',
          // Status (iOS)
          green:     '#34c759',
          orange:    '#ff9500',
          red:       '#ff3b30',
          blue:      '#0a84ff',
          // Position badge colors
          qb:   '#4a90e2',
          rb:   '#34c759',
          wr:   '#ff9500',
          te:   '#af52de',
          k:    '#8e8e93',
          def:  '#ff3b30',
        },
      },
      fontFamily: {
        // Yahoo Sans → fall back to SF Pro Display on iOS / Apple devices
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"SF Pro Display"',
          '"Helvetica Neue"',
          'Helvetica',
          'Arial',
          'sans-serif',
        ],
        // Barlow Condensed Bold — used for player name display, closest to Yahoo's condensed bold
        condensed: ['"Barlow Condensed"', 'Arial Narrow', 'sans-serif'],
      },
      borderRadius: {
        badge: '10px',
      },
    },
  },
  plugins: [],
}
