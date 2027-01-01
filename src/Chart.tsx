import { useEffect, useRef } from "react";
import { ColorType, createChart, CrosshairMode, IChartApi, UTCTimestamp } from "lightweight-charts";
import type { Candle } from "./api";

type Props = { candles: Candle[]; sma20: number | null };

export default function Chart({ candles, sma20 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    if (!host.current) return;
    const chart = createChart(host.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#101319" }, textColor: "#89909d" },
      grid: { vertLines: { color: "#1d222b" }, horzLines: { color: "#1d222b" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#252a34" },
      timeScale: { borderColor: "#252a34", timeVisible: true },
    });
    chartRef.current = chart;
    return () => {
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || candles.length === 0) return;
    const series = chart.addCandlestickSeries({
      upColor: "#40c990",
      downColor: "#f16d75",
      borderVisible: false,
      wickUpColor: "#40c990",
      wickDownColor: "#f16d75",
    });
    series.setData(candles.map((candle) => ({ ...candle, time: candle.time as UTCTimestamp })));
    const volumes = chart.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "",
      color: "#34404b",
      lastValueVisible: false,
      priceLineVisible: false,
    });
    chart.priceScale("").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    volumes.setData(candles.filter((candle): candle is Candle & { volume: number } => candle.volume !== null).map((candle) => ({
      time: candle.time as UTCTimestamp,
      value: candle.volume,
      color: candle.close >= candle.open ? "#254d43" : "#58343a",
    })));
    let movingAverage = null;
    if (sma20 !== null) {
      movingAverage = chart.addLineSeries({ color: "#65a9ed", lineWidth: 2, priceLineVisible: false });
      movingAverage.setData(candles.map((candle, index) => {
        const start = Math.max(0, index - 19);
        const window = candles.slice(start, index + 1);
        return { time: candle.time as UTCTimestamp, value: window.reduce((sum, item) => sum + item.close, 0) / window.length };
      }).slice(19));
    }
    chart.timeScale().fitContent();
    return () => {
      chart.removeSeries(series);
      chart.removeSeries(volumes);
      if (movingAverage) chart.removeSeries(movingAverage);
    };
  }, [candles, sma20]);

  return <div className="chart-host" ref={host} aria-label="Graphique en chandeliers et volumes" />;
}
