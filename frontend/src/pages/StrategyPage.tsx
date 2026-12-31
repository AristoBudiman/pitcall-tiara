import type { AlertThresholds, PlayerPayload, SessionPayload } from "../types/telemetry";
import { tyreCompoundColor } from "../utils/format";

interface StrategyPageProps {
  session: SessionPayload | undefined;
  player: PlayerPayload | undefined;
  thresholds: AlertThresholds;
}

function tempTrendLabel(code: number): string {
  if (code === 0) return "↑";
  if (code === 1) return "↓";
  return "→";
}

export function StrategyPage({ session, player, thresholds }: StrategyPageProps) {
  if (!session || !player) {
    return (
      <section className="card">
        <h2>Strategi</h2>
        <p className="muted">Menunggu data sesi &amp; prakiraan cuaca dari UDP...</p>
      </section>
    );
  }

  const maxWear = Math.max(0, ...player.wheels.wear);
  const wearWarn = maxWear >= thresholds.tyre_wear_pct;
  const idealLap = session.pit_stop_window_ideal_lap;
  const latestLap = session.pit_stop_window_latest_lap;
  const windowOpen =
    idealLap > 0 && player.lap_num >= idealLap && (latestLap === 0 || player.lap_num <= latestLap);
  const windowPassed = latestLap > 0 && player.lap_num > latestLap;

  const scActive = session.safety_car_status > 0;

  return (
    <div className="panel-grid">
      <div className="grid-3">
        <section className="card">
          <h2>Kondisi Saat Ini</h2>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">CUACA</span>
              <span className="kv-val">{session.weather_name}</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">PROGRES LAP</span>
              <span className="kv-val">
                {player.lap_num}
                {session.total_laps > 0 ? ` / ${session.total_laps}` : ""}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">SUHU TREK</span>
              <span className="kv-val">{session.track_temperature}°C</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">SUHU UDARA</span>
              <span className="kv-val">{session.air_temperature}°C</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">AKURASI PRAKIRAAN</span>
              <span className="kv-val">
                {session.forecast_accuracy === 0 ? "Perfect" : "Approximate"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">SISA FUEL</span>
              <span className="kv-val">
                {player.fuel_in_tank.toFixed(1)} kg (
                {player.fuel_remaining_laps >= 0 ? "+" : ""}
                {player.fuel_remaining_laps.toFixed(2)} laps)
              </span>
            </div>
          </div>
        </section>

        <section className="card">
          <h2>Safety Car &amp; Bendera</h2>
          <div style={{ marginBottom: 10 }}>
            <span
              className="pill"
              style={{
                borderColor: scActive ? "var(--yellow)" : "var(--green)",
                color: scActive ? "var(--yellow)" : "var(--green)",
                fontWeight: 800,
              }}
            >
              {scActive ? session.safety_car_name.toUpperCase() : "TRACK CLEAR"}
            </span>
          </div>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">FULL SAFETY CAR</span>
              <span className="kv-val">{session.num_safety_car_periods}x</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">VIRTUAL SC</span>
              <span className="kv-val">{session.num_virtual_safety_car_periods}x</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">RED FLAGS</span>
              <span className="kv-val">{session.num_red_flag_periods}x</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">PIT SPEED LIMIT</span>
              <span className="kv-val">{session.pit_speed_limit} km/h</span>
            </div>
          </div>
        </section>

        <section className="card">
          <h2>Pit Window &amp; Ban</h2>
          <div style={{ marginBottom: 10 }}>
            <span
              className="pill"
              style={{
                borderColor: windowOpen
                  ? "var(--green)"
                  : windowPassed
                  ? "var(--orange)"
                  : "var(--border)",
                color: windowOpen
                  ? "var(--green)"
                  : windowPassed
                  ? "var(--orange)"
                  : "var(--text)",
                fontWeight: 800,
              }}
            >
              {idealLap === 0
                ? "TIDAK ADA JENDELA PIT"
                : windowOpen
                ? "PIT WINDOW TERBUKA"
                : windowPassed
                ? "PIT WINDOW LEWAT"
                : `BUKA DI LAP ${idealLap}`}
            </span>
          </div>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">IDEAL / LATEST LAP</span>
              <span className="kv-val">
                {idealLap || "-"} / {latestLap || "-"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">PREDIKSI REJOIN</span>
              <span className="kv-val">
                {session.pit_stop_rejoin_position > 0
                  ? `P${session.pit_stop_rejoin_position}`
                  : "-"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">BAN SAAT INI</span>
              <span
                className="kv-val"
                style={{ color: tyreCompoundColor(player.tyre_compound) }}
              >
                {player.tyre_compound_name} ({player.tyre_age_laps}L)
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">WEAR MAKSIMUM</span>
              <span className={`kv-val ${wearWarn ? "crit-text" : ""}`}>
                {maxWear.toFixed(1)}%
              </span>
            </div>
          </div>
        </section>
      </div>

      <div className="grid-2">
        <section className="card">
          <h2>Riwayat Stint (Session History)</h2>
          {!player.stints || player.stints.length === 0 ? (
            <p className="muted">Menunggu paket Session History dari UDP...</p>
          ) : (
            <div className="table-wrap">
              <table className="timing-table">
                <thead>
                  <tr>
                    <th>Stint</th>
                    <th>Kompon</th>
                    <th>Akhir Lap</th>
                  </tr>
                </thead>
                <tbody>
                  {player.stints.map((st) => (
                    <tr key={st.stint}>
                      <td style={{ fontWeight: 700 }}>#{st.stint}</td>
                      <td style={{ color: tyreCompoundColor(st.visual_compound), fontWeight: 700 }}>
                        {st.compound_name}
                      </td>
                      <td>{st.end_lap === 255 ? "Aktif" : `Lap ${st.end_lap}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <h2>Set Ban (Tyre Sets)</h2>
          {!player.tyre_sets || player.tyre_sets.sets.length === 0 ? (
            <p className="muted">Menunggu paket Tyre Sets dari UDP...</p>
          ) : (
            <div className="table-wrap" style={{ maxHeight: 240, overflowY: "auto" }}>
              <table className="timing-table">
                <thead>
                  <tr>
                    <th>Set</th>
                    <th>Kompon</th>
                    <th>Wear</th>
                    <th>Sisa Lap</th>
                    <th>Delta</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {player.tyre_sets.sets.map((ts) => (
                    <tr key={ts.index} className={ts.fitted ? "player-row" : ""}>
                      <td>#{ts.index + 1}</td>
                      <td style={{ color: tyreCompoundColor(ts.visual_compound), fontWeight: 700 }}>
                        {ts.compound_name}
                      </td>
                      <td>{ts.wear}%</td>
                      <td>
                        {ts.life_span} / {ts.usable_life}L
                      </td>
                      <td className="muted">
                        {ts.lap_delta_ms === 0
                          ? "0.00s"
                          : `${ts.lap_delta_ms > 0 ? "+" : ""}${(ts.lap_delta_ms / 1000).toFixed(2)}s`}
                      </td>
                      <td>
                        {ts.fitted ? (
                          <span style={{ color: "var(--green)", fontWeight: 700 }}>FITTED</span>
                        ) : ts.available ? (
                          <span className="muted">Tersedia</span>
                        ) : (
                          <span className="muted">Terpakai</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <section className="card">
        <h2>Prakiraan Cuaca ({session.weather_forecast.length} Sampel)</h2>
        {session.weather_forecast.length === 0 ? (
          <p className="muted">Tidak ada sampel prakiraan cuaca pada sesi ini.</p>
        ) : (
          <div className="table-wrap">
            <table className="timing-table">
              <thead>
                <tr>
                  <th>Offset</th>
                  <th>Cuaca</th>
                  <th>Peluang Hujan</th>
                  <th>Suhu Trek</th>
                  <th>Suhu Udara</th>
                </tr>
              </thead>
              <tbody>
                {session.weather_forecast.map((wf, idx) => {
                  const rainSoon =
                    wf.time_offset <= thresholds.rain_warning_min && wf.rain_percentage >= 30;
                  return (
                    <tr key={`${wf.session_type}-${wf.time_offset}-${idx}`}>
                      <td style={{ fontWeight: 700 }}>+{wf.time_offset}m</td>
                      <td>{wf.weather_name}</td>
                      <td style={{ minWidth: 160 }}>
                        <div className="meter-label">
                          <span className={rainSoon ? "warn-text" : ""}>
                            {wf.rain_percentage}%
                          </span>
                          {rainSoon && <span className="warn-text">SOON</span>}
                        </div>
                        <div className="meter-track">
                          <div
                            className="meter-fill"
                            style={{
                              width: `${Math.min(100, wf.rain_percentage)}%`,
                              background: rainSoon ? "var(--orange)" : "var(--blue)",
                            }}
                          />
                        </div>
                      </td>
                      <td>
                        {wf.track_temperature}°C {tempTrendLabel(wf.track_temperature_change)}
                      </td>
                      <td>
                        {wf.air_temperature}°C {tempTrendLabel(wf.air_temperature_change)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
