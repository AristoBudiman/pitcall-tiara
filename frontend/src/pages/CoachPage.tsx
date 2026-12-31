import { useCallback, useEffect, useState } from "react";
import type {
  CoachSnapshot,
  CornerDef,
  CornerMetric,
  LapSummary,
} from "../types/telemetry";
import { formatDelta, formatLapTime } from "../utils/format";
import { kalimat, u } from "../utils/bahasa";

interface CoachPageProps {
  /** Hanya tampilkan kartu tertentu; tanpa ini semua kartu tampil. Dipakai PitCall. */
  bagian?: readonly string[];
  liveCoach: CoachSnapshot | null;
  liveDeltaS: number | null;
}

interface AnalyzedLapResponse {
  lap: LapSummary;
  reference: {
    mode: string;
    lap_id: number | null;
    lap_time_ms: number;
    source_lap_ids: number[];
  };
  corners: CornerDef[];
  corner_metrics: CornerMetric[];
  worst_corners: CornerMetric[];
}

function formatSignedMeters(v: number | null): string {
  if (v === null || v === undefined) return "-";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(0)} m`;
}

function formatSignedKph(v: number): string {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}`;
}

function quietLabel(reason: string | null): string {
  switch (reason) {
    case "disabled":
      return u("lama.radio.nonaktif", "NONAKTIF");
    case "safety_car":
      return u("lama.radio.sc", "DIAM (SAFETY CAR / VSC)");
    case "battle":
      return u("lama.radio.battle", "DIAM (BATTLE)");
    case "engineer_speaking":
      return u("lama.radio.bicara", "DIAM (ENGINEER BICARA)");
    case "in_pit":
      return u("lama.radio.pit", "DIAM (DI PIT)");
    default:
      return u("lama.radio.siap", "SIAP MEMBERI ABA-ABA");
  }
}

