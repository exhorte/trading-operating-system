"use client";

import { useEffect, useRef } from "react";
import { readPalette } from "@/lib/charts/theme";

/** One point of an equity curve: ISO time, equity in the account's currency, drawdown in percent (≤ 0). */
export interface EquityPoint {
  time: string;
  equity: number;
  drawdownPercent: number;
}

/**
 * An equity curve and its drawdown, one above the other (ECharts, modular — `echarts-core.ts`). Colours by tokens: the curve
 * `chart-1`, the drawdown `loss`. A measure of the past, not a forecast: the screen that shows it says so (18 §1, principle 7).
 */
export function EquityChart({ points, currency, height = 280 }: { points: EquityPoint[]; currency: string; height?: number }) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = container.current;
    if (element === null) {
      return;
    }
    let disposed = false;
    let dispose: (() => void) | undefined;
    void import("./echarts-core").then(({ echarts }) => {
      if (disposed) {
        return;
      }
      const palette = readPalette(getComputedStyle(element));
      const chart = echarts.init(element, undefined, { renderer: "canvas" });
      chart.setOption({
        animation: false,
        textStyle: { color: palette["muted-foreground"] },
        tooltip: { trigger: "axis" },
        grid: [
          { left: 56, right: 16, top: 16, height: "58%" },
          { left: 56, right: 16, top: "74%", bottom: 24 },
        ],
        xAxis: [
          { type: "time", gridIndex: 0, axisLabel: { show: false }, axisLine: { lineStyle: { color: palette.border } } },
          { type: "time", gridIndex: 1, axisLine: { lineStyle: { color: palette.border } } },
        ],
        yAxis: [
          { type: "value", gridIndex: 0, scale: true, name: currency, splitLine: { lineStyle: { color: palette.border } } },
          { type: "value", gridIndex: 1, max: 0, name: "%", splitLine: { lineStyle: { color: palette.border } } },
        ],
        series: [
          {
            name: "Équité",
            type: "line",
            showSymbol: false,
            xAxisIndex: 0,
            yAxisIndex: 0,
            lineStyle: { color: palette["chart-1"], width: 1.5 },
            itemStyle: { color: palette["chart-1"] },
            data: points.map((p) => [p.time, p.equity]),
          },
          {
            name: "Drawdown",
            type: "line",
            showSymbol: false,
            xAxisIndex: 1,
            yAxisIndex: 1,
            lineStyle: { color: palette.loss, width: 1 },
            itemStyle: { color: palette.loss },
            areaStyle: { color: palette.loss, opacity: 0.15 },
            data: points.map((p) => [p.time, p.drawdownPercent]),
          },
        ],
      });
      const resize = () => chart.resize();
      window.addEventListener("resize", resize);
      dispose = () => {
        window.removeEventListener("resize", resize);
        chart.dispose();
      };
    });
    return () => {
      disposed = true;
      dispose?.();
    };
  }, [points, currency]);

  return <div ref={container} style={{ height }} role="img" aria-label={`Courbe d'équité et drawdown (${currency})`} />;
}
