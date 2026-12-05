import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CHART_TOKENS, readPalette } from "./theme";

describe("chart colours", () => {
  it("come from tokens that both themes of globals.css define", () => {
    const css = readFileSync(new URL("../../app/globals.css", import.meta.url), "utf8");
    const light = css.slice(css.indexOf(":root"), css.indexOf("}", css.indexOf(":root")));
    const dark = css.slice(css.indexOf(".dark"), css.indexOf("}", css.indexOf(".dark")));
    for (const token of CHART_TOKENS) {
      expect(light, `--${token} in :root`).toContain(`--${token}:`);
      const aliased = new RegExp(`--${token}:\\s*var\\(`).test(light); // profit → success: follows the theme by itself
      if (!aliased) {
        expect(dark, `--${token} in .dark`).toContain(`--${token}:`);
      }
    }
  });

  it("refuses to guess a colour for a token that is not set", () => {
    const style = { getPropertyValue: (name: string) => (name === "--chart-3" ? "" : "#000") };
    expect(() => readPalette(style)).toThrow("--chart-3");
  });
});
