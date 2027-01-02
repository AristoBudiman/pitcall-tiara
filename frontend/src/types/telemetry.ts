export interface WeatherForecastSample {
  session_type: number;
  time_offset: number;
  weather: number;
  weather_name: string;
  track_temperature: number;
  track_temperature_change: number;
  air_temperature: number;
  air_temperature_change: number;
  rain_percentage: number;
}

export interface SessionPayload {
  session_uid: string;
  packet_format: number;
  session_time: number;
  track_id: number;
  track_name: string;
  session_type: number;
  session_type_name: string;
  formula: number;
  total_laps: number;
  track_length: number;
  weather: number;
  weather_name: string;
  track_temperature: number;
  air_temperature: number;
  session_time_left: number;
  session_duration: number;
  pit_speed_limit: number;
  game_paused: boolean;
  safety_car_status: number;
  safety_car_name: string;
  num_safety_car_periods: number;
  num_virtual_safety_car_periods: number;
  num_red_flag_periods: number;
  pit_stop_window_ideal_lap: number;
  pit_stop_window_latest_lap: number;
  pit_stop_rejoin_position: number;
  sector2_lap_distance_start: number;
  sector3_lap_distance_start: number;
  forecast_accuracy: number;
  weather_forecast: WeatherForecastSample[];
}

export interface WheelsPayload {
  order: string[]; // ["RL", "RR", "FL", "FR"]
  surface_temp: number[];
  inner_temp: number[];
  pressure: number[];
  brake_temp: number[];
  wear: number[];
  tyre_damage: number[];
  brake_damage: number[];
  tyre_blisters: number[];
}

export interface DamagePayload {
  front_left_wing: number;
  front_right_wing: number;
  rear_wing: number;
  floor: number;
  diffuser: number;
  sidepod: number;
  drs_fault: boolean;
  ers_fault: boolean;
  gearbox: number;
  engine: number;
  engine_mguh_wear: number;
  engine_es_wear: number;
  engine_ce_wear: number;
  engine_ice_wear: number;
  engine_mguk_wear: number;
  engine_tc_wear: number;
  engine_blown: boolean;
  engine_seized: boolean;
}

export interface CarSetupPayload {
  front_wing: number;
  rear_wing: number;
  next_front_wing: number;
  on_throttle: number;
  off_throttle: number;
  front_camber: number;
  rear_camber: number;
  front_toe: number;
  rear_toe: number;
  front_suspension: number;
  rear_suspension: number;
  front_anti_roll_bar: number;
  rear_anti_roll_bar: number;
  front_suspension_height: number;
  rear_suspension_height: number;
  brake_pressure: number;
  brake_bias: number;
  engine_braking: number;
  tyre_pressure: number[]; // RL, RR, FL, FR
  ballast: number;
  fuel_load: number;
}

export interface MotionExPayload {
  suspension_position: number[];
  suspension_velocity: number[];
  wheel_speed: number[];
  wheel_slip_ratio: number[];
  wheel_slip_angle: number[];
  wheel_vert_force: number[];
  front_aero_height: number;
  rear_aero_height: number;
  front_roll_angle: number;
  rear_roll_angle: number;
  front_wheels_angle: number;
}

export interface TyreSetItem {
  index: number;
  actual_compound: number;
  visual_compound: number;
  compound_name: string;
  wear: number;
  available: boolean;
  life_span: number;
  usable_life: number;
  lap_delta_ms: number;
  fitted: boolean;
}

export interface TyreSetsPayload {
  fitted_idx: number;
  sets: TyreSetItem[];
}

export interface StintHistoryItem {
  stint: number;
  end_lap: number;
  actual_compound: number;
  visual_compound: number;
  compound_name: string;
}

export interface FinalClassificationItem {
  car_index: number;
  is_player: boolean;
  driver_name: string;
  position: number;
  grid_position: number;
  num_laps: number;
  points: number;
  num_pit_stops: number;
  result_status: number;
  best_lap_time_ms: number;
  total_race_time: number;
  penalties_time: number;
  stints: { visual_compound: number; compound_name: string; end_lap: number }[];
}

export interface LapPositionsSeries {
  car_index: number;
  driver_name: string;
  is_player: boolean;
  positions: number[];
}

export interface LapPositionsPayload {
  num_laps: number;
  lap_start: number;
  series: LapPositionsSeries[];
}

