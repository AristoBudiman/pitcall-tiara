"""Race Engineer LLM berbasis Gemini Flash + function calling & mode mock deterministik."""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.bahasa import u
from app.config import AppConfig
from app.engineer.prompts import build_system_prompt, enforce_radio_style
from app.engineer.tools import TOOL_SPECS, EngineerToolbox
from app.state.live_state import f1_laps_remaining

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class EngineerReply:
    """Hasil jawaban Race Engineer beserta jejak pemanggilan tool."""

    question: str
    answer: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    latency_s: float = 0.0
    used_mock: bool = False
    model_used: str = ""
    network_error: bool = False
    transcript: str = ""
    cause: str = ""  # sebab kegagalan yang bisa diucapkan, kosong bila berhasil atau tidak dikenal


class BaseEngineerLlm(ABC):
    """Kontrak dasar LLM Race Engineer."""

    is_mock: bool = False

    @abstractmethod
    def ask(
        self,
        question: str,
        *,
        on_sentence: Callable[[str], None] | None = None,
    ) -> EngineerReply:
        """Jawab pertanyaan teks pembalap dengan mengambil data dari EngineerToolbox."""

    def ask_audio(
        self,
        wav_bytes: bytes,
        *,
        on_sentence: Callable[[str], None] | None = None,
    ) -> EngineerReply:
        """Jawab langsung dari rekaman audio WAV PTT (default fallback ke ask teks kosong)."""
        _ = wav_bytes
        return self.ask("", on_sentence=on_sentence)


def _fmt_num(val: float) -> str:
    return f"{val:.1f}".rstrip("0").rstrip(".").replace(".", ",")


