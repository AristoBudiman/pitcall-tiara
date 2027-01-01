import { useCallback, useEffect, useState } from "react";
import type {
  AlertsSnapshot,
  SettingsPayload,
  VoiceInteractionItem,
  VoiceStatusPayload,
} from "../types/telemetry";
import { kalimat, u } from "../utils/bahasa";

interface SettingsPageProps {
  /** Hanya tampilkan kartu tertentu; tanpa ini semua kartu tampil. Dipakai PitCall. */
  bagian?: readonly string[];
  /** Perekam mentah diatur di tempat lain; kartunya disembunyikan dan nilainya tidak ikut ditulis. Dipakai PitCall. */
  tanpaPerekam?: boolean;
  liveVoice: VoiceStatusPayload | null;
  liveAlerts: AlertsSnapshot | null;
  onSettingsSaved?: () => void;
}

export function SettingsPage({ liveVoice, liveAlerts, onSettingsSaved, bagian, tanpaPerekam }: SettingsPageProps) {
  const tampil = (k: string) => !bagian || bagian.includes(k);
  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [targetsText, setTargetsText] = useState<string>("127.0.0.1:20778");
  const [polledVoice, setPolledVoice] = useState<VoiceStatusPayload | null>(null);
  const [saving, setSaving] = useState<boolean>(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [restartRequired, setRestartRequired] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [askKetik, setAskInput] = useState<string | null>(null);
  const askInput = askKetik ?? u("lama.atur.contoh_tanya", "Gimana kondisi ban sekarang?");
  const [asking, setAsking] = useState<boolean>(false);
  const [askReply, setAskReply] = useState<VoiceInteractionItem | null>(null);

  const voiceStatus = liveVoice ?? polledVoice;

  const loadSettings = useCallback(async () => {
    try {
      const [sRes, vRes] = await Promise.all([
        fetch("/api/settings"),
        fetch("/api/voice/status"),
      ]);
      if (sRes.ok) {
        const data = (await sRes.json()) as SettingsPayload;
        setSettings(data);
        setTargetsText(data.forwarder.targets.join(", "));
      }
      if (vRes.ok) {
        setPolledVoice((await vRes.json()) as VoiceStatusPayload);
      }
    } catch {
      setErrorMsg(u("lama.atur.gagal_muat", "Gagal memuat konfigurasi dari backend."));
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    setSaveMessage(null);
    setErrorMsg(null);
    try {
      const targets = targetsText
        .split(",")
        .map((s) => s.trim())
        .filter((s) => s.length > 0);
      const payload = {
        udp: settings.udp,
        forwarder: { ...settings.forwarder, targets },
        ...(tanpaPerekam ? {} : { recorder: settings.recorder }),
        coach: settings.coach,
        engineer: settings.engineer,
        voice: settings.voice,
        ptt: settings.ptt,
        alerts: settings.alerts,
        dashboard: settings.dashboard ?? { steering_lock_deg: 360 },
      };
      const res = await fetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: u("lama.atur.gagal_simpan", "Gagal menyimpan pengaturan.") }));
        setErrorMsg(String(err.detail ?? u("lama.atur.gagal_simpan", "Gagal menyimpan pengaturan.")));
        return;
      }
      const json = (await res.json()) as {
        settings: SettingsPayload;
        restart_required: boolean;
      };
      setSettings(json.settings);
      setTargetsText(json.settings.forwarder.targets.join(", "));
      setRestartRequired(json.restart_required);
      onSettingsSaved?.();
      setSaveMessage(
        json.restart_required
          ? u("lama.atur.simpan_ulang", "Pengaturan disimpan ke config.toml. Restart aplikasi agar perubahan port/format UDP atau engine suara aktif.")
          : u("lama.atur.simpan_ok", "Pengaturan disimpan ke config.toml dan langsung diterapkan.")
      );
    } finally {
      setSaving(false);
    }
  };

  const handleAskEngineer = async () => {
    if (!askInput.trim()) return;
    setAsking(true);
    try {
      const res = await fetch("/api/engineer/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: askInput.trim() }),
      });
      if (res.ok) {
        const data = (await res.json()) as VoiceInteractionItem;
        setAskReply(data);
        void loadSettings();
      }
    } finally {
      setAsking(false);
    }
  };

  if (!settings) {
    return (
      <section className="card">
        <h2>{u("lama.atur.judul", "Pengaturan")}</h2>
        <p className="muted">{errorMsg ?? u("lama.atur.memuat", "Memuat konfigurasi...")}</p>
      </section>
    );
  }

  // Edge hanya ditawarkan bila paketnya memang terpasang dan sedang dipilih
  const edge = settings.voice.tts_engine === "edge" || !!voiceStatus?.tts_status?.edge;

  return (
    <div className="panel-grid">
      {/* Header & Simpan */}
      {tampil("simpan") && (
      <section className="card">
        <div className="analysis-toolbar">
          <div>
            <h2 style={{ marginBottom: 4 }}>{u("lama.atur.kepala", "Pengaturan Aplikasi & Radio")}</h2>
            <div className="muted" style={{ fontSize: 12 }}>
              {u("lama.atur.disimpan_ke", "Semua perubahan disimpan ke")} <code>config.toml</code>{u("lama.atur.kunci_dari", ". API Key Gemini dibaca dari")}{" "}
              <code>.env</code>:{" "}
              <strong className={settings.has_gemini_api_key ? "ok-text" : "warn-text"}>
                {settings.has_gemini_api_key ? u("lama.atur.terisi", "TERISI") : u("lama.atur.belum_isi", "BELUM DIISI (MODE MOCK)")}
              </strong>
            </div>
          </div>
          <div className="toolbar-actions">
            <button
              type="button"
              className="btn-secondary"
              disabled={saving}
              onClick={() => void loadSettings()}
            >
              {u("lama.atur.muat", "Muat Ulang")}
            </button>
            <button
              type="button"
              className="btn-primary"
              disabled={saving}
              onClick={() => void handleSave()}
            >
              {saving ? u("lama.atur.menyimpan", "Menyimpan...") : u("lama.atur.simpan", "Simpan Pengaturan")}
            </button>
          </div>
        </div>

        {saveMessage && (
          <p
            className={restartRequired ? "warn-text" : "ok-text"}
            style={{ marginTop: 10, marginBottom: 0, fontSize: 13 }}
          >
            {saveMessage}
          </p>
        )}
        {errorMsg && (
          <p className="crit-text" style={{ marginTop: 10, marginBottom: 0, fontSize: 13 }}>
            {errorMsg}
          </p>
        )}
      </section>
      )}

      {voiceStatus && voiceStatus.warnings && voiceStatus.warnings.length > 0 && (
        <section
          className="card"
          style={{ borderColor: "var(--orange)" }}
          aria-label={u("lama.atur.awas_aria", "Peringatan Perangkat dan Layanan")}
        >
          <h2 style={{ color: "var(--orange)" }}>
            {u("lama.atur.awas", "Peringatan Perangkat & Layanan (")}{voiceStatus.warnings.length})
          </h2>
          <p className="muted" style={{ marginTop: 0, fontSize: 12 }}>
            {u("lama.atur.awas_isi", "Aplikasi tetap berjalan penuh — dashboard telemetri & pelatih AI tetap aktif.")}
          </p>
          <div className="event-list">
            {voiceStatus.warnings.map((w) => (
              <div key={w.component} className="event-row">
                <span
                  className="event-code"
                  style={{ borderColor: "var(--orange)", color: "var(--orange)" }}
                >
                  {w.component.toUpperCase()}
                </span>
                <span>{kalimat({ ...w, text: w.message })}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid-2">
        {/* 1. UDP & Forwarder */}
        {tampil("udp") && (
        <section className="card">
          <h2>{u("lama.atur.udp", "Koneksi UDP & Forwarder (AiMotor)")}</h2>
          <div className="analysis-toolbar">
            <div className="toolbar-field">
              <label htmlFor="udp-host">{u("lama.atur.host", "UDP Listen Host")}</label>
              <input
                id="udp-host"
                type="text"
                value={settings.udp.listen_host}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    udp: { ...settings.udp, listen_host: e.target.value },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="udp-port">{u("lama.atur.port", "UDP Port")}</label>
              <input
                id="udp-port"
                type="number"
                min={1024}
                max={65535}
                value={settings.udp.listen_port}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    udp: { ...settings.udp, listen_port: Number(e.target.value) || 20777 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="udp-format">{u("lama.atur.format", "Format UDP")}</label>
              <select
                id="udp-format"
                value={settings.udp.format}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    udp: { ...settings.udp, format: Number(e.target.value) },
                  })
                }
              >
                <option value={2025}>{u("lama.atur.f2025", "2025 (F1 25 Standar · 22 mobil)")}</option>
                <option value={2026}>{u("lama.atur.f2026", "2026 (Season Pack · 24 mobil)")}</option>
              </select>
            </div>
            <div className="toolbar-field">
              <label htmlFor="udp-swap">{u("lama.atur.tukar", "Swap Grid/DriverStatus")}</label>
              <select
                id="udp-swap"
                value={String(settings.udp.lapdata_swap_status_grid)}
                onChange={(e) => {
                  const v = e.target.value;
                  const parsed = v === "auto" ? "auto" : v === "true";
                  setSettings({
                    ...settings,
                    udp: { ...settings.udp, lapdata_swap_status_grid: parsed },
                  });
                }}
              >
                <option value="auto">{u("lama.atur.tukar_auto", "Auto (Deteksi otomatis)")}</option>
                <option value="true">{u("lama.atur.ya", "True")}</option>
                <option value="false">{u("lama.atur.tidak", "False")}</option>
              </select>
            </div>
          </div>

          <div className="analysis-toolbar" style={{ marginTop: 12 }}>
            <div className="toolbar-field">
              <label htmlFor="fwd-enabled">{u("lama.atur.forwarder", "Forwarder UDP")}</label>
              <button
                id="fwd-enabled"
                type="button"
                className={settings.forwarder.enabled ? "btn-primary" : "btn-secondary"}
                onClick={() =>
                  setSettings({
                    ...settings,
                    forwarder: {
                      ...settings.forwarder,
                      enabled: !settings.forwarder.enabled,
                    },
                  })
                }
              >
                {settings.forwarder.enabled ? u("lama.atur.teruskan", "AKTIF (TERUSKAN)") : u("lama.radio.nonaktif", "NONAKTIF")}
              </button>
            </div>
            <div className="toolbar-field" style={{ flex: 1 }}>
              <label htmlFor="fwd-targets">{u("lama.atur.target", "Target Forwarder (pisahkan koma)")}</label>
              <input
                id="fwd-targets"
                type="text"
                value={targetsText}
                onChange={(e) => setTargetsText(e.target.value)}
                placeholder="127.0.0.1:20778"
              />
            </div>
            {!tanpaPerekam && (
            <div className="toolbar-field">
              <label htmlFor="rec-enabled">{u("lama.atur.perekam", "Perekam .bin")}</label>
              <button
                id="rec-enabled"
                type="button"
                className={settings.recorder.enabled ? "btn-primary" : "btn-secondary"}
                onClick={() =>
                  setSettings({
                    ...settings,
                    recorder: {
                      ...settings.recorder,
                      enabled: !settings.recorder.enabled,
                    },
                  })
                }
              >
                {settings.recorder.enabled ? u("lama.atur.rekam", "REKAM AKTIF") : u("lama.radio.nonaktif", "NONAKTIF")}
              </button>
            </div>
            )}
          </div>
        </section>
        )}

        {/* 2. PTT & Suara */}
        {tampil("ptt") && (
        <section className="card">
          <h2>{u("lama.atur.ptt", "Push-to-Talk (PTT) & Suara")}</h2>
          <div className="analysis-toolbar">
            <div className="toolbar-field">
              <label htmlFor="ptt-device">{u("lama.atur.perangkat", "Perangkat PTT")}</label>
              <select
                id="ptt-device"
                value={settings.ptt.device}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ptt: {
                      ...settings.ptt,
                      device: e.target.value as "joystick" | "keyboard" | "mock",
                    },
                  })
                }
              >
                <option value="joystick">{u("lama.atur.setir", "Setir / Joystick (setir USB)")}</option>
                <option value="keyboard">{u("lama.atur.keyboard", "Keyboard")}</option>
                <option value="mock">{u("lama.atur.mock", "Mock (Tes)")}</option>
              </select>
            </div>
            <div className="toolbar-field">
              <label htmlFor="ptt-joy-name">{u("lama.atur.filter", "Filter Nama Setir")}</label>
              <input
                id="ptt-joy-name"
                type="text"
                value={settings.ptt.joystick_name_contains}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ptt: { ...settings.ptt, joystick_name_contains: e.target.value },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="ptt-btn">{u("lama.atur.tombol", "Nomor Tombol Setir")}</label>
              <input
                id="ptt-btn"
                type="number"
                min={0}
                max={64}
                value={settings.ptt.joystick_button}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ptt: { ...settings.ptt, joystick_button: Number(e.target.value) || 0 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="ptt-key">{u("lama.atur.cadangan", "Keyboard Fallback")}</label>
              <input
                id="ptt-key"
                type="text"
                value={settings.ptt.keyboard_key}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ptt: { ...settings.ptt, keyboard_key: e.target.value },
                  })
                }
              />
            </div>
          </div>

          <div className="analysis-toolbar" style={{ marginTop: 12 }}>
            <div className="toolbar-field" style={{ flex: 1 }}>
              <label htmlFor="voice-volume">
                {u("lama.atur.volume", "Volume Suara Radio (")}{Math.round(settings.voice.volume * 100)}%)
              </label>
              <input
                id="voice-volume"
                type="range"
                min={0}
                max={100}
                value={Math.round(settings.voice.volume * 100)}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: {
                      ...settings.voice,
                      volume: Number(e.target.value) / 100,
                    },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="stt-engine">{u("lama.atur.stt", "Engine STT")}</label>
              <select
                id="stt-engine"
                value={settings.voice.stt_engine ?? "gemini"}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: { ...settings.voice, stt_engine: e.target.value },
                  })
                }
              >
                <option value="gemini">{u("lama.atur.stt_gemini", "Gemini Audio (1 Panggilan · Utama)")}</option>
                <option value="whisper">{u("lama.atur.stt_whisper", "Whisper Lokal (Offline)")}</option>
                <option value="mock">{u("lama.atur.mock", "Mock (Tes)")}</option>
              </select>
            </div>
            <div className="toolbar-field">
              <label htmlFor="stt-model">{u("lama.atur.model", "Model Whisper (Cadangan)")}</label>
              <select
                id="stt-model"
                value={settings.voice.stt_model}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: { ...settings.voice, stt_model: e.target.value },
                  })
                }
              >
                <option value="tiny">{u("lama.atur.tiny", "tiny (tercepat)")}</option>
                <option value="base">base</option>
                <option value="small">small</option>
                <option value="mock">mock</option>
              </select>
            </div>
            <div className="toolbar-field">
              <label htmlFor="tts-engine">{u("lama.atur.tts", "Engine TTS")}</label>
              <select
                id="tts-engine"
                value={settings.voice.tts_engine}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: { ...settings.voice, tts_engine: e.target.value },
                  })
                }
              >
                <option value="windows">{u("lama.atur.tts_windows", "Suara Windows (di laptop)")}</option>
                {edge && <option value="edge">{u("lama.atur.tts_edge", "Edge TTS (Online · ArdiNeural)")}</option>}
                <option value="piper">{u("lama.atur.tts_piper", "Piper Lokal (Offline)")}</option>
                <option value="mock">{u("lama.atur.tts_mock", "Mock (Teks saja)")}</option>
              </select>
            </div>
          </div>

          {edge && (
          <div className="analysis-toolbar" style={{ marginTop: 10 }}>
            <div className="toolbar-field">
              <label htmlFor="edge-voice">{u("lama.atur.suara", "Suara Edge TTS")}</label>
              <input
                id="edge-voice"
                type="text"
                value={settings.voice.edge_voice}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: { ...settings.voice, edge_voice: e.target.value },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="edge-rate">{u("lama.atur.laju", "Kecepatan Edge")}</label>
              <input
                id="edge-rate"
                type="text"
                value={settings.voice.edge_rate}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: { ...settings.voice, edge_rate: e.target.value },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="edge-timeout">{u("lama.atur.batas", "Timeout Edge (detik)")}</label>
              <input
                id="edge-timeout"
                type="number"
                min={0.2}
                max={15}
                step={0.1}
                value={settings.voice.edge_timeout_s}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    voice: {
                      ...settings.voice,
                      edge_timeout_s: Number(e.target.value) || 1.5,
                    },
                  })
                }
              />
            </div>
          </div>
          )}
          {voiceStatus && (
            <div className="muted" style={{ marginTop: 10, fontSize: 12 }}>
              <div>
                {u("lama.atur.aktif", "Status aktif: PTT")} <strong>{voiceStatus.ptt_mode}</strong>
                {voiceStatus.ptt_device_name ? (
                  <>
                    {" "}
                    (<strong>{voiceStatus.ptt_device_name}</strong>)
                  </>
                ) : null}{" "}
                · STT{" "}
                <strong>
                  {(settings.voice.stt_engine ?? "gemini") === "gemini" && !voiceStatus.mocks.llm && !voiceStatus.jawaban_lokal
                    ? "Gemini Audio"
                    : voiceStatus.mocks.stt
                      ? "mock"
                      : "faster-whisper"}
                </strong>{" "}
                · LLM{" "}
                <strong>{voiceStatus.jawaban_lokal ? u("lama.atur.lokal", "jawaban lokal") : voiceStatus.mocks.llm ? "mock" : "Gemini"}</strong> · TTS{" "}
                <strong>
                  {voiceStatus.mocks.tts
                    ? "mock"
                    : voiceStatus.tts_status?.engine === "edge"
                      ? `Edge (${voiceStatus.tts_status.voice ?? settings.voice.edge_voice})`
                      : voiceStatus.tts_status?.engine === "windows"
                        ? "Windows"
                        : "Piper"}
                </strong>
                {voiceStatus.tts_status && !voiceStatus.mocks.tts ? (
                  <>
                    {" "}
                    {u("lama.atur.terakhir", "· Terakhir:")} <strong>{voiceStatus.tts_status.last_engine_used}</strong> {u("lama.atur.cache", "· Cache:")}{" "}
                    <strong>{voiceStatus.tts_status.cache_entries}</strong> {u("lama.atur.frasa", "frasa")}
                  </>
                ) : null}
              </div>
              {voiceStatus.tts_status?.failover_active ? (
                <div className="warn-text" style={{ marginTop: 4 }}>
                  {u("lama.atur.failover", "Failover TTS aktif ke")}{" "}
                  <strong>{voiceStatus.tts_status.fallback_engine ?? "piper"}</strong>
                  {voiceStatus.tts_status.last_failover_reason
                    ? ` (${voiceStatus.tts_status.last_failover_reason})`
                    : ""}
                  .
                </div>
              ) : null}
              <div style={{ marginTop: 4 }}>
                {u("lama.atur.controller", "Perangkat setir/controller terdeteksi:")}{" "}
                <strong>
                  {voiceStatus.detected_joysticks && voiceStatus.detected_joysticks.length > 0
                    ? voiceStatus.detected_joysticks.join(", ")
                    : u("lama.atur.tidak_ada", "tidak ada")}
                </strong>
              </div>
            </div>
          )}
        </section>
        )}
      </div>

      <div className="grid-2">
        {/* 3. Cerewet Pelatih AI */}
        {tampil("pelatih") && (
        <section className="card">
          <h2>{u("lama.atur.cerewet", "Cerewet Pelatih AI")}</h2>
          <div className="analysis-toolbar">
            <div className="toolbar-field">
              <label htmlFor="coach-toggle">{u("lama.atur.status_pelatih", "Status Pelatih")}</label>
              <button
                id="coach-toggle"
                type="button"
                className={settings.coach.enabled ? "btn-primary" : "btn-secondary"}
                onClick={() =>
                  setSettings({
                    ...settings,
                    coach: { ...settings.coach, enabled: !settings.coach.enabled },
                  })
                }
              >
                {settings.coach.enabled ? u("lama.atur.nyala", "AKTIF") : u("lama.radio.nonaktif", "NONAKTIF")}
              </button>
            </div>
            <div className="toolbar-field">
              <label>{u("lama.atur.preset", "Preset Cerewet")}</label>
              <div style={{ display: "flex", gap: 6 }}>
                {[
                  { label: u("lama.atur.pendiam", "Pendiam"), val: 0.25 },
                  { label: u("lama.atur.normal", "Normal"), val: 0.12 },
                  { label: u("lama.atur.cerewet_opsi", "Cerewet"), val: 0.05 },
                ].map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    className={
                      Math.abs(settings.coach.min_time_loss_s - preset.val) < 0.01
                        ? "btn-primary"
                        : "btn-secondary"
                    }
                    onClick={() =>
                      setSettings({
                        ...settings,
                        coach: { ...settings.coach, min_time_loss_s: preset.val },
                      })
                    }
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="toolbar-field">
              <label htmlFor="coach-loss">{u("lama.atur.ambang", "Ambang Loss (detik)")}</label>
              <input
                id="coach-loss"
                type="number"
                step={0.01}
                min={0.01}
                max={2.0}
                value={settings.coach.min_time_loss_s}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    coach: {
                      ...settings.coach,
                      min_time_loss_s: Number(e.target.value) || 0.12,
                    },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="coach-lead">{u("lama.atur.jarak", "Jarak Aba-aba (m)")}</label>
              <input
                id="coach-lead"
                type="number"
                min={50}
                max={500}
                value={settings.coach.cue_lead_m}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    coach: { ...settings.coach, cue_lead_m: Number(e.target.value) || 250 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="coach-gap">{u("lama.atur.battle", "Diam Battle (< detik)")}</label>
              <input
                id="coach-gap"
                type="number"
                step={0.1}
                min={0}
                max={5}
                value={settings.coach.quiet_gap_s}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    coach: { ...settings.coach, quiet_gap_s: Number(e.target.value) || 0 },
                  })
                }
              />
            </div>
          </div>
        </section>
        )}

        {/* 4. Ambang Radio Otomatis */}
        {tampil("radio") && (
        <section className="card">
          <h2>{u("lama.atur.otomatis", "Radio Otomatis (Tanpa LLM)")}</h2>
          <div className="analysis-toolbar">
            <div className="toolbar-field">
              <label htmlFor="alerts-enabled">{u("lama.atur.status_otomatis", "Status Radio Otomatis")}</label>
              <button
                id="alerts-enabled"
                type="button"
                className={settings.alerts.enabled ? "btn-primary" : "btn-secondary"}
                onClick={() =>
                  setSettings({
                    ...settings,
                    alerts: { ...settings.alerts, enabled: !settings.alerts.enabled },
                  })
                }
              >
                {settings.alerts.enabled ? u("lama.atur.nyala", "AKTIF") : u("lama.radio.nonaktif", "NONAKTIF")}
              </button>
            </div>
            <div className="toolbar-field">
              <label htmlFor="engineer-radio-chatter">{u("lama.atur.kabar", "Kabar Otomatis Engineer")}</label>
              <select
                id="engineer-radio-chatter"
                value={settings.engineer.radio_chatter ?? "normal"}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    engineer: { ...settings.engineer, radio_chatter: e.target.value },
                  })
                }
              >
                <option value="off">{u("lama.atur.kabar_off", "Off (Mati)")}</option>
                <option value="minimal">{u("lama.atur.kabar_minimal", "Minimal (Kejadian Penting)")}</option>
                <option value="normal">{u("lama.atur.kabar_normal", "Normal (Update Lap + Kejadian)")}</option>
                <option value="full">{u("lama.atur.kabar_full", "Full (Update Lap + Lap Time + Kejadian)")}</option>
              </select>
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-wear">{u("lama.atur.wear", "Wear Ban (%)")}</label>
              <input
                id="alert-wear"
                type="number"
                value={settings.alerts.tyre_wear_pct}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: { ...settings.alerts, tyre_wear_pct: Number(e.target.value) || 60 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-tyre-temp">{u("lama.atur.suhu_ban", "Suhu Ban (°C)")}</label>
              <input
                id="alert-tyre-temp"
                type="number"
                value={settings.alerts.tyre_temp_high_c}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: {
                      ...settings.alerts,
                      tyre_temp_high_c: Number(e.target.value) || 110,
                    },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-brake-temp">{u("lama.atur.suhu_rem", "Suhu Rem (°C)")}</label>
              <input
                id="alert-brake-temp"
                type="number"
                value={settings.alerts.brake_temp_high_c}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: {
                      ...settings.alerts,
                      brake_temp_high_c: Number(e.target.value) || 1000,
                    },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-fuel">{u("lama.atur.fuel", "Margin Fuel (lap)")}</label>
              <input
                id="alert-fuel"
                type="number"
                step={0.1}
                value={settings.alerts.fuel_laps_margin}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: {
                      ...settings.alerts,
                      fuel_laps_margin: Number(e.target.value) || 0.3,
                    },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-drs">{u("lama.atur.drs", "DRS Gap (detik)")}</label>
              <input
                id="alert-drs"
                type="number"
                step={0.1}
                value={settings.alerts.drs_gap_s}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: { ...settings.alerts, drs_gap_s: Number(e.target.value) || 1.0 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="alert-rain">{u("lama.atur.hujan", "Info Hujan (menit)")}</label>
              <input
                id="alert-rain"
                type="number"
                value={settings.alerts.rain_warning_min}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    alerts: { ...settings.alerts, rain_warning_min: Number(e.target.value) || 5 },
                  })
                }
              />
            </div>
            <div className="toolbar-field">
              <label htmlFor="dash-steer-lock">{u("lama.atur.lock", "Steering Lock (°)")}</label>
              <input
                id="dash-steer-lock"
                type="number"
                min={90}
                max={1080}
                step={10}
                value={settings.dashboard?.steering_lock_deg ?? 360}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    dashboard: {
                      steering_lock_deg: Number(e.target.value) || 360,
                    },
                  })
                }
              />
            </div>
          </div>
        </section>
        )}
      </div>

      {/* 5. Uji Cepat Race Engineer & Log Radio Otomatis */}
      <div className="grid-2">
        {tampil("tanya") && (
        <section className="card">
          <h2>{u("lama.atur.uji", "Uji Cepat Race Engineer")}</h2>
          <div className="analysis-toolbar">
            <div className="toolbar-field" style={{ flex: 1 }}>
              <label htmlFor="eng-question">{u("lama.atur.tanya", "Pertanyaan ke Engineer")}</label>
              <input
                id="eng-question"
                type="text"
                value={askInput}
                onChange={(e) => setAskInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleAskEngineer();
                }}
              />
            </div>
            <button
              type="button"
              className="btn-primary"
              disabled={asking}
              onClick={() => void handleAskEngineer()}
            >
              {asking ? u("lama.atur.memproses", "Memproses...") : u("lama.atur.tombol_tanya", "Tanya Engineer")}
            </button>
          </div>
          {askReply && (
            <div className="coach-cue-banner" style={{ marginTop: 12 }}>
              <div className="pill-label">
                {u("lama.atur.jawaban", "JAWABAN ENGINEER · LLM")} {askReply.latency.llm_s.toFixed(3)}s · TTS{" "}
                {askReply.latency.tts_start_s.toFixed(3)}s · TOTAL{" "}
                {askReply.latency.total_s.toFixed(3)}s
                {askReply.latency.tts_engine ? ` (${askReply.latency.tts_engine})` : ""}
              </div>
              <div className="coach-cue-text">“{askReply.answer}”</div>
            </div>
          )}
        </section>
        )}

        {tampil("log") && (
        <section className="card">
          <h2>{u("lama.atur.log", "Log Radio Otomatis Terbaru")}</h2>
          {liveAlerts && liveAlerts.recent_alerts.length > 0 ? (
            <div className="event-list" style={{ maxHeight: 180 }}>
              {liveAlerts.recent_alerts.map((a, idx) => (
                <div key={`${a.rule}-${a.session_time}-${idx}`} className="event-row">
                  <span className="event-code">{a.priority_name}</span>
                  <span>{kalimat(a)}</span>
                  <span className="muted" style={{ marginLeft: "auto" }}>
                    L{a.lap_num}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">{u("lama.atur.log_kosong", "Belum ada peringatan radio otomatis pada sesi ini.")}</p>
          )}
        </section>
        )}
      </div>
    </div>
  );
}
