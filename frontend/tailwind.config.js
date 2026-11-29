const c = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: c("ink"), panel: c("panel"), fg: c("fg"), dim: c("dim"), line: c("line"),
        // accent: links, the active page, primary buttons. sea, violet and sand are data colours;
        // danger and good only ever mean "needs attention" and "fine".
        accent: c("accent"), onaccent: c("on-accent"),
        sea: c("sea"), violet: c("violet"), sand: c("sand"),
        danger: c("danger"), good: c("good"),
      },
      // One radius scale with a hierarchy: panels 14px, controls 10px, small items 8px.
      borderRadius: {
        lg: "0.5rem",
        xl: "0.625rem",
        "2xl": "0.875rem",
      },
      fontFamily: {
        sans: ["Sora Variable", "Sora", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono Variable", "JetBrains Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