class MockEngineerLlm(BaseEngineerLlm):
    """Race Engineer mock yang memanggil EngineerToolbox nyata tanpa Gemini API."""

    is_mock: bool = True

    def __init__(self, toolbox: EngineerToolbox, *, max_words: int = 20) -> None:
        self.toolbox = toolbox
        self.max_words = max_words

    def _invoke(self, name: str, args: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        res = self.toolbox.call_tool(name, args)
        return {"name": name, "args": args or {}, "result": res}, res

    def ask(
        self,
        question: str,
        *,
        on_sentence: Callable[[str], None] | None = None,
    ) -> EngineerReply:
        _ = on_sentence
        t0 = time.perf_counter()
        q = question.strip().lower()
        calls: list[dict[str, Any]] = []

        if not q:
            return EngineerReply(
                question=question,
                answer="Ulangi pesan, tidak terdengar.",
                tool_calls=[],
                latency_s=time.perf_counter() - t0,
                used_mock=True,
            )

        if any(k in q for k in ("top 5", "top5", "top 10", "top10", "klasemen", "standings", "lima besar", "sepuluh besar")):
            top_n = 10 if ("10" in q or "sepuluh" in q) else 5
            call, res = self._invoke("get_standings", {"top_n": top_n})
            calls.append(call)
            if not res.get("available") or not res.get("cars"):
                ans = "Data klasemen belum tersedia."
            else:
                cars = res["cars"]
                if top_n >= 10:
                    entries = [f"P{c['position']} {c['driver_name']}" for c in cars[:10]]
                else:
                    entries = [f"P{c['position']} {c['driver_name']} {c['tyre_compound']}" for c in cars[:5]]
                ans = ", ".join(entries) + "."

        elif any(k in q for k in ("teammate", "rekan setim", "rekan tim", "rekan aku")):
            call, res = self._invoke("get_rival", {"query": "teammate"})
            calls.append(call)
            if not res.get("available"):
                ans = "Data teammate tidak ditemukan di sesi ini."
            else:
                g_p = float(res.get("gap_to_player_s") or 0.0)
                rel = f"{_fmt_num(abs(g_p))} detik di depanmu" if g_p < 0 else f"{_fmt_num(g_p)} detik di belakangmu"
                ans = f"Teammate {res['driver_name']} di P{res['position']}, {rel}, ban {res['tyre_compound']}."

        elif any(k in q for k in ("berapa lap lagi", "sisa lap", "tinggal berapa lap", "lap ke berapa", "sekarang lap berapa")):
            call, res = self._invoke("get_session_info")
            calls.append(call)
            if not res.get("available"):
                ans = "Data lap belum tersedia."
            else:
                cur = int(res.get("current_lap") or 0)
                tot = int(res.get("total_laps") or 0)
                rem = res.get("laps_remaining")
                if tot > 0 and (res.get("is_last_lap") or rem == 1):
                    ans = f"Last lap, sekarang lap {cur} dari {tot}."
                elif tot > 0 and rem is not None and rem > 1:
                    ans = f"Sisa {rem} lap lagi, sekarang lap {cur} dari {tot}."
                else:
                    ans = f"Sekarang lap {cur}."

        elif any(k in q for k in ("mobil depan", "depan pakai ban", "ban mobil depan", "ban depan rival")):
            call, res = self._invoke("get_car", {"name": "ahead"})
            calls.append(call)
            if res.get("player_is_leader"):
                ans = "Kamu sedang P1 memimpin balapan, tidak ada mobil di depan."
            elif not res.get("available"):
                ans = "Data mobil depan belum tersedia."
            else:
                ans = (
                    f"P{res['position']} {res['driver_name']} pakai {res['tyre_compound']} "
                    f"umur {res['tyre_age_laps']} lap."
                )

        elif any(k in q for k in ("rival", "belakang", "leader")) or re.search(r"\bp\d+\b", q):
            target_q = "behind" if "belakang" in q else ("leader" if "leader" in q else "ahead")
            m_pos = re.search(r"\b(p\d+)\b", q)
            if m_pos:
                target_q = m_pos.group(1)
            call, res = self._invoke("get_rival", {"query": target_q})
            calls.append(call)
            if not res.get("available"):
                ans = "Data rival belum tersedia."
            else:
                ans = (
                    f"P{res['position']} {res['driver_name']} pakai {res['tyre_compound']} "
                    f"umur {res['tyre_age_laps']} lap."
                )

        elif any(k in q for k in ("ban", "tyre", "tire", "wear", "aus", "kompon", "suhu rem", "brake")):
            call, res = self._invoke("get_tyres")
            calls.append(call)
            if not res.get("available"):
                ans = "Data ban belum tersedia."
            else:
                temp_c = res.get("max_inner_temp_c") or res.get("max_surface_temp_c", 0)
                ans = (
                    f"Ban {res['compound']} umur {res['age_laps']} lap, "
                    f"wear maks {round(res['max_wear_pct'])} persen, "
                    f"suhu {temp_c} derajat."
                )

        elif any(k in q for k in ("fuel", "bensin", "bbm", "bahan bakar", "mix")):
            call, res = self._invoke("get_fuel")
            calls.append(call)
            if not res.get("available"):
                ans = "Data fuel belum tersedia."
            elif res.get("margin_laps") is not None:
                m = float(res["margin_laps"])
                if m < 0:
                    ans = f"Fuel defisit {_fmt_num(abs(m))} lap ke finis, lakukan lift and coast."
                else:
                    ans = f"Fuel aman {_fmt_num(res['fuel_in_tank_kg'])} kilo, margin plus {_fmt_num(m)} lap."
            else:
                ans = f"Fuel {_fmt_num(res['fuel_in_tank_kg'])} kilo, cukup {_fmt_num(res['fuel_remaining_laps'])} lap."

        elif any(k in q for k in ("ers", "baterai", "battery", "overtake", "deploy", "drs")):
            call, res = self._invoke("get_ers")
            calls.append(call)
            if not res.get("available"):
                ans = "Data ERS belum tersedia."
            else:
                drs_txt = "DRS ready" if res["drs_allowed"] else "DRS belum aktif"
                ans = f"ERS {round(res['ers_pct'])} persen mode {res['deploy_mode']}, {drs_txt}."

        elif any(k in q for k in ("rusak", "damage", "sayap", "wing", "floor", "mesin", "gearbox")):
            call, res = self._invoke("get_damage")
            calls.append(call)
            if not res.get("available"):
                ans = "Data kerusakan belum tersedia."
            elif res["max_aero_damage_pct"] == 0 and not res["drs_fault"] and not res["ers_fault"]:
                ans = "Mobil bersih, tidak ada kerusakan aero."
            else:
                ans = (
                    f"Sayap kiri {res['front_left_wing']} persen, "
                    f"kanan {res['front_right_wing']} persen, "
                    f"floor {res['floor']} persen."
                )

        elif any(k in q for k in ("gap", "jarak", "posisi", "depan")):
            call, res = self._invoke("get_gaps")
            calls.append(call)
            if not res.get("available"):
                ans = "Data gap belum tersedia."
            elif res["gap_ahead_s"] is not None:
                ans = f"Posisi P{res['position']}, gap ke depan {_fmt_num(res['gap_ahead_s'])} detik."
            elif res["position"] == 1:
                ans = f"Kamu P1, memimpin balapan lap {res['lap_num']}."
            else:
                ans = f"Posisi P{res['position']}, lap {res['lap_num']}, gap ke depan belum terbaca."

        elif any(k in q for k in ("cuaca", "hujan", "weather", "rain", "trek")):
            call, res = self._invoke("get_weather_forecast")
            calls.append(call)
            if not res.get("available"):
                ans = "Data cuaca belum tersedia."
            elif res.get("next_rain_in_min") is not None:
                ans = f"Cuaca {res['current_weather']}, hujan diperkirakan {res['next_rain_in_min']} menit lagi."
            else:
                ans = f"Cuaca {res['current_weather']}, belum ada tanda hujan, suhu trek {res['track_temp_c']} derajat."

        elif any(k in q for k in ("pit", "box", "window", "undercut", "overcut")):
            call, res = self._invoke("get_pit_window")
            calls.append(call)
            if not res.get("available"):
                ans = "Data pit window belum tersedia."
            elif res["in_window"] and int(res.get("num_pit_stops") or 0) == 0:
                ans = f"Pit window terbuka, ideal lap {res['ideal_lap']}, keluar perkiraan P{res['rejoin_position']}."
            elif res.get("pit_recommended"):
                reasons = ", ".join(res.get("pit_reasons") or [])
                ans = f"Data mendukung box karena {reasons}."
            elif not res.get("mandatory_pit"):
                ans = "Tidak ada jadwal pit di balapan ini, stay out sampai finis."
            else:
                ans = (
                    f"Belum waktunya box, pit window lap {res['ideal_lap']} sampai {res['latest_lap']}, "
                    f"sekarang lap {res['current_lap']}."
                )

        elif any(k in q for k in ("penalti", "penalty", "warning", "track limit")):
            call, res = self._invoke("get_penalties")
            calls.append(call)
            if not res.get("available"):
                ans = "Data penalti belum tersedia."
            elif res["penalties_s"] == 0 and res["total_warnings"] == 0:
                ans = "Bersih, belum ada penalti maupun warning."
            else:
                ans = f"Penalti {res['penalties_s']} detik, total {res['total_warnings']} warning."

        elif any(k in q for k in ("lap", "delta", "pace", "waktu", "tikungan", "best")):
            call, res = self._invoke("get_lap_compare")
            calls.append(call)
            if not res.get("available"):
                ans = "Data lap belum tersedia."
            elif res.get("live_delta_s") is not None:
                d = res["live_delta_s"]
                sign = "+" if d > 0 else ""
                ans = f"Delta live {sign}{_fmt_num(d)} detik dari best lap."
            elif res.get("last_lap_ms"):
                ans = f"Lap terakhir {res['last_lap_ms'] / 1000.0:.1f} detik, terus push."
            else:
                ans = "Lap pertama berjalan, belum ada pembanding."

        elif any(k in q for k in ("sesi", "session", "safety car", "sc", "vsc", "sisa")):
            call, res = self._invoke("get_session_info")
            calls.append(call)
            if not res.get("available"):
                ans = "Data sesi belum tersedia."
            else:
                ans = (
                    f"{res['track_name']} lap {res['current_lap']} dari {res['total_laps']}, "
                    f"status {res['safety_car_name']}."
                )

        else:
            call, res = self._invoke("get_session_info")
            calls.append(call)
            if not res.get("available"):
                ans = "Data telemetri belum tersedia."
            else:
                ans = "Copy, fokus di trek. Tanya ban, fuel, gap, atau pit window."

        return EngineerReply(
            question=question,
            answer=enforce_radio_style(ans, max_words=self.max_words),
            tool_calls=calls,
            latency_s=time.perf_counter() - t0,
            used_mock=True,
        )


RADIO_ERROR_REPLY: str = "Radio bermasalah"
SLOW_MODEL_REST_S: float = 120.0


def failure_cause(exc: BaseException) -> str:
    """Sebab kegagalan dalam satu kalimat pendek untuk radio; kosong bila tidak dikenal."""
    chain: list[BaseException] = []
    cur: BaseException | None = exc
    while cur is not None and cur not in chain and len(chain) < 8:
        chain.append(cur)
        cur = cur.__cause__ or cur.__context__
    msg = " ".join(f"{type(e).__name__} {e}" for e in chain).lower()
    code = next((c for e in chain for c in (getattr(e, "code", None), getattr(e, "status_code", None)) if c), None)
    if "certificate" in msg:
        return u("jawab.sebab.sertifikat", "Sertifikat Gemini ditolak, cek antivirus.")
    if code in (401, 403) or "api key not valid" in msg or "api_key_invalid" in msg:
        return u("jawab.sebab.kunci", "Kunci Gemini ditolak.")
    if code == 429 or "resource_exhausted" in msg:
        return u("jawab.sebab.kuota", "Kuota Gemini habis.")
    if any(isinstance(e, TimeoutError) for e in chain) or "timeout" in msg or code == 504:
        return u("jawab.sebab.lama", "Gemini terlalu lama menjawab.")
    if code in (500, 502, 503) or "unavailable" in msg:
        return u("jawab.sebab.penuh", "Gemini sedang penuh.")
    if any(_is_network_connection_error(e) for e in chain):
        return u("jawab.sebab.internet", "Internet putus.")
    return ""


def _is_network_connection_error(exc: BaseException) -> bool:
    """Deteksi kegagalan koneksi jaringan/offline agar layanan suara dapat beralih ke Whisper lokal."""
    if isinstance(exc, (ConnectionError, OSError)):
        # TimeoutError adalah subclass OSError di Python 3.11+, tetapi untuk Gemini API kita bedakan
        if not isinstance(exc, TimeoutError):
            return True
    cls_name = type(exc).__name__.lower()
    if any(k in cls_name for k in ("connecterror", "networkerror", " gaierror", "dnserror")):
        return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "getaddrinfo failed",
            "name or service not known",
            "network is unreachable",
            "connection refused",
            "connecterror",
            "failed to establish a new connection",
            "server disconnected",
        )
    )


