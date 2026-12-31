import { useMemo, useState } from "react";
import type { MiniSector } from "../types/telemetry";
import { formatDelta } from "../utils/format";
import { u } from "../utils/bahasa";

interface MiniSectorTrackMapProps {
  miniSectors: MiniSector[];
  onSelectRange?: (range: [number, number]) => void;
}

function sectorColor(status: MiniSector["status"]): string {
  if (status === "faster") return "#22c55e";
  if (status === "slower") return "#ef4444";
  return "#64748b";
}

export function MiniSectorTrackMap({
  miniSectors,
  onSelectRange,
}: MiniSectorTrackMapProps) {
  const [hovered, setHovered] = useState<MiniSector | null>(null);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);

  const bounds = useMemo(() => {
    const pts: [number, number][] = [];
    for (const ms of miniSectors) {
      for (const [x, z] of ms.points) {
        if (Number.isFinite(x) && Number.isFinite(z)) pts.push([x, z]);
      }
    }
    if (pts.length === 0) return null;
    let minX = pts[0][0];
    let maxX = pts[0][0];
    let minZ = pts[0][1];
    let maxZ = pts[0][1];
    for (const [x, z] of pts) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (z < minZ) minZ = z;
      if (z > maxZ) maxZ = z;
    }
    const padX = Math.max(40, (maxX - minX) * 0.12);
    const padZ = Math.max(40, (maxZ - minZ) * 0.12);
    return {
      minX: minX - padX,
      maxX: maxX + padX,
      minZ: minZ - padZ,
      maxZ: maxZ + padZ,
    };
  }, [miniSectors]);

  const counts = useMemo(() => {
    let faster = 0;
    let slower = 0;
    let neutral = 0;
    for (const ms of miniSectors) {
      if (ms.status === "faster") faster += 1;
      else if (ms.status === "slower") slower += 1;
      else neutral += 1;
    }
    return { faster, slower, neutral };
  }, [miniSectors]);

  if (!bounds || miniSectors.length === 0) {
    return <p className="muted">{u("lama.mini.kosong", "Data koordinat lintasan tidak tersedia untuk mini-sektor.")}</p>;
  }

  const width = Math.max(10, bounds.maxX - bounds.minX);
  const height = Math.max(10, bounds.maxZ - bounds.minZ);
  const scaleRef = Math.max(width, height);
  const baseStroke = Math.max(6, scaleRef * 0.016);
  const startPt = miniSectors[0].points[0];

  const activeSector =
    hovered ?? miniSectors.find((m) => m.index === selectedIdx) ?? null;

  return (
    <div>
      <div className="minisector-legend">
        <span>
          <i className="legend-swatch" style={{ background: "#22c55e" }} />{u("lama.mini.cepat", "B lebih cepat (")}
          {counts.faster})
        </span>
        <span>
          <i className="legend-swatch" style={{ background: "#ef4444" }} />{u("lama.mini.lambat", "B lebih lambat (")}
          {counts.slower})
        </span>
        <span>
          <i className="legend-swatch" style={{ background: "#64748b" }} />{u("lama.mini.netral", "Netral (")}
          {counts.neutral})
        </span>
      </div>

      <svg
        viewBox={`${bounds.minX} ${bounds.minZ} ${width} ${height}`}
        style={{
          width: "100%",
          height: 290,
          background: "var(--bg-elevated)",
          borderRadius: 8,
          border: "1px solid var(--border)",
        }}
        aria-label={u("lama.mini.aria", "Peta Lintasan Mini-Sektor")}
      >
        {miniSectors.map((ms) => {
          const ptsStr = ms.points.map(([x, z]) => `${x},${z}`).join(" ");
          const isActive =
            hovered?.index === ms.index || selectedIdx === ms.index;
          return (
            <polyline
              key={ms.index}
              points={ptsStr}
              fill="none"
              stroke={sectorColor(ms.status)}
              strokeWidth={isActive ? baseStroke * 1.6 : baseStroke}
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity={hovered && hovered.index !== ms.index ? 0.55 : 0.95}
              style={{ cursor: "pointer" }}
              onMouseEnter={() => setHovered(ms)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => {
                setSelectedIdx(ms.index);
                onSelectRange?.([ms.start_m, ms.end_m]);
              }}
            >
              <title>{`MS #${ms.index} (${ms.start_m}–${ms.end_m} m): ${formatDelta(ms.delta_s)}`}</title>
            </polyline>
          );
        })}

        {startPt && (
          <g>
            <circle
              cx={startPt[0]}
              cy={startPt[1]}
              r={baseStroke * 0.95}
              fill="#ffffff"
              stroke="#0b0e14"
              strokeWidth={baseStroke * 0.3}
            />
            <text
              x={startPt[0]}
              y={startPt[1] - baseStroke * 1.4}
              fill="#ffffff"
              fontSize={baseStroke * 1.5}
              fontWeight="bold"
              textAnchor="middle"
            >
              S/F
            </text>
          </g>
        )}
      </svg>

      <div className="minisector-status muted">
        {activeSector ? (
          <span>
            <strong>MS #{activeSector.index}</strong> ({activeSector.start_m}–
            {activeSector.end_m} m) · Δ{" "}
            <strong
              style={{
                color:
                  activeSector.status === "faster"
                    ? "var(--green)"
                    : activeSector.status === "slower"
                    ? "var(--red)"
                    : "var(--text)",
              }}
            >
              {formatDelta(activeSector.delta_s)}
            </strong>{" "}
            (A {activeSector.time_a_s.toFixed(3)}s vs B {activeSector.time_b_s.toFixed(3)}{u("lama.mini.klik", "s) · Klik untuk zoom grafik")}
          </span>
        ) : (
          <span>{u("lama.mini.petunjuk", "Arahkan kursor atau klik segmen lintasan untuk men-zoom grafik ke mini-sektor.")}</span>
        )}
      </div>
    </div>
  );
}
