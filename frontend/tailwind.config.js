/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          50: "#eff4fb",
          100: "#dce7f6",
          200: "#b8ceec",
          300: "#85abdf",
          400: "#4b81cc",
          500: "#2860b3",
          600: "#1d4a91",
          700: "#173b75",
          800: "#132f5e",
          900: "#0f2447",
          950: "#091730"
        }
      }
    }
  },
  plugins: []
};
