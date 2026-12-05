/**
 * ECharts, imported piece by piece (18 §4.2): only the series and components the cockpit draws, never the whole library. A chart that
 * needs another series adds it here, in this one place.
 */

import { LineChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, CanvasRenderer]);

export { echarts };
