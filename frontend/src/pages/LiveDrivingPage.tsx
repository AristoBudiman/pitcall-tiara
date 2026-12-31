import type { AlertThresholds, PlayerPayload, VoiceStatusPayload } from "../types/telemetry";
import { SteeringWheel } from "../components/SteeringWheel";
import {
  WHEEL_FL,
  WHEEL_FR,
  WHEEL_RL,
  WHEEL_RR,
  formatDelta,
  formatGear,
  formatLapTime,
  formatSectorTime,
  tyreCompoundColor,
} from "../utils/format";

interface LiveDrivingPageProps {
  player: PlayerPayload | undefined;
  thresholds: AlertThresholds;
  voice?: VoiceStatusPayload | null;
}

const WHEEL_SLOTS: { label: string; idx: number }[] = [
  { label: "FL (Depan Kiri)", idx: WHEEL_FL },
  { label: "FR (Depan Kanan)", idx: WHEEL_FR },
  { label: "RL (Belakang Kiri)", idx: WHEEL_RL },
  { label: "RR (Belakang Kanan)", idx: WHEEL_RR },
];

function RadioCompactCard({ voice }: { voice?: VoiceStatusPayload | null }) {
  const last = voice?.last_interaction ?? null;
  const pttPressed = Boolean(voice?.ptt_pressed);

  return (
    <section className="card radio-card">
      <div className="radio-head">
        <h2>Radio</h2>
        {pttPressed && <span className="pill radio-ptt-pill">PTT AKTIF</span>}
      </div>
      {last ? (
        <div className="radio-body">
          <div className="radio-line">
            <span className="radio-tag">TANYA</span>
            <span className="radio-question">
              &ldquo;{last.transcript || "(suara tidak jelas)"}&rdquo;
            </span>
          </div>
          <div className="radio-line">
            <span className="radio-tag radio-tag-eng">ENG</span>
            <span className="radio-answer">{last.answer}</span>
          </div>
          <div className="radio-latency">
            <span>STT {last.latency.stt_s.toFixed(2)}s</span>
            <span>·</span>
            <span>LLM {last.latency.llm_s.toFixed(2)}s</span>
            <span>·</span>
            <span>
              TTS {last.latency.tts_start_s.toFixed(2)}s
              {last.latency.tts_engine ? ` (${last.latency.tts_engine})` : ""}
            </span>
            <span>·</span>
            <strong className={last.latency.within_target ? "ok-text" : "warn-text"}>
              Total {last.latency.total_s.toFixed(2)}s
            </strong>
            <span className="muted">(target {last.latency.target_s.toFixed(1)}s)</span>
          </div>
        </div>
      ) : (
        <p className="muted radio-empty">
          Belum ada transkripsi radio. Tahan tombol PTT untuk berbicara dengan Race Engineer.
        </p>
      )}
    </section>
  );
}

