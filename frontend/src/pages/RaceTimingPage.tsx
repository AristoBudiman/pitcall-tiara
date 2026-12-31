import type {
  CarRowPayload,
  EventPayload,
  FinalClassificationItem,
  LapPositionsPayload,
} from "../types/telemetry";
import {
  formatGap,
  formatLapTime,
  formatSessionClock,
  tyreCompoundColor,
  tyreCompoundShort,
} from "../utils/format";
import { driverShortCode, getTeamColor } from "../utils/teams";

interface RaceTimingPageProps {
  cars: CarRowPayload[];
  trackOutline: [number, number][];
  events: EventPayload[];
  lapPositions?: LapPositionsPayload | null;
  finalClassification?: FinalClassificationItem[];
}

function buildTrackBounds(
  outline: [number, number][],
  cars: CarRowPayload[]
): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
  const pts: [number, number][] = [];
  for (const [x, z] of outline) {
    if (Number.isFinite(x) && Number.isFinite(z)) pts.push([x, z]);
  }
  for (const c of cars) {
    if ((c.x !== 0 || c.z !== 0) && Number.isFinite(c.x) && Number.isFinite(c.z)) {
      pts.push([c.x, c.z]);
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
  const padX = Math.max(40, (maxX - minX) * 0.1);
  const padZ = Math.max(40, (maxZ - minZ) * 0.1);
  return {
    minX: minX - padX,
    maxX: maxX + padX,
    minZ: minZ - padZ,
    maxZ: maxZ + padZ,
  };
}

export function RaceTimingPage({
  cars,
  trackOutline,
  events,
  lapPositions,
  finalClassification = [],
}: RaceTimingPageProps) {
  const bounds = buildTrackBounds(trackOutline, cars);
  const viewBox = bounds
    ? `${bounds.minX} ${bounds.minZ} ${Math.max(10, bounds.maxX - bounds.minX)} ${Math.max(
        10,
        bounds.maxZ - bounds.minZ
      )}`
    : "-100 -100 200 200";
  const scaleRef = bounds
    ? Math.max(bounds.maxX - bounds.minX, bounds.maxZ - bounds.minZ)
    : 200;
  const strokeW = Math.max(4, scaleRef * 0.012);
  const dotR = Math.max(6, scaleRef * 0.015);
  const teammateR = dotR * 1.22;
  const playerR = dotR * 1.5;
  const labelSize = Math.max(10, dotR * 1.25);

  const outlinePoints = trackOutline.map(([x, z]) => `${x},${z}`).join(" ");
  const playerCar = cars.find((c) => c.is_player);
  const playerTeamId = playerCar ? playerCar.team_id : 255;

  const isTeammateCar = (car: CarRowPayload): boolean => {
    if (car.is_player) return false;
    if (typeof car.is_teammate === "boolean") return car.is_teammate;
    return playerTeamId !== 255 && playerTeamId !== 65535 && car.team_id === playerTeamId;
  };

  // Urutkan render: mobil lain dulu, lalu teammate, lalu pemain paling atas agar tidak tertutup
  const orderedMapCars = [...cars].sort((a, b) => {
    const rank = (c: CarRowPayload) => (c.is_player ? 2 : isTeammateCar(c) ? 1 : 0);
    return rank(a) - rank(b);
  });

  return (
    <div className="panel-grid">
      <div className="grid-2" style={{ gridTemplateColumns: "minmax(460px, 1.6fr) minmax(320px, 1fr)" }}>
        <section className="card">
          <h2>Timing Tower ({cars.length} Mobil)</h2>
          {cars.length === 0 ? (
            <p className="muted">Belum ada data mobil aktif.</p>
          ) : (
            <div className="table-wrap">
              <table className="timing-table">
                <thead>
                  <tr>
                    <th>Pos</th>
                    <th>Driver</th>
                    <th>Gap</th>
                    <th>Int</th>
                    <th>Last Lap</th>
                    <th>Current</th>
                    <th>Tyre</th>
                    <th>Pit</th>
                    <th>Pen</th>
                    <th>DRS</th>
                  </tr>
                </thead>
                <tbody>
                  {cars.map((car) => {
                    const compColor = tyreCompoundColor(car.tyre_compound);
                    const compShort = tyreCompoundShort(car.tyre_compound_name);
                    const teamColor = getTeamColor(car.team_id, car.team_color);
                    const teammate = isTeammateCar(car);
                    return (
                      <tr key={car.car_index} className={car.is_player ? "player-row" : ""}>
                        <td style={{ fontWeight: 800 }}>P{car.position}</td>
                        <td style={{ fontWeight: car.is_player ? 800 : teammate ? 700 : 500 }}>
                          <span
                            style={{
                              display: "inline-block",
                              width: 4,
                              height: 12,
                              borderRadius: 2,
                              background: teamColor,
                              marginRight: 7,
                              verticalAlign: "middle",
                            }}
                          />
                          {car.driver_name}
                          {car.is_player ? " ★" : teammate ? " (TM)" : ""}
                        </td>
                        <td>{formatGap(car.gap_leader_ms, car.position)}</td>
                        <td className="muted">
                          {car.position === 1 ? "-" : formatGap(car.gap_front_ms, car.position)}
                        </td>
                        <td>{formatLapTime(car.last_lap_ms)}</td>
                        <td>{formatLapTime(car.current_lap_ms)}</td>
                        <td>
                          <span className="tyre-badge" style={{ color: compColor }}>
                            {compShort}
                          </span>
                          <span className="muted">{car.tyre_age_laps}L</span>
                        </td>
                        <td>
                          {car.pit_status > 0 ? (
                            <span style={{ color: "var(--yellow)", fontWeight: 700 }}>
                              IN PIT ({car.num_pit_stops})
                            </span>
                          ) : (
                            <span className="muted">{car.num_pit_stops}</span>
                          )}
                        </td>
                        <td>
                          {car.penalties_s > 0 ? (
                            <span className="crit-text">+{car.penalties_s}s</span>
                          ) : car.warnings > 0 ? (
                            <span className="warn-text">{car.warnings}W</span>
                          ) : (
                            <span className="muted">-</span>
                          )}
                        </td>
                        <td>
                          {car.drs ? (
                            <span style={{ color: "var(--green)", fontWeight: 700 }}>ON</span>
                          ) : (
                            <span className="muted">-</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <div className="panel-grid">
          <section className="card">
            <h2>Peta Lintasan (Motion)</h2>
            {!bounds ? (
              <p className="muted">Menunggu koordinat Motion...</p>
            ) : (
              <svg
                viewBox={viewBox}
                style={{
                  width: "100%",
                  height: 290,
                  background: "var(--bg-elevated)",
                  borderRadius: 8,
                  border: "1px solid var(--border)",
                }}
                aria-label="Peta Lintasan"
              >
                {trackOutline.length > 2 && (
                  <polygon
                    points={outlinePoints}
                    fill="none"
                    stroke="#334155"
                    strokeWidth={strokeW}
                    strokeLinejoin="round"
                  />
                )}
                {orderedMapCars.map((car) => {
                  const teamColor = getTeamColor(car.team_id, car.team_color);
                  const teammate = isTeammateCar(car);
                  const shortCode = car.driver_short || driverShortCode(car.driver_name, car.car_index);
                  const r = car.is_player ? playerR : teammate ? teammateR : dotR;
                  return (
                    <g key={car.car_index}>
                      {car.is_player && (
                        <circle
                          cx={car.x}
                          cy={car.z}
                          r={playerR * 1.38}
                          fill="none"
                          stroke="#ffffff"
                          strokeWidth={strokeW * 0.25}
                          opacity={0.7}
                        />
                      )}
                      {teammate && (
                        <circle
                          cx={car.x}
                          cy={car.z}
                          r={teammateR * 1.42}
                          fill="none"
                          stroke="#facc15"
                          strokeWidth={strokeW * 0.28}
                          strokeDasharray={`${strokeW * 0.8} ${strokeW * 0.5}`}
                        />
                      )}
                      <circle
                        cx={car.x}
                        cy={car.z}
                        r={r}
                        fill={teamColor}
                        stroke={car.is_player ? "#ffffff" : teammate ? "#facc15" : "#0b0e14"}
                        strokeWidth={car.is_player ? strokeW * 0.45 : teammate ? strokeW * 0.35 : strokeW * 0.25}
                      />
                      <text
                        x={car.x}
                        y={car.z - r * 1.35}
                        fill={car.is_player ? "#ffffff" : teammate ? "#fde047" : "#e2e8f0"}
                        stroke="#0b0e14"
                        strokeWidth={strokeW * 0.35}
                        paintOrder="stroke"
                        fontSize={car.is_player ? labelSize * 1.2 : labelSize}
                        fontWeight={car.is_player || teammate ? "bold" : "600"}
                        textAnchor="middle"
                      >
                        {shortCode}
                      </text>
                    </g>
                  );
                })}
              </svg>
            )}
            <div
              className="muted"
              style={{
                display: "flex",
                gap: 12,
                flexWrap: "wrap",
                fontSize: 11,
                marginTop: 6,
              }}
            >
              <span>● Warna titik = Tim</span>
              <span style={{ color: "#ffffff" }}>◉ Outline putih = Kamu</span>
              <span style={{ color: "#fde047" }}>◌ Ring kuning = Teammate</span>
            </div>
          </section>

          <section className="card">
            <h2>Log Event ({events.length})</h2>
            {events.length === 0 ? (
              <p className="muted">Belum ada event tercatat di sesi ini.</p>
            ) : (
              <div className="event-list">
                {events.map((ev, idx) => (
                  <div key={`${ev.frame_identifier}-${ev.code}-${idx}`} className="event-row">
                    <span className="muted" style={{ minWidth: 44 }}>
                      {formatSessionClock(ev.session_time)}
                    </span>
                    <span className="event-code">{ev.code}</span>
                    <span>{ev.summary}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>

      <div className="grid-2">
        <section className="card">
          <h2>Grafik Posisi per Lap</h2>
          {!lapPositions || lapPositions.num_laps === 0 || lapPositions.series.length === 0 ? (
            <p className="muted">Menunggu paket Lap Positions (ID 15) dari UDP...</p>
          ) : (
            (() => {
              const nLaps = lapPositions.num_laps;
              const maxPos = Math.max(
                20,
                ...lapPositions.series.flatMap((s) => s.positions.filter((p) => p > 0))
              );
              const W = 560;
              const H = 220;
              const padL = 32;
              const padR = 14;
              const padT = 12;
              const padB = 22;
              const xOf = (i: number) =>
                nLaps <= 1
                  ? padL + (W - padL - padR) / 2
                  : padL + (i / (nLaps - 1)) * (W - padL - padR);
              const yOf = (pos: number) =>
                padT + ((pos - 1) / Math.max(1, maxPos - 1)) * (H - padT - padB);
              const palette = ["#38bdf8", "#a855f7", "#22c55e", "#eab308", "#f97316", "#94a3b8"];
              const topSeries = lapPositions.series.slice(0, 10);
              return (
                <svg
                  viewBox={`0 0 ${W} ${H}`}
                  style={{
                    width: "100%",
                    height: 220,
                    background: "var(--bg-elevated)",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                  }}
                  aria-label="Grafik Posisi per Lap"
                >
                  {[1, 5, 10, 15, 20].map((p) => (
                    <g key={p}>
                      <line
                        x1={padL}
                        x2={W - padR}
                        y1={yOf(p)}
                        y2={yOf(p)}
                        stroke="#1e293b"
                        strokeDasharray="3 3"
                      />
                      <text x={6} y={yOf(p) + 4} fill="#94a3b8" fontSize={10}>
                        P{p}
                      </text>
                    </g>
                  ))}
                  {topSeries.map((s, sIdx) => {
                    const pts = s.positions
                      .map((pos, i) => (pos > 0 ? `${xOf(i).toFixed(1)},${yOf(pos).toFixed(1)}` : null))
                      .filter(Boolean)
                      .join(" ");
                    if (!pts) return null;
                    return (
                      <polyline
                        key={s.car_index}
                        points={pts}
                        fill="none"
                        stroke={s.is_player ? "#e10600" : palette[sIdx % palette.length]}
                        strokeWidth={s.is_player ? 3 : 1.5}
                        opacity={s.is_player ? 1 : 0.65}
                      />
                    );
                  })}
                  <text x={padL} y={H - 5} fill="#94a3b8" fontSize={10}>
                    Lap {lapPositions.lap_start + 1}
                  </text>
                  <text x={W - padR - 42} y={H - 5} fill="#94a3b8" fontSize={10}>
                    Lap {lapPositions.lap_start + nLaps}
                  </text>
                </svg>
              );
            })()
          )}
        </section>

        <section className="card">
          <h2>Hasil Akhir (Final Classification)</h2>
          {finalClassification.length === 0 ? (
            <p className="muted">Tampil otomatis setelah sesi selesai (paket ID 8).</p>
          ) : (
            <div className="table-wrap" style={{ maxHeight: 220, overflowY: "auto" }}>
              <table className="timing-table">
                <thead>
                  <tr>
                    <th>Pos</th>
                    <th>Driver</th>
                    <th>Grid</th>
                    <th>Lap</th>
                    <th>Pit</th>
                    <th>Best Lap</th>
                    <th>Pts</th>
                  </tr>
                </thead>
                <tbody>
                  {finalClassification.map((row) => (
                    <tr key={row.car_index} className={row.is_player ? "player-row" : ""}>
                      <td style={{ fontWeight: 800 }}>P{row.position}</td>
                      <td>
                        {row.driver_name}
                        {row.is_player ? " ★" : ""}
                      </td>
                      <td className="muted">P{row.grid_position}</td>
                      <td>{row.num_laps}</td>
                      <td>{row.num_pit_stops}</td>
                      <td>{formatLapTime(row.best_lap_time_ms)}</td>
                      <td style={{ fontWeight: 700 }}>{row.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
