/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        papi: {
          50: "#E8FFF4",
          100: "#C6FFE4",
          200: "#8FF7C8",
          300: "#4FE7A6",
          400: "#22D489",
          500: "#00C46A",
          600: "#00A257",
          700: "#007C44",
          800: "#006137",
          900: "#004D2D",
        },
        ink: {
          900: "#050B08",
          800: "#08120D",
          700: "#0B1712",
          600: "#101F19",
          500: "#16291F",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 30px 80px -30px rgba(0,0,0,.9), 0 0 0 1px rgba(255,255,255,.05)",
        glow: "0 0 0 1px rgba(0,196,106,.35), 0 20px 60px -20px rgba(0,196,106,.45)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(10px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        shake: {
          "0%,100%": { transform: "translateX(0)" },
          "20%": { transform: "translateX(-5px)" },
          "40%": { transform: "translateX(5px)" },
          "60%": { transform: "translateX(-3px)" },
          "80%": { transform: "translateX(3px)" },
        },
        shimmer: {
          "0%": { transform: "translateX(-100%)" },
          "100%": { transform: "translateX(100%)" },
        },
        drift: {
          "0%,100%": { transform: "translate3d(0,0,0)" },
          "50%": { transform: "translate3d(0,-18px,0)" },
        },
      },
      animation: {
        "fade-up": "fade-up .5s cubic-bezier(.2,.8,.2,1) both",
        shake: "shake .4s ease-in-out",
        shimmer: "shimmer 1.4s linear infinite",
        drift: "drift 9s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
