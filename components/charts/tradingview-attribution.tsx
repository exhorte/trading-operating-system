import { TRADINGVIEW_ATTRIBUTION } from "@/lib/charts/theme";

/** The visible « Charts by TradingView » mention and link, under every lightweight-charts chart (licence NOTICE, 18 §4.2). */
export function TradingViewAttribution() {
  return (
    <p className="text-right text-[0.6875rem] text-muted-foreground" data-testid="tradingview-attribution">
      <a href={TRADINGVIEW_ATTRIBUTION.href} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline">
        {TRADINGVIEW_ATTRIBUTION.text}
      </a>
    </p>
  );
}