def _is_stale_connection_error(exc: BaseException) -> bool:
    """Sambungan yang dipakai ulang ternyata sudah ditutup server sebelum satu byte pun dijawab."""
    return type(exc).__name__ in ("RemoteProtocolError", "ReadError", "WriteError")


def _open_stream(client: Any, **request: Any) -> Iterator[Any]:
    """Aliran jawaban Gemini. Permintaan baru dikirim saat potongan pertama dibaca, jadi sambungan basi diulang di sini, satu kali."""
    try:
        stream = iter(client.models.generate_content_stream(**request))
        first = next(stream, None)
    except Exception as exc:
        if not _is_stale_connection_error(exc):
            raise
        logger.info("Sambungan lama ke Gemini sudah tertutup; dibuka lagi.")
        stream = iter(client.models.generate_content_stream(**request))
        first = next(stream, None)
    if first is not None:
        yield first
        yield from stream


def _is_retryable_overload_error(exc: BaseException) -> bool:
    """Deteksi error sementara 503/429/timeout agar langsung beralih ke model cadangan."""
    if isinstance(exc, TimeoutError):
        return True
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if val in (429, 500, 502, 503, 504):
            return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "503",
            "429",
            "504",
            "unavailable",
            "resource_exhausted",
            "high demand",
            "overloaded",
            "rate limit",
            "timed out",
            "timeout",
        )
    )


_SENTENCE_SPLIT_RE = re.compile(r"(?<!\d)[.!?](?:\s+|\n)|\n")
_AUDIO_TRANSCRIPT_LABEL_RE = re.compile(
    r"(?:^|\n)\s*(?:TRANSKRIP|TRANSCRIPT|PERTANYAAN|DENGAR)\s*:\s*(.+?)(?=\n\s*(?:JAWABAN|JAWAB|ANSWER|BALASAN)\s*:|$)",
    re.IGNORECASE | re.DOTALL,
)
_AUDIO_ANSWER_LABEL_RE = re.compile(
    r"(?:^|\n)\s*(?:JAWABAN|JAWAB|ANSWER|BALASAN)\s*:\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_AUDIO_ANSWER_MARKER_RE = re.compile(
    r"(?:^|\n)\s*(?:JAWABAN|JAWAB|ANSWER|BALASAN)\s*:\s*",
    re.IGNORECASE,
)
_SILENT_TRANSCRIPT_TOKENS = frozenset(
    {
        "",
        "-",
        "none",
        "null",
        "n/a",
        "tidak_terdengar",
        "tidak terdengar",
        "tidak jelas",
        "tidak ada",
        "(tidak terdengar)",
        "(suara tidak jelas)",
        "(hening)",
        "hening",
    }
)

# Petunjuk ejaan fonetik Indonesia untuk nama pembalap F1 yang rawan salah dengar di mode audio
DRIVER_PHONETIC_HINTS: dict[str, str] = {
    "HADJAR": "Hajar",
    "TSUNODA": "Sunoda/Tsunoda",
    "ANTONELLI": "Antoneli",
    "BORTOLETO": "Bortoleto/Bortuleto",
    "VERSTAPPEN": "Ferstapen/Verstapen",
    "LECLERC": "Lekler/Leklerk",
    "RUSSELL": "Rasel/Restrasal",
    "HAMILTON": "Hemilton",
    "NORRIS": "Noris",
    "PIASTRI": "Piastri",
    "SAINZ": "Sains",
    "ALBON": "Albon",
    "ALONSO": "Alonso",
    "STROLL": "Strol",
    "LAWSON": "Losen/Lawson",
    "BEARMAN": "Berman/Birmen",
    "COLAPINTO": "Kolapinto",
    "GASLY": "Gasli",
    "HULKENBERG": "Hulkenberg",
    "HÜLKENBERG": "Hulkenberg",
    "OCON": "Okon",
    "DOOHAN": "Duhan",
    "PEREZ": "Peres",
    "BOTTAS": "Botas",
    "LINDBLAD": "Linblad",
}

F1_AUDIO_GLOSSARY: str = (
    "teammate (oleh penutur/TTS Indonesia sering terdengar 'timet'/'tim meit'/'temate'/'temat'/'mata'/'temanya'/'teumata'/'tiamat'/'kamu mat' "
    "— JANGAN dengar sebagai 'mata'/'gimana'/'kamu mat'/'temanya', artinya SELALU 'teammate' = rekan setim!), "
    "rekan setim, pace (sering terdengar 'pes'/'peis'), box, pit, pit window, gap, interval, undercut, overcut, "
    "soft, medium, hard, inters, wets, ERS, DRS, lift and coast, trail braking, "
    "Safety Car, VSC, fastest lap, track limits, penalti, wear, top 5, top 10"
)


def _format_audio_driver_roster(cars_list: list[dict[str, Any]]) -> str:
    """Bangun daftar semua nama pembalap aktif di sesi beserta petunjuk fonetik Indonesia."""
    entries: list[str] = []
    seen: set[str] = set()
    for c in cars_list:
        name = str(c.get("driver_name") or "").strip()
        if not name or name.upper() in seen:
            continue
        seen.add(name.upper())
        # Cek kecocokan nama belakang atau nama penuh di tabel fonetik
        last_tok = name.split()[-1].upper()
        hint = DRIVER_PHONETIC_HINTS.get(name.upper()) or DRIVER_PHONETIC_HINTS.get(last_tok)
        if hint and hint.lower() != name.lower():
            entries.append(f"{name}({hint})")
        else:
            entries.append(name)
    return ", ".join(entries)


def parse_structured_audio_response(raw_text: str) -> tuple[str, str]:
    """Ekstrak (transcript, answer) dari output terstruktur mode audio Gemini.

    Mendukung format utama 2-baris:
      TRANSKRIP: <ucapan pembalap>
      JAWABAN: <jawaban singkat Race Engineer>
    serta fallback JSON ``{"transcript": ..., "answer": ...}`` dan teks polos.
    """
    text = (raw_text or "").strip()
    if not text:
        return "", ""

    # Fallback defensif bila model membalas dalam format JSON
    if text.startswith("{") and text.endswith("}"):
        try:
            import json

            parsed = json.loads(text)
            if isinstance(parsed, dict):
                t_raw = str(
                    parsed.get("transcript")
                    or parsed.get("transkrip")
                    or parsed.get("question")
                    or ""
                ).strip()
                a_raw = str(
                    parsed.get("answer")
                    or parsed.get("jawaban")
                    or parsed.get("reply")
                    or ""
                ).strip()
                t_clean = _clean_audio_transcript(t_raw)
                return t_clean, a_raw
        except Exception:
            pass

    m_ans = _AUDIO_ANSWER_LABEL_RE.search(text)
    m_tr = _AUDIO_TRANSCRIPT_LABEL_RE.search(text)
    if m_ans is not None:
        answer = m_ans.group(1).strip()
        transcript = _clean_audio_transcript(m_tr.group(1)) if m_tr is not None else ""
        return transcript, answer

    if m_tr is not None:
        # Hanya ada baris TRANSKRIP tanpa JAWABAN (jarang terjadi)
        transcript = _clean_audio_transcript(m_tr.group(1))
        return transcript, ""

    return "", text


