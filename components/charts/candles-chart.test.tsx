// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CandlesChart } from "./candles-chart";

const created: { options: Record<string, unknown> }[] = [];

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  createChart: (_element: HTMLElement, options: Record<string, unknown>) => {
    created.push({ options });
    return {
      addSeries: () => ({ setData: vi.fn(), createPriceLine: vi.fn() }),
      timeScale: () => ({ fitContent: vi.fn() }),
      remove: vi.fn(),
    };
  },
}));

vi.mock("@/lib/charts/theme", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/charts/theme")>();
  return { ...actual, readPalette: () => Object.fromEntries(actual.CHART_TOKENS.map((t) => [t, "#000000"])) };
});

afterEach(cleanup);

describe("the price chart (18 §4.2)", () => {
  it("always carries the visible TradingView mention and link, and keeps the library's own logo", async () => {
    await act(async () => {
      render(<CandlesChart candles={[{ time: 1, open: 1, high: 2, low: 0.5, close: 1.5 }]} />);
    });
    const mention = screen.getByTestId("tradingview-attribution");
    expect(mention.textContent).toBe("Charts by TradingView");
    expect(mention.querySelector("a")?.getAttribute("href")).toBe("https://www.tradingview.com/");
    await vi.waitFor(() => expect(created.length).toBe(1));
    expect((created[0].options.layout as { attributionLogo: boolean }).attributionLogo).toBe(true);
  });
});
