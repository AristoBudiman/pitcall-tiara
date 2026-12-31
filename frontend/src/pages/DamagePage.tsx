import type { AlertThresholds, PlayerPayload } from "../types/telemetry";
import { WHEEL_FL, WHEEL_FR, WHEEL_RL, WHEEL_RR } from "../utils/format";

interface DamagePageProps {
  player: PlayerPayload | undefined;
  thresholds: AlertThresholds;
}

function severityColor(pct: number): string {
  if (pct <= 0) return "var(--green)";
  if (pct <= 25) return "var(--yellow)";
  if (pct <= 50) return "var(--orange)";
  return "var(--red)";
}

function DamageBar({ label, pct }: { label: string; pct: number }) {
  const clamped = Math.max(0, Math.min(100, pct));
  const color = severityColor(clamped);
  return (
    <div className="damage-bar-row">
      <div className="meter-label">
        <span>{label}</span>
        <span style={{ color, fontWeight: 700 }}>{clamped.toFixed(0)}%</span>
      </div>
      <div className="meter-track">
        <div className="meter-fill" style={{ width: `${clamped}%`, background: color }} />
      </div>
    </div>
  );
}

const CORNER_SLOTS: { label: string; idx: number }[] = [
  { label: "FL (Depan Kiri)", idx: WHEEL_FL },
  { label: "FR (Depan Kanan)", idx: WHEEL_FR },
  { label: "RL (Belakang Kiri)", idx: WHEEL_RL },
  { label: "RR (Belakang Kanan)", idx: WHEEL_RR },
];

