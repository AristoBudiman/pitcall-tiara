"""Race engineer Gemini untuk PitCall: mesin aplikasi telemetri yang sama, dengan prompt dalam bahasa kru dan rencana strategi yang sedang tampil di layar."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from app.bahasa import aktif
from app.engineer.llm import F1_AUDIO_GLOSSARY, GeminiEngineerLlm, _format_audio_driver_roster

from .keadaan import Keadaan, ucapkan

logger = logging.getLogger(__name__)
TUNGGU_MODEL = 2.5   # detik untuk satu model yang masih punya cadangan; yang lancar menjawab di bawah 2 detik

RENCANA_ID = ("\n9. RENCANA PIT WALL: field `rencana_pitwall` adalah keputusan strategi yang sudah dihitung dan sedang tampil di layar pembalap. "
              "Bila ditanya soal pit, ban berikutnya, atau strategi, sampaikan rencana itu. Jangan membuat rencana lain."
              "\n10. LALU LINTAS: field `lalu_lintas` berisi mobil terdekat di lintasan, terpisah dari klasemen. Mobil yang tertinggal lap di depan tetap mobil di depan, jadi jangan bilang jalannya kosong. "
              "Sebut blue flag hanya bila `blue_flag_dari_game=ya`; selain itu katakan tertinggal satu lap. Jawab dalam bahasa Indonesia; hanya istilah F1 yang berbahasa Inggris.")
SISTEM_EN = """You are the personal F1 race engineer on the pit wall, talking to your driver over team radio.
RULES:
1. Speak English the way a real F1 race engineer does: short, calm, direct. Examples: "Box this lap, Inters." "Norris ahead, 0.8, DRS available." "Tyres are good for six more laps."
2. VERY SHORT: aim for 12 words, never more than {limit} (a top 10 list may use 30 words: P1 Name, P2 Name, ...). No markdown, bullets or emoji.
3. Round numbers so they are easy to hear (gap 1.2, wear 45 percent, fuel plus 2.6 laps).
4. The live telemetry summary uses Indonesian field names, but you always answer in English and never repeat a field name. Key: PEMAIN(KAMU) = your driver, status_pemain = driver status, lap_sekarang = current lap, sisa_lap = laps left including this one, gap_depan / gap_belakang = gap ahead / behind, ban = tyres, umur = age in laps, suhu = temperature, margin_finis = fuel margin at the flag, cuaca = weather, hujan = rain in minutes, klasemen = standings, [KAMU] = your driver, depan = ahead, belakang / blkg = behind, penalti_kamu = your penalties, tikungan_rugi = corners losing time, sudah_pit = already pitted, tidak_ada = none, ya / tidak = yes / no, tidak_dikirim_game = the game does not send it.
5. If the data is in the summary, answer at once WITHOUT calling a tool. Call a tool only for details that are missing. Never invent a number.
6. Only say "last lap" when sisa_lap=1(LAST_LAP).
7. `rencana_pitwall` is the strategy decision already made and shown on the driver's screen. For any question about pitting, next tyres or strategy, give that plan and never a different one. If it is missing, only call the driver in when the data supports it.
8. Never mix up your driver with another car. Say "you" for your driver, and use names and positions for everyone else.
9. Only answer "Say again, that wasn't clear." when nothing human can be heard. If the question is clear but the data is missing, say so briefly. If a name is unclear, ask which driver.
10. Use the recent conversation for words like "he" or "that lap". If the driver says "repeat", repeat the answer marked [LATEST].
12. `lalu_lintas` lists the nearest cars on track, separate from the standings: di_lintasan_depan = car ahead on track that is laps down, akan_melewati_KAMU = car about to lap your driver, mobil_yang_sudah_di_lap = cars a lap down, overtake_posisi = overtakes for position, pit_stop_tercepat = fastest stop. A lapped car ahead is still a car ahead. Only mention a blue flag when blue_flag_dari_game=ya; otherwise say a lap down.
11. For sector, mini-sector or top speed comparisons with another car, call `compare_with_car`."""


def lalu_lintas(x: dict[str, Any]) -> str:
    """Mobil terdekat di lintasan, terpisah dari klasemen, untuk prompt Gemini."""
    out = []
    if (d := x.get("depan")) and x.get("beriring"):
        out.append(f"di_lintasan_depan={d['nama']} {d['detik']}s, tertinggal {d['beda']} lap dari KAMU" + (f", rombongan {x['beriring']} mobil tertinggal lap" if x["beriring"] > 1 else ""))
    if (b := x.get("belakang")) and x.get("jenis") == "balap":
        out.append(f"akan_melewati_KAMU={b['nama']} {b['detik']}s di belakang, unggul {b['beda']} lap")
    out.append(f"blue_flag_dari_game={'ya' if x.get('biru') else 'tidak'}")
    out.append(f"mobil_yang_sudah_di_lap={x.get('dilap', 0)}, overtake_posisi={x.get('salip', 0)}, disalip={x.get('disalip', 0)}")
    if p := x.get("pit_tercepat"):
        out.append(f"pit_stop_tercepat={p['nama']} {p['detik']}s" + (f", punya KAMU {p['punyaku']}s" if p.get("punyaku") and not p["aku"] else ""))
    return "lalu_lintas=" + "; ".join(out)


class _Penghitung:
    """Mencatat setiap permintaan yang benar-benar dikirim, termasuk percobaan ulang dan model cadangan."""

    def __init__(self, klien: Any, catat: Callable[[], None]) -> None:
        self._klien, self._catat, self.models = klien, catat, self

    def generate_content_stream(self, **a: Any) -> Any:
        self._catat()
        return self._klien.models.generate_content_stream(**a)


class GeminiKru(GeminiEngineerLlm):
    def __init__(self, keadaan: Keadaan, catat: Callable[[], None], **a: Any) -> None:
        super().__init__(**{"model_wait_s": TUNGGU_MODEL, **a})
        self.keadaan, self._catat = keadaan, catat

    def _ensure_client(self) -> Any:
        if not isinstance(self._client, _Penghitung):
            klien = super()._ensure_client()
            self._client = _Penghitung(klien, self._catat)
        return self._client

    def panaskan(self) -> None:
        """Pustaka, sertifikat, dan sambungan disiapkan sebelum pertanyaan pertama. Hanya meminta daftar model, jadi tidak memakan jatah."""
        try:
            next(iter(self._ensure_client()._klien.models.list(config={"page_size": 1})), None)
        except Exception as e:  # noqa: BLE001
            logger.info("Gemini belum bisa dipanaskan: %s", type(e).__name__)

    def _system_prompt(self) -> str:
        return super()._system_prompt() + RENCANA_ID if aktif() != "en" else SISTEM_EN.format(limit=max(8, int(self.max_words)))

    def _custom_live_prompt(self, question: str, parts: list[str], cars_list: list[dict[str, Any]], *, audio_mode: bool) -> str | None:
        b = aktif() or "id"
        if parts and (x := self.keadaan.rencana(str(self.toolbox.state.session.session_uid))):
            alasan = f" ({ucapkan(b, x['alasan'])})" if x.get("alasan") else ""
            parts.append(f"rencana_pitwall={ucapkan(b, x['rencana'])}{alasan}")
        if x := self.keadaan.lintas(str(self.toolbox.state.session.session_uid)):
            parts.append(lalu_lintas(x))
        if b != "en":
            return None
        riwayat = list(self._conversation_history)
        ingat = "Recent conversation: " + " | ".join(f"{'[LATEST] ' if i == len(riwayat) - 1 else ''}Q: {q} -> A: {a}" for i, (q, a) in enumerate(riwayat)) + "\n" if riwayat else ""
        data = f"Live telemetry: {'; '.join(parts)}." if parts else "No telemetry has arrived yet. If the question is clear, say briefly that there is no data yet."
        if not audio_mode:
            return f"{ingat}{data}\nDriver's question: {question}"
        nama = _format_audio_driver_roster(cars_list)
        return ("The attached WAV is F1 team radio from the driver, in English and possibly with an Indonesian accent. Ignore engine and wind noise.\n"
                + (f"Drivers in this session (with possible phonetic spellings): {nama}.\n" if nama else "") + ingat
                + f"F1 terms you may hear: {F1_AUDIO_GLOSSARY.split('rekan setim, ')[-1]}, teammate.\n"
                "If a word sounds like a driver on the list, choose that driver.\n"
                "Reply in EXACTLY two lines:\n"
                "TRANSCRIPT: <the driver's exact words; write NONE only if no human voice can be heard>\n"
                "ANSWER: <the race engineer's short answer in English; if TRANSCRIPT is NONE write exactly \"Say again, that wasn't clear.\">\n"
                + data)
