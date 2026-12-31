import { useState } from "react";
import { Layout } from "./components/Layout";
import { useLiveTelemetry } from "./hooks/useLiveTelemetry";
import { CoachPage } from "./pages/CoachPage";
import { DamagePage } from "./pages/DamagePage";
import { LapAnalysisPage } from "./pages/LapAnalysisPage";
import { LiveDrivingPage } from "./pages/LiveDrivingPage";
import { RaceTimingPage } from "./pages/RaceTimingPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StrategyPage } from "./pages/StrategyPage";
import type { DashboardTab } from "./types/telemetry";

export function App() {
  const [activeTab, setActiveTab] = useState<DashboardTab>("driving");
  const { snapshot, status, hz, thresholds, refreshThresholds } = useLiveTelemetry();

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      snapshot={snapshot}
      wsStatus={status}
      hz={hz}
    >
      {activeTab === "driving" && (
        <LiveDrivingPage
          player={snapshot?.player}
          thresholds={thresholds}
          voice={snapshot?.voice ?? null}
        />
      )}
      {activeTab === "timing" && (
        <RaceTimingPage
          cars={snapshot?.cars ?? []}
          trackOutline={snapshot?.track_outline ?? []}
          events={snapshot?.events ?? []}
          lapPositions={snapshot?.lap_positions ?? null}
          finalClassification={snapshot?.final_classification ?? []}
        />
      )}
      {activeTab === "strategy" && (
        <StrategyPage
          session={snapshot?.session}
          player={snapshot?.player}
          thresholds={thresholds}
        />
      )}
      {activeTab === "damage" && (
        <DamagePage player={snapshot?.player} thresholds={thresholds} />
      )}
      {activeTab === "analysis" && (
        <LapAnalysisPage activeSessionUid={snapshot?.session?.session_uid} />
      )}
      {activeTab === "coach" && (
        <CoachPage
          liveCoach={snapshot?.coach ?? null}
          liveDeltaS={snapshot?.player?.live_delta_s ?? null}
        />
      )}
      {activeTab === "settings" && (
        <SettingsPage
          liveVoice={snapshot?.voice ?? null}
          liveAlerts={snapshot?.alerts ?? null}
          onSettingsSaved={refreshThresholds}
        />
      )}
    </Layout>
  );
}

export default App;