export function DamagePage({ player, thresholds }: DamagePageProps) {
  if (!player) {
    return (
      <section className="card">
        <h2>Kerusakan</h2>
        <p className="muted">Menunggu paket Car Damage dari UDP...</p>
      </section>
    );
  }

  const dmg = player.damage;
  const w = player.wheels;

  const faults: { label: string; active: boolean }[] = [
    { label: "DRS FAULT", active: dmg.drs_fault },
    { label: "ERS FAULT", active: dmg.ers_fault },
    { label: "ENGINE BLOWN", active: dmg.engine_blown },
    { label: "ENGINE SEIZED", active: dmg.engine_seized },
  ];

  return (
    <div className="panel-grid">
      <div className="grid-2">
        <section className="card">
          <h2>Aerodinamika &amp; Bodi</h2>
          <DamageBar label="Front Wing Kiri" pct={dmg.front_left_wing} />
          <DamageBar label="Front Wing Kanan" pct={dmg.front_right_wing} />
          <DamageBar label="Rear Wing" pct={dmg.rear_wing} />
          <DamageBar label="Floor" pct={dmg.floor} />
          <DamageBar label="Diffuser" pct={dmg.diffuser} />
          <DamageBar label="Sidepod" pct={dmg.sidepod} />
        </section>

        <section className="card">
          <h2>Ban &amp; Rem (4 Sudut)</h2>
          <div className="wheels-grid">
            {CORNER_SLOTS.map(({ label, idx }) => {
              const wear = w.wear[idx] ?? 0;
              const tDmg = w.tyre_damage[idx] ?? 0;
              const blisters = w.tyre_blisters[idx] ?? 0;
              const bDmg = w.brake_damage[idx] ?? 0;
              return (
                <div key={label} className="wheel-card">
                  <div className="wheel-head">
                    <span>{label}</span>
                    <span
                      style={{
                        color:
                          wear >= thresholds.tyre_wear_pct
                            ? "var(--red)"
                            : severityColor(wear),
                      }}
                    >
                      Wear {wear.toFixed(1)}%
                    </span>
                  </div>
                  <div className="kv-grid">
                    <div className="kv-item">
                      <span className="kv-label">TYRE DMG</span>
                      <span className="kv-val" style={{ color: severityColor(tDmg) }}>
                        {tDmg}%
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">BRAKE DMG</span>
                      <span className="kv-val" style={{ color: severityColor(bDmg) }}>
                        {bDmg}%
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">BLISTERS</span>
                      <span className="kv-val" style={{ color: severityColor(blisters) }}>
                        {blisters}%
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>

      <div className="grid-2">
        <section className="card">
          <h2>Gearbox &amp; Status Fault</h2>
          <DamageBar label="Gearbox Damage" pct={dmg.gearbox} />
          <DamageBar label="Engine Damage" pct={dmg.engine} />
          <div className="status-pills" style={{ marginTop: 12 }}>
            {faults.map((f) => (
              <span
                key={f.label}
                className="pill"
                style={{
                  borderColor: f.active ? "var(--red)" : "var(--border)",
                  color: f.active ? "var(--red)" : "var(--green)",
                  fontWeight: 700,
                }}
              >
                {f.label}: {f.active ? "FAULT" : "OK"}
              </span>
            ))}
          </div>
        </section>

        <section className="card">
          <h2>Keausan 6 Komponen Mesin</h2>
          <DamageBar label="ICE (Internal Combustion Engine)" pct={dmg.engine_ice_wear} />
          <DamageBar label="MGU-K" pct={dmg.engine_mguk_wear} />
          <DamageBar label="MGU-H" pct={dmg.engine_mguh_wear} />
          <DamageBar label="Energy Store (ES)" pct={dmg.engine_es_wear} />
          <DamageBar label="Control Electronics (CE)" pct={dmg.engine_ce_wear} />
          <DamageBar label="Turbocharger (TC)" pct={dmg.engine_tc_wear} />
        </section>
      </div>

      <div className="grid-2">
        <section className="card">
          <h2>Setup Mobil (Car Setups)</h2>
          {!player.setup ? (
            <p className="muted">Menunggu paket Car Setups (ID 5) dari UDP...</p>
          ) : (
            <div className="kv-grid">
              <div className="kv-item">
                <span className="kv-label">AERO (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_wing} / {player.setup.rear_wing}
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">DIFF (ON / OFF)</span>
                <span className="kv-val">
                  {player.setup.on_throttle}% / {player.setup.off_throttle}%
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">CAMBER (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_camber.toFixed(2)}° / {player.setup.rear_camber.toFixed(2)}°
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">TOE (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_toe.toFixed(2)}° / {player.setup.rear_toe.toFixed(2)}°
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">SUSPENSI (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_suspension} / {player.setup.rear_suspension}
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">ARB (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_anti_roll_bar} / {player.setup.rear_anti_roll_bar}
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">RIDE HEIGHT (F / R)</span>
                <span className="kv-val">
                  {player.setup.front_suspension_height} / {player.setup.rear_suspension_height}
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">BRAKE PRESS / BIAS</span>
                <span className="kv-val">
                  {player.setup.brake_pressure}% / {player.setup.brake_bias}%
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">ENGINE BRAKING</span>
                <span className="kv-val">{player.setup.engine_braking}%</span>
              </div>
              <div className="kv-item">
                <span className="kv-label">FUEL LOAD</span>
                <span className="kv-val">{player.setup.fuel_load.toFixed(1)} kg</span>
              </div>
            </div>
          )}
        </section>

        <section className="card">
          <h2>Slip &amp; Suspensi (Motion Ex)</h2>
          {!player.motion_ex ? (
            <p className="muted">Menunggu paket Motion Ex (ID 13) dari UDP...</p>
          ) : (
            <>
              <div className="wheels-grid">
                {CORNER_SLOTS.map(({ label, idx }) => {
                  const slip = player.motion_ex!.wheel_slip_ratio[idx] ?? 0;
                  const susp = player.motion_ex!.suspension_position[idx] ?? 0;
                  const vel = player.motion_ex!.suspension_velocity[idx] ?? 0;
                  const isLockup = slip <= -0.25;
                  const isSpin = slip >= 0.25;
                  return (
                    <div key={label} className="wheel-card">
                      <div className="wheel-head">
                        <span>{label}</span>
                        <span
                          style={{
                            color: isLockup
                              ? "var(--red)"
                              : isSpin
                              ? "var(--orange)"
                              : "var(--green)",
                            fontWeight: 700,
                          }}
                        >
                          {isLockup ? "LOCK-UP" : isSpin ? "WHEELSPIN" : "GRIP"}
                        </span>
                      </div>
                      <div className="kv-grid">
                        <div className="kv-item">
                          <span className="kv-label">SLIP RATIO</span>
                          <span className="kv-val">{(slip * 100).toFixed(1)}%</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">SUSP POS</span>
                          <span className="kv-val">{susp.toFixed(1)} mm</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">SUSP VEL</span>
                          <span className="kv-val">{vel.toFixed(1)}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="kv-grid" style={{ marginTop: 10 }}>
                <div className="kv-item">
                  <span className="kv-label">AERO HEIGHT (F / R)</span>
                  <span className="kv-val">
                    {(player.motion_ex.front_aero_height * 1000).toFixed(1)} /{" "}
                    {(player.motion_ex.rear_aero_height * 1000).toFixed(1)} mm
                  </span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">ROLL ANGLE (F / R)</span>
                  <span className="kv-val">
                    {player.motion_ex.front_roll_angle.toFixed(3)} /{" "}
                    {player.motion_ex.rear_roll_angle.toFixed(3)} rad
                  </span>
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
