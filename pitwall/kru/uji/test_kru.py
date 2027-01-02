"""Bagian PitCall di dalam aplikasi telemetri. Jalankan: .venv/Scripts/python.exe -m pytest -q pitwall/kru/uji

Tidak ada suara, mikrofon, internet, atau key asli: suara dan Gemini tiruan, brankas dimatikan, pemakaian di folder sementara.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

PW = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PW.parent / "backend"), str(PW.parent), str(PW / "kru" / "uji")]
os.environ["PITWALL_BRANKAS"] = "mati"

from fastapi.testclient import TestClient  # noqa: E402

from app import bahasa as pintu  # noqa: E402
from app.bahasa import Kalimat  # noqa: E402
from app.config import AppConfig  # noqa: E402
from app.engineer.llm import EngineerReply, GeminiEngineerLlm  # noqa: E402
from app.main import create_app  # noqa: E402
from app.voice.queue import VoicePriority  # noqa: E402
from app.voice.tts import EdgeTtsEngine, MockTtsEngine  # noqa: E402

LOKAL = ("127.0.0.1", 5000)


@pytest.fixture(autouse=True)
def bersih(tmp_path, monkeypatch):
    monkeypatch.setenv("PITWALL_UCAP", "1")
    monkeypatch.setenv("PITWALL_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    yield
    pintu.pasang(None, None)


def buat(tmp_path, **a):
    app = create_app(AppConfig(root_dir=tmp_path, **a), enable_udp=False, db_path=tmp_path / "t.db")
    return app, app.state.pitwall_kru


_PAKET: list = []


def isi_balapan(app):
    """Sesi sintetis: dua lap lebih, pemain di tengah balapan."""
    from tools.synth_session import simulate_session
    if not _PAKET:
        _PAKET.extend(simulate_session(target_player_laps=2, tick_hz=4, num_active_cars=20, enable_safety_car=False, enable_pit_stop=False).packets)
    for x in _PAKET[:int(len(_PAKET) * .3)]:   # lap 1, pemain masih di belakang tiga mobil
        app.state.pipeline.ingest_raw(x.data, timestamp_ns=x.timestamp_ns)


# ---------- kalimat bawaan dan katalog ----------
def _panggilan():
    for f in ("engineer/alerts.py", "coach/cues.py", "engineer/llm.py", "engineer/prompts.py", "voice/service.py"):
        for x in ast.walk(ast.parse((PW.parent / "backend/app" / f).read_text(encoding="utf-8"))):
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "u" and isinstance(x.args[0], ast.Constant):
                yield x


NILAI = {"label": "T4", "meters": 15, "diff": 8, "metric": N(ref_min_gear=3), "cur_dmg": (18,) * 6, "part": "front wing kiri", "idx": 0, "AERO_KEYS": ("front_left_wing",), "added": 5, "pen_s": 10, "s": N(weather=3), "weather_name": lambda _: "Light Rain",
         "drv": "NORRIS", "t_str": "1:21,3", "f_ms": 81250, "cur_pos": 7, "seconds": 5, "reason": "tabrakan", "_REASON_TEXT": {"tabrakan": ": tabrakan. Hati-hati"}, "also": "berikut", "extra": " dan berikutnya", "int": int, "float": float}


def test_katalog_indonesia_sama_dengan_kalimat_bawaan():
    """Sisanya diperiksa skrip/kait_bahasa.py saat test lama dijalankan."""
    import app.api.pitwall as p
    p.pasang_kru(N(state=None))   # hanya memuat paketnya
    from pitwall_kru.keadaan import susun, ucapkan
    tercakup = set()
    for x in _panggilan():
        k = x.args[0].value
        assert all(k in isi for isi in susun.KATALOG.values()), k
        try:
            bawaan = eval(compile(ast.Expression(x.args[1]), "x", "eval"), dict(NILAI))   # noqa: S307
            n = {a.arg: eval(compile(ast.Expression(a.value), "x", "eval"), dict(NILAI)) for a in x.keywords if a.arg}   # noqa: S307
        except (NameError, AttributeError, TypeError):
            continue
        assert ucapkan("id", {"k": k, "n": n}) == bawaan, k
        tercakup.add(k)
    assert {"aba.apex", "aba.gigi", "aba.rem_dalam", "jawab.belum_ada", "peringatan.steward", "peringatan.cuaca", "peringatan.drive_through", "peringatan.ers_rusak", "peringatan.lap_cepat", "peringatan.mesin", "peringatan.penalti_tambah", "peringatan.rusak",
            "peringatan.stop_go", "peringatan.turun", "peringatan.vsc"} <= tercakup, tercakup


# ---------- maksud ----------
@pytest.mark.parametrize("berkas", sorted((PW / "kru/uji").glob("*_??.txt")), ids=lambda f: f.stem)
def test_kumpulan_pertanyaan(berkas):
    import nilai
    r = nilai.nilai(berkas)
    assert not r["salah"], r["salah"]
    assert len(r["ditolak"]) <= len(nilai.kasus(berkas)) * .05, r["ditolak"]


# ---------- jawaban lokal ----------
SEMUA = ["gap depan", "gap belakang", "gap berapa", "gap ke pemimpin", "aku posisi berapa", "teammate di mana", "ban gimana", "mobil depan pakai ban apa", "kapan box", "kalau pit sekarang keluar P berapa", "ban berikutnya apa", "hujan nggak", "bensin cukup nggak", "baterai berapa",
         "DRS bisa nggak", "ada kerusakan", "ada penalti", "berapa lap lagi", "lap tadi berapa", "lap terbaik berapa", "ada safety car", "ada bendera", "siapa lawan terdekat", "siapa P3", "top 5", "mobil depan udah pit", "tikungan mana paling rugi", "suhu rem", "suhu trek", "ringkasan", "copy"]


@pytest.mark.parametrize("bahasa", ["id", "en"])
def test_semua_maksud_dijawab_dari_data(tmp_path, bahasa):
    app, kru = buat(tmp_path)
    kru.pakai_bahasa(bahasa)
    with TestClient(app, client=LOKAL):
        kosong = [kru.otak.ask(t).answer for t in SEMUA[:-1]]
        assert all(k.pesan["k"] == "jawab.tanpa_sesi" for k in kosong), "sebelum ada data, tidak ada yang dikarang"
        isi_balapan(app)
        for t in SEMUA:
            r = kru.otak.ask(t)
            assert r.answer.bahasa == bahasa and r.answer.pesan["k"] not in ("jawab.tak_tahu", "jawab.belum_ada"), (t, r.answer)
            assert "[" not in r.answer and "{" not in r.answer and "None" not in r.answer, (t, r.answer)
            assert len(r.answer.split()) <= 34, (t, r.answer)
        r = kru.otak.ask("berapa gaji Hamilton")
        assert r.answer.pesan["k"] == "jawab.tak_tahu"


def test_dua_bahasa_makna_dan_angkanya_sama(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        hasil = {}
        for b in ("id", "en"):
            kru.pakai_bahasa(b)
            hasil[b] = [kru.otak.ask(t).answer for t in SEMUA]
        assert [x.pesan for x in hasil["id"]] == [x.pesan for x in hasil["en"]]
        assert sum(a != b for a, b in zip(hasil["id"], hasil["en"])) >= len(SEMUA) - 2


def test_rencana_mengikuti_layar(tmp_path, monkeypatch):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL) as c:
        isi_balapan(app)
        uid = str(app.state.live_state.session.session_uid)
        kirim = {"uid": uid, "rencana": {"k": "rencana.box_kini"}, "alasan": {"k": "alasan.habis"}, "ban": "Hard"}
        assert c.post("/api/pitwall/rencana", json=kirim).status_code == 200
        assert kru.otak.ask("kapan box").answer.pesan["n"]["rencana"] == {"k": "rencana.box_kini"}
        assert kru.otak.ask("ban berikutnya apa").answer.pesan["n"]["ban"] == "Hard"
        c.post("/api/pitwall/rencana", json={**kirim, "uid": "999"})
        assert kru.keadaan.rencana(uid) is None, "rencana sesi lain tidak dipakai"
        c.post("/api/pitwall/rencana", json=kirim)
        asli = time.monotonic
        monkeypatch.setattr(time, "monotonic", lambda: asli() + 60)
        assert kru.keadaan.rencana(uid) is None, "server pit wall mati: rencana lama tidak dibacakan"


# ---------- bahasa ----------
def test_ganti_bahasa_saat_push_to_talk(tmp_path):
    """Bahasa satu giliran dipegang sejak tombol ditekan; giliran berikutnya memakai yang baru."""
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        s = app.state.voice_service
        s.stt.mesin.push_transcript("gap depan")
        s.stt.mesin.push_transcript("gap depan")
        s._start_tts_worker = False
        s._on_ptt_press()
        time.sleep(.35)
        kru.pakai_bahasa("en")
        a = s.process_ptt_release().to_dict()
        s._on_ptt_press()
        time.sleep(.35)
        b = s.process_ptt_release().to_dict()
        assert (a["bahasa"], b["bahasa"]) == ("id", "en") and a["pesan"] == b["pesan"] and "detik" in a["answer"] and "ahead" in b["answer"]


def test_antrean_membawa_bahasa_dan_dibacakan_suaranya(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL) as c:
        q = app.state.voice_queue
        en = kru.suara.mesin("en")
        assert isinstance(en, MockTtsEngine) and en is not kru.suara.mesin("id")
        c.post("/api/pitwall/ucap", json={"teks": "Box this lap.", "kunci": "a", "bahasa": "en"})
        c.post("/api/pitwall/ucap", json={"teks": "Box lap ini.", "kunci": "b", "bahasa": "id"})
        q.enqueue(VoicePriority.ENGINEER, "engineer", "Teks dari Gemini.")
        t = time.time()
        while (len(en.spoken_texts) < 1 or len(kru.suara.mesin("id").spoken_texts) < 2) and time.time() - t < 5:
            time.sleep(.02)
        assert en.spoken_texts == ["Box this lap."] and set(kru.suara.mesin("id").spoken_texts) == {"Box lap ini.", "Teks dari Gemini."}
        assert c.post("/api/pitwall/bahasa", json={"bahasa": "en"}).json()["bahasa"] == "en"
        assert c.post("/api/pitwall/bahasa", json={"bahasa": "id"}, headers={"origin": "http://x"}).status_code == 403


def test_aba_aba_lama_disusun_ulang_setelah_bahasa_diganti(tmp_path):
    app, kru = buat(tmp_path)
    x = pintu.u("aba.lepas", "T4, lepas rem lebih halus menuju apex.", t="T4")
    assert x.bahasa == "id"
    kru.pakai_bahasa("en")
    m = app.state.voice_queue.enqueue(VoicePriority.COACH, "coach", x)
    assert m.text.bahasa == "en" and m.text.startswith("T4, release") and m.to_dict()["pesan"] == x.pesan


def test_suara_inggris_tidak_pernah_memakai_suara_indonesia(tmp_path):
    pytest.importorskip("edge_tts")
    from pitwall_kru import suara
    cfg = AppConfig(root_dir=tmp_path)
    cfg.voice.tts_engine = "edge"
    m = suara.buat("en", cfg, folder=tmp_path / "kosong")
    assert isinstance(m, EdgeTtsEngine) and m.voice.startswith("en-") and isinstance(m.fallback_engine, suara.BelumTerpasang)
    utama = MockTtsEngine()
    s = suara.SuaraKru(utama, cfg, lambda: "en", folder=tmp_path / "kosong")
    s._mesin["en"] = suara.BelumTerpasang()
    s.speak(Kalimat("Box this lap.", None, "en"))
    assert utama.spoken_texts == [] and s.active_engine_name == "belum-terpasang" and not s.cadangan_terpasang()
    cfg.voice.tts_engine = "piper"
    assert isinstance(suara.buat("en", cfg, folder=tmp_path / "kosong"), suara.BelumTerpasang)


def test_cache_dipisah_menurut_suara(tmp_path):
    pytest.importorskip("edge_tts")
    from pitwall_kru import suara
    cfg = AppConfig(root_dir=tmp_path)
    cfg.voice.tts_engine = "edge"
    a, b = (suara.buat("en", cfg, v, tmp_path)._cache_path_for("Copy.") for v in suara.PILIHAN["en"][:2])
    lama = EdgeTtsEngine(cache_dir=tmp_path / "voices/cache", cache_all=True)._cache_path_for("Copy.")
    assert a and b and lama and len({a.name, b.name, lama.name}) == 3 and a.parent == tmp_path / "cache"
    assert suara.buat("en", cfg, "", tmp_path)._cache_path_for("Norris ahead, 0.8.") is None, "hanya frasa tetap yang disimpan"


# ---------- perintah ----------
def test_diam_dan_ulangi(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        assert kru.otak.ask("ulangi").answer.pesan["k"] == "jawab.kosong_ulang"
        isi_balapan(app)
        s, q, suara = app.state.voice_service, app.state.voice_queue, kru.suara.mesin("id")
        jawab = s.ask_text("ban gimana").answer
        assert s.ask_text("ulangi").answer == jawab
        s.ask_text("diam dulu")
        n = len(suara.spoken_texts)
        q.enqueue(VoicePriority.UPDATE, "auto:lap_update", "Kabar lap.")
        q.enqueue(VoicePriority.COACH, "coach", "Aba-aba.")
        q.enqueue(VoicePriority.CRITICAL, "auto:safety_car", "Safety Car.")
        time.sleep(.5)
        assert suara.spoken_texts[n:] == ["Safety Car."], "yang genting tetap diucapkan"
        s.ask_text("bicara lagi")
        q.enqueue(VoicePriority.UPDATE, "auto:x", "Kabar baru.")
        time.sleep(.4)
        assert suara.spoken_texts[-1] == "Kabar baru."


# ---------- Gemini tiruan ----------
class Palsu:
    is_mock = False

    def __init__(self, kerja):
        self.kerja, self.panggil = kerja, 0

    def ask(self, question, *, on_sentence=None):
        self.panggil += 1
        return self.kerja(question, on_sentence)

    def ask_audio(self, wav, *, on_sentence=None):
        return self.ask("(audio)", on_sentence=on_sentence)


def otak(kru, kerja, **a):
    from pitwall_kru.otak import OtakKru
    g = Palsu(kerja)
    return OtakKru(kru.otak.lokal, kru.otak.dengar, gemini=lambda _k: g, key="x", tunggu=.4, **a), g


def gagal(k):
    return lambda q, _s: EngineerReply(question=q, answer="Radio bermasalah", cause=pintu.u(f"jawab.sebab.{k}", ""))


def test_gemini_dipakai_lalu_jatuh_ke_lokal(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        terucap: list[str] = []

        def baik(q, s):
            s("Semua aman.")
            return EngineerReply(question=q, answer="Semua aman.", model_used="palsu")
        o, g = otak(kru, baik)
        assert o.ask("menurutmu gimana peluang kita", on_sentence=terucap.append).answer == "Semua aman." and terucap == ["Semua aman."]
        assert o.ask("ulangi").model_used == "lokal" and g.panggil == 1, "perintah singkat tidak memakan jatah"

        jam = [0.0]
        o, g = otak(kru, gagal("kuota"), jam=lambda: jam[0])
        r = o.ask("gap depan")
        assert r.answer.pesan["k"] == "jawab.dengan_sebab" and r.answer.pesan["n"]["sebab"] == {"k": "jawab.sebab.kuota"} and r.model_used == "lokal"
        r = o.ask("gap depan")
        assert g.panggil == 1 and r.answer.pesan["k"] == "jawab.gap_depan", "tidak mencoba lagi dan tidak mengulang sebabnya"
        jam[0] = 121
        o.ask("gap depan")
        assert g.panggil == 2

        o, g = otak(kru, baik, habis=lambda: True)
        assert o.ask("gap depan").answer.pesan["n"]["sebab"] == {"k": "jawab.sebab.batas"} and g.panggil == 0


def test_kalimat_gemini_campur_bahasa_tidak_diucapkan(tmp_path):
    app, kru = buat(tmp_path)
    isi_balapan(app)

    def campur(_q, k):
        k("Box is not needed, stay out with Inters!")
        return EngineerReply(question="", answer="Box is not needed, stay out with Inters!", model_used="g")
    kata = []
    r = otak(kru, campur)[0].ask("kapan pit", on_sentence=kata.append)
    assert not kata and r.model_used == "lokal" and "needed" not in r.answer

    def separuh(_q, k):
        k("Kamu P1, memimpin balapan.")
        k("You are leading the race.")
        return EngineerReply(question="", answer="Kamu P1, memimpin balapan. You are leading the race.", model_used="g")
    r = otak(kru, separuh)[0].ask("posisi berapa", on_sentence=kata.append)
    assert kata == ["Kamu P1, memimpin balapan."] and r.answer == kata[0]
    # tanpa streaming, jawabannya diperiksa utuh
    r = otak(kru, lambda _q, _k: EngineerReply(question="", answer="Box close pit lane, kita lanjut dengan Inters!", model_used="g"))[0].ask("kapan pit")
    assert r.model_used == "lokal"


def test_gemini_macet_tidak_menahan_dan_tidak_menyusul(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        lepas, terucap = threading.Event(), []

        def macet(q, s):
            lepas.wait(3)
            s("Jawaban terlambat.")
            return EngineerReply(question=q, answer="Jawaban terlambat.", model_used="palsu")
        o, _ = otak(kru, macet)
        t = time.perf_counter()
        r = o.ask_audio(b"", on_sentence=terucap.append)
        assert time.perf_counter() - t < 1.5 and r.model_used == "lokal" and r.answer.pesan["n"]["sebab"] == {"k": "jawab.sebab.lama"}
        lepas.set()
        time.sleep(.2)
        assert terucap == [], "jawaban yang terlambat tidak ikut diucapkan"


# ---------- Gemini lambat, sibuk, atau tidak terjangkau: pustaka google-genai yang asli terhadap server di laptop ini ----------
CEPAT, MEMBISU = "cepat", "membisu"


@pytest.fixture
def google_lokal(monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from google import genai
    from google.genai import types as jenis
    sifat, diminta, lepas = {}, [], threading.Event()

    class Jawab(BaseHTTPRequestHandler):
        def kirim(self, kode, isi, tipe="application/json"):
            self.send_response(kode)
            self.send_header("Content-Type", tipe)
            self.end_headers()
            self.wfile.write(isi)
            self.wfile.flush()

        def do_GET(self):
            diminta.append("daftar")
            self.kirim(200, json.dumps({"models": [{"name": "models/uji"}]}).encode())

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            model = self.path.split("/models/")[1].split(":")[0]
            diminta.append(model)
            assert int(self.headers["X-Server-Timeout"]) >= 10, "Google menolak tenggat di bawah 10 detik"
            s = sifat.get(model, CEPAT)
            if (kunci := self.headers.get("x-goog-api-key", "")).startswith("tunda-"):   # lama jawabannya dititipkan di key, supaya beberapa kelambatan diuji bersamaan
                lepas.wait(float(kunci[6:]))
            if isinstance(s, int):
                nama = {404: "NOT_FOUND", 429: "RESOURCE_EXHAUSTED", 503: "UNAVAILABLE"}.get(s, "INTERNAL")
                return self.kirim(s, json.dumps({"error": {"code": s, "status": nama, "message": "uji"}}).encode())
            teks = "TRANSKRIP: posisi berapa\nJAWABAN: Kamu memimpin. " + ("" if s == MEMBISU else "Ban aman.")
            self.kirim(200, b"data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": teks}]}}]}).encode() + b"\r\n\r\n", "text/event-stream")
            if s == MEMBISU:   # kalimat pertama sampai, lalu diam
                lepas.wait(10)

        def log_message(self, *_):
            pass

    class Server(ThreadingHTTPServer):
        def handle_error(self, *_):   # klien yang sudah pergi bukan masalah
            pass
    s = Server(("127.0.0.1", 0), Jawab)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    asli, alamat = genai.Client, {"u": f"http://127.0.0.1:{s.server_port}"}
    monkeypatch.setattr(genai, "Client", lambda api_key, http_options: asli(api_key=api_key, http_options=jenis.HttpOptions(timeout=http_options.timeout, base_url=alamat["u"])))
    yield N(sifat=sifat, diminta=diminta, alamat=alamat)
    lepas.set()
    s.shutdown()
    s.server_close()


def kru_gemini(app, kru, pengenal, **a):
    from pitwall_kru.otak import OtakKru
    dengar = N(bisa=pengenal, belum_diunduh=not pengenal, transcribe=lambda _w: N(text="gap depan"))
    return OtakKru(kru.otak.lokal, dengar, gemini=kru._gemini, key="kunci-palsu", **a)


SATU, DUA, TIGA = "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"


@pytest.mark.parametrize("pengenal", [True, False])
@pytest.mark.parametrize("nama, sifat, sebab", [
    ("cepat", {}, ""), ("pertama sibuk", {SATU: 503}, ""), ("pertama tidak ada", {SATU: 404}, ""),
    ("kuota", {SATU: 429, DUA: 429, TIGA: 429}, "kuota"), ("sibuk", {SATU: 503, DUA: 503, TIGA: 503}, "penuh"), ("rusak", {SATU: 500, DUA: 500, TIGA: 500}, "penuh"), ("tanpa internet", None, "internet")])
def test_keadaan_gemini_dikatakan_apa_adanya(tmp_path, google_lokal, nama, sifat, sebab, pengenal):
    import wave, io
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(b"\x00\x10" * 8000)
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        if sifat is None:
            google_lokal.alamat["u"] = "http://127.0.0.1:9"
        google_lokal.sifat.update(sifat or {})
        o, ucap, t = kru_gemini(app, kru, pengenal), [], time.perf_counter()
        r = o.ask_audio(f.getvalue(), on_sentence=ucap.append)
        lama = time.perf_counter() - t
        assert lama < (5.5 if pengenal else 9), f"{nama}: {lama:.1f} detik"
        if not sebab:
            assert r.model_used == (DUA if sifat else SATU) and " ".join(ucap) == r.answer == "Kamu memimpin. Ban aman."
            if sifat:   # model utamanya tetap dicoba lebih dulu pada pertanyaan berikutnya
                google_lokal.sifat.clear()
                google_lokal.diminta.clear()
                assert o.ask_audio(f.getvalue()).model_used == SATU and google_lokal.diminta == [SATU]
            return
        assert not ucap and r.model_used == "lokal" and "anpa Gemini" not in r.answer
        p = r.answer.pesan
        if pengenal:
            assert p["k"] == "jawab.dengan_sebab" and p["n"]["sebab"] == {"k": f"jawab.sebab.{sebab}"} and r.transcript == "gap depan"
        else:
            assert p == {"k": "jawab.tawar_pengenal", "n": {"sebab": {"k": f"jawab.sebab.{sebab}"}}}
            assert o.ask_audio(f.getvalue()).answer.pesan == {"k": f"jawab.sebab.{sebab}"}, "tawarannya tidak diulang"
            from pitwall_kru.keadaan import ucapkan
            assert "ithout Gemini" not in ucapkan("en", p) and "Gemini" in ucapkan("en", p) or sebab == "internet"


def _wav(pcm=b"\x00\x10" * 8000):
    import io
    import wave
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(pcm)
    return f.getvalue()


def test_gemini_yang_lambat_tetap_ditunggu(tmp_path, google_lokal):
    """Satu model diberi waktu penuh. Jawaban yang datang dalam 20 detik selalu terdengar, dan tidak ada model lain yang dipanggil."""
    from concurrent.futures import ThreadPoolExecutor
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        app.state.pipeline.state._lap_data_at += 60   # di balapan sungguhan datanya terus masuk selama menunggu
        from pitwall_kru.otak import OtakKru

        def tanya(detik):
            ucap, sela = [], []
            dengar = N(bisa=True, belum_diunduh=False, transcribe=lambda _w: N(text="Restrasal berapa."))
            o = OtakKru(kru.otak.lokal, dengar, gemini=kru._gemini, key=f"tunda-{detik}", sebentar=lambda: sela.append(1) or True)
            t = time.perf_counter()
            r = o.ask_audio(_wav(), on_sentence=ucap.append)
            return detik, r, ucap, len(sela), time.perf_counter() - t, o.halangan
        with ThreadPoolExecutor(5) as ex:
            hasil = list(ex.map(tanya, (1, 4, 8, 15, 30)))
        for detik, r, ucap, sela, lama, halangan in hasil[:4]:
            assert r.model_used == SATU and ucap == ["Kamu memimpin.", "Ban aman."], detik
            assert sela == (detik > 3) and lama < detik + 2, (detik, sela, lama)
        _, r, ucap, sela, lama, halangan = hasil[4]
        assert not ucap and sela == 1 and 19 < lama < 23 and halangan == "", "yang lambat tidak membuat pertanyaan berikutnya ditolak"
        assert r.answer.pesan == {"k": "jawab.tanya_lagi", "n": {"sebab": {"k": "jawab.sebab.lama"}}}, "tidak disebut di luar data"
        assert google_lokal.diminta == [SATU] * 5


def test_sambungan_yang_sudah_ditutup_dibuka_lagi():
    import httpx2
    from app.engineer.llm import _open_stream
    kali = []

    def alir(**_):
        kali.append(1)
        if len(kali) == 1:
            raise httpx2.RemoteProtocolError("Server disconnected without sending a response.")
        yield "a"
        yield "b"
    assert list(_open_stream(N(models=N(generate_content_stream=alir)), model="x")) == ["a", "b"] and len(kali) == 2

    def putus(**_):
        kali.append(1)
        raise httpx2.ConnectError("getaddrinfo failed")
        yield
    kali.clear()
    with pytest.raises(httpx2.ConnectError):
        list(_open_stream(N(models=N(generate_content_stream=putus)), model="x"))
    assert len(kali) == 1


def _tunggu(syarat, detik=5.0):
    batas = time.time() + detik
    while not syarat() and time.time() < batas:
        time.sleep(.01)
    assert syarat()


def test_dua_pertanyaan_dan_peringatan_selama_menunggu(tmp_path):
    from pitwall_kru.otak import OtakKru
    app, kru = buat(tmp_path)
    s, q = app.state.voice_service, app.state.voice_queue
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        lepas, diterima = {1: threading.Event(), 2: threading.Event()}, []

        class Lambat:
            is_mock = False

            def ask_audio(self, wav, *, on_sentence=None):
                diterima.append(wav)
                n = len(diterima)
                lepas[n].wait(10)
                on_sentence(f"Jawaban {n}.")
                return EngineerReply(question="", answer=f"Jawaban {n}.", model_used="palsu", transcript=f"tanya {n}")
        s.llm = kru.otak = OtakKru(kru.otak.lokal, kru.otak.dengar, gemini=lambda _k: Lambat(), key="x", sebentar=kru._sebentar, jeda_sebentar=.2)
        rekaman = [_wav(b"\x01\x10" * 8000), _wav(b"\x02\x10" * 9000)]
        antre = list(rekaman)
        s.recorder.stop = lambda: antre.pop(0)
        terucap = lambda: [m["text"] for m in q.recent_spoken()][::-1]   # noqa: E731
        s.ptt.trigger_press()
        s.ptt.trigger_release()
        _tunggu(lambda: "Sebentar, kucek dulu." in terucap())
        assert s.status_snapshot()["kru"] == "cari", "layar menunjukkan kru sedang mencari"
        q.enqueue(VoicePriority.CRITICAL, "auto:x", "Bendera merah.")
        _tunggu(lambda: "Bendera merah." in terucap())
        assert not lepas[1].is_set(), "peringatan genting terdengar selama menunggu"
        s.ptt.trigger_press()
        s.ptt.trigger_release()
        assert antre == [], "rekaman kedua langsung diambil, tidak menunggu jawaban pertama"
        lepas[1].set()
        _tunggu(lambda: len(diterima) == 2)
        assert s.status_snapshot()["kru"] in ("jawab", "cari"), "pertanyaan kedua masih ditunggu"
        lepas[2].set()
        _tunggu(lambda: "Jawaban 2." in terucap())
        assert diterima == rekaman and [x for x in terucap() if x.startswith("Jawaban")] == ["Jawaban 1.", "Jawaban 2."]
        _tunggu(lambda: s.status_snapshot()["kru"] is None)
        assert kru._terakhir() == "Jawaban 2."


def test_jawaban_tidak_memotong_peringatan_genting(tmp_path):
    app, kru = buat(tmp_path)
    q, henti = app.state.voice_queue, []
    q._tts = N(stop=lambda: henti.append(1))
    for prioritas, dipotong in ((VoicePriority.CRITICAL, 0), (VoicePriority.COACH, 1)):
        q._currently_speaking = N(id=int(prioritas), priority=prioritas, source="auto:x", text="Box.", metadata={})
        q.enqueue(VoicePriority.ENGINEER, "engineer", f"Jawaban {int(prioritas)}.")
        assert len(henti) == dipotong
        assert kru._sebentar() is False, "tidak menyela yang sedang bicara"
    q._currently_speaking = q._tts = None


# ---------- tanpa sesi yang berjalan ----------
def test_tanpa_sesi_gemini_tidak_ditanya(tmp_path):
    app, kru = buat(tmp_path)
    st = app.state.pipeline.state

    def jawab(teks="kondisi sekarang bagaimana"):
        o, g = otak(kru, lambda q, _s: EngineerReply(question=q, answer="Kamu P1, memimpin balapan.", model_used="g"))
        o.dengar = N(bisa=False, belum_diunduh=True)
        x = [o.ask(teks), o.ask_audio(b"")]
        o.dengar = N(bisa=True, belum_diunduh=False, transcribe=lambda _w: N(text=teks))
        x.append(o.ask_audio(b""))
        assert g.panggil in (0, 3)
        return g.panggil, {(r.answer if isinstance(r.answer, str) and not hasattr(r.answer, "pesan") else r.answer.pesan["k"]) for r in x}
    with TestClient(app, client=LOKAL):
        assert jawab() == (0, {"jawab.tanpa_sesi"}), "game tertutup"
        st.packets_processed = 5   # di menu hanya ada paket lain, tidak ada data lap
        assert jawab() == (0, {"jawab.tanpa_sesi"}), "di menu"
        isi_balapan(app)
        assert jawab()[0] == 3, "sesi berjalan"
        st._lap_data_at -= 11
        assert jawab() == (0, {"jawab.sesi_berhenti"}) and jawab("gap depan") == (0, {"jawab.sesi_berhenti"}), "game ditutup di tengah sesi"
        assert kru.otak.ask("copy").answer.pesan["k"] == "jawab.copy", "perintah tidak butuh data"
        st._lap_data_at = time.monotonic()
        st._session_ended = True
        assert jawab()[0] == 3, "pemimpin sudah finis, pemain masih balapan"
        st.final_classification_num_cars = 20
        st.player_car.final_classification = N(position=7)
        assert jawab() == (0, {"jawab.sesi_selesai"}) and kru.otak.lokal.ask("gap depan").answer == "Sesinya sudah selesai, kamu P7."
        st.reset_for_session(99)
        assert jawab() == (0, {"jawab.tanpa_sesi"}), "sesi baru belum mengirim data lap"


def test_data_sebagian_dan_contoh_prompt_bukan_data(tmp_path):
    from pitwall_kru.gemini import SISTEM_EN
    app, kru = buat(tmp_path)
    isi_balapan(app)
    g, st = kru._gemini("x"), app.state.pipeline.state
    utuh = g._build_live_context_prompt("ban gimana")
    p = st.player_car
    p.damage = p.status = p.telemetry = None
    bolong = g._build_live_context_prompt("ban gimana")
    assert "; ban=" in utuh and "; fuel=" in utuh and "; ban=" not in bolong and "; fuel=" not in bolong and "klasemen=[" in bolong
    for aturan in (g._system_prompt(), SISTEM_EN):
        assert not re.search(r"memimpin balapan|\b(?:wear|lap|gap|plus|ahead,) \d", aturan), "contoh kalimat tidak memuat angka yang bisa disangka data"
    g.record_turn("posisi", "Kamu P3.")
    assert "Kamu P3." in g._build_live_context_prompt("dan sekarang")
    st.session.session_uid += 1
    assert "Kamu P3." not in g._build_live_context_prompt("dan sekarang"), "jawaban sesi lama tidak terbawa"


@pytest.mark.parametrize("pengenal", [True, False])
def test_tanpa_key_dengan_dan_tanpa_pengenal(tmp_path, pengenal):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        o = kru_gemini(app, kru, pengenal)
        o.pakai_key("")
        assert o.ask_audio(b"").answer.pesan["k"] == ("jawab.gap_depan" if pengenal else "jawab.belum_diunduh")


def test_jawaban_yang_terputus_tidak_diulang_model_lain(tmp_path, google_lokal):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        google_lokal.sifat[SATU] = MEMBISU
        ucap = []
        r = kru._gemini("kunci-palsu").ask_audio(b"", on_sentence=ucap.append)
        assert ucap == ["Kamu memimpin."] and r.answer == "Kamu memimpin." and google_lokal.diminta == [SATU]


def test_gemini_dipanaskan_tanpa_memakan_jatah(tmp_path, google_lokal):
    app, kru = buat(tmp_path)
    kru._gemini("kunci-palsu").panaskan()
    assert google_lokal.diminta == ["daftar"] and kru.pakai.hari_ini() == 0
    google_lokal.alamat["u"] = "http://127.0.0.1:9"
    kru._gemini("kunci-palsu").panaskan()   # tanpa internet: diam


@pytest.mark.parametrize("bahasa", ["id", "en"])
def test_prompt_gemini_dalam_bahasa_kru(tmp_path, bahasa, monkeypatch):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL) as c:
        isi_balapan(app)
        kru.pakai_bahasa(bahasa)
        c.post("/api/pitwall/rencana", json={"uid": str(app.state.live_state.session.session_uid), "rencana": {"k": "rencana.box_kini"}, "alasan": {"k": "alasan.habis"}})
        monkeypatch.setattr(GeminiEngineerLlm, "_ensure_client", lambda s: N(models=N(generate_content_stream=lambda **a: (kirim.append(a), iter([N(candidates=None, function_calls=None, text="Oke." if bahasa == "id" else "OK.")]))[1])))
        kirim: list[dict] = []
        g = kru._gemini("kunci-palsu")
        r = g.ask("tanya bebas")
        assert r.model_used and kru.pakai.hari_ini() == 1, "tiap permintaan dihitung"
        sistem, isi = kirim[0]["config"].system_instruction, kirim[0]["contents"][0]
        from pitwall_kru.keadaan import ucapkan
        assert f"rencana_pitwall={ucapkan(bahasa, {'k': 'rencana.box_kini'})}" in isi and "rencana_pitwall" in sistem
        assert ("You are the personal F1 race engineer" in sistem) == (bahasa == "en") and ("Driver's question: tanya bebas" in isi) == (bahasa == "en")
        assert "kunci-palsu" not in json.dumps([sistem, isi])


def test_label_jawaban_inggris_terbaca():
    from app.engineer.llm import parse_structured_audio_response as urai
    assert urai("TRANSCRIPT: how are the tyres\nANSWER: Tyres are good.") == ("how are the tyres", "Tyres are good.")
    assert urai("TRANSCRIPT: NONE\nANSWER: Say again, that wasn't clear.")[0] == ""


# ---------- tanpa key ----------
def test_tanpa_key_tidak_ada_sambungan_ke_luar(tmp_path, monkeypatch):
    """Satu putaran semua pertanyaan tanpa key: soket ke luar komputer ini menggagalkan test, dan modul Gemini tidak pernah dimuat."""
    import socket
    keluar = []
    asli = socket.socket.connect

    def sambung(s, alamat):
        if isinstance(alamat, tuple) and alamat[0] not in ("127.0.0.1", "::1", "localhost"):
            keluar.append(alamat)
            raise OSError("dilarang saat uji")
        return asli(s, alamat)
    monkeypatch.setattr(socket.socket, "connect", sambung)
    cari = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, *a, **k: cari(h, *a, **k) if h in (None, "127.0.0.1", "localhost", "::1") else keluar.append(h) or (_ for _ in ()).throw(OSError("dilarang")))
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        isi_balapan(app)
        assert not kru.otak.ada_gemini
        for t in SEMUA:
            app.state.voice_service.ask_text(t)
    assert not keluar


def test_jawaban_tiruan_tidak_sampai_ke_pemakai(tmp_path):
    """MockEngineerLlm dan pengenal ucapan tiruan milik aplikasi lama tidak dipakai lagi di jalur PitCall."""
    from pitwall_kru.dengar import PendengarKru
    from app.engineer.llm import MockEngineerLlm
    from app.voice.stt import MockSttEngine
    app, kru = buat(tmp_path)
    s = app.state.voice_service
    assert not isinstance(s.llm, MockEngineerLlm) and not s.llm.is_mock and s.status_snapshot()["mocks"]["llm"] is False
    d = PendengarKru(MockSttEngine())   # faster-whisper tidak terpasang di laptop pemakai
    assert not d.bisa and d.transcribe(b"").text == ""
    kru.otak.dengar = d
    assert kru.otak.ask_audio(b"").answer.pesan["k"] == "jawab.tak_bisa_dengar"
    sumber = "".join(f.read_text(encoding="utf-8") for f in (PW / "kru").glob("*.py"))
    assert not re.search(r"import .*MockEngineerLlm|MockEngineerLlm\(", sumber)


def test_peringatan_perangkat_dua_bahasa(tmp_path):
    app, kru = buat(tmp_path)
    kru.pakai_bahasa("en")
    w = app.state.voice_service.device_warnings()
    assert w and all(x["pesan"]["k"].startswith("alat.") and "mock" not in x["message"].lower() for x in w) and not any("gemini" in x["component"] for x in w)


def test_tanpa_pitwall_tidak_berubah(tmp_path, monkeypatch):
    from app.engineer.llm import MockEngineerLlm
    monkeypatch.delenv("PITWALL_UCAP")
    app = create_app(AppConfig(root_dir=tmp_path), enable_udp=False, db_path=tmp_path / "t.db")
    assert not hasattr(app.state, "pitwall_kru") and isinstance(app.state.voice_service.llm, MockEngineerLlm) and pintu.aktif() is None
    x = pintu.u("jawab.belum_ada", "Data belum tersedia.")
    assert type(x) is str and type(app.state.voice_queue.enqueue(VoicePriority.INFO, "x", "Halo.").text) is str
    assert "bahasa" not in app.state.voice_service.ask_text("ban").to_dict()


# ---------- key ----------
KEY = "AQ.KenariRahasia-7f3b9d21c4e8a605f1-ZXCV"


def test_key_dipasang_diganti_dihapus_tanpa_mulai_ulang_dan_tidak_bocor(tmp_path, monkeypatch, caplog):
    """Aplikasi telemetri membaca key dari brankas; semua jalur termasuk yang gagal dijalankan, lalu key dicari di semua keluarannya."""
    import logging
    app, kru = buat(tmp_path)
    from google import genai
    from pitwall_kru import pasang as modul
    peti, dipakai = {"k": ""}, []
    monkeypatch.setattr(modul.brankas, "baca", lambda: peti["k"])

    def klien(api_key, **_):
        def kirim(**__):
            dipakai.append(api_key)
            raise RuntimeError(f"401 key {api_key} ditolak: API key not valid")
        return N(models=N(generate_content_stream=kirim))
    monkeypatch.setattr(genai, "Client", klien)
    caplog.set_level(logging.DEBUG)
    with TestClient(app, client=LOKAL) as c:
        isi_balapan(app)
        assert not kru.otak.ada_gemini and c.get("/api/pitwall/kunci").json() == {"gemini": False, "halangan": ""}
        keluar = []
        for k in (KEY, KEY[:-4] + "BARU"):
            peti["k"] = k
            assert c.post("/api/pitwall/kunci").json() == {"gemini": True}
            r = c.post("/api/engineer/ask", json={"question": "gap depan"})
            assert r.json()["pesan"]["k"] in ("jawab.dengan_sebab", "jawab.gap_depan") and dipakai[-1] == k
            assert c.get("/api/pitwall/kunci").json() == {"gemini": True, "halangan": "kunci"}
            keluar.append(r.text)
        assert kru.pakai.hari_ini() == len(dipakai)
        peti["k"] = ""
        assert c.post("/api/pitwall/kunci").json() == {"gemini": False} and "Gemini" not in kru.otak.ask("gap depan").answer
        with c.websocket_connect("/ws/live") as ws:
            keluar.append(ws.receive_text())
        keluar += [c.get(u).text for u in ("/api/voice/status", "/api/config", "/api/health")]
    catatan = "\n".join(logging.Formatter().format(r) for r in caplog.records)
    for f in tmp_path.rglob("*"):
        if f.is_file():
            keluar.append(f.read_bytes().decode("utf-8", "replace"))
    assert KEY[:-4] not in "\n".join(keluar) + catatan and "[key]" in catatan


def test_ganti_bahasa_saat_suara_berbunyi(tmp_path):
    """Kalimat yang sedang dibacakan diselesaikan suaranya sendiri; yang berikutnya memakai bahasa dan suara baru, tanpa tumpang tindih."""
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL):
        q, a, b = app.state.voice_queue, kru.suara.mesin("id"), kru.suara.mesin("en")
        a.simulated_duration_s = .5
        q.enqueue(VoicePriority.CRITICAL, "auto:a", pintu.u("peringatan.kuning", "Yellow flag di sektor depan, dilarang overtake."))
        time.sleep(.15)
        assert a.is_speaking
        lalu = pintu.u("peringatan.biru", "Blue flag, beri jalan mobil di belakang.")   # disusun sebelum bahasanya diganti
        kru.pakai_bahasa("en")
        q.enqueue(VoicePriority.CRITICAL, "auto:b", lalu)
        time.sleep(.1)
        assert a.is_speaking and not b.spoken_texts
        time.sleep(.7)
        assert a.spoken_texts == ["Yellow flag di sektor depan, dilarang overtake."] and not a.interrupted_texts and b.spoken_texts == ["Blue flag. Let the car behind through."]


# ---------- mobil yang di-lap ----------
def test_lalu_lintas_dijawab_dari_server(tmp_path):
    app, kru = buat(tmp_path)
    with TestClient(app, client=LOKAL) as c:
        isi_balapan(app)
        uid = str(app.state.live_state.session.session_uid)
        isi = {"depan": {"kode": "HAD", "nama": "HADJAR", "car_index": 15, "posisi": 20, "beda": 1, "meter": 90, "detik": 1.5}, "belakang": None, "beriring": 1, "biru": False, "jenis": "balap", "dilap": 3, "melewati": 2, "salip": 4, "disalip": 1,
               "pit_tercepat": {"kode": "NOR", "nama": "NORRIS", "detik": 2.2, "aku": False, "punyaku": 2.9}, "rugi": 6.0}

        def kirim(**ubah):
            assert c.post("/api/pitwall/lintas", json={"uid": uid, "isi": {**isi, **ubah}}).status_code == 200

        def jawab(t):
            r = kru.otak.ask(t).answer
            assert "{" not in r and "None" not in r
            return r
        kirim()
        assert "HADJAR 1,5 detik di depan, tertinggal satu lap" in jawab("berapa jarak dengan mobil depan yang mau aku lap")
        kirim(depan={**isi["depan"], "detik": .05})   # lebih dekat daripada lawan posisi
        assert "HADJAR" in jawab("di depan ada siapa") and "Driver_01" in jawab("di depan ada siapa")
        assert "3 mobil" in jawab("berapa mobil yang sudah aku lap") and "4 overtake" in jawab("berapa mobil yang sudah aku lewati")
        assert "NORRIS, 2,2" in jawab("pit stop tercepat siapa") and jawab("siapa di belakang yang mau lewat").pesan["k"] == "jawab.melap_kosong"
        assert "Blue flag" not in jawab("ada blue flag"), "tidak menyebut bendera yang tidak dikirim game"
        kirim(belakang={"kode": "VER", "nama": "VERSTAPPEN", "car_index": 1, "posisi": 1, "beda": 1, "meter": 60, "detik": .9}, biru=True, beriring=0, depan=None)
        assert jawab("ada blue flag").startswith("Blue flag. VERSTAPPEN 0,9") and "VERSTAPPEN" in jawab("siapa yang mau nge-lap aku")
        kru.pakai_bahasa("en")
        assert "a lap up" in jawab("who is lapping me")
        kru.pakai_bahasa("id")
        from pitwall_kru.gemini import lalu_lintas
        assert "blue_flag_dari_game=tidak" in lalu_lintas(isi) and "tertinggal 1 lap dari KAMU" in lalu_lintas(isi)
        kru.keadaan._lintas = (time.monotonic() - 10, {"uid": uid, "isi": isi})
        assert jawab("berapa mobil yang sudah aku lap").pesan["k"] == "jawab.belum_ada", "data lama tidak dipakai"


# ---------- suara langsung keluar ----------
class EdgePalsu(EdgeTtsEngine):
    """Edge yang bersuara setelah `lama` detik, atau gagal di tengah kalimat."""

    def __init__(self, lama, tmp_path):
        super().__init__(timeout_s=3.0, cache_dir=tmp_path / "c", communicate_factory=lambda *_: None)
        self.lama, self.kata, self.putus = lama, [], False

    def _stream_and_play(self, text, *, volume, on_audio_start=None, timeout_override_s=None):
        batas = timeout_override_s or self.timeout_s
        time.sleep(min(self.lama, batas))
        if self.lama > batas:
            raise TimeoutError("lambat")
        self.kata.append(text)
        on_audio_start()
        if self.putus:
            raise RuntimeError("putus")
        return self.lama, None


class PiperPalsu(MockTtsEngine):
    engine_name = "piper"

    def synthesize(self, text):
        self.siap = [*getattr(self, "siap", []), text]
        return b""


def test_suara_tidak_menunggu_edge(tmp_path, monkeypatch):
    kru = buat(tmp_path)[1]   # memuat paketnya
    from pitwall_kru import suara
    monkeypatch.setattr(suara, "BATAS_EDGE", .15)
    jam = [0.0]

    def ucap(g, teks, jeda=60):
        jam[0] += jeda
        t, mulai = time.perf_counter(), []
        g.speak(teks, on_audio_start=lambda: mulai.append(time.perf_counter() - t))
        assert len(mulai) == 1, "bunyi pertama dilaporkan tepat sekali"
        return mulai[0]
    e, p = EdgePalsu(.02, tmp_path), PiperPalsu()
    g = suara.Gesit(e, p, jam=lambda: jam[0], coba_latar=False)
    assert ucap(g, "satu") < .15 and g.last_engine_used == "edge"
    e.lama = 2.4   # seperti terukur di server Microsoft untuk kalimat baru
    assert ucap(g, "dua") < .4 and g.last_engine_used == "piper" and g.mode == "edge", "sekali lambat belum pindah"
    e.lama = .02
    ucap(g, "tiga", jeda=1)
    assert g.last_engine_used == "piper", "satu jawaban tidak berganti suara walaupun Edge sudah cepat lagi"
    e.lama = 2.4
    ucap(g, "empat")
    ucap(g, "lima")
    assert g.mode == "piper" and g.active_engine_name != "edge"
    n = e._edge_attempts
    assert ucap(g, "enam") < .1 and e._edge_attempts == n, "sesudah itu Edge tidak ditunggu lagi"
    # putus di tengah kalimat: tidak diulang dengan suara lain
    e2, p2 = EdgePalsu(.02, tmp_path), PiperPalsu()
    e2.putus = True
    g2 = suara.Gesit(e2, p2, jam=lambda: jam[0], coba_latar=False)
    ucap(g2, "tujuh")
    assert e2.kata == ["tujuh"] and not p2.spoken_texts
    assert kru.suara.tts_status()["engine"]


def test_edge_dipakai_lagi_setelah_cepat(tmp_path, monkeypatch):
    buat(tmp_path)
    from pitwall_kru import suara
    monkeypatch.setattr(suara, "BATAS_EDGE", .05)
    monkeypatch.setattr(suara, "JEDA_COBA", (.05, .1))
    tidur = time.sleep
    monkeypatch.setattr(suara.time, "sleep", lambda s: tidur(min(s, .05)))
    e = EdgePalsu(9, tmp_path)
    g = suara.Gesit(e, PiperPalsu())
    hasil = [2.4, .5, 2.2, .4, .4]
    g.ukur_edge = lambda: hasil.pop(0)
    for i in range(2):
        g._selesai = -99
        g.speak(f"kalimat {i}")
    assert g.mode == "piper"
    batas = time.time() + 5
    while g.mode == "piper" and time.time() < batas:
        g._selesai = time.time()   # ada yang bicara, jadi percobaan boleh jalan
        tidur(.02)
    assert g.mode == "edge" and not hasil, "baru kembali setelah dua percobaan cepat berturut-turut"


def test_layar_tahu_kru_sedang_menjawab(tmp_path):
    app, kru = buat(tmp_path)
    s, q = app.state.voice_service, app.state.voice_queue
    assert s.status_snapshot()["kru"] is None
    q.set_engineer_busy(True)
    assert s.status_snapshot()["kru"] == "jawab"
    q.set_engineer_busy(False)
    assert s.status_snapshot()["kru"] is None


# ---------- suara Windows ----------
class SuaraPalsu:
    def __init__(self, nama, bahasa):
        self.display_name, self.language = nama, bahasa


def test_suara_windows_hanya_untuk_bahasanya_sendiri(monkeypatch):
    from app.voice import tts_windows as w
    bunyi = []
    monkeypatch.setattr(w, "_play_wav_bytes", lambda wav, **a: bunyi.append(len(wav)) or a["on_audio_start"] and a["on_audio_start"]() or .1)
    monkeypatch.setattr(w.WindowsTtsEngine, "daftar", staticmethod(lambda: [("David", "en-US", SuaraPalsu("David", "en-US"))]))
    m, mulai = w.WindowsTtsEngine("id"), []
    assert not m.tersedia and m.speak("Box lap ini.", on_audio_start=lambda: mulai.append(1)) == 0 and not bunyi and not mulai
    assert m.synthesize("x")[:4] == b"RIFF"


def test_suara_windows_ditemukan_sesudah_ditambahkan(monkeypatch):
    """Suara asli di laptop ini dipakai bila ada; hanya disintesis, tidak diputar."""
    from app.voice import tts_windows as w
    asli = w.WindowsTtsEngine.daftar()
    if not asli:
        pytest.skip("tidak ada suara Windows")
    kode = asli[0][1].split("-")[0]
    m = w.WindowsTtsEngine(kode)
    monkeypatch.setattr(w.WindowsTtsEngine, "daftar", staticmethod(lambda: []))
    assert not m.tersedia
    monkeypatch.setattr(w.WindowsTtsEngine, "daftar", staticmethod(lambda: asli))
    assert not m.tersedia, "tidak diperiksa terus-menerus"
    m._dicari = -1e9
    assert m.tersedia and m.warmup()
    wav = m.synthesize("Box this lap.")
    from app.voice.tts import wav_duration_seconds
    assert wav_duration_seconds(wav) > .5


def test_suara_windows_tidak_memuat_pustaka_c_lama():
    """Paket winrt membawa msvcp140.dll lama. Bila itu yang termuat lebih dulu, Whisper menjatuhkan seluruh proses."""
    kode = """if 1:
        import ctypes, sys
        sys.path.insert(0, sys.argv[1])
        from app.voice.tts_windows import WindowsTtsEngine
        WindowsTtsEngine.daftar()
        k = ctypes.WinDLL("kernel32")
        k.GetModuleHandleW.restype = ctypes.c_void_p
        nama = ctypes.create_unicode_buffer(1024)
        k.GetModuleFileNameW(ctypes.c_void_p(k.GetModuleHandleW("msvcp140.dll")), nama, 1024)
        print(nama.value)"""
    if not (Path(os.environ["SystemRoot"]) / "System32" / "msvcp140.dll").is_file():
        pytest.skip("Windows ini tidak punya msvcp140.dll")
    h = subprocess.run([sys.executable, "-c", kode, str(PW.parent / "backend")], capture_output=True, text=True, timeout=60)
    assert h.returncode == 0, h.stderr
    assert Path(h.stdout.strip()).parent.name.lower() == "system32", h.stdout


def test_suara_indonesia_yang_belum_ada_terbaca_dan_bisa_diperiksa_lagi(tmp_path, monkeypatch):
    from app.voice.tts_windows import WindowsTtsEngine
    ada = []
    monkeypatch.setattr(WindowsTtsEngine, "daftar", staticmethod(lambda: list(ada)))
    app, kru = buat(tmp_path)
    kru.suara._mesin["id"] = m = WindowsTtsEngine("id")
    masuk = []
    monkeypatch.setattr(app.state.voice_queue, "enqueue", lambda p, asal, teks, **a: masuk.append(teks))
    c = TestClient(app, client=("127.0.0.1", 5))
    kru.pakai_bahasa("id")
    assert c.get("/api/pitwall/suara").json() == {"bahasa": "id", "ada": False, "nama": ""}
    assert kru.suara.tts_status()["suara_kosong"] is True
    assert c.post("/api/pitwall/suara").json()["ada"] is False and not masuk, "tidak ada yang dibacakan tanpa suaranya"
    ada.append(("Microsoft Andika", "id-ID", SuaraPalsu("Andika", "id-ID")))
    assert c.get("/api/pitwall/suara").json()["ada"] is False, "pencarian biasa dijarangkan"

    def siap(self):   # pembicara WinRT yang asli tidak menerima suara palsu
        if self._pembicara is None and self._dicari < 0 and self.daftar():
            self._pembicara, self.nama = object(), self.daftar()[0][0]
        return self._pembicara
    monkeypatch.setattr(WindowsTtsEngine, "_siap", siap)
    assert c.get("/api/pitwall/suara", params={"periksa": True}).json() == {"bahasa": "id", "ada": True, "nama": "Microsoft Andika"}
    assert c.post("/api/pitwall/suara").json()["ada"] and len(masuk) == 1 and masuk[0].bahasa == "id" and "ban medium" in masuk[0]
    assert kru.suara.tts_status()["suara_kosong"] is False and m.tersedia
    kru.pakai_bahasa("en")
    assert c.get("/api/pitwall/suara").json()["ada"] is None and kru.suara.tts_status()["suara_kosong"] is False, "bahasa Inggris tidak memakai suara Windows"


def test_pilihan_bawaan_tanpa_edge_dan_tanpa_suara_nonkomersial(tmp_path, monkeypatch):
    import json as j
    import tomllib
    from app.voice.tts import create_tts_engine
    from app.voice.tts_windows import WindowsTtsEngine
    from pitwall_kru import suara
    akar = Path(suara.PITWALL)
    awal = tomllib.loads((akar / "pemasangan" / "config.awal.toml").read_text(encoding="utf-8"))
    assert awal["voice"]["tts_engine"] == "windows" and not awal["voice"]["piper_voice"]
    bahan = j.loads((akar / "pemasangan" / "bahan.json").read_text(encoding="utf-8"))
    assert "suara-id" not in bahan and "NC" not in "".join(x["lisensi"] for x in bahan.values())
    assert "edge-tts" not in (akar / "pemasangan" / "kebutuhan.txt").read_text(encoding="utf-8")
    cfg = AppConfig(root_dir=tmp_path)
    m = create_tts_engine(cfg.voice, root_dir=tmp_path)
    assert isinstance(m, WindowsTtsEngine) and m.bahasa == "id"
    monkeypatch.setattr(WindowsTtsEngine, "daftar", staticmethod(lambda: []))
    s = suara.SuaraKru(m, cfg, lambda: "id", folder=tmp_path)
    assert not s.cadangan_terpasang() and not s.tts_status()["edge"] and s.tts_status()["engine"] == "windows"
    assert isinstance(suara.buat("en", cfg, folder=tmp_path), suara.BelumTerpasang)