def _clean_audio_transcript(raw_transcript: str) -> str:
    cleaned = " ".join((raw_transcript or "").replace("\n", " ").split())
    cleaned = cleaned.strip().strip('"').strip("'").strip("`").strip()
    if cleaned.lower() in _SILENT_TRANSCRIPT_TOKENS or not any(ch.isalpha() for ch in cleaned):
        return ""
    return cleaned


def _build_thinking_config(types_mod: Any, model_name: str, thinking_level: str) -> Any | None:
    """Bangun ThinkingConfig paling ringan yang didukung masing-masing model Gemini."""
    thinking_cls = getattr(types_mod, "ThinkingConfig", None)
    if thinking_cls is None:
        return None
    lvl = (thinking_level or "minimal").strip().lower()
    m_low = model_name.lower()
    if "2.5" in m_low:
        budget = 0 if lvl in ("minimal", "none", "off") else 128
        return thinking_cls(thinking_budget=budget)
    level_enum = getattr(types_mod, "ThinkingLevel", None)
    if level_enum is not None:
        # Model non-lite (seperti gemini-4-hydrogen & gemini-3.8-flash) level terendahnya LOW;
        # model lite (seperti gemini-3.5-flash-lite) mendukung MINIMAL.
        if lvl == "minimal" and "lite" not in m_low:
            enum_name = "LOW"
        else:
            enum_name = {
                "minimal": "MINIMAL",
                "low": "LOW",
                "medium": "MEDIUM",
                "high": "HIGH",
            }.get(lvl, "LOW")
        level_val = getattr(level_enum, enum_name, None)
        if level_val is not None:
            return thinking_cls(thinking_level=level_val)
    return thinking_cls(thinking_budget=0)


def _extract_chunk_parts(chunk: Any) -> tuple[list[str], list[Any], Any | None]:
    """Baca teks & function_call langsung dari candidates.content.parts agar bebas warning non-text parts."""
    candidates = getattr(chunk, "candidates", None)
    if candidates is not None:
        texts: list[str] = []
        calls: list[Any] = []
        model_content: Any = None
        for cand in candidates:
            content = getattr(cand, "content", None)
            parts = getattr(content, "parts", None) or []
            for part in parts:
                fc = getattr(part, "function_call", None)
                if fc is not None:
                    calls.append(fc)
                    if model_content is None:
                        model_content = content
                    continue
                if getattr(part, "thought", False):
                    continue
                p_text = getattr(part, "text", None)
                if p_text:
                    texts.append(str(p_text))
        return texts, calls, model_content

    # Fallback hanya untuk objek mock sederhana tanpa atribut candidates
    calls = list(getattr(chunk, "function_calls", None) or [])
    raw_text = getattr(chunk, "text", None)
    texts = [str(raw_text)] if raw_text else []
    return texts, calls, None