export interface PlayerPayload {
  car_index: number;
  driver_name: string;
  position: number;
  lap_num: number;
  lap_distance: number;
  speed: number;
  gear: number;
  suggested_gear: number;
  rpm: number;
  max_rpm: number;
  rev_lights_percent: number;
  rev_lights_bit_value: number;
  throttle: number;
  brake: number;
  steer: number;
  drs: boolean;
  drs_allowed: boolean;
  drs_activation_distance: number;
  engine_temp: number;
  current_lap_time_ms: number;
  last_lap_time_ms: number;
  best_lap_ms: number | null;
  sector1_ms: number;
  sector2_ms: number;
  sector: number;
  current_lap_invalid: boolean;
  live_delta_s: number | null;
  pit_status: number;
  num_pit_stops: number;
  penalties_s: number;
  warnings: number;
  ers_store_energy: number;
  ers_max_energy: number;
  ers_pct: number;
  ers_deploy_mode: number;
  ers_deploy_mode_name: string;
  ers_harvested_mguk: number;
  ers_harvested_mguh: number;
  ers_deployed: number;
  fuel_in_tank: number;
  fuel_capacity: number;
  fuel_remaining_laps: number;
  fuel_mix: number;
  fuel_mix_name: string;
  front_brake_bias: number;
  tyre_compound: number;
  tyre_compound_name: string;
  tyre_age_laps: number;
  wheels: WheelsPayload;
  damage: DamagePayload;
  setup?: CarSetupPayload | null;
  motion_ex?: MotionExPayload | null;
  tyre_sets?: TyreSetsPayload | null;
  stints?: StintHistoryItem[];
}

export interface CarRowPayload {
  car_index: number;
  is_player: boolean;
  is_teammate?: boolean;
  driver_name: string;
  driver_short?: string;
  team_id: number;
  team_name?: string;
  team_color?: string;
  race_number: number;
  position: number;
  lap_num: number;
  lap_distance: number;
  gap_front_ms: number;
  gap_leader_ms: number;
  last_lap_ms: number;
  current_lap_ms: number;
  tyre_compound: number;
  tyre_compound_name: string;
  tyre_age_laps: number;
  pit_status: number;
  num_pit_stops: number;
  penalties_s: number;
  warnings: number;
  drs: boolean;
  x: number;
  z: number;
  /** Spesifikasi: -1 tidak diketahui, 0 tidak ada, 1 hijau, 2 biru, 3 kuning. Tidak ada di replay lama. */
  fia_flag?: number;
  driver_status?: number;
  result_status?: number;
  pit_stop_ms?: number;
}

export interface EventPayload {
  session_time: number;
  frame_identifier: number;
  code: string;
  summary: string;
  details: Record<string, unknown>;
}

export interface CoachReference {
  mode: "best" | "ideal" | "custom";
  lap_id: number | null;
  lap_time_ms: number;
  source_lap_ids: number[];
}

export interface CornerDef {
  corner_number: number;
  name: string;
  brake_start_m: number;
  apex_m: number;
  throttle_on_m: number;
  exit_end_m: number;
}

export interface CornerMetric {
  corner_number: number;
  name: string;
  brake_start_m: number | null;
  ref_brake_start_m: number | null;
  brake_delta_m: number | null;
  brake_peak: number;
  ref_brake_peak: number;
  brake_duration_m: number;
  min_speed_kph: number;
  ref_min_speed_kph: number;
  min_speed_delta_kph: number;
  throttle_on_m: number | null;
  ref_throttle_on_m: number | null;
  throttle_delta_m: number | null;
  exit_speed_kph: number;
  ref_exit_speed_kph: number;
  exit_speed_delta_kph: number;
  min_gear: number;
  ref_min_gear: number;
  time_loss_s: number;
}

export interface CoachCueItem {
  corner_number: number;
  corner_name: string;
  reason: string;
  time_loss_s: number;
  text: string;
  trigger_distance_m: number;
  source_lap: number;
  delivered_lap: number | null;
  delivered_at_session_time: number | null;
  delivered_at_distance_m: number | null;
}

export interface VoiceQueueItem {
  id: number;
  priority: number;
  priority_name: string;
  source: string;
  text: string;
  created_at: number;
}

export interface CoachSnapshot {
  enabled: boolean;
  reference_mode: "best" | "ideal";
  min_time_loss_s: number;
  cue_lead_m: number;
  quiet_gap_s: number;
  quiet_reason: string | null;
  track_id: number;
  reference: CoachReference | null;
  corners: CornerDef[];
  last_analyzed_lap_number: number | null;
  worst_corners: CornerMetric[];
  corner_metrics: CornerMetric[];
  pending_cues: CoachCueItem[];
  last_cue: CoachCueItem | null;
  recent_cues: CoachCueItem[];
  voice_queue: VoiceQueueItem[];
}

export interface VoiceLatencyItem {
  stt_s: number;
  llm_s: number;
  tts_start_s: number;
  total_s: number;
  target_s: number;
  within_target: boolean;
  tts_engine?: string;
}

export interface VoiceInteractionItem {
  transcript: string;
  answer: string;
  latency: VoiceLatencyItem;
  message_id: number;
  created_at: number;
}

export interface VoiceDeviceWarning {
  component: string;
  severity: string;
  message: string;
}

export interface VoiceTtsStatus {
  edge?: boolean;
  suara_kosong?: boolean;
  engine: string;
  voice?: string;
  rate?: string;
  last_engine_used: string;
  failover_active: boolean;
  failover_count: number;
  last_failover_reason: string;
  fallback_engine: string | null;
  cache_entries: number;
}

