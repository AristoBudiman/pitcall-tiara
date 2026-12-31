import { useCallback, useEffect, useRef, useState } from "react";
import type { AlertThresholds, LiveSnapshot } from "../types/telemetry";

export type WsStatus = "connecting" | "live" | "disconnected";

const DEFAULT_THRESHOLDS: AlertThresholds = {
  tyre_wear_pct: 60,
  tyre_temp_high_c: 110,
  brake_temp_high_c: 1000,
  fuel_laps_margin: 0.3,
  drs_gap_s: 1.0,
  rain_warning_min: 5,
  steering_lock_deg: 360,
};

export function useLiveTelemetry() {
  const [snapshot, setSnapshot] = useState<LiveSnapshot | null>(null);
  const [status, setStatus] = useState<WsStatus>("connecting");
  const [hz, setHz] = useState<number>(0);
  const [thresholds, setThresholds] = useState<AlertThresholds>(DEFAULT_THRESHOLDS);
  const msgTimestamps = useRef<number[]>([]);

  const refreshThresholds = useCallback(() => {
    fetch("/api/config/thresholds")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: AlertThresholds | null) => {
        if (data) setThresholds(data);
      })
      .catch(() => {
        // gunakan default jika backend belum siap
      });
  }, []);

  useEffect(() => {
    refreshThresholds();
  }, [refreshThresholds]);

  useEffect(() => {
    let cancelled = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;

    const connect = () => {
      if (cancelled) return;
      setStatus("connecting");
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${proto}//${window.location.host}/ws/live`;
      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (!cancelled) setStatus("live");
      };

      ws.onmessage = (ev) => {
        if (cancelled) return;
        try {
          const parsed = JSON.parse(ev.data) as LiveSnapshot;
          setSnapshot(parsed);

          const now = performance.now();
          msgTimestamps.current.push(now);
          msgTimestamps.current = msgTimestamps.current.filter((t) => now - t <= 1000);
          setHz(msgTimestamps.current.length);
        } catch {
          // abaikan payload rusak
        }
      };

      ws.onclose = () => {
        if (cancelled) return;
        setStatus("disconnected");
        setHz(0);
        reconnectTimer = window.setTimeout(connect, 1000);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  return { snapshot, status, hz, thresholds, refreshThresholds };
}
