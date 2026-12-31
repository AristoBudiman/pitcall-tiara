"""Mesin radio otomatis berbasis aturan (tanpa LLM) untuk peringatan & info balapan real-time."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from app.bahasa import asal, u
from app.config import AlertsConfig
from app.parser.dispatcher import ParsedPacket
from app.parser.header import WHEEL_ORDER
from app.parser.packets import (
    FastestLapDetails,
    PacketCarDamageData,
    PacketEventData,
    PenaltyDetails,
    TeamMateInPitsDetails,
)
from app.state.live_state import LiveState, f1_laps_remaining, weather_name
from app.voice.queue import VoicePriority, VoiceQueue


@dataclass(slots=True, frozen=True)
class AutoAlert:
    """Satu pesan radio otomatis yang dipicu oleh aturan telemetri."""

    rule: str
    priority: VoicePriority
    text: str
    session_time: float
    lap_num: int
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["priority"] = int(self.priority)
        d["priority_name"] = self.priority.name
        d.update(asal(self.text))
        return d


# Urutan bagian aero pada tuple kerusakan, dipakai sebagai kunci bahasa
AERO_KEYS = ("front_left_wing", "front_right_wing", "rear_wing", "floor", "diffuser", "sidepod")


# Lampiran spesifikasi "Penalty types" dan "Infringement types". Waktu 255 berarti tidak ada nilai waktu.
NO_TIME = 255
_REASONS = {
    **dict.fromkeys((3, 4, 5, 6, 35), "tabrakan"),
    **dict.fromkeys((7, 8, 9, 25, 26, 27, 28, 29), "batas_trek"),
    11: "biru",
    12: "kuning",
    17: "pit",
    **dict.fromkeys((36, 37, 38, 43), "sc"),
}
_REASON_TEXT = {
    "tabrakan": ": tabrakan. Hati-hati",
    "batas_trek": ": track limits. Jaga garis trek",
    "biru": ": blue flag diabaikan. Beri jalan",
    "kuning": ": yellow flag diabaikan",
    "pit": ": terlalu cepat di pit lane",
    "sc": ": terlalu cepat saat Safety Car",
}


def penalty_radio(d: PenaltyDetails) -> tuple[str, bool] | None:
    """Kalimat radio menurut jenis penalti dan apakah mendesak. None bila tidak perlu diucapkan (misalnya keluar dari balapan)."""
    kind, seconds = d.penalty_type, d.time if 0 < d.time < NO_TIME else 0
    if kind == 0:
        return u("peringatan.drive_through", "Penalti drive through diterima, box dalam tiga lap."), True
    if kind == 1:
        return u("peringatan.stop_go", "Penalti stop and go diterima, masuk pit segera."), True
    if kind == 2:
        return u("peringatan.penalti_grid", "Penalti grid untuk balapan berikutnya."), False
    if kind == 3:
        return u("peringatan.penalti_ingat", "Ingat, penaltimu belum dijalani."), True
    if kind == 4:
        if seconds:
            return u("peringatan.penalti", f"Penalti {seconds} detik diterima.", detik=seconds), True
        return u("peringatan.penalti_waktu", "Penalti waktu diterima."), True
    if kind == 5:
        reason = _REASONS.get(d.infringement_type)
        return u("peringatan.steward", f"Peringatan steward{_REASON_TEXT.get(reason or '', '')}.", sebab=reason), False
    if kind == 6:
        return u("peringatan.diskualifikasi", "Kita didiskualifikasi."), True
    if 10 <= kind <= 15:
        also = "berikut" if kind in (11, 13) else "sebelum" if kind in (14, 15) else None
        extra = {"berikut": " dan berikutnya", "sebelum": " dan sebelumnya"}.get(also or "", "")
        return u("peringatan.lap_dihapus", f"Lap ini{extra} tidak dihitung.", ikut=also), False
    if kind == 16:
        return None
    if kind == 17:
        return u("peringatan.black_flag", "Black flag, steward memanggil kita."), True
    return u("peringatan.pelanggaran", "Steward mencatat pelanggaran."), False


def _fmt_1dp(val: float) -> str:
    return f"{val:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _fmt_lap_ms_radio(ms: int) -> str:
    if ms <= 0:
        return ""
    total_s = ms / 1000.0
    mins = int(total_s // 60)
    secs = total_s - mins * 60.0
    sec_str = f"{secs:04.1f}".replace(".", ",")
    return f"{mins}:{sec_str}" if mins > 0 else f"{sec_str} detik"


def _blue_flag_text(state: LiveState) -> str:
    """Bendera birunya dari game; siapa yang datang dihitung dari jarak di lintasan. Tanpa nama bila tidak yakin."""
    me, length = state.player_car, float(state.session.track_length or 0)
    near: tuple[float, Any] | None = None
    if length > 0 and me.lap is not None:
        mine = (me.lap_num - 1) * length + float(me.lap.lap_distance)
        for c in state.standings:
            if c.is_player or c.lap is None or c.lap.pit_status or c.lap.result_status not in (0, 2):
                continue
            behind = (float(me.lap.lap_distance) - float(c.lap.lap_distance)) % length
            theirs = (c.lap_num - 1) * length + float(c.lap.lap_distance)
            if round((theirs + behind - mine) / length) >= 1 and behind < 700 and (near is None or behind < near[0]):
                near = (behind, c)
    if near is None:
        return u("peringatan.biru", "Blue flag, beri jalan mobil di belakang.")
    speed = float(near[1].telemetry.speed) / 3.6 if near[1].telemetry is not None else 0.0
    gap = near[0] / max(speed, 15.0)
    name = near[1].driver_name
    txt = f"Blue flag, {name} {gap:.1f} detik di belakang. Beri jalan.".replace(".", ",", 1) if "." not in name else ""
    return u("peringatan.biru", txt or "Blue flag, beri jalan mobil di belakang.", nama=name, gap=gap)


class AutoRadioEngine:
    """Evaluasi aturan radio otomatis (tanpa LLM) & kabar otomatis ala F1 pada setiap pembaruan state."""

    def __init__(
        self,
        config: AlertsConfig | None = None,
        voice_queue: VoiceQueue | None = None,
        *,
        radio_chatter: str = "normal",
        corners_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> None:
        self.config = config or AlertsConfig()
        self.voice_queue = voice_queue or VoiceQueue()
        self.radio_chatter: str = self._normalize_chatter(radio_chatter)
        self._corners_provider = corners_provider
        self._session_uid: int = 0
        self._last_fired_at: dict[str, float] = {}
        self._last_fired_frame: dict[str, int] = {}
        self._last_fired_text: dict[str, tuple[str, float]] = {}
        self._history: deque[AutoAlert] = deque(maxlen=80)

        # State pelacak transisi agar tidak spam
        self._last_wear_alert_pct: float | None = None
        self._prev_sc_status: int | None = None
        self._prev_fia_flag: int | None = None
        self._prev_car_pit_status: dict[int, int] = {}
        self._prev_damage_tuple: tuple[int, ...] | None = None
        self._prev_penalties_s: int | None = None
        self._prev_dt_pens: int | None = None
        self._prev_sg_pens: int | None = None
        self._last_pena_frame: int = -1
        self._last_pena_at: dict[int, float] = {}  # jenis penalti -> waktu event PENA terakhir
        # Pelacak histeresis & durasi bertahan untuk suhu ban dan rem
        self._tyre_temp_over_since: float | None = None
        self._tyre_temp_armed: bool = True
        self._brake_temp_over_since: float | None = None
        self._brake_temp_armed: bool = True
        self._drs_ahead_since: float | None = None
        self._drs_ahead_car_idx: int | None = None
        self._drs_behind_since: float | None = None
        self._drs_behind_car_idx: int | None = None
        # Pelacak kabar otomatis engineer ala F1 (Bug 35)
        self._prev_lap_num: int = 0
        self._pending_lap_update_lap: int | None = None
        self._last_announced_lap_update: int = 0
        self._last_lap_announced: bool = False
        self._prev_lap_gap_ahead_s: float | None = None
        self._prev_lap_gap_behind_s: float | None = None
        self._stable_position: int | None = None
        self._candidate_position: int | None = None
        self._candidate_pos_since: float | None = None
        self._prev_weather: int | None = None
        self._last_info_lap: dict[str, int] = {}

    @staticmethod
    def _normalize_chatter(mode: str) -> str:
        val = (mode or "normal").strip().lower()
        return val if val in ("off", "minimal", "normal", "full") else "normal"

    def set_radio_chatter(self, mode: str) -> str:
        self.radio_chatter = self._normalize_chatter(mode)
        return self.radio_chatter

    def set_corners_provider(self, provider: Callable[[], Sequence[Any]] | None) -> None:
        self._corners_provider = provider

    def reset_session(self, session_uid: int = 0) -> None:
        self._session_uid = session_uid
        self._last_fired_at.clear()
        self._last_fired_frame.clear()
        self._last_fired_text.clear()
        if hasattr(self.voice_queue, "reset_dedup"):
            self.voice_queue.reset_dedup()
        self._last_wear_alert_pct = None
        self._prev_sc_status = None
        self._prev_fia_flag = None
        self._prev_car_pit_status.clear()
        self._prev_damage_tuple = None
        self._prev_penalties_s = None
        self._prev_dt_pens = None
        self._prev_sg_pens = None
        self._last_pena_frame = -1
        self._last_pena_at.clear()
        self._tyre_temp_over_since = None
        self._tyre_temp_armed = True
        self._brake_temp_over_since = None
        self._brake_temp_armed = True
        self._drs_ahead_since = None
        self._drs_ahead_car_idx = None
        self._drs_behind_since = None
        self._drs_behind_car_idx = None
        self._prev_lap_num = 0
        self._pending_lap_update_lap = None
        self._last_announced_lap_update = 0
        self._last_lap_announced = False
        self._prev_lap_gap_ahead_s = None
        self._prev_lap_gap_behind_s = None
        self._stable_position = None
        self._candidate_position = None
        self._candidate_pos_since = None
        self._prev_weather = None
        self._last_info_lap.clear()

    def _just_announced(self, kind: int, now_s: float) -> bool:
        """Penalti yang sama sudah dikabarkan lewat event PENA; hitungan di LapData menyusul beberapa frame kemudian."""
        at = self._last_pena_at.get(kind)
        return at is not None and 0.0 <= now_s - at < 3.0

    def _in_tight_battle(self, state: LiveState) -> bool:
        rg = state.player_race_gaps()
        for key in ("gap_ahead_s", "gap_behind_s"):
            val = rg.get(key)
            if val is not None and 0.0 < float(val) < 1.0:
                return True
        return False

    def _lap_repeat_ok(self, key: str, current_lap: int, min_lap_gap: int = 2) -> bool:
        prev_lap = self._last_info_lap.get(key)
        if prev_lap is None:
            return True
        if current_lap < prev_lap:
            return True
        return (current_lap - prev_lap) >= min_lap_gap

    def _in_brake_or_corner_zone(self, lap_dist_m: float) -> bool:
        if self._corners_provider is None:
            return False
        corners = self._corners_provider() or ()
        for c in corners:
            b_start = float(getattr(c, "brake_start_m", 0.0))
            e_end = float(getattr(c, "exit_end_m", 0.0))
            if (b_start - 60.0) <= lap_dist_m <= (e_end + 30.0):
                return True
        return False

    def _is_on_straight_safe_for_update(self, state: LiveState) -> bool:
        """Pastikan mobil berada di lintasan lurus aman (bukan zona pengereman/tikungan, gas penuh, setir lurus)."""
        p = state.player_car
        telem = p.telemetry
        lap = p.lap
        if telem is None or lap is None:
            return False
        if lap.pit_status != 0 or lap.result_status != 2:
            return False
        dist = float(lap.lap_distance)
        track_len = float(state.session.track_length or 0)
        if dist < 40.0:
            return False
        if track_len > 300.0 and dist > (track_len - 120.0):
            return False
        if self._in_brake_or_corner_zone(dist):
            return False
        return (
            float(telem.throttle) >= 0.85
            and float(telem.brake) <= 0.05
            and abs(float(telem.steer)) <= 0.15
            and int(telem.speed) >= 120
        )

    def _build_lap_update_text(self, state: LiveState, *, full_mode: bool) -> str:
        """Susun kalimat update lap ringkas ala F1 Race Engineer."""
        p = state.player_car
        s = state.session
        rg = state.player_race_gaps()
        pos = p.position
        ga = rg.get("gap_ahead_s")
        gb = rg.get("gap_behind_s")
        ahead_car = rg.get("ahead_car")
        behind_car = rg.get("behind_car")

        segs: list[str] = [f"P{pos}"]
        nilai: dict[str, Any] = {"posisi": pos}
        tren = {"": None, ", makin dekat": "dekat", ", makin jauh": "jauh"}

        if ga is not None and ahead_car is not None:
            trend_a = ""
            if self._prev_lap_gap_ahead_s is not None:
                diff_a = float(ga) - self._prev_lap_gap_ahead_s
                if diff_a <= -0.2:
                    trend_a = ", makin dekat"
                elif diff_a >= 0.2:
                    trend_a = ", makin jauh"
            nilai |= {"depan": ahead_car.driver_name, "gap_depan": float(ga), "tren_depan": tren[trend_a]}
            segs.append(f"depan {ahead_car.driver_name} {_fmt_1dp(float(ga))} detik{trend_a}")

        if gb is not None and behind_car is not None:
            trend_b = ""
            if self._prev_lap_gap_behind_s is not None:
                diff_b = float(gb) - self._prev_lap_gap_behind_s
                if diff_b <= -0.2:
                    trend_b = ", makin dekat"
                elif diff_b >= 0.2:
                    trend_b = ", makin jauh"
            nilai |= {"belakang": behind_car.driver_name, "gap_belakang": float(gb), "tren_belakang": tren[trend_b]}
            segs.append(f"belakang {behind_car.driver_name} {_fmt_1dp(float(gb))} detik{trend_b}")

        rem = f1_laps_remaining(p.lap_num, s.total_laps)
        if rem is not None and rem > 1:
            nilai["sisa"] = rem
            segs.append(f"sisa {rem} lap lagi")

        if full_mode and p.lap is not None and p.lap.last_lap_time_in_ms > 0:
            last_ms = int(p.lap.last_lap_time_in_ms)
            last_txt = _fmt_lap_ms_radio(last_ms)
            nilai |= {"ms": last_ms, "pendek": last_ms < 60000}
            best_ms = state.best_lap_ms
            if best_ms is not None and best_ms > 0:
                delta_s = (last_ms - best_ms) / 1000.0
                nilai |= {
                    "banding": "pb" if abs(delta_s) < 0.05 else "cepat" if delta_s < 0 else "lambat",
                    "beda": abs(delta_s),
                }
                if abs(delta_s) < 0.05:
                    segs.append(f"lap tadi {last_txt}, personal best")
                elif delta_s < 0:
                    segs.append(f"lap tadi {last_txt}, lebih cepat {_fmt_1dp(abs(delta_s))} detik")
                else:
                    segs.append(f"lap tadi {last_txt}, plus {_fmt_1dp(delta_s)} dari best")
            else:
                segs.append(f"lap tadi {last_txt}")

        # Simpan gap lap ini untuk perbandingan tren di lap berikutnya
        self._prev_lap_gap_ahead_s = float(ga) if ga is not None else None
        self._prev_lap_gap_behind_s = float(gb) if gb is not None else None

        return u("peringatan.kabar_lap", ". ".join(segs) + ".", **nilai)

    def _cooldown_ok(self, key: str, now_s: float, cooldown_s: float) -> bool:
        prev = self._last_fired_at.get(key)
        if prev is None:
            return True
        # Hanya izinkan jika sesi benar-benar mundur jauh (flashback/restart > 5s),
        # bukan karena perbedaan sub-detik/pembulatan antar paket dalam frame yang sama.
        if now_s < prev:
            return (prev - now_s) > 5.0
        return (now_s - prev) >= cooldown_s

    def _can_emit_dedup(
        self,
        *,
        rule: str,
        key: str,
        text: str,
        state: LiveState,
        min_same_text_gap_s: float = 2.0,
    ) -> bool:
        """Cegah duplikasi peringatan di frame atau milidetik yang sama di sisi AutoRadioEngine."""
        now_s = float(state.session.session_time)
        overall_frame = int(state.session.overall_frame_identifier or 0)
        prev_key_s = self._last_fired_at.get(key)
        if (
            overall_frame > 0
            and self._last_fired_frame.get(key) == overall_frame
            and prev_key_s is not None
            and abs(now_s - prev_key_s) < 0.05
        ):
            return False

        if prev_key_s is not None and not ((prev_key_s - now_s) > 5.0):
            if abs(now_s - prev_key_s) < 0.25 and rule not in ("safety_car", "fia_flag"):
                return False

        norm_txt = " ".join(text.strip().lower().split())
        prev_txt_info = self._last_fired_text.get(rule)
        if prev_txt_info is not None:
            prev_txt, prev_s = prev_txt_info
            # Izinkan jika flashback mundur > 5 detik
            if prev_txt == norm_txt and not ((prev_s - now_s) > 5.0):
                if abs(now_s - prev_s) < min_same_text_gap_s:
                    return False
        return True

    def _emit(
        self,
        *,
        rule: str,
        priority: VoicePriority,
        text: str,
        state: LiveState,
        cooldown_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AutoAlert | None:
        raw_now_s = float(state.session.session_time)
        key = cooldown_key or rule
        if not self._can_emit_dedup(rule=rule, key=key, text=text, state=state):
            return None

        prev_t = self._last_fired_at.get(key)
        if prev_t is not None and (prev_t - raw_now_s) <= 5.0:
            self._last_fired_at[key] = max(prev_t, raw_now_s)
        else:
            self._last_fired_at[key] = raw_now_s

        overall_frame = int(state.session.overall_frame_identifier or 0)
        if overall_frame > 0:
            self._last_fired_frame[key] = overall_frame
        self._last_fired_text[rule] = (" ".join(text.strip().lower().split()), raw_now_s)

        alert = AutoAlert(
            rule=rule,
            priority=priority,
            text=text,
            session_time=round(raw_now_s, 2),
            lap_num=state.player_car.lap_num,
            details=dict(details) if details else {},
        )
        self._history.append(alert)
        self.voice_queue.enqueue(
            priority,
            f"auto:{rule}",
            text,
            metadata={"rule": rule, "dedup_key": f"auto:{key}", **(details or {})},
        )
        return alert

    def process(
        self,
        state: LiveState,
        *,
        packet: ParsedPacket | None = None,
        session_reset: bool = False,
    ) -> list[AutoAlert]:
        """Periksa semua aturan radio otomatis untuk tick state terkini."""
        uid = state.session.session_uid
        if session_reset or (uid != 0 and self._session_uid != 0 and uid != self._session_uid):
            self.reset_session(uid)
        elif self._session_uid == 0 and uid != 0:
            self._session_uid = uid

        if not self.config.enabled or state.packets_processed <= 0:
            return []

        emitted_raw: list[AutoAlert | None] = []
        emitted = emitted_raw  # alias lokal yang difilter di akhir process()
        now_s = float(state.session.session_time)
        s = state.session
        p = state.player_car

        # 1. Event langsung (Red Flag, Penalty PENA, Teammate in Pits)
        if isinstance(packet, PacketEventData):
            code = packet.event_string_code
            if code == "RDFL" and self._cooldown_ok("red_flag", now_s, 10.0):
                emitted.append(
                    self._emit(
                        rule="red_flag",
                        priority=VoicePriority.CRITICAL,
                        text=u("peringatan.red_flag", "Red Flag! Balapan dihentikan, masuk pit lane."),
                        state=state,
                    )
                )
            elif code == "PENA" and isinstance(packet.details, PenaltyDetails):
                if packet.details.vehicle_idx == p.car_index:
                    self._last_pena_frame = packet.header.frame_identifier
                    self._last_pena_at[packet.details.penalty_type] = now_s
                    said = penalty_radio(packet.details)
                    if said is not None:
                        emitted.append(
                            self._emit(
                                rule="penalty",
                                priority=VoicePriority.CRITICAL if said[1] else VoicePriority.UPDATE,
                                text=said[0],
                                state=state,
                                details={
                                    "seconds": packet.details.time if 0 < packet.details.time < NO_TIME else 0,
                                    "penalty_type": packet.details.penalty_type,
                                },
                            )
                        )
            elif code == "TMPT" and isinstance(packet.details, TeamMateInPitsDetails):
                idx = packet.details.vehicle_idx
                if idx != p.car_index and 0 <= idx < len(state.cars):
                    mate_name = state.cars[idx].driver_name
                    if self._cooldown_ok(f"tmpt:{idx}", now_s, 20.0):
                        emitted.append(
                            self._emit(
                                rule="teammate_pit",
                                priority=VoicePriority.INFO,
                                text=u("peringatan.teman_pit", f"Rekan setim {mate_name} masuk pit.", nama=mate_name),
                                state=state,
                                cooldown_key=f"tmpt:{idx}",
                                details={"car_index": idx},
                            )
                        )

        # 2. Safety Car / VSC
        sc = s.safety_car_status
        if self._prev_sc_status is None:
            self._prev_sc_status = sc
        elif sc != self._prev_sc_status:
            prev_sc = self._prev_sc_status
            self._prev_sc_status = sc
            if sc == 1:
                emitted.append(
                    self._emit(
                        rule="safety_car",
                        priority=VoicePriority.CRITICAL,
                        text=u("peringatan.sc", "Full Safety Car keluar, jaga delta positif."),
                        state=state,
                        details={"safety_car_status": sc},
                    )
                )
            elif sc == 2:
                emitted.append(
                    self._emit(
                        rule="safety_car",
                        priority=VoicePriority.CRITICAL,
                        text=u("peringatan.vsc", "VSC aktif, patuhi delta di setir."),
                        state=state,
                        details={"safety_car_status": sc},
                    )
                )
            elif sc == 0 and prev_sc in (1, 2):
                emitted.append(
                    self._emit(
                        rule="safety_car",
                        priority=VoicePriority.CRITICAL,
                        text=u("peringatan.sc_masuk", "Safety Car masuk, siap restart."),
                        state=state,
                        details={"safety_car_status": sc},
                    )
                )

        # 3. Bendera FIA pada mobil pemain (Yellow = 3, Blue = 2)
        if p.status is not None:
            flag = p.status.vehicle_fia_flags
            if self._prev_fia_flag is None:
                self._prev_fia_flag = flag
            elif flag != self._prev_fia_flag:
                self._prev_fia_flag = flag
                if flag == 3 and sc == 0 and self._cooldown_ok("flag:yellow", now_s, 15.0):
                    emitted.append(
                        self._emit(
                            rule="fia_flag",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.kuning", "Yellow flag di sektor depan, dilarang overtake."),
                            state=state,
                            cooldown_key="flag:yellow",
                            details={"flag": "yellow"},
                        )
                    )
                elif flag == 2 and self._cooldown_ok("flag:blue", now_s, 15.0):
                    emitted.append(
                        self._emit(
                            rule="fia_flag",
                            priority=VoicePriority.CRITICAL,
                            text=_blue_flag_text(state),
                            state=state,
                            cooldown_key="flag:blue",
                            details={"flag": "blue"},
                        )
                    )

        # 4. Wear & suhu ban + suhu rem
        if p.damage is not None:
            wear_vals = p.damage.tyres_wear
            max_wear = max(wear_vals) if wear_vals else 0.0
            if max_wear < max(0.0, self.config.tyre_wear_pct - 10.0):
                self._last_wear_alert_pct = None
            elif max_wear >= self.config.tyre_wear_pct:
                should_alert = (
                    self._last_wear_alert_pct is None
                    or (max_wear - self._last_wear_alert_pct) >= 15.0
                )
                if should_alert:
                    self._last_wear_alert_pct = max_wear
                    w_idx = wear_vals.index(max_wear)
                    wheel = WHEEL_ORDER[w_idx] if w_idx < len(WHEEL_ORDER) else "Ban"
                    emitted.append(
                        self._emit(
                            rule="tyre_wear",
                            priority=VoicePriority.CRITICAL,
                            text=u(
                                "peringatan.aus",
                                f"Wear ban {wheel} {round(max_wear)} persen. Pertimbangkan box.",
                                ban=wheel,
                                pct=round(float(max_wear), 1),
                            ),
                            state=state,
                            details={"wheel": wheel, "wear_pct": round(max_wear, 1)},
                        )
                    )

            # 5. Kerusakan baru pada komponen aero/mekanis
            dmg = p.damage
            cur_dmg = (
                dmg.front_left_wing_damage,
                dmg.front_right_wing_damage,
                dmg.rear_wing_damage,
                dmg.floor_damage,
                dmg.diffuser_damage,
                dmg.sidepod_damage,
                dmg.drs_fault,
                dmg.ers_fault,
                dmg.engine_blown,
                dmg.engine_seized,
            )
            if self._prev_damage_tuple is None:
                # Jika paket pertama adalah CarDamage dengan kerusakan awal 0, catat baseline;
                # jika langsung rusak saat pertama kali teramati pada sesi berjalan, tetap laporkan.
                if isinstance(packet, PacketCarDamageData) and any(cur_dmg[:6]):
                    pass
                self._prev_damage_tuple = cur_dmg
            elif cur_dmg != self._prev_damage_tuple:
                prev = self._prev_damage_tuple
                self._prev_damage_tuple = cur_dmg
                if (cur_dmg[8] and not prev[8]) or (cur_dmg[9] and not prev[9]):
                    emitted.append(
                        self._emit(
                            rule="new_damage",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.mesin", "Mesin rusak serius, segera menepi."),
                            state=state,
                            details={"part": "engine"},
                        )
                    )
                elif cur_dmg[6] and not prev[6]:
                    emitted.append(
                        self._emit(
                            rule="new_damage",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.drs_rusak", "DRS fault terdeteksi, DRS tidak tersedia."),
                            state=state,
                            details={"part": "drs_fault"},
                        )
                    )
                elif cur_dmg[7] and not prev[7]:
                    emitted.append(
                        self._emit(
                            rule="new_damage",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.ers_rusak", "ERS fault terdeteksi, cek mode baterai."),
                            state=state,
                            details={"part": "ers_fault"},
                        )
                    )
                else:
                    aero_names = (
                        "front wing kiri",
                        "front wing kanan",
                        "rear wing",
                        "floor",
                        "diffuser",
                        "sidepod",
                    )
                    deltas = [cur_dmg[i] - prev[i] for i in range(6)]
                    max_delta = max(deltas)
                    if max_delta >= 5:
                        idx = deltas.index(max_delta)
                        part = aero_names[idx]
                        emitted.append(
                            self._emit(
                                rule="new_damage",
                                priority=VoicePriority.CRITICAL,
                                text=u(
                                    "peringatan.rusak",
                                    f"Kerusakan baru {part} {cur_dmg[idx]} persen.",
                                    bagian=AERO_KEYS[idx],
                                    pct=int(cur_dmg[idx]),
                                ),
                                state=state,
                                details={"part": part, "pct": cur_dmg[idx]},
                            )
                        )

        car_in_pit = p.lap is not None and p.lap.pit_status != 0
        car_racing = p.lap is None or p.lap.result_status in (0, 2)
        if p.telemetry is not None and not car_in_pit and car_racing:
            # Gunakan suhu inner/carcass (bukan surface yang melonjak sesaat saat rem/slide)
            inner = p.telemetry.tyres_inner_temperature
            if inner:
                max_t = max(inner)
                rearm_t = self.config.tyre_temp_high_c - max(0.0, self.config.tyre_temp_hysteresis_c)
                if max_t < rearm_t:
                    self._tyre_temp_over_since = None
                    self._tyre_temp_armed = True
                elif max_t >= self.config.tyre_temp_high_c:
                    if self._tyre_temp_over_since is None or (self._tyre_temp_over_since - now_s) > 5.0:
                        self._tyre_temp_over_since = now_s
                    sustained_s = max(0.0, now_s - self._tyre_temp_over_since)
                    if (
                        self._tyre_temp_armed
                        and sustained_s >= max(0.0, self.config.tyre_temp_sustain_s)
                        and self._cooldown_ok("tyre_temp", now_s, self.config.tyre_temp_cooldown_s)
                    ):
                        w_idx = inner.index(max_t)
                        wheel = WHEEL_ORDER[w_idx] if w_idx < len(WHEEL_ORDER) else "Ban"
                        self._tyre_temp_armed = False
                        self._tyre_temp_over_since = None
                        emitted.append(
                            self._emit(
                                rule="tyre_temp",
                                priority=VoicePriority.CRITICAL,
                                text=u(
                                    "peringatan.suhu_ban",
                                    f"Suhu ban {wheel} {max_t} derajat, dinginkan ban.",
                                    ban=wheel,
                                    suhu=max_t,
                                ),
                                state=state,
                                details={"wheel": wheel, "temp_c": max_t, "sensor": "inner"},
                            )
                        )
                else:
                    # Zona histeresis: belum cukup dingin untuk re-arm, tapi tidak lagi di atas ambang
                    self._tyre_temp_over_since = None

            brakes = p.telemetry.brakes_temperature
            if brakes:
                max_b = max(brakes)
                rearm_b = self.config.brake_temp_high_c - max(0.0, self.config.brake_temp_hysteresis_c)
                if max_b < rearm_b:
                    self._brake_temp_over_since = None
                    self._brake_temp_armed = True
                elif max_b >= self.config.brake_temp_high_c:
                    if self._brake_temp_over_since is None or (self._brake_temp_over_since - now_s) > 5.0:
                        self._brake_temp_over_since = now_s
                    sustained_b = max(0.0, now_s - self._brake_temp_over_since)
                    if (
                        self._brake_temp_armed
                        and sustained_b >= max(0.0, self.config.brake_temp_sustain_s)
                        and self._cooldown_ok("brake_temp", now_s, self.config.brake_temp_cooldown_s)
                    ):
                        w_idx = brakes.index(max_b)
                        wheel = WHEEL_ORDER[w_idx] if w_idx < len(WHEEL_ORDER) else "Rem"
                        self._brake_temp_armed = False
                        self._brake_temp_over_since = None
                        emitted.append(
                            self._emit(
                                rule="brake_temp",
                                priority=VoicePriority.CRITICAL,
                                text=u(
                                    "peringatan.suhu_rem",
                                    f"Suhu rem {wheel} {max_b} derajat, atur brake bias.",
                                    ban=wheel,
                                    suhu=max_b,
                                ),
                                state=state,
                                details={"wheel": wheel, "temp_c": max_b},
                            )
                        )
                else:
                    self._brake_temp_over_since = None

        # 6. Prakiraan hujan dalam X menit
        if s.weather < 3 and s.weather_forecast and self._cooldown_ok("rain_warning", now_s, 120.0):
            for wf in s.weather_forecast:
                if 0 < wf.time_offset <= self.config.rain_warning_min and (
                    wf.weather >= 3 or wf.rain_percentage >= 50
                ):
                    emitted.append(
                        self._emit(
                            rule="rain_warning",
                            priority=VoicePriority.INFO,
                            text=u(
                                "peringatan.hujan",
                                f"Hujan diperkirakan {wf.time_offset} menit lagi, siap inters.",
                                menit=wf.time_offset,
                            ),
                            state=state,
                            details={"minutes": wf.time_offset, "rain_pct": wf.rain_percentage},
                        )
                    )
                    break

        # 7. Fuel kritis / tipis (m_fuelRemainingLaps di Race SUDAH berupa margin MFD terhadap finis!)
        if (
            p.status is not None
            and p.lap_num >= 1
            and not car_in_pit
            and car_racing
            and s.session_type != 18
            and self._cooldown_ok("fuel_low", now_s, self.config.fuel_low_cooldown_s)
        ):
            fuel_sum = state.player_fuel_summary()
            margin = fuel_sum.get("margin_laps")
            if margin is not None:
                if margin < 0.0:
                    emitted.append(
                        self._emit(
                            rule="fuel_low",
                            priority=VoicePriority.CRITICAL,
                            text=u(
                                "peringatan.bbm_kurang",
                                f"Fuel defisit {_fmt_1dp(abs(margin))} lap ke finis! Lift and coast.",
                                lap=abs(float(margin)),
                            ),
                            state=state,
                            details={"margin_laps": round(margin, 2), "mode": "race_deficit"},
                        )
                    )
                elif margin < self.config.fuel_laps_margin:
                    emitted.append(
                        self._emit(
                            rule="fuel_low",
                            priority=VoicePriority.INFO,
                            text=u(
                                "peringatan.bbm_tipis",
                                f"Fuel tipis, margin plus {_fmt_1dp(margin)} lap. Jaga konsumsi.",
                                lap=float(margin),
                            ),
                            state=state,
                            details={"margin_laps": round(margin, 2), "mode": "race_thin_margin"},
                        )
                    )
            else:
                tank_laps = float(fuel_sum.get("estimated_tank_laps") or 0.0)
                if float(p.status.fuel_in_tank) > 0.1 and tank_laps < max(0.5, self.config.fuel_laps_margin):
                    emitted.append(
                        self._emit(
                            rule="fuel_low",
                            priority=VoicePriority.CRITICAL,
                            text=u(
                                "peringatan.bbm_tangki",
                                f"Fuel tangki sisa {_fmt_1dp(tank_laps)} lap, siap box.",
                                lap=tank_laps,
                            ),
                            state=state,
                            details={"tank_laps": round(tank_laps, 2), "mode": "practice_tank"},
                        )
                    )

        # 8. DRS range & lawan di depan/belakang masuk pit (pakai satu fungsi gap terpadu LiveState)
        race_gaps = state.player_race_gaps()
        ahead_car = race_gaps["ahead_car"]
        behind_car = race_gaps["behind_car"]

        # Deteksi lawan dekat masuk pit
        for label, rival in (("depan", ahead_car), ("belakang", behind_car)):
            if rival is None or rival.lap is None:
                continue
            cur_pit = rival.lap.pit_status
            prev_pit = self._prev_car_pit_status.get(rival.car_index)
            self._prev_car_pit_status[rival.car_index] = cur_pit
            if prev_pit == 0 and cur_pit != 0 and self._cooldown_ok(f"rival_pit:{rival.car_index}", now_s, 20.0):
                emitted.append(
                    self._emit(
                        rule="rival_pit",
                        priority=VoicePriority.INFO,
                        text=u(
                            "peringatan.lawan_pit",
                            f"{rival.driver_name} di {label} masuk pit lap ini.",
                            nama=rival.driver_name,
                            arah=label,
                        ),
                        state=state,
                        cooldown_key=f"rival_pit:{rival.car_index}",
                        details={"car_index": rival.car_index, "side": label},
                    )
                )

        # DRS range hanya untuk mobil bersebelahan posisi (bukan lapped) dan saat DRS relevan
        if race_gaps["drs_relevant"]:
            gap_ahead_ms = race_gaps["gap_ahead_ms"]
            if (
                race_gaps["drs_eligible_ahead"]
                and ahead_car is not None
                and gap_ahead_ms is not None
                and gap_ahead_ms > 0
                and (gap_ahead_ms / 1000.0) <= self.config.drs_gap_s
            ):
                if (
                    self._drs_ahead_since is None
                    or self._drs_ahead_car_idx != ahead_car.car_index
                    or now_s < self._drs_ahead_since
                ):
                    self._drs_ahead_since = now_s
                    self._drs_ahead_car_idx = ahead_car.car_index
                if (now_s - self._drs_ahead_since) >= max(0.0, self.config.drs_sustain_s) and self._cooldown_ok(
                    "drs_ahead", now_s, self.config.drs_cooldown_s
                ):
                    gap_s = gap_ahead_ms / 1000.0
                    emitted.append(
                        self._emit(
                            rule="drs_ahead",
                            priority=VoicePriority.INFO,
                            text=u(
                                "peringatan.drs_depan",
                                f"DRS range ke {ahead_car.driver_name}, gap {_fmt_1dp(gap_s)} detik.",
                                nama=ahead_car.driver_name,
                                gap=gap_s,
                            ),
                            state=state,
                            details={"car": ahead_car.driver_name, "gap_s": round(gap_s, 2)},
                        )
                    )
            else:
                self._drs_ahead_since = None
                self._drs_ahead_car_idx = None

            gap_behind_ms = race_gaps["gap_behind_ms"]
            if (
                race_gaps["drs_eligible_behind"]
                and behind_car is not None
                and gap_behind_ms is not None
                and gap_behind_ms > 0
                and (gap_behind_ms / 1000.0) <= self.config.drs_gap_s
            ):
                if (
                    self._drs_behind_since is None
                    or self._drs_behind_car_idx != behind_car.car_index
                    or now_s < self._drs_behind_since
                ):
                    self._drs_behind_since = now_s
                    self._drs_behind_car_idx = behind_car.car_index
                if (now_s - self._drs_behind_since) >= max(0.0, self.config.drs_sustain_s) and self._cooldown_ok(
                    "drs_behind", now_s, self.config.drs_cooldown_s
                ):
                    gap_b = gap_behind_ms / 1000.0
                    emitted.append(
                        self._emit(
                            rule="drs_behind",
                            priority=VoicePriority.INFO,
                            text=u(
                                "peringatan.drs_belakang",
                                f"{behind_car.driver_name} di belakang masuk DRS, gap {_fmt_1dp(gap_b)}.",
                                nama=behind_car.driver_name,
                                gap=gap_b,
                            ),
                            state=state,
                            details={"car": behind_car.driver_name, "gap_s": round(gap_b, 2)},
                        )
                    )
            else:
                self._drs_behind_since = None
                self._drs_behind_car_idx = None
        else:
            self._drs_ahead_since = None
            self._drs_ahead_car_idx = None
            self._drs_behind_since = None
            self._drs_behind_car_idx = None

        # 9. Perubahan penalti via LapData (cadangan jika event PENA tidak muncul)
        if p.lap is not None:
            pen_s = p.lap.penalties
            dt_n = p.lap.num_unserved_drive_through_pens
            sg_n = p.lap.num_unserved_stop_go_pens
            if self._prev_penalties_s is None:
                self._prev_penalties_s = pen_s
                self._prev_dt_pens = dt_n
                self._prev_sg_pens = sg_n
            else:
                if (
                    pen_s > self._prev_penalties_s
                    and s.frame_identifier != self._last_pena_frame
                    and not self._just_announced(4, now_s)
                ):
                    added = pen_s - self._prev_penalties_s
                    emitted.append(
                        self._emit(
                            rule="penalty",
                            priority=VoicePriority.CRITICAL,
                            text=u(
                                "peringatan.penalti_tambah",
                                f"Penalti +{added} detik, total {pen_s} detik.",
                                detik=added,
                                total=pen_s,
                            ),
                            state=state,
                            details={"added_s": added, "total_s": pen_s},
                        )
                    )
                self._prev_penalties_s = pen_s

                if dt_n > (self._prev_dt_pens or 0) and not self._just_announced(0, now_s):
                    emitted.append(
                        self._emit(
                            rule="penalty",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.drive_through", "Penalti drive through diterima, box dalam tiga lap."),
                            state=state,
                            details={"drive_through": dt_n},
                        )
                    )
                self._prev_dt_pens = dt_n

                if sg_n > (self._prev_sg_pens or 0) and not self._just_announced(1, now_s):
                    emitted.append(
                        self._emit(
                            rule="penalty",
                            priority=VoicePriority.CRITICAL,
                            text=u("peringatan.stop_go", "Penalti stop and go diterima, masuk pit segera."),
                            state=state,
                            details={"stop_go": sg_n},
                        )
                    )
                self._prev_sg_pens = sg_n

        # 10. Kabar otomatis race engineer ala F1 (Bug 35: minimal / normal / full)
        chatter = self.radio_chatter
        is_race_session = s.total_laps > 1 and s.session_type not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 18)
        if chatter != "off" and p.lap is not None and p.lap.result_status == 2:
            tight_battle = self._in_tight_battle(state)
            cur_lap = int(p.lap_num)

            # 10a. Event Fastest Lap (FTLP)
            if (
                isinstance(packet, PacketEventData)
                and packet.event_string_code == "FTLP"
                and isinstance(packet.details, FastestLapDetails)
                and not tight_battle
                and cur_lap >= 2
                and self._cooldown_ok("fastest_lap", now_s, 20.0)
            ):
                f_idx = packet.details.vehicle_idx
                f_ms = int(round(float(packet.details.lap_time) * 1000.0))
                t_str = _fmt_lap_ms_radio(f_ms)
                f_key = f"ftlp:{f_idx}"
                if self._lap_repeat_ok(f_key, cur_lap, min_lap_gap=2):
                    self._last_info_lap[f_key] = cur_lap
                    if f_idx == p.car_index:
                        txt = u("peringatan.lap_cepat_kamu", f"Fastest lap! {t_str}.", ms=f_ms, pendek=f_ms < 60000)
                    else:
                        drv = state.cars[f_idx].driver_name if 0 <= f_idx < len(state.cars) else f"Car {f_idx + 1}"
                        txt = u(
                            "peringatan.lap_cepat",
                            f"Fastest lap baru oleh {drv}, {t_str}.",
                            nama=drv,
                            ms=f_ms,
                            pendek=f_ms < 60000,
                        )
                    emitted.append(
                        self._emit(
                            rule="fastest_lap",
                            priority=VoicePriority.UPDATE,
                            text=txt,
                            state=state,
                            details={
                                "vehicle_idx": f_idx,
                                "lap_time_s": round(float(packet.details.lap_time), 3),
                                "in_brake_zone": self._in_brake_or_corner_zone(float(p.lap.lap_distance)),
                            },
                        )
                    )

            # 10b. Perubahan cuaca aktual
            if self._prev_weather is None:
                self._prev_weather = s.weather
            elif s.weather != self._prev_weather:
                self._prev_weather = s.weather
                w_key = f"weather:{s.weather}"
                if self._lap_repeat_ok(w_key, cur_lap, min_lap_gap=2) and self._cooldown_ok("weather_change", now_s, 30.0):
                    self._last_info_lap[w_key] = cur_lap
                    emitted.append(
                        self._emit(
                            rule="weather_change",
                            priority=VoicePriority.UPDATE,
                            text=u("peringatan.cuaca", f"Cuaca berubah ke {weather_name(s.weather)}.", kode=s.weather),
                            state=state,
                            details={"weather": s.weather, "weather_name": weather_name(s.weather)},
                        )
                    )

            # 10c. Perubahan posisi balapan (stabil >= 1,5 s setelah start t >= 8 s)
            cur_pos = int(p.position)
            if is_race_session and cur_pos > 0 and now_s >= 8.0 and p.lap.pit_status == 0:
                if self._stable_position is None:
                    self._stable_position = cur_pos
                elif cur_pos != self._stable_position:
                    if self._candidate_position != cur_pos or self._candidate_pos_since is None or now_s < self._candidate_pos_since:
                        self._candidate_position = cur_pos
                        self._candidate_pos_since = now_s
                    elif (now_s - self._candidate_pos_since) >= 1.5:
                        prev_pos = self._stable_position
                        self._stable_position = cur_pos
                        self._candidate_position = None
                        self._candidate_pos_since = None
                        pos_key = f"pos:{cur_pos}"
                        if self._lap_repeat_ok(pos_key, cur_lap, min_lap_gap=2) and self._cooldown_ok("position_change", now_s, 12.0):
                            self._last_info_lap[pos_key] = cur_lap
                            if cur_pos < prev_pos:
                                txt = u("peringatan.naik", f"Mantap, naik ke P{cur_pos}.", posisi=cur_pos)
                            else:
                                txt = u("peringatan.turun", f"Turun ke P{cur_pos}, jaga pace.", posisi=cur_pos)
                            emitted.append(
                                self._emit(
                                    rule="position_change",
                                    priority=VoicePriority.UPDATE,
                                    text=txt,
                                    state=state,
                                    details={
                                        "prev_pos": prev_pos,
                                        "new_pos": cur_pos,
                                        "in_brake_zone": self._in_brake_or_corner_zone(float(p.lap.lap_distance)),
                                    },
                                )
                            )
                else:
                    self._candidate_position = None
                    self._candidate_pos_since = None

            # 10d. Transisi lap baru: "last lap" (minimal/normal/full) atau jadwalkan update lap lurus (normal/full)
            if is_race_session and cur_lap >= 1:
                if self._prev_lap_num == 0:
                    self._prev_lap_num = cur_lap
                    self._prev_lap_gap_ahead_s = race_gaps.get("gap_ahead_s")
                    self._prev_lap_gap_behind_s = race_gaps.get("gap_behind_s")
                elif cur_lap > self._prev_lap_num:
                    self._prev_lap_num = cur_lap
                    if cur_lap == s.total_laps and not self._last_lap_announced:
                        self._pending_lap_update_lap = cur_lap
                    elif chatter in ("normal", "full") and cur_lap >= 2 and cur_lap < s.total_laps:
                        self._pending_lap_update_lap = cur_lap

                # Panggilan "Last lap!" pada lintasan lurus setelah garis start/finish (atau langsung jika > 150m)
                if (
                    cur_lap == s.total_laps
                    and not self._last_lap_announced
                    and float(p.lap.lap_distance) >= 40.0
                    and (self._is_on_straight_safe_for_update(state) or float(p.lap.lap_distance) >= 180.0)
                    and not self.voice_queue.is_engineer_speaking
                ):
                    self._last_lap_announced = True
                    self._pending_lap_update_lap = None
                    gb = race_gaps.get("gap_behind_s")
                    gb_part = f", belakang {_fmt_1dp(float(gb))} detik" if gb is not None else ""
                    emitted.append(
                        self._emit(
                            rule="last_lap",
                            priority=VoicePriority.UPDATE,
                            text=u(
                                "peringatan.lap_akhir",
                                f"Last lap! P{cur_pos}{gb_part}, push sampai finis.",
                                posisi=cur_pos,
                                belakang=float(gb) if gb is not None else None,
                            ),
                            state=state,
                            details={
                                "lap_distance_m": round(float(p.lap.lap_distance), 1),
                                "on_straight": self._is_on_straight_safe_for_update(state),
                                "in_brake_zone": self._in_brake_or_corner_zone(float(p.lap.lap_distance)),
                            },
                        )
                    )

                # Update tiap lap (normal/full) HANYA di lintasan lurus aman, tidak battle ketat, tidak tumpang tindih pelatih
                if (
                    chatter in ("normal", "full")
                    and self._pending_lap_update_lap == cur_lap
                    and self._last_announced_lap_update != cur_lap
                    and cur_lap < s.total_laps
                    and not tight_battle
                    and not self.voice_queue.is_engineer_speaking
                    and not getattr(self.voice_queue, "is_coach_busy", False)
                    and self._is_on_straight_safe_for_update(state)
                ):
                    self._last_announced_lap_update = cur_lap
                    self._pending_lap_update_lap = None
                    upd_text = self._build_lap_update_text(state, full_mode=(chatter == "full"))
                    emitted.append(
                        self._emit(
                            rule="lap_update",
                            priority=VoicePriority.UPDATE,
                            text=upd_text,
                            state=state,
                            details={
                                "lap_distance_m": round(float(p.lap.lap_distance), 1),
                                "on_straight": True,
                                "in_brake_zone": False,
                                "mode": chatter,
                            },
                        )
                    )

        return [a for a in emitted_raw if a is not None]

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        return [a.to_dict() for a in list(self._history)[-max(1, limit) :][::-1]]

    def snapshot(self) -> dict[str, Any]:
        recent_items = self.recent(15)
        return {
            "enabled": self.config.enabled,
            "last_alert": recent_items[0] if recent_items else None,
            "recent_alerts": recent_items,
        }


__all__ = ["AutoAlert", "AutoRadioEngine"]
