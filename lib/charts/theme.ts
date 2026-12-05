/**
 * Chart colours come from the design tokens only (ADR 0017, 18 §4.3): `chart-1…5`, `profit`, `loss`, read from the CSS variables of
 * `app/globals.css` at draw time, so both themes follow. Nothing here is a colour of its own.
 */

export const CHART_TOKENS = [
  "chart-1",
  "chart-2",
  "chart-3",
  "chart-4",
  "chart-5",
  "profit",
  "loss",
  "border",
  "foreground",
  "muted-foreground",
  "background",
] as const;

export type ChartToken = (typeof CHART_TOKENS)[number];
export type ChartPalette = Record<ChartToken, string>;

/** The palette from a style reader (`getComputedStyle(element)` in the browser). An unset token is an error, not a guessed colour. */
export function readPalette(style: Pick<CSSStyleDeclaration, "getPropertyValue">): ChartPalette {
  const palette = {} as ChartPalette;
  for (const token of CHART_TOKENS) {
    const value = style.getPropertyValue(`--${token}`).trim();
    if (value === "") {
      throw new Error(`design token --${token} is not set`);
    }
    palette[token] = value;
  }
  return palette;
}

/** The attribution TradingView's licence asks for, wherever lightweight-charts draws (NOTICE, docs/opensource). */
export const TRADINGVIEW_ATTRIBUTION = {
  text: "Charts by TradingView",
  href: "https://www.tradingview.com/",
} as const;