export function CoachPage({ liveCoach, liveDeltaS, bagian }: CoachPageProps) {
  const tampil = (k: string) => !bagian || bagian.includes(k);
  const [polledCoach, setPolledCoach] = useState<CoachSnapshot | null>(null);
  const [laps, setLaps] = useState<LapSummary[]>([]);
  const [selectedLapId, setSelectedLapId] = useState<string>("live");
  const [analyzedLap, setAnalyzedLap] = useState<AnalyzedLapResponse | null>(null);
  const [saving, setSaving] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const coach = liveCoach ?? polledCoach;

  const refreshStatusAndLaps = useCallback(async () => {
    try {
      const [cRes, lRes] = await Promise.all([
        fetch("/api/coach/status"),
        fetch("/api/laps"),
      ]);
      if (cRes.ok) {
        setPolledCoach((await cRes.json()) as CoachSnapshot);
      }
      if (lRes.ok) {
        setLaps((await lRes.json()) as LapSummary[]);
      }
    } catch {
      // abaikan saat backend belum aktif
    }
  }, []);

  useEffect(() => {
    void refreshStatusAndLaps();
  }, [refreshStatusAndLaps]);

  useEffect(() => {
    if (selectedLapId === "live") {
      setAnalyzedLap(null);
      return;
    }
    const mode = coach?.reference_mode ?? "best";
    let cancelled = false;
    fetch(`/api/coach/analyze/${selectedLapId}?mode=${mode}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((json: AnalyzedLapResponse | null) => {
        if (!cancelled) setAnalyzedLap(json);
      })
      .catch(() => {
        if (!cancelled) setAnalyzedLap(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedLapId, coach?.reference_mode]);

  const patchConfig = async (payload: Record<string, unknown>) => {
    setSaving(true);
    setStatusMsg(null);
    try {
      const res = await fetch("/api/coach/config", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const updated = (await res.json()) as CoachSnapshot;
        setPolledCoach(updated);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleRedetectCorners = async () => {
    const trackId = coach?.track_id ?? -1;
    if (trackId < 0) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      const res = await fetch(
        `/api/tracks/${trackId}/corners/detect?mode=${coach?.reference_mode ?? "best"}`,
        { method: "POST" }
      );
      if (res.ok) {
        setStatusMsg(u("lama.pelatih.deteksi_ok", "Tikungan berhasil dideteksi ulang dari lap acuan."));
        await refreshStatusAndLaps();
      } else {
        setStatusMsg(u("lama.pelatih.deteksi_gagal", "Gagal mendeteksi tikungan (pastikan sudah ada lap acuan valid)."));
      }
    } finally {
      setSaving(false);
    }
  };

  const activeWorst =
    selectedLapId === "live"
      ? coach?.worst_corners ?? []
      : analyzedLap?.worst_corners ?? [];
  const activeMetrics =
    selectedLapId === "live"
      ? coach?.corner_metrics ?? []
      : analyzedLap?.corner_metrics ?? [];

  return (
    <div className="panel-grid">
      {/* Baris 1: Kontrol & Status Pelatih */}
      {tampil("kontrol") && (
      <section className="card">
        <div className="analysis-toolbar">
          <div className="toolbar-field">
            <label htmlFor="coach-enabled">{u("lama.pelatih.status", "Status Pelatih")}</label>
            <button
              id="coach-enabled"
              type="button"
              className={coach?.enabled ? "btn-primary" : "btn-secondary"}
              disabled={saving || !coach}
              onClick={() => void patchConfig({ enabled: !coach?.enabled })}
            >
              {coach?.enabled ? u("lama.umum.nyala_on", "AKTIF (ON)") : u("lama.umum.mati_off", "NONAKTIF (OFF)")}
            </button>
          </div>

          <div className="toolbar-field">
            <label htmlFor="coach-ref-mode">{u("lama.pelatih.acuan", "Lap Acuan")}</label>
            <select
              id="coach-ref-mode"
              value={coach?.reference_mode ?? "best"}
              disabled={saving}
              onChange={(e) => void patchConfig({ reference: e.target.value })}
            >
              <option value="best">{u("lama.pelatih.best", "Best Lap (Valid Terbaik)")}</option>
              <option value="ideal">{u("lama.pelatih.ideal", "Ideal Lap (Mini-Sektor Terbaik)")}</option>
            </select>
          </div>

          <div className="toolbar-field">
            <label htmlFor="coach-threshold">{u("lama.pelatih.ambang", "Ambang Loss (detik)")}</label>
            <input
              id="coach-threshold"
              type="number"
              step={0.01}
              min={0.01}
              max={1.0}
              value={coach?.min_time_loss_s ?? 0.12}
              disabled={saving}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (Number.isFinite(v) && v >= 0) {
                  void patchConfig({ min_time_loss_s: v });
                }
              }}
            />
          </div>

          <div className="toolbar-field">
            <label htmlFor="coach-lap-select">{u("lama.pelatih.dianalisis", "Lap Dianalisis")}</label>
            <select
              id="coach-lap-select"
              value={selectedLapId}
              onChange={(e) => setSelectedLapId(e.target.value)}
            >
              <option value="live">
                {u("lama.pelatih.live", "Live (Lap Terakhir")}
                {coach?.last_analyzed_lap_number ? ` #${coach.last_analyzed_lap_number}` : ""})
              </option>
              {laps.map((l) => (
                <option key={l.id} value={String(l.id)}>
                  #{l.id} {u("lama.pelatih.lap", "· Lap")} {l.lap_number} · {formatLapTime(l.lap_time_ms)}
                  {l.is_valid ? "" : " [INV]"}
                </option>
              ))}
            </select>
          </div>

          <div className="toolbar-actions">
            <button
              type="button"
              className="btn-secondary"
              disabled={saving || !coach || coach.track_id < 0}
              onClick={() => void handleRedetectCorners()}
            >
              {u("lama.pelatih.deteksi", "Deteksi Ulang Tikungan")}
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => void refreshStatusAndLaps()}
            >
              {u("lama.pelatih.segarkan", "Refresh")}
            </button>
          </div>
        </div>

        <div className="coach-kpi-row">
          <div className="coach-kpi">
            <span className="pill-label">{u("lama.pelatih.delta", "DELTA LIVE")}</span>
            <strong
              style={{
                color:
                  liveDeltaS === null
                    ? "var(--muted)"
                    : liveDeltaS <= 0
                    ? "var(--green)"
                    : "var(--red)",
              }}
            >
              {formatDelta(liveDeltaS)}
            </strong>
          </div>
          <div className="coach-kpi">
            <span className="pill-label">{u("lama.pelatih.acuan_pil", "ACUAN (")}{coach?.reference?.mode?.toUpperCase() ?? "-"})</span>
            <strong>{formatLapTime(coach?.reference?.lap_time_ms)}</strong>
          </div>
          <div className="coach-kpi">
            <span className="pill-label">{u("lama.pelatih.terdeteksi", "TIKUNGAN TERDETEKSI")}</span>
            <strong>{coach?.corners.length ?? 0}</strong>
          </div>
          <div className="coach-kpi">
            <span className="pill-label">{u("lama.pelatih.kondisi", "KONDISI RADIO")}</span>
            <strong style={{ color: coach?.quiet_reason ? "var(--yellow)" : "var(--green)" }}>
              {quietLabel(coach?.quiet_reason ?? null)}
            </strong>
          </div>
        </div>

        {statusMsg && (
          <p className="muted" style={{ marginTop: 8, marginBottom: 0 }}>
            {statusMsg}
          </p>
        )}
      </section>
      )}

      {/* Baris 2: Aba-aba Terakhir + 3 Tikungan Terburuk */}
      <div className="grid-2">
        {tampil("aba") && (
        <section className="card">
          <h2>{u("lama.pelatih.aba", "Aba-Aba Pelatih (Radio Stub)")}</h2>
          {coach?.last_cue ? (
            <div className="coach-cue-banner">
              <div className="pill-label">
                {u("lama.pelatih.aba_terakhir", "ABA-ABA TERAKHIR ·")} {coach.last_cue.corner_name} {u("lama.pelatih.aba_lap", "· LAP")}{" "}
                {coach.last_cue.delivered_lap ?? "-"}
              </div>
              <div className="coach-cue-text">“{kalimat(coach.last_cue)}”</div>
              <div className="muted" style={{ fontSize: 12 }}>
                {u("lama.pelatih.loss", "Time loss +")}{coach.last_cue.time_loss_s.toFixed(3)}{u("lama.pelatih.pemicu", "s · Pemicu")}{" "}
                {coach.last_cue.trigger_distance_m} m
              </div>
            </div>
          ) : (
            <p className="muted">
              {u("lama.pelatih.aba_kosong", "Belum ada aba-aba yang dikirim. Selesaikan minimal 2 lap untuk melihat koreksi tikungan.")}
            </p>
          )}

          {coach && coach.pending_cues.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div className="pill-label" style={{ marginBottom: 6 }}>
                {u("lama.pelatih.jadwal", "DIJADWALKAN UNTUK LAP BERIKUTNYA (")}{coach.pending_cues.length})
              </div>
              <div className="event-list" style={{ maxHeight: 140 }}>
                {coach.pending_cues.map((c) => (
                  <div key={`${c.corner_number}-${c.source_lap}`} className="event-row">
                    <span className="event-code">{c.corner_name}</span>
                    <span>{kalimat(c)}</span>
                    <span className="muted" style={{ marginLeft: "auto" }}>
                      @{c.trigger_distance_m}m
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {coach && coach.recent_cues.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div className="pill-label" style={{ marginBottom: 6 }}>
                {u("lama.pelatih.riwayat", "RIWAYAT ABA-ABA (")}{coach.recent_cues.length})
              </div>
              <div className="event-list" style={{ maxHeight: 160 }}>
                {coach.recent_cues.map((c, idx) => (
                  <div key={`${c.corner_number}-${c.delivered_lap}-${idx}`} className="event-row">
                    <span className="event-code">L{c.delivered_lap ?? "-"}</span>
                    <span>{kalimat(c)}</span>
                    <span className="crit-text" style={{ marginLeft: "auto" }}>
                      +{c.time_loss_s.toFixed(2)}s
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
        )}

        {tampil("buruk") && (
        <section className="card">
          <h2>{u("lama.pelatih.buruk", "Ringkasan 3 Tikungan Terburuk")}</h2>
          {activeWorst.length === 0 ? (
            <p className="muted">{u("lama.pelatih.buruk_kosong", "Belum ada kehilangan waktu signifikan yang tercatat.")}</p>
          ) : (
            <div className="panel-grid" style={{ gap: 10 }}>
              {activeWorst.map((m, idx) => (
                <div key={m.corner_number} className="worst-corner-card">
                  <div className="worst-corner-head">
                    <strong>
                      #{idx + 1} · {m.name}
                    </strong>
                    <span className="crit-text" style={{ fontWeight: 800 }}>
                      +{m.time_loss_s.toFixed(3)}s
                    </span>
                  </div>
                  <div className="worst-corner-meta muted">
                    <span>{u("lama.pelatih.rem", "Brake Δ:")} {formatSignedMeters(m.brake_delta_m)}</span>
                    <span>{u("lama.pelatih.gas", "Throttle Δ:")} {formatSignedMeters(m.throttle_delta_m)}</span>
                    <span>{u("lama.pelatih.min", "Min Speed:")} {m.min_speed_kph.toFixed(0)} ({formatSignedKph(m.min_speed_delta_kph)})</span>
                    <span>{u("lama.pelatih.keluar", "Exit +100m:")} {m.exit_speed_kph.toFixed(0)} ({formatSignedKph(m.exit_speed_delta_kph)})</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
        )}
      </div>

      {/* Baris 3: Tabel Metrik Semua Tikungan */}
      {tampil("metrik") && (
      <section className="card">
        <h2>{u("lama.pelatih.metrik", "Metrik Per Tikungan (")}{activeMetrics.length})</h2>
        {activeMetrics.length === 0 ? (
          <p className="muted">{u("lama.pelatih.metrik_kosong", "Belum ada analisis tikungan.")}</p>
        ) : (
          <div className="table-wrap">
            <table className="timing-table">
              <thead>
                <tr>
                  <th>{u("lama.pelatih.tikungan", "Tikungan")}</th>
                  <th>{u("lama.pelatih.k_loss", "Time Loss")}</th>
                  <th>{u("lama.pelatih.k_rem", "Brake Start (Δ)")}</th>
                  <th>{u("lama.pelatih.k_puncak", "Brake Peak")}</th>
                  <th>{u("lama.pelatih.k_min", "Min Speed (Δ)")}</th>
                  <th>{u("lama.pelatih.k_gas", "Throttle-On (Δ)")}</th>
                  <th>{u("lama.pelatih.k_keluar", "Exit +100m (Δ)")}</th>
                  <th>{u("lama.pelatih.k_gigi", "Min Gear")}</th>
                </tr>
              </thead>
              <tbody>
                {activeMetrics.map((m) => (
                  <tr key={m.corner_number}>
                    <td style={{ fontWeight: 700 }}>{m.name}</td>
                    <td
                      style={{
                        fontWeight: 700,
                        color:
                          m.time_loss_s >= (coach?.min_time_loss_s ?? 0.12)
                            ? "var(--red)"
                            : m.time_loss_s < -0.01
                            ? "var(--green)"
                            : "var(--text)",
                      }}
                    >
                      {formatDelta(m.time_loss_s)}
                    </td>
                    <td>
                      {m.brake_start_m !== null ? `${m.brake_start_m.toFixed(0)}m` : "-"}{" "}
                      <span className="muted">({formatSignedMeters(m.brake_delta_m)})</span>
                    </td>
                    <td>{Math.round(m.brake_peak * 100)}%</td>
                    <td>
                      {m.min_speed_kph.toFixed(0)} km/h{" "}
                      <span className="muted">({formatSignedKph(m.min_speed_delta_kph)})</span>
                    </td>
                    <td>
                      {m.throttle_on_m !== null ? `${m.throttle_on_m.toFixed(0)}m` : "-"}{" "}
                      <span className="muted">({formatSignedMeters(m.throttle_delta_m)})</span>
                    </td>
                    <td>
                      {m.exit_speed_kph.toFixed(0)} km/h{" "}
                      <span className="muted">({formatSignedKph(m.exit_speed_delta_kph)})</span>
                    </td>
                    <td>
                      G{m.min_gear || "-"}
                      {m.ref_min_gear > 0 && m.min_gear !== m.ref_min_gear ? (
                        <span className="warn-text"> {u("lama.pelatih.ref", "(ref G")}{m.ref_min_gear})</span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      )}
    </div>
  );
}
