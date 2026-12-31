import { useCallback, useEffect, useMemo, useState } from "react";
import { MiniSectorTrackMap } from "../components/MiniSectorTrackMap";
import { SyncedTelemetryCharts } from "../components/SyncedTelemetryCharts";
import type { LapCompareResponse, LapSummary, SessionSummary } from "../types/telemetry";
import { formatDelta, formatLapTime, formatSectorTime } from "../utils/format";

interface LapAnalysisPageProps {
  /** Hanya tampilkan kartu tertentu; tanpa ini semua kartu tampil. Dipakai PitCall. */
  bagian?: readonly string[];
  /** Dipanggil saat hasil perbandingan mini-sektor berubah. */
  onMiniSectors?: (sectors: LapCompareResponse["mini_sectors"]) => void;
  activeSessionUid?: string;
}

export function LapAnalysisPage({ activeSessionUid, bagian, onMiniSectors }: LapAnalysisPageProps) {
  const tampil = (k: string) => !bagian || bagian.includes(k);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [selectedSession, setSelectedSession] = useState<string>("all");
  const [laps, setLaps] = useState<LapSummary[]>([]);
  const [lapAId, setLapAId] = useState<number | null>(null);
  const [lapBId, setLapBId] = useState<number | null>(null);
  const [miniSectorM, setMiniSectorM] = useState<number>(75);
  const [compareData, setCompareData] = useState<LapCompareResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [resetCounter, setResetCounter] = useState<number>(0);
  const [highlightRange, setHighlightRange] = useState<[number, number] | null>(null);

  const loadSessionsAndLaps = useCallback(async () => {
    try {
      const sRes = await fetch("/api/sessions?limit=50");
      if (sRes.ok) {
        const sList = (await sRes.json()) as SessionSummary[];
        setSessions(sList);
      }
      const query =
        selectedSession !== "all"
          ? `/api/laps?session_uid=${encodeURIComponent(selectedSession)}`
          : "/api/laps";
      const lRes = await fetch(query);
      if (!lRes.ok) {
        throw new Error(`Gagal memuat daftar lap (${lRes.status})`);
      }
      const lList = (await lRes.json()) as LapSummary[];
      setLaps(lList);

      if (lList.length >= 2) {
        setLapAId((prev) => {
          if (prev !== null && lList.some((l) => l.id === prev)) return prev;
          const valid = lList.filter((l) => l.is_valid === 1 && l.lap_time_ms > 0);
          const best = valid.length
            ? valid.reduce((acc, cur) => (cur.lap_time_ms < acc.lap_time_ms ? cur : acc))
            : lList[0];
          return best.id;
        });
        setLapBId((prev) => {
          if (prev !== null && lList.some((l) => l.id === prev)) return prev;
          return lList[lList.length - 1].id;
        });
      } else if (lList.length === 1) {
        setLapAId(lList[0].id);
        setLapBId(lList[0].id);
      } else {
        setLapAId(null);
        setLapBId(null);
        setCompareData(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat data lap");
    }
  }, [selectedSession]);

  useEffect(() => {
    if (activeSessionUid && activeSessionUid !== "0" && selectedSession === "all") {
      // Tetap biarkan user lihat semua sesi, hanya refresh data
      void loadSessionsAndLaps();
    } else {
      void loadSessionsAndLaps();
    }
  }, [activeSessionUid, selectedSession, loadSessionsAndLaps]);

  useEffect(() => {
    if (lapAId === null || lapBId === null) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetch(`/api/laps/compare?lap_a=${lapAId}&lap_b=${lapBId}&mini_sector_m=${miniSectorM}`)
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`Gagal membandingkan lap (${res.status})`);
        }
        return (await res.json()) as LapCompareResponse;
      })
      .then((json) => {
        if (!cancelled) {
          setCompareData(json);
          onMiniSectors?.(json.mini_sectors);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Gagal memuat perbandingan");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [lapAId, lapBId, miniSectorM]);

  const handleBestVsLast = () => {
    if (laps.length === 0) return;
    const valid = laps.filter((l) => l.is_valid === 1 && l.lap_time_ms > 0);
    const best = valid.length
      ? valid.reduce((acc, cur) => (cur.lap_time_ms < acc.lap_time_ms ? cur : acc))
      : laps[0];
    const last = laps[laps.length - 1];
    setLapAId(best.id);
    setLapBId(last.id);
  };

  const labelA = useMemo(() => {
    const l = laps.find((x) => x.id === lapAId);
    return l ? `L${l.lap_number} (${formatLapTime(l.lap_time_ms)})` : "Lap A";
  }, [laps, lapAId]);

  const labelB = useMemo(() => {
    const l = laps.find((x) => x.id === lapBId);
    return l ? `L${l.lap_number} (${formatLapTime(l.lap_time_ms)})` : "Lap B";
  }, [laps, lapBId]);

  const finalDelta =
    compareData && compareData.delta_s.length > 0
      ? compareData.delta_s[compareData.delta_s.length - 1]
      : null;

  return (
    <div className="panel-grid">
      {tampil("kontrol") && (
      <section className="card">
        <div className="analysis-toolbar">
          <div className="toolbar-field">
            <label htmlFor="session-select">Sesi</label>
            <select
              id="session-select"
              value={selectedSession}
              onChange={(e) => setSelectedSession(e.target.value)}
            >
              <option value="all">Semua Sesi ({sessions.length})</option>
              {sessions.map((s) => (
                <option key={s.session_uid} value={s.session_uid}>
                  Track #{s.track_id} · {s.lap_count} lap · Best {formatLapTime(s.best_lap_ms)}
                </option>
              ))}
            </select>
          </div>

          <div className="toolbar-field">
            <label htmlFor="lap-a-select">Lap Acuan (A — Biru)</label>
            <select
              id="lap-a-select"
              value={lapAId ?? ""}
              onChange={(e) => setLapAId(Number(e.target.value))}
              disabled={laps.length === 0}
            >
              {laps.map((l) => (
                <option key={l.id} value={l.id}>
                  #{l.id} · Lap {l.lap_number} · {formatLapTime(l.lap_time_ms)}
                  {l.is_valid ? "" : " [INV]"}
                  {l.is_pit_lap ? " [PIT]" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="toolbar-field">
            <label htmlFor="lap-b-select">Lap Pembanding (B — Merah)</label>
            <select
              id="lap-b-select"
              value={lapBId ?? ""}
              onChange={(e) => setLapBId(Number(e.target.value))}
              disabled={laps.length === 0}
            >
              {laps.map((l) => (
                <option key={l.id} value={l.id}>
                  #{l.id} · Lap {l.lap_number} · {formatLapTime(l.lap_time_ms)}
                  {l.is_valid ? "" : " [INV]"}
                  {l.is_pit_lap ? " [PIT]" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="toolbar-field">
            <label htmlFor="minisector-select">Mini-sektor</label>
            <select
              id="minisector-select"
              value={miniSectorM}
              onChange={(e) => setMiniSectorM(Number(e.target.value))}
            >
              <option value={50}>50 m</option>
              <option value={75}>75 m</option>
              <option value={100}>100 m</option>
            </select>
          </div>

          <div className="toolbar-actions">
            <button type="button" className="btn-secondary" onClick={handleBestVsLast} disabled={laps.length < 1}>
              Best vs Last
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setHighlightRange(null);
                setResetCounter((c) => c + 1);
              }}
              disabled={!compareData}
            >
              Reset Zoom
            </button>
            <button type="button" className="btn-secondary" onClick={() => void loadSessionsAndLaps()}>
              Refresh
            </button>
          </div>
        </div>

        {error && <p className="crit-text" style={{ marginTop: 10 }}>{error}</p>}
        {laps.length === 0 && !error && (
          <p className="muted" style={{ marginTop: 10 }}>
            Belum ada lap tersimpan di database. Jalankan sesi atau replay rekaman terlebih dahulu.
          </p>
        )}
      </section>
      )}

      {compareData && (
        <>
          <div className="grid-2" style={{ gridTemplateColumns: "minmax(320px, 1fr) minmax(340px, 1.1fr)" }}>
            {tampil("ringkas") && (
            <section className="card">
              <h2>Ringkasan Perbandingan</h2>
              <div className="compare-summary-grid">
                <div>
                  <div className="pill-label">LAP ACUAN (A)</div>
                  <div className="compare-time" style={{ color: "var(--blue)" }}>
                    {formatLapTime(compareData.lap_a.lap_time_ms)}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    S1 {formatSectorTime(compareData.lap_a.sector1_ms)} · S2{" "}
                    {formatSectorTime(compareData.lap_a.sector2_ms)} · S3{" "}
                    {formatSectorTime(compareData.lap_a.sector3_ms)}
                  </div>
                </div>
                <div>
                  <div className="pill-label">LAP PEMBANDING (B)</div>
                  <div className="compare-time" style={{ color: "var(--red)" }}>
                    {formatLapTime(compareData.lap_b.lap_time_ms)}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    S1 {formatSectorTime(compareData.lap_b.sector1_ms)} · S2{" "}
                    {formatSectorTime(compareData.lap_b.sector2_ms)} · S3{" "}
                    {formatSectorTime(compareData.lap_b.sector3_ms)}
                  </div>
                </div>
                <div>
                  <div className="pill-label">DELTA AKHIR (B − A)</div>
                  <div
                    className="compare-time"
                    style={{
                      color:
                        finalDelta === null
                          ? "var(--muted)"
                          : finalDelta <= 0
                          ? "var(--green)"
                          : "var(--red)",
                    }}
                  >
                    {formatDelta(finalDelta)}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {compareData.distances.length} titik · step {compareData.step_m} m
                  </div>
                </div>
              </div>
            </section>
            )}

            {tampil("peta") && (
            <section className="card">
              <h2>Peta Lintasan per Mini-Sektor ({compareData.mini_sectors.length})</h2>
              <MiniSectorTrackMap
                miniSectors={compareData.mini_sectors}
                onSelectRange={(range) => setHighlightRange(range)}
              />
            </section>
            )}
          </div>

          {tampil("grafik") && (
          <section className="card">
            <h2>
              Grafik Telemetri Tersinkron (Drag untuk Zoom · Double-Click Reset)
              {loading ? " · Memuat..." : ""}
            </h2>
            <SyncedTelemetryCharts
              data={compareData}
              labelA={labelA}
              labelB={labelB}
              resetCounter={resetCounter}
              highlightRange={highlightRange}
            />
          </section>
          )}
        </>
      )}
    </div>
  );
}
