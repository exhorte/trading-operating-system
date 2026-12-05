"use client";

import { useEffect, useRef } from "react";
import { readPalette } from "@/lib/charts/theme";
import { TradingViewAttribution } from "./tradingview-attribution";

/** One bar, time in seconds since the epoch (UTC), as lightweight-charts takes it. */
export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

/** A level drawn across the chart: an entry, a stop, a target. */
export interface Level {
  price: number;
  label: string;
  tone: "profit" | "loss" | "chart-1" | "chart-5";
}

/**
 * Prices over time (18 §4.3: lightweight-charts for everything that is a price in time), with its levels and the TradingView mention,
 * always visible under it. The library is loaded only in the browser, when the chart is drawn: the core's pages that do not draw a
 * chart do not carry it.
 */
export function CandlesChart({ candles, levels = [], height = 320 }: { candles: Candle[]; levels?: Level[]; height?: number }) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = container.current;
    if (element === null) {
      return;
    }
    let disposed = false;
    let remove: (() => void) | undefined;
    void import("lightweight-charts").then(({ createChart, CandlestickSeries }) => {
      if (disposed) {
        return;
      }
      const palette = readPalette(getComputedStyle(element));
      const chart = createChart(element, {
        height,
        autoSize: true,
        layout: {
          background: { color: palette.background },
          textColor: palette["muted-foreground"],
          attributionLogo: true,
        },
        grid: { vertLines: { color: palette.border }, horzLines: { color: palette.border } },
        timeScale: { timeVisible: true, secondsVisible: false },
      });
      const series = chart.addSeries(CandlestickSeries, {
        upColor: palette.profit,
        downColor: palette.loss,
        borderUpColor: palette.profit,
        borderDownColor: palette.loss,
        wickUpColor: palette.profit,
        wickDownColor: palette.loss,
      });
      series.setData(candles.map((c) => ({ ...c, time: c.time as never })));
      for (const level of levels) {
        series.createPriceLine({ price: level.price, color: palette[level.tone], lineWidth: 1, title: level.label });
      }
      chart.timeScale().fitContent();
      remove = () => chart.remove();
    });
    return () => {
      disposed = true;
      remove?.();
    };
  }, [candles, levels, height]);

  return (
    <figure className="flex flex-col gap-1">
      <div ref={container} style={{ height }} />
      <TradingViewAttribution />
    </figure>
  );
}
