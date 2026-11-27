/** @type {import('tailwindcss').Config} */
const v = (n) => `rgb(var(--${n}) / <alpha-value>)`;
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Inter Variable"', "Inter", "Segoe UI", "system-ui", "sans-serif"] },
      colors: {
        bg: v("bg"), panel: v("panel"), raised: v("raised"), line: v("line"),
        fg: v("fg"), muted: v("muted"), faint: v("faint"),
        accent: v("accent"), ok: v("ok"), warn: v("warn"), bad: v("bad"), inv: v("inv"), invfg: v("invfg"),
      },
      borderRadius: { xl2: "14px" },
      keyframes: {
        fadein: { from: { opacity: 0, transform: "translateY(4px)" }, to: { opacity: 1, transform: "none" } },
        indet: { "0%": { transform: "translateX(-100%)" }, "100%": { transform: "translateX(250%)" } },
        pulseDot: { "0%,100%": { opacity: 1 }, "50%": { opacity: 0.35 } },
      },
      animation: {
        fadein: "fadein .22s ease-out both",
        indet: "indet 1.4s ease-in-out infinite",
        pulseDot: "pulseDot 1.6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
