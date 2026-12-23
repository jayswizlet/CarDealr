import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#111214",
        soft: "#565b63", // secondary text
        rule: "#d5d8dc",
        marker: "#ffe500", // windshield marker: only ever used for savings
      },
      fontFamily: {
        sans: ["var(--font-body)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Arial Narrow", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
