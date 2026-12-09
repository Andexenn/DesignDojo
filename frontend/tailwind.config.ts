import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    // Belt/agent palettes live in lib/dojo-constants.ts; without this glob their
    // dynamic class names (e.g. bg-slate-200 for the white belt) are purged.
    "./src/lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
        kanji: ["var(--font-kanji)", "Hiragino Sans", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      colors: {
        obsidian: "#080A0F",
        tatami: "#111622",
        elevated: "#161D2E",
        torii: "#EA580C",
        bamboo: "#10B981",
        katana: "#38BDF8",
        kumite: "#EF4444",
      },
      transitionTimingFunction: {
        dojo: "cubic-bezier(0.22, 1, 0.36, 1)",
      },
    },
  },
  plugins: [],
};

export default config;