class GeminiEngineerLlm(BaseEngineerLlm):
    """Race Engineer LLM menggunakan SDK resmi google-genai (streaming + function calling + timeout + fallback)."""

    is_mock: bool = False

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        toolbox: EngineerToolbox,
        fallback_models: Sequence[str] = (),
        max_words: int = 20,
        max_output_tokens: int = 80,
        thinking_level: str = "minimal",
        timeout_s: float = 10.0,
    ) -> None:
        self.api_key = api_key
        self.model = model.strip()
        seen: set[str] = set()
        candidates: list[str] = []
        for m in [self.model, *fallback_models]:
            cleaned = str(m).strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                candidates.append(cleaned)
        self.model_candidates: list[str] = candidates or [self.model]
        self.toolbox = toolbox
        self.max_words = max_words
        self.max_output_tokens = max(16, int(max_output_tokens))
        self.thinking_level = (thinking_level or "minimal").strip().lower()
        self.timeout_s = max(10.0, float(timeout_s))
        self._slow_until: dict[str, float] = {}
        self._client: Any = None
        # Ingatan percakapan 3 tanya-jawab terakhir untuk pertanyaan lanjutan (Item 36)
        self._conversation_history: deque[tuple[str, str]] = deque(maxlen=3)

    @property
    def conversation_history(self) -> list[tuple[str, str]]:
        return list(self._conversation_history)

    def clear_history(self) -> None:
        self._conversation_history.clear()

    def record_turn(self, question: str, answer: str) -> None:
        q_clean = " ".join(str(question or "").split()).strip()
        a_clean = " ".join(str(answer or "").split()).strip()
        if q_clean and a_clean and q_clean != "(audio Gemini)" and a_clean != RADIO_ERROR_REPLY:
            self._conversation_history.append((q_clean, a_clean))

    def _ensure_client(self) -> Any:
        if self._client is None:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]

            http_opts = types.HttpOptions(timeout=int(self.timeout_s * 1000), **self._connection_options())
            self._client = genai.Client(api_key=self.api_key, http_options=http_opts)
        return self._client

    def _connection_options(self) -> dict[str, Any]:
        """Kait untuk PitCall: pengaturan sambungan tambahan bagi klien Google."""
        return {}

    def _try_next_model(self, exc: BaseException) -> bool:
        """Apakah kegagalan ini pantas dilanjutkan ke model cadangan."""
        _ = exc
        return True

    def _ordered_models(self) -> list[str]:
        """Model yang baru saja macet atau penuh dicoba paling akhir sampai masa istirahatnya lewat."""
        now = time.monotonic()
        return sorted(self.model_candidates, key=lambda m: self._slow_until.get(m, 0.0) > now)

    def _system_prompt(self) -> str:
        return build_system_prompt(self.max_words)

    def _custom_live_prompt(
        self,
        question: str,
        parts: list[str],
        cars_list: list[dict[str, Any]],
        *,
        audio_mode: bool,
    ) -> str | None:
        """Kait untuk PitCall: boleh menambah `parts` atau mengganti seluruh prompt. Bawaannya tidak mengubah apa pun."""
        _ = (question, parts, cars_list, audio_mode)
        return None

    def _build_live_context_prompt(self, question: str, *, audio_mode: bool = False) -> str:
        """Sertakan ringkasan telemetri ringkas agar pertanyaan umum terjawab dalam 1 round-trip API."""
        parts: list[str] = []
        total_laps = 0
        try:
            sess = self.toolbox.call_tool("get_session_info")
            if sess.get("available"):
                total_laps = int(sess.get("total_laps") or 0)
                parts.append(f"sesi={sess.get('session_type')} trek={sess.get('track_name')}")
                sc_status = int(sess.get("safety_car_status") or 0)
                parts.append(f"SC={sess.get('safety_car_name')}" if sc_status > 0 else "SC=tidak_ada")
        except Exception:
            pass

        for tool_name in (
            "get_gaps",
            "get_tyres",
            "get_fuel",
            "get_ers",
            "get_weather_forecast",
            "get_pit_window",
            "get_damage",
        ):
            try:
                res = self.toolbox.call_tool(tool_name)
            except Exception:
                continue
            if not res.get("available"):
                continue
            if tool_name == "get_gaps":
                cur_lap = int(res["lap_num"])
                if total_laps > 0:
                    rem_laps = f1_laps_remaining(cur_lap, total_laps)
                    if cur_lap == total_laps:
                        sisa_str = "1(LAST_LAP)"
                    elif rem_laps is not None and rem_laps > 1:
                        sisa_str = f"{rem_laps}(termasuk_lap_ini,BUKAN_last_lap)"
                    else:
                        sisa_str = "0(FINIS)"
                    lap_str = f"lap_sekarang={cur_lap} total_lap={total_laps} sisa_lap={sisa_str}"
                else:
                    lap_str = f"lap_sekarang={cur_lap}"
                ga_str = f"{res['gap_ahead_s']}s" if res["gap_ahead_s"] is not None else "tidak_ada(P1)"
                gb_str = f"{res['gap_behind_s']}s" if res["gap_behind_s"] is not None else "tidak_ada"
                p_name = res.get("player_name") or "PEMAIN"
                p_team = res.get("player_team") or ""
                team_part = f", Tim={p_team}" if p_team and p_team != "Unknown Team" else ""
                parts.insert(
                    0,
                    f"PEMAIN(KAMU)={p_name}(P{res['position']}{team_part})",
                )
                parts.append(
                    f"status_pemain=P{res['position']} {lap_str} gap_depan={ga_str} gap_belakang={gb_str}"
                )
            elif tool_name == "get_tyres":
                inner_c = res.get("max_inner_temp_c") or res.get("max_surface_temp_c", 0)
                parts.append(
                    f"ban={res['compound']} umur={res['age_laps']}L wear_max={round(res['max_wear_pct'])}% suhu_inner={inner_c}C"
                )
            elif tool_name == "get_fuel":
                m_val = res.get("margin_laps")
                if m_val is not None:
                    m_f = float(m_val)
                    sign = "+" if m_f >= 0 else ""
                    f_state = "surplus_aman" if m_f >= 0.3 else ("tipis" if m_f >= 0.0 else "defisit_kritis")
                    parts.append(
                        f"fuel={res['fuel_in_tank_kg']:.1f}kg margin_finis={sign}{m_f:.1f}L({f_state})"
                    )
                else:
                    parts.append(
                        f"fuel={res['fuel_in_tank_kg']:.1f}kg sisa_tangki={res['fuel_remaining_laps']:.1f}L"
                    )
            elif tool_name == "get_ers":
                parts.append(
                    f"ERS={round(res['ers_pct'])}% mode={res.get('deploy_mode', '')} DRS={'ok' if res['drs_allowed'] else 'off'}"
                )
            elif tool_name == "get_weather_forecast":
                rain_val = res.get("next_rain_in_min")
                rain_str = f"{rain_val}m" if rain_val is not None else "tidak"
                parts.append(
                    f"cuaca={res['current_weather']} trek={res.get('track_temp_c')}C hujan={rain_str}"
                )
            elif tool_name == "get_pit_window":
                ideal = int(res.get("ideal_lap") or 0)
                latest = int(res.get("latest_lap") or 0)
                reasons = list(res.get("pit_reasons") or [])
                rec_tag = f"ya({'+'.join(reasons)})" if res.get("pit_recommended") else "tidak_jangan_box"
                if ideal > 0:
                    in_w = "ya" if res.get("in_window") else "tidak"
                    n_stops = int(res.get("num_pit_stops") or 0)
                    parts.append(
                        f"pit_window=L{ideal}-{latest}(terbuka={in_w},pit_done={n_stops},rekomendasi_box={rec_tag})"
                    )
                else:
                    parts.append(f"pit_window=tidak_ada_pit_wajib(rekomendasi_box={rec_tag})")
            elif tool_name == "get_damage":
                parts.append(f"aero_dmg={res['max_aero_damage_pct']}%")

        # Tambahkan info mobil depan, belakang, teammate, dan klasemen lengkap semua mobil aktif
        cars_list: list[dict[str, Any]] = []
        try:
            st_res = self.toolbox.call_tool("get_standings", {"top_n": 24})
            if st_res.get("available") and st_res.get("cars"):
                cars_list = st_res["cars"]
                player_idx = next((i for i, c in enumerate(cars_list) if c.get("is_player")), None)
                if player_idx is not None:
                    pl_row = cars_list[player_idx]
                    if int(pl_row.get("top_speed_kph") or 0) > 0:
                        parts.append(f"top_speed_kamu={pl_row['top_speed_kph']}kph")
                    if player_idx > 0:
                        ah = cars_list[player_idx - 1]
                        pit_tag = " PIT" if ah.get("in_pit") else ""
                        ah_top = f" top={ah['top_speed_kph']}kph" if int(ah.get("top_speed_kph") or 0) > 0 else ""
                        parts.append(
                            f"mobil_depan=P{ah['position']} {ah['driver_name']} ({ah.get('team_name', '')}) {ah['tyre_compound']}({ah['tyre_age_laps']}L){ah_top}{pit_tag}"
                        )
                    else:
                        parts.append("mobil_depan=tidak_ada(kamu_P1)")
                    if player_idx + 1 < len(cars_list):
                        bh = cars_list[player_idx + 1]
                        pit_tag = " PIT" if bh.get("in_pit") else ""
                        bh_top = f" top={bh['top_speed_kph']}kph" if int(bh.get("top_speed_kph") or 0) > 0 else ""
                        parts.append(
                            f"mobil_belakang=P{bh['position']} {bh['driver_name']} ({bh.get('team_name', '')}) {bh['tyre_compound']}({bh['tyre_age_laps']}L){bh_top}{pit_tag}"
                        )

                tm = st_res.get("teammate")
                if isinstance(tm, dict):
                    tm_gp = float(tm.get("gap_to_player_s") or 0.0)
                    tm_rel = (
                        f"-{abs(tm_gp):.1f}s_depan_kamu"
                        if tm_gp < 0
                        else f"+{tm_gp:.1f}s_belakang_kamu"
                    )
                    tm_flags = (" DNF" if tm.get("is_dnf") else "") + (" PIT" if tm.get("in_pit") else "")
                    parts.append(
                        f"teammate=P{tm['position']} {tm['driver_name']} ({tm.get('team_name', '')}) "
                        f"{tm['tyre_compound']}({tm['tyre_age_laps']}L) {tm_rel}{tm_flags}"
                    )
                else:
                    parts.append("teammate=tidak_ditemukan")

                standings_tokens: list[str] = []
                for c in cars_list:
                    if c.get("is_player"):
                        role_tag = " [KAMU]"
                    elif c.get("is_teammate"):
                        role_tag = " [TEAMMATE]"
                    else:
                        role_tag = ""
                    flags = (" DNF" if c.get("is_dnf") else "") + (" PIT" if c.get("in_pit") else "")
                    gap_ldr = "LDR" if c["position"] == 1 else f"+{c['gap_to_leader_s']:.1f}s"
                    if c.get("is_player"):
                        gap_info = gap_ldr
                    else:
                        gp = float(c.get("gap_to_player_s") or 0.0)
                        gp_str = f"-{abs(gp):.1f}s_depan" if gp < 0 else f"+{gp:.1f}s_blkg"
                        gap_info = f"{gap_ldr}({gp_str})"
                    t_lbl = c.get("team_name") or ""
                    team_str = f" ({t_lbl})" if t_lbl and t_lbl != "Unknown Team" else ""
                    l_ms = int(c.get("last_lap_ms") or 0)
                    lap_str = (
                        f" L:{l_ms // 60000}:{(l_ms % 60000) / 1000.0:05.2f}"
                        if l_ms > 0
                        else ""
                    )
                    top_k = int(c.get("top_speed_kph") or 0)
                    top_str = f" {top_k}kph" if top_k > 0 else ""
                    pit_n = int(c.get("num_pit_stops") or 0)
                    pit_cnt = f" pit={pit_n}" if pit_n > 0 else ""
                    standings_tokens.append(
                        f"P{c['position']} {c['driver_name']}{role_tag}{team_str} "
                        f"{c['tyre_compound']}({c['tyre_age_laps']}L) {gap_info}{lap_str}{top_str}{pit_cnt}{flags}"
                    )
                if standings_tokens:
                    parts.append("klasemen=[" + ", ".join(standings_tokens) + "]")

                # Ringkasan lintas mobil untuk pertanyaan katalog (Item 36)
                fl = st_res.get("fastest_lap")
                if isinstance(fl, dict) and int(fl.get("lap_time_ms") or 0) > 0:
                    fl_ms = int(fl["lap_time_ms"])
                    parts.append(
                        f"fastest_lap={fl['driver_name']}(P{fl['position']},{fl_ms // 60000}:{(fl_ms % 60000) / 1000.0:05.2f})"
                    )
                pitted = st_res.get("already_pitted") or []
                parts.append(f"sudah_pit=[{', '.join(pitted)}]" if pitted else "sudah_pit=belum_ada")
                dnfs = st_res.get("dnf_drivers") or []
                parts.append(f"dnf=[{', '.join(dnfs)}]" if dnfs else "dnf=tidak_ada")
                pens = st_res.get("penalized_drivers") or []
                if pens:
                    p_toks = [f"{x['driver_name']}({x['penalties_s']}s)" for x in pens[:6]]
                    parts.append(f"penalti_pembalap=[{', '.join(p_toks)}]")
                else:
                    parts.append("penalti_pembalap=tidak_ada")
                bm = st_res.get("biggest_mover")
                if isinstance(bm, dict) and int(bm.get("positions_gained") or 0) > 0:
                    parts.append(
                        f"naik_posisi_terbanyak={bm['driver_name']}(+{bm['positions_gained']},P{bm['grid_position']}->P{bm['position']})"
                    )
                t10 = st_res.get("both_in_top10_teams") or []
                if t10:
                    parts.append(f"tim_dua_mobil_top10=[{', '.join(t10)}]")
        except Exception:
            pass

        # Tambahkan tren gap per lap, penalti pemain, perbandingan lap/sektor, set ban, setup, & Time Trial (Item 36)
        try:
            g_res = self.toolbox.call_tool("get_gaps")
            if g_res.get("available"):
                trend_bits: list[str] = []
                if g_res.get("prev_lap") is not None:
                    if g_res.get("prev_lap_gap_ahead_s") is not None:
                        da = g_res.get("gap_ahead_delta_s_per_lap")
                        trend_bits.append(
                            f"depan_lap{g_res['prev_lap']}={g_res['prev_lap_gap_ahead_s']:.1f}s"
                            + (f"(tren={g_res['gap_ahead_trend']},{da:+.1f}s/L)" if da is not None else "")
                        )
                    if g_res.get("prev_lap_gap_behind_s") is not None:
                        db = g_res.get("gap_behind_delta_s_per_lap")
                        trend_bits.append(
                            f"belakang_lap{g_res['prev_lap']}={g_res['prev_lap_gap_behind_s']:.1f}s"
                            + (f"(tren={g_res['gap_behind_trend']},{db:+.1f}s/L)" if db is not None else "")
                        )
                if trend_bits:
                    parts.append("tren_gap=" + " ".join(trend_bits))
        except Exception:
            pass

        try:
            pen_res = self.toolbox.call_tool("get_penalties")
            if pen_res.get("available"):
                parts.append(
                    f"penalti_kamu={pen_res['penalties_s']}s warning={pen_res['total_warnings']}(track_limit={pen_res['corner_cutting_warnings']})"
                )
        except Exception:
            pass

        try:
            lc = self.toolbox.call_tool("get_lap_compare")
            if lc.get("available"):
                def _fmt_ms(ms: int | None) -> str:
                    if not ms or ms <= 0:
                        return "-"
                    return f"{ms // 60000}:{(ms % 60000) / 1000.0:05.2f}"
                wc = lc.get("worst_corners") or []
                wc_str = ",".join(f"{w['corner']}(+{w['time_loss_s']:.2f}s)" for w in wc[:3]) if wc else "belum_ada"
                parts.append(
                    f"waktu_lap_kamu=last:{_fmt_ms(lc.get('last_lap_ms'))} best:{_fmt_ms(lc.get('best_lap_ms'))} "
                    f"delta:{lc.get('live_delta_s') if lc.get('live_delta_s') is not None else '-'} tikungan_rugi:{wc_str}"
                )
        except Exception:
            pass

        if parts:
            try:
                ts_res = self.toolbox.call_tool("get_tyre_sets")
                if ts_res.get("available"):
                    avail = ts_res.get("available_by_compound") or {}
                    parts.append("set_ban_tersisa=" + ",".join(f"{k}:{v}" for k, v in avail.items()))
                else:
                    parts.append("set_ban_tersisa=tidak_dikirim_game")
            except Exception:
                pass

            try:
                su_res = self.toolbox.call_tool("get_setup")
                if su_res.get("available"):
                    tp = su_res.get("tyre_pressure_psi") or {}
                    parts.append(
                        f"setup=sayap_depan:{su_res['front_wing']}/belakang:{su_res['rear_wing']} "
                        f"tekanan_ban:FL{tp.get('FL')}/FR{tp.get('FR')}/RL{tp.get('RL')}/RR{tp.get('RR')}psi"
                    )
                else:
                    parts.append("setup=tidak_dikirim_game")
            except Exception:
                pass

            try:
                tt_res = self.toolbox.call_tool("get_time_trial")
                if tt_res.get("available"):
                    parts.append(
                        f"time_trial=valid:{'ya' if tt_res['current_lap_valid'] else 'tidak'} "
                        f"delta_pb:{tt_res.get('live_delta_s')}"
                    )
                else:
                    parts.append("time_trial=bukan_sesi_time_trial")
            except Exception:
                pass

        khusus = self._custom_live_prompt(question, parts, cars_list, audio_mode=audio_mode)
        if khusus is not None:
            return khusus

        history_line = ""
        if self._conversation_history:
            hist_list = list(self._conversation_history)
            h_items = [
                f"{idx + 1}{'[TERAKHIR]' if idx == len(hist_list) - 1 else ''}) Q: {q} -> A: {a}"
                for idx, (q, a) in enumerate(hist_list)
            ]
            history_line = (
                "Riwayat percakapan terakhir (untuk 'dia'/'lap lalu', atau jika diminta 'Ulangi' ulangi jawaban [TERAKHIR]): "
                + " | ".join(h_items)
                + "\n"
            )

        if not parts:
            if audio_mode:
                return (
                    "Audio WAV terlampir adalah rekaman radio Push-to-Talk pembalap F1 di kokpit. "
                    "Dengarkan ucapan pembalap (abaikan deru mesin di latar belakang) lalu balas PERSIS dalam format 2 baris berikut:\n"
                    "TRANSKRIP: <teks persis ucapan pembalap; tulis TIDAK_TERDENGAR HANYA jika sama sekali tidak ada suara manusia>\n"
                    "JAWABAN: <jika TRANSKRIP=TIDAK_TERDENGAR tulis persis 'Ulangi pesan, suara tidak jelas.'; "
                    "jika ucapan terdengar jelas tetapi data telemetri belum ada, katakan singkat datanya belum tersedia (JANGAN bilang suara tidak jelas)>"
                )
            return question
        if audio_mode:
            roster_str = _format_audio_driver_roster(cars_list)
            roster_line = (
                f"Daftar pembalap di sesi ini (beserta ejaan fonetik Indonesia): {roster_str}.\n"
                if roster_str
                else ""
            )
            return (
                "Audio WAV terlampir adalah radio kokpit F1 dari penutur bahasa Indonesia (abaikan noise mesin/angin).\n"
                f"{roster_line}"
                f"{history_line}"
                f"Glosarium istilah F1: {F1_AUDIO_GLOSSARY}.\n"
                "ATURAN TRANSKRIPSI FONETIK WAJIB:\n"
                "- Jika sebelum 'aku posisi berapa' atau 'aku di mana' terdengar kata dengan bunyi '...mat...'/'...ma...'/'...meit...'/'...met...' "
                "(mis. 'timet', 'temate', 'mata', 'temanya', 'tiamat', 'teumata', 'kamu mat', 'gimana'), "
                "itu adalah kata Inggris 'teammate' yang diucapkan aksen Indonesia (di F1 tidak ada pertanyaan 'mata aku posisi berapa'): "
                "WAJIB tulis TRANSKRIP sebagai 'Teammate aku ...' dan jawab posisi [TEAMMATE] (BUKAN posisi pemain!).\n"
                "- Jika kata terdengar mirip nama pembalap di daftar (mis. 'Hajar'->Hadjar, 'Sunoda'->Tsunoda, 'Bortoleto', 'Antoneli'->Antonelli), "
                "PILIH nama pembalap tersebut.\n"
                "Balas PERSIS dalam format 2 baris terstruktur:\n"
                "TRANSKRIP: <teks persis ucapan pembalap setelah menerapkan aturan fonetik di atas; tulis TIDAK_TERDENGAR HANYA jika audio kosong/hanya noise>\n"
                "JAWABAN: <jawaban singkat Race Engineer dalam bahasa campur sesuai aturan sistem. "
                "HANYA tulis 'Ulangi pesan, suara tidak jelas.' jika TRANSKRIP=TIDAK_TERDENGAR! "
                "Jika masih ragu nama pembalap mana yang dimaksud, tanya klarifikasi singkat (mis. 'Maksudnya Hadjar?') "
                "daripada menjawab posisi pemain atau topik lain. "
                "Jika ucapan terdengar jelas namun datanya tidak ada di telemetri, katakan singkat datanya tidak tersedia.>\n"
                "Gunakan ringkasan telemetri berikut TANPA memanggil tool jika sudah cukup:\n"
                f"Telemetri live saat ini: {'; '.join(parts)}."
            )
        roster_str = _format_audio_driver_roster(cars_list)
        return (
            f"{history_line}"
            + (f"Nama pembalap dan ejaan yang sering salah dengar: {roster_str}.\n" if roster_str else "")
            + f"Telemetri live saat ini: {'; '.join(parts)}.\n"
            f"Jawab langsung dari data di atas TANPA memanggil tool jika sudah cukup; "
            f"panggil tool hanya jika butuh detail lain (mis. compare_with_car untuk sektor/mini-sektor/top speed, atau get_team).\n"
            f"Pertanyaan pembalap: {question}"
        )

    def ask(
        self,
        question: str,
        *,
        on_sentence: Callable[[str], None] | None = None,
    ) -> EngineerReply:
        prompt_text = self._build_live_context_prompt(question, audio_mode=False)
        return self._generate_with_failover(
            initial_contents=[prompt_text],
            question_label=question,
            on_sentence=on_sentence,
        )

    def ask_audio(
        self,
        wav_bytes: bytes,
        *,
        on_sentence: Callable[[str], None] | None = None,
    ) -> EngineerReply:
        """Kirim audio WAV PTT + konteks telemetri live ke Gemini dalam SATU panggilan API."""
        # Pre-check audio hening murni (mencegah halusinasi STT & hemat kuota API)
        try:
            import io
            import struct
            import wave

            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                if wf.getsampwidth() == 2 and wf.getnframes() > 0:
                    raw = wf.readframes(wf.getnframes())
                    if raw:
                        n_s = len(raw) // 2
                        samples = struct.unpack(f"<{n_s}h", raw)
                        peak = max(abs(x) for x in samples)
                        if peak < 15:
                            ans = u("jawab.tak_jelas", "Ulangi pesan, suara tidak jelas.")
                            if on_sentence is not None:
                                on_sentence(ans)
                            return EngineerReply(
                                question="",
                                answer=ans,
                                tool_calls=[],
                                latency_s=0.0,
                                used_mock=False,
                                model_used=self.model,
                                transcript="",
                            )
        except Exception:
            pass

        from google.genai import types  # type: ignore[import-not-found]

        audio_part = types.Part.from_bytes(data=bytes(wav_bytes), mime_type="audio/wav")
        prompt_text = self._build_live_context_prompt("", audio_mode=True)
        return self._generate_with_failover(
            initial_contents=[prompt_text, audio_part],
            question_label="(audio Gemini)",
            on_sentence=on_sentence,
            parse_audio_transcript=True,
        )

    def _generate_with_failover(
        self,
        *,
        initial_contents: list[Any],
        question_label: str,
        on_sentence: Callable[[str], None] | None = None,
        parse_audio_transcript: bool = False,
    ) -> EngineerReply:
        t0 = time.perf_counter()
        deadline = t0 + self.timeout_s
        from google.genai import types  # type: ignore[import-not-found]

        client = self._ensure_client()
        declarations = [
            types.FunctionDeclaration(
                name=spec["name"],
                description=spec["description"],
                parameters=spec["parameters"],
            )
            for spec in TOOL_SPECS
        ]
        tool_obj = types.Tool(function_declarations=declarations)

        recorded_calls: list[dict[str, Any]] = []
        answer_text = ""
        heard_transcript = ""
        model_used = ""
        saw_network_error = False
        cause = ""

        effective_max_tokens = (
            max(self.max_output_tokens, 180) if parse_audio_transcript else max(self.max_output_tokens, 120)
        )

        models = self._ordered_models()
        spoken: list[str] = []
        say = on_sentence
        if on_sentence is not None:
            def say(sentence: str) -> None:
                spoken.append(sentence)
                on_sentence(sentence)

        for idx, model_name in enumerate(models):
            has_next = idx + 1 < len(models)
            cfg_kwargs: dict[str, Any] = {
                "system_instruction": self._system_prompt(),
                "tools": [tool_obj],
                "temperature": 0.2,
                "max_output_tokens": effective_max_tokens,
            }
            thinking_cfg = _build_thinking_config(types, model_name, self.thinking_level)
            if thinking_cfg is not None:
                cfg_kwargs["thinking_config"] = thinking_cfg
            gen_cfg = types.GenerateContentConfig(**cfg_kwargs)

            contents: list[Any] = list(initial_contents)
            model_calls: list[dict[str, Any]] = []
            try:
                for _ in range(4):
                    if time.perf_counter() > deadline:
                        raise TimeoutError(f"Gemini timeout (> {self.timeout_s:.1f}s)")

                    stream = _open_stream(
                        client,
                        model=model_name,
                        contents=contents,
                        config=gen_cfg,
                    )
                    text_parts: list[str] = []
                    fn_calls: list[Any] = []
                    model_content: Any = None
                    sentence_buf = ""
                    raw_stream_buf = ""
                    answer_stream_started = not parse_audio_transcript

                    for chunk in stream:
                        # batasnya sampai kalimat pertama; yang sudah mulai bicara diberi waktu untuk selesai
                        if time.perf_counter() > (deadline + self.timeout_s if spoken else deadline):
                            raise TimeoutError(f"Gemini stream timeout (> {self.timeout_s:.1f}s)")
                        chunk_texts, chunk_calls, chunk_content = _extract_chunk_parts(chunk)
                        if chunk_calls:
                            fn_calls.extend(chunk_calls)
                            if chunk_content is not None and model_content is None:
                                model_content = chunk_content
                        if chunk_texts:
                            piece = "".join(chunk_texts)
                            text_parts.append(piece)
                            if on_sentence is not None and not fn_calls:
                                if not answer_stream_started:
                                    raw_stream_buf += piece
                                    m_ans = _AUDIO_ANSWER_MARKER_RE.search(raw_stream_buf)
                                    if m_ans is not None:
                                        answer_stream_started = True
                                        sentence_buf += raw_stream_buf[m_ans.end() :]
                                else:
                                    sentence_buf += piece

                                if answer_stream_started:
                                    while True:
                                        m_sep = _SENTENCE_SPLIT_RE.search(sentence_buf)
                                        if m_sep is None:
                                            break
                                        cut = m_sep.end()
                                        raw_sent = sentence_buf[:cut].strip()
                                        sentence_buf = sentence_buf[cut:]
                                        if raw_sent:
                                            cleaned_sent = enforce_radio_style(
                                                raw_sent, max_words=self.max_words
                                            )
                                            if cleaned_sent:
                                                say(cleaned_sent)

                    if not fn_calls:
                        raw_full = "".join(text_parts).strip()
                        if parse_audio_transcript:
                            parsed_tr, parsed_ans = parse_structured_audio_response(raw_full)
                            heard_transcript = parsed_tr
                            answer_text = parsed_ans
                            if on_sentence is not None and answer_stream_started and sentence_buf.strip():
                                tail_sent = enforce_radio_style(
                                    sentence_buf.strip(), max_words=self.max_words
                                )
                                if tail_sent:
                                    say(tail_sent)
                        else:
                            if on_sentence is not None and sentence_buf.strip():
                                tail_sent = enforce_radio_style(
                                    sentence_buf.strip(), max_words=self.max_words
                                )
                                if tail_sent:
                                    say(tail_sent)
                            answer_text = raw_full
                        break

                    if model_content is not None:
                        contents.append(model_content)

                    part_responses = []
                    for fc in fn_calls:
                        fc_name = fc.name
                        fc_args = dict(fc.args or {})
                        tool_res = self.toolbox.call_tool(fc_name, fc_args)
                        model_calls.append(
                            {"name": fc_name, "args": fc_args, "result": tool_res}
                        )
                        part_responses.append(
                            types.Part.from_function_response(
                                name=fc_name,
                                response=tool_res,
                            )
                        )
                    contents.append(types.Content(role="user", parts=part_responses))

                if answer_text:
                    recorded_calls = model_calls
                    model_used = model_name
                    saw_network_error = False
                    logger.info(
                        "Race Engineer dijawab oleh model '%s' dalam %.2fs.",
                        model_used,
                        time.perf_counter() - t0,
                    )
                    break
            except Exception as exc:
                cause = failure_cause(exc)
                if spoken:  # sebagian jawaban sudah terdengar: model lain tidak boleh menjawab dari awal
                    logger.warning("Gemini '%s' terputus di tengah jawaban: %s", model_name, exc)
                    answer_text = " ".join(spoken)
                    model_used = model_name
                    break
                if _is_network_connection_error(exc):
                    saw_network_error = True
                    logger.warning(
                        "Koneksi jaringan ke Gemini gagal (%s): %s",
                        model_name,
                        exc,
                    )
                    answer_text = RADIO_ERROR_REPLY
                    break
                if _is_retryable_overload_error(exc):
                    self._slow_until[model_name] = time.monotonic() + SLOW_MODEL_REST_S
                if has_next and not self._try_next_model(exc):
                    logger.warning("Gemini '%s' gagal dalam %.1fs: %s", model_name, time.perf_counter() - t0, exc)
                    break
                if has_next and _is_retryable_overload_error(exc):
                    logger.warning(
                        "Model Gemini '%s' sibuk (503/429: %s); langsung beralih ke model cadangan '%s'.",
                        model_name,
                        exc,
                        models[idx + 1],
                    )
                    continue
                logger.warning("Gemini Race Engineer gagal/timeout (%s): %s", model_name, exc)
                if not has_next:
                    answer_text = RADIO_ERROR_REPLY
                    break

        if not answer_text:
            answer_text = RADIO_ERROR_REPLY

        final_question = heard_transcript if (parse_audio_transcript and heard_transcript) else question_label
        styled_answer = enforce_radio_style(answer_text, max_words=self.max_words)
        if model_used and not (saw_network_error and not bool(model_used)):
            self.record_turn(final_question, styled_answer)
        return EngineerReply(
            question=final_question,
            answer=styled_answer,
            tool_calls=recorded_calls,
            latency_s=time.perf_counter() - t0,
            used_mock=False,
            model_used=model_used,
            network_error=saw_network_error and not bool(model_used),
            cause="" if model_used else cause,
            transcript=heard_transcript,
        )


