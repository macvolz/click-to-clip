import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#09090B",
          900: "#0E0E11",
          850: "#131316",
          800: "#18181C",
          700: "#1F1F24",
          600: "#2A2A31",
          500: "#3A3A43",
          400: "#55555F",
          300: "#71717C",
          200: "#9B9BA5",
          100: "#C9C9D1",
        },
        accent: {
          DEFAULT: "#6D5BFF",
          hover: "#7E6FFF",
          soft: "rgba(109, 91, 255, 0.12)",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "pulse-soft": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.45" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-400px 0" },
          "100%": { backgroundPosition: "400px 0" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.4s ease-out both",
        "pulse-soft": "pulse-soft 1.6s ease-in-out infinite",
        shimmer: "shimmer 1.4s linear infinite",
      },
      boxShadow: {
        card: "0 1px 0 0 rgba(255,255,255,0.04) inset, 0 8px 24px -12px rgba(0,0,0,0.5)",
        glow: "0 0 40px -8px rgba(109, 91, 255, 0.35)",
      },
    },
  },
  plugins: [],
};

export default config;