export function LiveDrivingPage({ player, thresholds, voice }: LiveDrivingPageProps) {
  if (!player) {
    return (
      <div className="panel-grid">
        <section className="card">
          <h2>Live Driving</h2>
          <p className="muted">Menunggu data telemetri pemain dari UDP...</p>
        </section>
        <RadioCompactCard voice={voice} />
      </div>
    );
  }

  const revPct = Math.max(0, Math.min(100, player.rev_lights_percent));
  const litLeds = Math.round((revPct / 100) * 15);
  const throttlePct = Math.round(Math.max(0, Math.min(1, player.throttle)) * 100);
  const brakePct = Math.round(Math.max(0, Math.min(1, player.brake)) * 100);

  const deltaClass =
    player.live_delta_s === null
      ? ""
      : player.live_delta_s <= 0
      ? "delta-fast"
      : "delta-slow";

  const fuelLow = player.fuel_remaining_laps < thresholds.fuel_laps_margin;

  return (
    <div className="panel-grid">
      {/* Baris 1: Cockpit + Pedal + Timing/Delta */}
      <div className="grid-3">
        <section className="card">
          <h2>Cockpit &amp; Rev Lights</h2>
          <div className="rev-bar" aria-label="Rev Lights">
            {Array.from({ length: 15 }, (_, i) => {
              const on = i < litLeds;
              const cls = !on
                ? "rev-led"
                : i < 5
                ? "rev-led on-green"
                : i < 10
                ? "rev-led on-red"
                : "rev-led on-blue";
              return <div key={i} className={cls} />;
            })}
          </div>
          <div className="cockpit-main">
            <div className="gear-box">
              <span className="gear-val">{formatGear(player.gear)}</span>
              <span className="unit">
                {player.suggested_gear > 0 ? `REC ${player.suggested_gear}` : "GEAR"}
              </span>
            </div>
            <div>
              <div className="speed-val">{player.speed}</div>
              <div className="unit">KM/H</div>
            </div>
            <div>
              <div style={{ fontSize: 22, fontWeight: 700 }}>{player.rpm.toLocaleString()}</div>
              <div className="unit">/ {player.max_rpm.toLocaleString()} RPM</div>
            </div>
            <div
              className={`drs-pill ${
                player.drs ? "active" : player.drs_allowed ? "ready" : ""
              }`}
            >
              {player.drs ? "DRS ACTIVE" : player.drs_allowed ? "DRS READY" : "DRS OFF"}
            </div>
          </div>
        </section>

        <section className="card">
          <h2>Pedal &amp; Steering</h2>
          <div className="bar-row">
            <div>
              <div className="meter-label">
                <span>Throttle</span>
                <span>{throttlePct}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${throttlePct}%`, background: "var(--green)" }}
                />
              </div>
            </div>

            <div>
              <div className="meter-label">
                <span>Brake</span>
                <span>{brakePct}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${brakePct}%`, background: "var(--red)" }}
                />
              </div>
            </div>

            <div>
              <div className="meter-label">
                <span>Steer</span>
                <span>{player.steer.toFixed(2)}</span>
              </div>
              <SteeringWheel
                steer={player.steer}
                steeringLockDeg={thresholds.steering_lock_deg ?? 360}
                gear={player.gear}
                revLightsPercent={player.rev_lights_percent}
                drs={player.drs}
                drsAllowed={player.drs_allowed}
              />
            </div>

            <div className="kv-grid" style={{ marginTop: 4 }}>
              <div className="kv-item">
                <span className="kv-label">BRAKE BIAS</span>
                <span className="kv-val">{player.front_brake_bias}%</span>
              </div>
              <div className="kv-item">
                <span className="kv-label">ENGINE TEMP</span>
                <span className="kv-val">{player.engine_temp}°C</span>
              </div>
            </div>
          </div>
        </section>

        <section className="card">
          <h2>Timing &amp; Delta Live</h2>
          <div
            style={{
              display: "flex",
              alignItems: "baseline",
              justifyContent: "space-between",
              marginBottom: 10,
            }}
          >
            <div>
              <div className="kv-label">DELTA LIVE</div>
              <div className={deltaClass} style={{ fontSize: 30, fontWeight: 800 }}>
                {formatDelta(player.live_delta_s)}
              </div>
            </div>
            {player.current_lap_invalid && (
              <span
                className="pill"
                style={{ borderColor: "var(--red)", color: "var(--red)", fontWeight: 800 }}
              >
                INVALID LAP
              </span>
            )}
          </div>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">CURRENT LAP</span>
              <span className="kv-val">{formatLapTime(player.current_lap_time_ms)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">LAST LAP</span>
              <span className="kv-val">{formatLapTime(player.last_lap_time_ms)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">BEST SESSION</span>
              <span className="kv-val" style={{ color: "var(--purple)" }}>
                {formatLapTime(player.best_lap_ms)}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">S1 / S2</span>
              <span className="kv-val">
                {formatSectorTime(player.sector1_ms)} / {formatSectorTime(player.sector2_ms)}
              </span>
            </div>
          </div>
        </section>
      </div>

      {/* Baris 2: ERS & Fuel + 4 Ban & Suhu Rem */}
      <div className="grid-2">
        <section className="card">
          <h2>ERS &amp; Fuel</h2>
          <div className="bar-row">
            <div>
              <div className="meter-label">
                <span>
                  ERS Battery ({player.ers_deploy_mode_name})
                </span>
                <span>
                  {player.ers_pct.toFixed(1)}% ({(player.ers_store_energy / 1_000_000).toFixed(2)} MJ)
                </span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${player.ers_pct}%`, background: "var(--yellow)" }}
                />
              </div>
            </div>

            <div className="kv-grid">
              <div className="kv-item">
                <span className="kv-label">ERS DEPLOYED (LAP)</span>
                <span className="kv-val">{(player.ers_deployed / 1_000_000).toFixed(2)} MJ</span>
              </div>
              <div className="kv-item">
                <span className="kv-label">HARVEST MGU-K / MGU-H</span>
                <span className="kv-val">
                  {(player.ers_harvested_mguk / 1_000_000).toFixed(2)} /{" "}
                  {(player.ers_harvested_mguh / 1_000_000).toFixed(2)} MJ
                </span>
              </div>
            </div>

            <div style={{ marginTop: 6 }}>
              <div className="meter-label">
                <span>Fuel ({player.fuel_mix_name})</span>
                <span className={fuelLow ? "crit-text" : ""}>
                  {player.fuel_in_tank.toFixed(1)} kg ·{" "}
                  {player.fuel_remaining_laps >= 0 ? "+" : ""}
                  {player.fuel_remaining_laps.toFixed(2)} laps
                </span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{
                    width: `${Math.min(
                      100,
                      player.fuel_capacity > 0 ? (player.fuel_in_tank / player.fuel_capacity) * 100 : 0
                    )}%`,
                    background: fuelLow ? "var(--red)" : "var(--blue)",
                  }}
                />
              </div>
            </div>
          </div>
        </section>

        <section className="card">
          <h2>
            4 Ban &amp; Suhu Rem{" "}
            <span
              style={{
                color: tyreCompoundColor(player.tyre_compound),
                marginLeft: 8,
              }}
            >
              [{player.tyre_compound_name} · {player.tyre_age_laps}L]
            </span>
          </h2>
          <div className="wheels-grid">
            {WHEEL_SLOTS.map(({ label, idx }) => {
              const surf = player.wheels.surface_temp[idx] ?? 0;
              const inner = player.wheels.inner_temp[idx] ?? 0;
              const press = player.wheels.pressure[idx] ?? 0;
              const wear = player.wheels.wear[idx] ?? 0;
              const brk = player.wheels.brake_temp[idx] ?? 0;

              const tempWarn = inner >= thresholds.tyre_temp_high_c;
              const wearWarn = wear >= thresholds.tyre_wear_pct;
              const brkWarn = brk >= thresholds.brake_temp_high_c;

              return (
                <div key={label} className="wheel-card">
                  <div className="wheel-head">
                    <span>{label}</span>
                    <span className={wearWarn ? "crit-text" : "muted"}>
                      Wear {wear.toFixed(1)}%
                    </span>
                  </div>
                  <div className="kv-grid">
                    <div className="kv-item">
                      <span className="kv-label">SURF / INNER</span>
                      <span className={`kv-val ${tempWarn ? "warn-text" : ""}`}>
                        {surf}° / {inner}°C
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">PRESSURE</span>
                      <span className="kv-val">{press.toFixed(1)} PSI</span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">BRAKE TEMP</span>
                      <span className={`kv-val ${brkWarn ? "crit-text" : ""}`}>{brk}°C</span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">BLISTERS</span>
                      <span className="kv-val">{player.wheels.tyre_blisters[idx] ?? 0}%</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>

      {/* Baris 3: Kotak kecil Radio (transkripsi, jawaban, rincian latensi) */}
      <RadioCompactCard voice={voice} />
    </div>
  );
}
