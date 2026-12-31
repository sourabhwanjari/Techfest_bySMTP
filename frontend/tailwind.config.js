/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        // Crisp white & royal-blue professional institutional theme
        // matching the TGPCET certificate design!
        bg: "#F8FAFC",
        surface: "#FFFFFF",
        border: "#E2E8F0",
        accent: {
          DEFAULT: "#0F3D6E",
          hover: "#0A2B50",
          bright: "#1D6FA5",
          soft: "#EFF6FF",
        },
        brandMaroon: "#9B2C2C",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};
