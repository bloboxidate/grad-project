/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      keyframes: {
        'quiz-card-in': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'option-pop': {
          '0%': { transform: 'scale(0.98)' },
          '50%': { transform: 'scale(1.02)' },
          '100%': { transform: 'scale(1)' },
        },
      },
      animation: {
        'quiz-card-in': 'quiz-card-in 0.3s ease-out forwards',
        'option-pop': 'option-pop 0.25s ease-out',
      },
    },
  },
  plugins: [],
}

