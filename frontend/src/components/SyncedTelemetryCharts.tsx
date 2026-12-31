import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import type { LapCompareResponse } from "../types/telemetry";

interface SyncedTelemetryChartsProps {
  data: LapCompareResponse;
  labelA: string;
  labelB: string;
  resetCounter: number;
  highlightRange?: [number, number] | null;
}

const SYNC_KEY = "f1-lap-analysis-sync";

function buildBaseAxes(unitY: string): uPlot.Axis[] {
  return [
    {
      stroke: "#8b98b0",
      grid: { stroke: "rgba(148,163,184,0.12)", width: 1 },
      ticks: { stroke: "rgba(148,163,184,0.2)", width: 1 },
      values: (_u, vals) => vals.map((v) => `${Math.round(v)}m`),
    },
    {
      stroke: "#8b98b0",
      grid: { stroke: "rgba(148,163,184,0.12)", width: 1 },
      ticks: { stroke: "rgba(148,163,184,0.2)", width: 1 },
      size: 56,
      values: (_u, vals) => vals.map((v) => (unitY ? `${v}${unitY}` : String(v))),
    },
  ];
}

export function SyncedTelemetryCharts({
  data,
  labelA,
  labelB,
  resetCounter,
  highlightRange,
}: SyncedTelemetryChartsProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const deltaRef = useRef<HTMLDivElement | null>(null);
  const speedRef = useRef<HTMLDivElement | null>(null);
  const pedalsRef = useRef<HTMLDivElement | null>(null);
  const gearRef = useRef<HTMLDivElement | null>(null);
  const steerRef = useRef<HTMLDivElement | null>(null);
  const plotsRef = useRef<uPlot[]>([]);

  useEffect(() => {
    const container = containerRef.current;
    if (
      !container ||
      !deltaRef.current ||
      !speedRef.current ||
      !pedalsRef.current ||
      !gearRef.current ||
      !steerRef.current ||
      data.distances.length === 0
    ) {
      return;
    }

    const sync = uPlot.sync(SYNC_KEY);
    const computePlotWidth = (stackEl: HTMLElement, panelEl: HTMLElement): number => {
      const cs = window.getComputedStyle(panelEl);
      const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
      const borderX =
        (parseFloat(cs.borderLeftWidth) || 0) + (parseFloat(cs.borderRightWidth) || 0);
      const panelInner = panelEl.clientWidth - padX;
      const stackInner = stackEl.clientWidth - padX - borderX;
      const avail = Math.min(panelInner, stackInner) - 2;
      return Math.max(280, Math.floor(avail));
    };
    const width = computePlotWidth(container, deltaRef.current);
    const minD = data.distances[0];
    const maxD = data.distances[data.distances.length - 1];

    const sharedCursor: uPlot.Cursor = {
      sync: {
        key: sync.key,
        setSeries: true,
        scales: ["x", null],
      },
      drag: {
        x: true,
        y: false,
        setScale: true,
      },
    };

    const sharedScales: uPlot.Scales = {
      x: {
        time: false,
        min: minD,
        max: maxD,
      },
    };

    const stepped = uPlot.paths.stepped ? uPlot.paths.stepped({ align: 1 }) : undefined;

    const zeroLine = data.distances.map(() => 0);

    const deltaPlot = new uPlot(
      {
        title: "Delta Waktu (B − A, detik; negatif = B lebih cepat)",
        width,
        height: 150,
        cursor: sharedCursor,
        scales: sharedScales,
        axes: buildBaseAxes("s"),
        series: [
          { label: "Jarak (m)" },
          {
            label: "0.000s",
            stroke: "rgba(148,163,184,0.4)",
            width: 1,
            dash: [4, 4],
            points: { show: false },
          },
          {
            label: "Delta (B-A)",
            stroke: "#f97316",
            width: 2,
            fill: "rgba(249, 115, 22, 0.12)",
            points: { show: false },
          },
        ],
      },
      [data.distances, zeroLine, data.delta_s],
      deltaRef.current
    );

    const speedPlot = new uPlot(
      {
        title: "Kecepatan (km/h)",
        width,
        height: 185,
        cursor: sharedCursor,
        scales: sharedScales,
        axes: buildBaseAxes(""),
        series: [
          { label: "Jarak (m)" },
          {
            label: `A: ${labelA}`,
            stroke: "#38bdf8",
            width: 2,
            dash: [6, 3],
            points: { show: false },
          },
          {
            label: `B: ${labelB}`,
            stroke: "#ef4444",
            width: 2,
            points: { show: false },
          },
        ],
      },
      [data.distances, data.a.speed, data.b.speed],
      speedRef.current
    );

    const pedalsPlot = new uPlot(
      {
        title: "Throttle & Brake (%)",
        width,
        height: 165,
        cursor: sharedCursor,
        scales: {
          ...sharedScales,
          y: { range: [0, 105] },
        },
        axes: buildBaseAxes("%"),
        series: [
          { label: "Jarak (m)" },
          {
            label: "Throttle A",
            stroke: "rgba(34, 197, 94, 0.65)",
            width: 1.5,
            dash: [5, 3],
            points: { show: false },
          },
          {
            label: "Throttle B",
            stroke: "#22c55e",
            width: 2,
            points: { show: false },
          },
          {
            label: "Brake A",
            stroke: "rgba(239, 68, 68, 0.65)",
            width: 1.5,
            dash: [5, 3],
            points: { show: false },
          },
          {
            label: "Brake B",
            stroke: "#ef4444",
            width: 2,
            points: { show: false },
          },
        ],
      },
      [
        data.distances,
        data.a.throttle.map((v) => Math.round(v * 1000) / 10),
        data.b.throttle.map((v) => Math.round(v * 1000) / 10),
        data.a.brake.map((v) => Math.round(v * 1000) / 10),
        data.b.brake.map((v) => Math.round(v * 1000) / 10),
      ],
      pedalsRef.current
    );

    const gearPlot = new uPlot(
      {
        title: "Gear",
        width,
        height: 135,
        cursor: sharedCursor,
        scales: {
          ...sharedScales,
          y: { range: [-1, 8.5] },
        },
        axes: buildBaseAxes(""),
        series: [
          { label: "Jarak (m)" },
          {
            label: "Gear A",
            stroke: "#38bdf8",
            width: 1.5,
            dash: [5, 3],
            paths: stepped,
            points: { show: false },
          },
          {
            label: "Gear B",
            stroke: "#eab308",
            width: 2,
            paths: stepped,
            points: { show: false },
          },
        ],
      },
      [data.distances, data.a.gear, data.b.gear],
      gearRef.current
    );

    const steerPlot = new uPlot(
      {
        title: "Steer (-1 kiri .. +1 kanan)",
        width,
        height: 140,
        cursor: sharedCursor,
        scales: {
          ...sharedScales,
          y: { range: [-1.05, 1.05] },
        },
        axes: buildBaseAxes(""),
        series: [
          { label: "Jarak (m)" },
          {
            label: "Steer A",
            stroke: "#38bdf8",
            width: 1.5,
            dash: [5, 3],
            points: { show: false },
          },
          {
            label: "Steer B",
            stroke: "#a855f7",
            width: 2,
            points: { show: false },
          },
        ],
      },
      [data.distances, data.a.steer, data.b.steer],
      steerRef.current
    );

    const plots = [deltaPlot, speedPlot, pedalsPlot, gearPlot, steerPlot];
    plotsRef.current = plots;
    plots.forEach((p) => sync.sub(p));

    let lastWidth = width;
    const observer = new ResizeObserver(() => {
      if (!deltaRef.current) return;
      const nextW = computePlotWidth(container, deltaRef.current);
      if (Math.abs(nextW - lastWidth) < 2) return;
      lastWidth = nextW;
      for (const p of plots) {
        p.setSize({ width: nextW, height: p.height });
      }
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      plots.forEach((p) => {
        sync.unsub(p);
        p.destroy();
      });
      plotsRef.current = [];
    };
  }, [data, labelA, labelB]);

  useEffect(() => {
    if (data.distances.length === 0 || plotsRef.current.length === 0) return;
    const minD = data.distances[0];
    const maxD = data.distances[data.distances.length - 1];
    for (const p of plotsRef.current) {
      p.setScale("x", { min: minD, max: maxD });
    }
  }, [resetCounter, data.distances]);

  useEffect(() => {
    if (!highlightRange || plotsRef.current.length === 0) return;
    const [s, e] = highlightRange;
    const pad = Math.max(40, (e - s) * 0.5);
    const minD = Math.max(data.distances[0] ?? 0, s - pad);
    const maxD = Math.min(data.distances[data.distances.length - 1] ?? e, e + pad);
    for (const p of plotsRef.current) {
      p.setScale("x", { min: minD, max: maxD });
    }
  }, [highlightRange, data.distances]);

  return (
    <div ref={containerRef} className="uplot-stack">
      <div className="uplot-panel" ref={deltaRef} />
      <div className="uplot-panel" ref={speedRef} />
      <div className="uplot-panel" ref={pedalsRef} />
      <div className="uplot-panel" ref={gearRef} />
      <div className="uplot-panel" ref={steerRef} />
    </div>
  );
}