export interface VoiceStatusPayload {
  started: boolean;
  volume: number;
  ptt_mode: string;
  ptt_pressed: boolean;
  /** Hanya dari PitCall: yang sedang dilakukan kru setelah tombol bicara. */
  kru?: "dengar" | "jawab" | "cari" | "bicara" | null;
  tenang?: boolean;
  ptt_device_name?: string;
  detected_joysticks?: string[];
  /** Hanya ada bila dijalankan bersama PitCall: pertanyaan dijawab di laptop, tanpa Gemini. */
  jawaban_lokal?: boolean;
  mocks: {
    ptt: boolean;
    recorder: boolean;
    stt: boolean;
    llm: boolean;
    tts: boolean;
  };
  preloaded?: {
    stt: boolean;
    tts: boolean;
  };
  tts_status?: VoiceTtsStatus;
  warnings?: VoiceDeviceWarning[];
  latency_target_s: number;
  last_interaction: VoiceInteractionItem | null;
  recent_interactions: VoiceInteractionItem[];
  voice_queue: VoiceQueueItem[];
}

export interface AutoAlertItem {
  rule: string;
  priority: number;
  priority_name: string;
  text: string;
  session_time: number;
  lap_num: number;
}

export interface AlertsSnapshot {
  enabled: boolean;
  last_alert: AutoAlertItem | null;
  recent_alerts: AutoAlertItem[];
}

export interface SettingsPayload {
  udp: {
    listen_host: string;
    listen_port: number;
    format: number;
    lapdata_swap_status_grid: "auto" | boolean;
  };
  forwarder: {
    enabled: boolean;
    targets: string[];
  };
  recorder: {
    enabled: boolean;
    folder: string;
  };
  api: {
    host: string;
    port: number;
  };
  coach: {
    enabled: boolean;
    min_time_loss_s: number;
    cue_lead_m: number;
    quiet_gap_s: number;
    reference: "best" | "ideal";
  };
  engineer: {
    model: string;
    max_words: number;
    radio_chatter?: string;
  };
  voice: {
    stt_engine?: string;
    stt_model: string;
    stt_language: string;
    stt_cpu_threads?: number;
    tts_engine: string;
    edge_voice: string;
    edge_rate: string;
    edge_timeout_s: number;
    piper_voice: string;
    piper_executable: string;
    volume: number;
    latency_target_s: number;
  };
  ptt: {
    device: "joystick" | "keyboard" | "mock";
    joystick_name_contains: string;
    joystick_button: number;
    keyboard_key: string;
  };
  alerts: AlertThresholds & { enabled: boolean };
  dashboard?: {
    steering_lock_deg: number;
  };
  has_gemini_api_key: boolean;
}

export interface LiveSnapshot {
  connected: boolean;
  packets_processed: number;
  session: SessionPayload;
  player: PlayerPayload;
  cars: CarRowPayload[];
  track_outline: [number, number][];
  events: EventPayload[];
  final_classification?: FinalClassificationItem[];
  lap_positions?: LapPositionsPayload | null;
  coach?: CoachSnapshot | null;
  alerts?: AlertsSnapshot | null;
  voice?: VoiceStatusPayload | null;
}

export interface AlertThresholds {
  tyre_wear_pct: number;
  tyre_temp_high_c: number;
  brake_temp_high_c: number;
  fuel_laps_margin: number;
  drs_gap_s: number;
  rain_warning_min: number;
  steering_lock_deg?: number;
}

export interface SessionSummary {
  session_uid: string;
  packet_format: number;
  track_id: number;
  session_type: number;
  formula: number;
  track_length: number;
  total_laps: number;
  weather: number;
  track_temperature: number;
  air_temperature: number;
  started_at: string;
  updated_at: string;
  lap_count: number;
  best_lap_ms: number | null;
}

export interface LapSummary {
  id: number;
  session_uid: string;
  lap_number: number;
  car_index: number;
  track_id: number;
  team_id: number;
  formula: number;
  lap_time_ms: number;
  sector1_ms: number;
  sector2_ms: number;
  sector3_ms: number;
  is_valid: number;
  is_pit_lap: number;
  tyre_compound: number;
  tyre_age_laps: number;
  fuel_start_kg: number;
  fuel_end_kg: number;
  created_at: string;
}

export interface TraceChannels {
  times_s: number[];
  speed: number[];
  throttle: number[];
  brake: number[];
  steer: number[];
  gear: number[];
  rpm: number[];
  x: number[];
  z: number[];
}

export interface MiniSector {
  index: number;
  start_m: number;
  end_m: number;
  time_a_s: number;
  time_b_s: number;
  delta_s: number;
  status: "faster" | "slower" | "neutral";
  points: [number, number][];
}

export interface LapCompareResponse {
  lap_a: LapSummary;
  lap_b: LapSummary;
  step_m: number;
  track_length_m: number;
  distances: number[];
  delta_s: number[];
  a: TraceChannels;
  b: TraceChannels;
  mini_sectors: MiniSector[];
}

export type DashboardTab = "driving" | "timing" | "strategy" | "damage" | "analysis" | "coach" | "settings";