def create_engineer_llm(
    config: AppConfig,
    toolbox: EngineerToolbox,
    *,
    mock: bool | None = None,
) -> BaseEngineerLlm:
    """Buat GeminiEngineerLlm atau fallback ke MockEngineerLlm jika key/SDK belum siap."""
    if mock is True:
        return MockEngineerLlm(toolbox, max_words=config.engineer.max_words)

    if not config.gemini_api_key.strip():
        logger.warning("GEMINI_API_KEY belum diisi di .env; memakai MockEngineerLlm.")
        return MockEngineerLlm(toolbox, max_words=config.engineer.max_words)

    try:
        import google.genai  # type: ignore[import-not-found] # noqa: F401
    except ImportError:
        logger.warning("Paket google-genai belum terpasang; memakai MockEngineerLlm.")
        return MockEngineerLlm(toolbox, max_words=config.engineer.max_words)

    return GeminiEngineerLlm(
        api_key=config.gemini_api_key.strip(),
        model=config.engineer.model,
        fallback_models=config.engineer.fallback_models,
        toolbox=toolbox,
        max_words=config.engineer.max_words,
        max_output_tokens=config.engineer.max_output_tokens,
        thinking_level=config.engineer.thinking_level,
        timeout_s=config.engineer.timeout_s,
    )


__all__ = [
    "RADIO_ERROR_REPLY",
    "failure_cause",
    "BaseEngineerLlm",
    "EngineerReply",
    "GeminiEngineerLlm",
    "MockEngineerLlm",
    "create_engineer_llm",
    "parse_structured_audio_response",
]
