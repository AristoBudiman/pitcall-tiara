import type { ReactNode } from "react";
import type { DashboardTab, LiveSnapshot } from "../types/telemetry";
import type { WsStatus } from "../hooks/useLiveTelemetry";
import { formatSessionClock } from "../utils/format";

interface LayoutProps {
  activeTab: DashboardTab;
  onSelectTab: (tab: DashboardTab) => void;
  snapshot: LiveSnapshot | null;
  wsStatus: WsStatus;
  hz: number;
  children: ReactNode;
}

const TABS: { id: DashboardTab; label: string }[] = [
  { id: "driving", label: "Live Driving" },
  { id: "timing", label: "Race / Timing" },
  { id: "strategy", label: "Strategi" },
  { id: "damage", label: "Kerusakan" },
  { id: "analysis", label: "Analisis Lap" },
  { id: "coach", label: "Pelatih AI" },
  { id: "settings", label: "Pengaturan" },
];

export function Layout({
  activeTab,
  onSelectTab,
  snapshot,
  wsStatus,
  hz,
  children,
}: LayoutProps) {
  const sess = snapshot?.session;
  const player = snapshot?.player;
  const scActive = (sess?.safety_car_status ?? 0) > 0;

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand-block">
          <span className="brand-dot" />
          <div>
            <div className="brand-title">F1 25 RACE ENGINEER</div>
            <div className="brand-sub">
              {sess && sess.session_uid !== "0"
                ? `${sess.track_name} · ${sess.session_type_name} · Format ${sess.packet_format}`
                : "Menunggu telemetri UDP..."}
            </div>
          </div>
        </div>

        <div className="status-pills">
          <div className="pill">
            <span className="pill-label">LAP</span>
            <span className="pill-val">
              {player?.lap_num ?? 0}
              {sess?.total_laps ? `/${sess.total_laps}` : ""}
            </span>
          </div>
          <div className="pill">
            <span className="pill-label">POS</span>
            <span className="pill-val">P{player?.position || "-"}</span>
          </div>
          <div className="pill">
            <span className="pill-label">CUACA</span>
            <span className="pill-val">
              {sess?.weather_name ?? "-"} ({sess?.track_temperature ?? 0}°C / {sess?.air_temperature ?? 0}°C)
            </span>
          </div>
          <div className="pill">
            <span className="pill-label">TIME</span>
            <span className="pill-val">{formatSessionClock(sess?.session_time ?? 0)}</span>
          </div>
          {scActive && (
            <div className="pill pill-warn">
              <span className="pill-val">{sess?.safety_car_name.toUpperCase()}</span>
            </div>
          )}
          <div className={`pill pill-ws ws-${wsStatus}`}>
            <span className="ws-indicator" />
            <span>
              {wsStatus === "live"
                ? snapshot?.connected
                  ? `LIVE ${hz} Hz`
                  : "WS READY (IDLE)"
                : wsStatus === "connecting"
                ? "CONNECTING"
                : "DISCONNECTED"}
            </span>
          </div>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Navigasi Dashboard">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nav-tab ${activeTab === t.id ? "active" : ""}`}
            onClick={() => onSelectTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <main className="main-content">{children}</main>
    </div>
  );
}
