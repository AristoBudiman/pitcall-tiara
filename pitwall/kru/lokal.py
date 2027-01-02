"""Race engineer tanpa AI: menjawab pertanyaan umum dari data telemetri di laptop ini, dan mengaku bila tidak tahu.

Rencana pit diambil dari server pit wall (yang tampil di layar) bila ada, jadi suara dan layar tidak pernah berbeda.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from app.bahasa import Kalimat, isi, u
from app.engineer.llm import DRIVER_PHONETIC_HINTS, BaseEngineerLlm, EngineerReply
from app.engineer.tools import EngineerToolbox

from .keadaan import Keadaan
from .maksud import Maksud, kenali

# ejaan tambahan yang sering ditulis Whisper; daftar pokoknya milik aplikasi telemetri
EJAAN = {**DRIVER_PHONETIC_HINTS, "SAINZ": f"{DRIVER_PHONETIC_HINTS['SAINZ']}/Science"}
TREN = {"makin_dekat": "dekat", "makin_jauh": "jauh"}
CUACA = ("clear", "light_cloud", "overcast", "light_rain", "heavy_rain", "storm")
BAGIAN = ("front_left_wing", "front_right_wing", "rear_wing", "floor", "diffuser", "sidepod")


def S(kunci: str, **n: Any) -> str:
    return u(f"jawab.{kunci}", "", **n)


class JawabLokal(BaseEngineerLlm):
    is_mock = False

    def __init__(self, toolbox: EngineerToolbox, keadaan: Keadaan, *, terakhir: Callable[[], str | None] | None = None, tenang: Callable[[bool], None] | None = None) -> None:
        self.toolbox, self.keadaan = toolbox, keadaan
        self._terakhir, self._tenang = terakhir or (lambda: None), tenang or (lambda _: None)

    # ---------- pintu ----------
    def nama(self) -> list[str]:
        return [c.driver_name for c in self.toolbox.state.standings if not c.is_player]

    def maksud(self, tanya: str) -> Maksud | None:
        return kenali(tanya, self.nama(), EJAAN)

    def ask(self, question: str, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
        t0, dipakai = time.perf_counter(), []

        def alat(nama: str, **a: Any) -> dict[str, Any]:
            r = self.toolbox.call_tool(nama, a)
            dipakai.append({"name": nama, "args": a, "result": r})
            return r
        m = self.maksud(question)
        jawab = S("tak_jelas") if not question.strip() else (self.tanpa_sesi() or S("tak_tahu")) if m is None else self.jawab(m, alat)
        return EngineerReply(question=question, answer=jawab, tool_calls=dipakai, latency_s=time.perf_counter() - t0, model_used="lokal")

    def jawab(self, m: Maksud, alat: Callable[..., dict[str, Any]]) -> str:
        if m.kunci in ("ulangi", "diam", "bicara", "copy", "nama_ragu", "nama_asing"):
            return self._perintah(m.kunci)
        if x := self.tanpa_sesi():
            return x
        return getattr(self, f"_{m.kunci}")(m.arg, alat)

    def tanpa_sesi(self) -> str | None:
        """Jawaban untuk semua pertanyaan bila tidak ada data sesi yang masih segar; None bila sesinya sedang berjalan."""
        st = self.toolbox.state
        tahap = st.session_phase()
        if tahap == "running":
            return None
        if tahap == "ended":
            x = st.player_car.final_classification
            return S("sesi_selesai", posisi=x.position if x is not None and x.position > 0 else None)
        return S("sesi_berhenti" if tahap == "stale" else "tanpa_sesi")

    def _perintah(self, k: str) -> str:
        if k == "ulangi":
            x = self._terakhir()
            return (Kalimat(x, getattr(x, "pesan", None), getattr(x, "bahasa", "")) if x else S("kosong_ulang"))
        if k in ("diam", "bicara"):
            self._tenang(k == "diam")
        return S({"diam": "diam", "bicara": "bicara", "copy": "copy", "nama_ragu": "nama_ragu", "nama_asing": "nama_asing"}[k])

    def _dua(self, a: str, b: str) -> str:
        return S("dua", a=isi(a), b=isi(b))

    # ---------- posisi dan jarak ----------
    def _gap(self, arah: str, alat: Any) -> str:
        r = alat("get_gaps")
        if not r.get("available"):
            return S("belum_ada")
        depan = arah == "depan"
        g, nama = r["gap_ahead_s" if depan else "gap_behind_s"], r["car_ahead" if depan else "car_behind"]
        if depan and (x := self._lap_dekat()) and (r["position"] == 1 or g is None or g > x["depan"]["detik"]):
            isi_lap = self._kata_lap(x)   # yang terdekat di lintasan adalah mobil yang di-lap
            return S("memimpin_lap", isi=isi(isi_lap)) if r["position"] == 1 else self._dua(isi_lap, S("gap_depan", nama=nama, gap=float(g), tren=TREN.get(r["gap_ahead_trend"]), drs=bool(r["in_drs_range_ahead"]))) if nama and g is not None else isi_lap
        if depan and r["position"] == 1:
            return S("memimpin")
        if nama is None or g is None:
            return S("belum_ada") if depan or self._masih_ada_belakang(r["position"]) else S("paling_belakang")
        return S(f"gap_{arah}", nama=nama, gap=float(g), tren=TREN.get(r[f"gap_{'ahead' if depan else 'behind'}_trend"]), drs=bool(r["in_drs_range_ahead" if depan else "rival_in_drs_behind"]))

    # ---------- mobil yang di-lap, yang akan melewati, overtake ----------
    def _lintas(self) -> dict[str, Any] | None:
        return self.keadaan.lintas(str(self.toolbox.state.session.session_uid))

    def _lap_dekat(self) -> dict[str, Any] | None:
        x = self._lintas()
        return x if x and x.get("beriring") and x.get("depan") else None

    @staticmethod
    def _kata_lap(x: dict[str, Any]) -> str:
        d = x["depan"]
        return S("lap_depan", n=x["beriring"], nama=d["nama"], detik=float(d["detik"]), beda=d["beda"])

    def _lap_depan(self, _: str, alat: Any) -> str:
        if self._lintas() is None:
            return S("belum_ada")
        x = self._lap_dekat()
        return self._kata_lap(x) if x else S("lap_depan_kosong")

    def _melap(self, _: str, alat: Any) -> str:
        x = self._lintas()
        if x is None:
            return S("belum_ada")
        b = x.get("belakang")
        return S("melap", nama=b["nama"], detik=float(b["detik"]), biru=bool(x.get("biru"))) if b else S("melap_kosong")

    def _jumlah_lap(self, _: str, alat: Any) -> str:
        x = self._lintas()
        return S("belum_ada") if x is None else S("jumlah_lap", n=x["dilap"])

    def _jumlah_salip(self, _: str, alat: Any) -> str:
        x = self._lintas()
        return S("belum_ada") if x is None else S("jumlah_salip", n=x["salip"], lap=x["melewati"])

    def _pit_tercepat(self, _: str, alat: Any) -> str:
        x = self._lintas()
        if x is None:
            return S("belum_ada")
        p = x.get("pit_tercepat")
        return S("pit_tercepat", **{k: p[k] for k in ("nama", "detik", "aku", "punyaku")}) if p else S("pit_tercepat_kosong")

    def _masih_ada_belakang(self, posisi: int) -> bool:
        return any(c.position > posisi and not c.is_dnf for c in self.toolbox.state.standings)

    def _gap_depan(self, _: str, alat: Any) -> str:
        return self._gap("depan", alat)

    def _gap_belakang(self, _: str, alat: Any) -> str:
        return self._gap("belakang", alat)

    def _gap_dua(self, _: str, alat: Any) -> str:
        return self._dua(self._gap("depan", alat), self._gap("belakang", alat))

    def _lawan_ini(self, siapa: str, alat: Any) -> dict[str, Any]:
        return alat("get_rival", query={"depan": "ahead", "belakang": "behind", "pemimpin": "leader"}.get(siapa, siapa))

    def _tanpa_lawan(self, siapa: str, r: dict[str, Any]) -> str:
        return S("memimpin") if r.get("player_is_leader") else S("teman_kosong") if siapa == "teammate" else S("belum_ada")

    def _gap_nama(self, siapa: str, alat: Any) -> str:
        r = self._lawan_ini(siapa, alat)
        if not r.get("available"):
            return self._tanpa_lawan(siapa, r)
        if r["is_player"]:
            return self._posisi("", alat)
        g = float(r["gap_to_player_s"] or 0)
        return S("gap_nama", nama=r["driver_name"], posisi=r["position"], gap=abs(g), arah="depan" if r["position"] < self.toolbox.state.player_car.position else "belakang")

    def _gap_pemimpin(self, _: str, alat: Any) -> str:
        return S("memimpin") if self.toolbox.state.player_car.position == 1 else self._gap_nama("pemimpin", alat)

    def _posisi(self, _: str, alat: Any) -> str:
        r = alat("get_session_info")
        return S("posisi", posisi=self.toolbox.state.player_car.position, lap=r.get("current_lap"), dari=r.get("total_laps") or None)

    def _posisi_nama(self, siapa: str, alat: Any) -> str:
        return self._gap_nama(siapa, alat)

    def _siapa(self, siapa: str, alat: Any) -> str:
        if siapa in ("depan", "belakang"):
            return self._gap(siapa, alat)
        return self._gap_nama(f"P{siapa}" if siapa.isdigit() else siapa, alat)

    def _teman(self, _: str, alat: Any) -> str:
        a = self._gap_nama("teammate", alat)
        r = self._lawan_ini("teammate", alat)
        return self._dua(a, S("ban_lawan", nama=r["driver_name"], ban=r["tyre_compound"], umur=r["tyre_age_laps"])) if r.get("available") else a

    def _lawan(self, _: str, alat: Any) -> str:
        r = alat("get_gaps")
        a, b = r.get("gap_ahead_s"), r.get("gap_behind_s")
        if a is None and b is None:
            return S("belum_ada")
        return self._gap("depan" if b is None or a is not None and a <= b else "belakang", alat)

    def _klasemen(self, banyak: str, alat: Any) -> str:
        r = alat("get_standings", top_n=int(banyak or 5))
        return S("klasemen", daftar=[f"P{c['position']} {c['driver_name']}" for c in r["cars"]]) if r.get("available") else S("belum_ada")

    # ---------- ban, pit, cuaca ----------
    def _ban(self, _: str, alat: Any) -> str:
        r = alat("get_tyres")
        if not r.get("available") or not r["wear_pct"]:
            return S("belum_ada")
        roda = max(r["wear_pct"], key=lambda k: r["wear_pct"][k])
        return S("ban", ban=r["compound"], umur=r["age_laps"], aus=float(r["max_wear_pct"]), roda=roda, suhu=r["max_inner_temp_c"] or None, panas=float(r["max_inner_temp_c"] or 0) >= self.toolbox.alerts_config.tyre_temp_high_c)

    def _ban_lawan(self, siapa: str, alat: Any) -> str:
        r = self._lawan_ini(siapa, alat)
        return S("ban_lawan", nama=r["driver_name"], ban=r["tyre_compound"], umur=r["tyre_age_laps"]) if r.get("available") else self._tanpa_lawan(siapa, r)

    def _pit_lawan(self, siapa: str, alat: Any) -> str:
        r = self._lawan_ini(siapa, alat)
        if not r.get("available"):
            return self._tanpa_lawan(siapa, r)
        return S("pit_lawan", nama=r["driver_name"], n=r["num_pit_stops"], di_pit=bool(r["in_pit"]), ban=r["tyre_compound"], umur=r["tyre_age_laps"])

    def _rencana_layar(self) -> dict[str, Any] | None:
        return self.keadaan.rencana(str(self.toolbox.state.session.session_uid))

    def _pit(self, _: str, alat: Any) -> str:
        if x := self._rencana_layar():
            return S("rencana", rencana=x["rencana"], alasan=x.get("alasan"))
        r = alat("get_pit_window")
        if not r.get("available"):
            return S("belum_ada")
        if r["pit_reasons"]:
            return S("pit_sebab", sebab=r["pit_reasons"][-1])
        return S("pit_jendela", awal=r["ideal_lap"], akhir=r["latest_lap"]) if r["mandatory_pit"] and not r["num_pit_stops"] else S("pit_kosong")

    def _pit_keluar(self, _: str, alat: Any) -> str:
        r = alat("get_pit_window")
        return S("pit_keluar", posisi=r["rejoin_position"]) if r.get("available") and r["rejoin_position"] else S("pit_keluar_kosong")

    def _ban_ganti(self, _: str, alat: Any) -> str:
        x = self._rencana_layar()
        if x is None:
            return S("ban_ganti_kosong")
        return S("ban_ganti", ban=x["ban"], rencana=x["rencana"]) if x.get("ban") else S("rencana", rencana=x["rencana"], alasan=x.get("alasan"))

    def _hujan(self, _: str, alat: Any) -> str:
        r = alat("get_weather_forecast")
        kini = CUACA[min(5, max(0, int(r["current_weather_code"])))]
        depan = [x for x in r["samples"] if x["time_offset_min"] > 0]
        if r["current_weather_code"] >= 3:
            reda = next((x["time_offset_min"] for x in depan if x["weather_code"] < 3), None)
            return S("hujan_kini", cuaca=kini, menit=reda)
        turun = next((x for x in depan if x["weather_code"] >= 3 or x["rain_pct"] >= 50), None)
        if turun:
            return S("hujan_nanti", cuaca=kini, menit=turun["time_offset_min"], persen=turun["rain_pct"])
        return S("kering", cuaca=kini, persen=max((x["rain_pct"] for x in depan), default=None), ada=bool(depan))

    # ---------- mobil ----------
    def _bbm(self, _: str, alat: Any) -> str:
        r = alat("get_fuel")
        if not r.get("available"):
            return S("belum_ada")
        m = r["margin_laps"]
        if m is None:
            return S("bbm_tangki", lap=float(r["estimated_tank_laps"]))
        return S("bbm", lap=abs(float(m)), keadaan="kurang" if m < 0 else "tipis" if m < self.toolbox.alerts_config.fuel_laps_margin else "cukup")

    def _ers(self, _: str, alat: Any) -> str:
        r = alat("get_ers")
        return S("ers", pct=float(r["ers_pct"])) if r.get("available") else S("belum_ada")

    def _drs(self, _: str, alat: Any) -> str:
        r, g, d = alat("get_ers"), alat("get_gaps"), alat("get_damage")
        if not r.get("available"):
            return S("belum_ada")
        if d.get("drs_fault"):
            return S("drs_rusak")
        if r["drs_allowed"]:
            return S("drs_boleh")
        dekat, gap = bool(g.get("in_drs_range_ahead")), g.get("gap_ahead_s")
        return S("drs_belum", dekat=dekat, gap=None if gap is None or g.get("position") == 1 else float(gap))

    def _rusak(self, _: str, alat: Any) -> str:
        r = alat("get_damage")
        if not r.get("available"):
            return S("belum_ada")
        if r["engine_blown"] or r["engine_seized"]:
            return u("peringatan.mesin", "")
        ada = sorted((k for k in BAGIAN if r[k] > 0), key=lambda k: -r[k])
        lain = next((k for k in ("drs_fault", "ers_fault") if r[k]), None)
        if not ada:
            return u("peringatan.drs_rusak" if lain == "drs_fault" else "peringatan.ers_rusak", "") if lain else S("utuh")
        return S("rusak", bagian=ada[0], pct=r[ada[0]], dua=ada[1] if len(ada) > 1 else None, pct_dua=r[ada[1]] if len(ada) > 1 else None)

    def _rem(self, _: str, alat: Any) -> str:
        r = alat("get_tyres")
        t = r.get("brake_temp_c") or {}
        if not t:
            return S("belum_ada")
        roda = max(t, key=lambda k: t[k])
        return S("rem", roda=roda, suhu=t[roda], panas=t[roda] >= self.toolbox.alerts_config.brake_temp_high_c)

    def _suhu_trek(self, _: str, alat: Any) -> str:
        r = alat("get_weather_forecast")
        return S("suhu_trek", trek=r["track_temp_c"], udara=r["air_temp_c"])

    # ---------- balapan ----------
    def _penalti(self, _: str, alat: Any) -> str:
        r = alat("get_penalties")
        if not r.get("available"):
            return S("belum_ada")
        jalani = "drive_through" if r["unserved_drive_through"] else "stop_go" if r["unserved_stop_go"] else None
        return S("penalti", detik=r["penalties_s"], warning=r["total_warnings"], jalani=jalani)

    def _lap(self, _: str, alat: Any) -> str:
        r = alat("get_session_info")
        k, n = r["current_lap"], r["total_laps"]
        if n > 1:
            return S("lap_akhir") if r["is_last_lap"] else S("lap", sisa=r["laps_remaining"], lap=k, dari=n)
        return S("lap_waktu", lap=k, menit=int(r["session_time_left_s"] // 60) if r["session_time_left_s"] else None)

    def _laju(self, _: str, alat: Any) -> str:
        r = alat("get_lap_compare")
        if not r.get("available"):
            return S("belum_ada")
        a, b, d = r["last_lap_ms"], r["best_lap_ms"], r["live_delta_s"]
        if a:
            return S("laju", ms=a, beda=abs(a - b) / 1000 if b else None, arah=None if not b else "sama" if abs(a - b) < 50 else "cepat" if a < b else "lambat")
        return S("delta", detik=abs(float(d)), arah="cepat" if d < 0 else "lambat") if d is not None else S("lap_pertama")

    def _lap_terbaik(self, _: str, alat: Any) -> str:
        r = alat("get_standings", top_n=24)
        if not r.get("available"):
            return S("belum_ada")
        aku, cepat = next((c for c in r["cars"] if c["is_player"]), None), r["fastest_lap"]
        if not cepat:
            return S("lap_pertama")
        milikku = bool(aku and cepat["driver_name"] == aku["driver_name"])
        return S("lap_terbaik", ms=(aku or {}).get("best_lap_ms") or None, nama=None if milikku else cepat["driver_name"], tercepat=cepat["lap_time_ms"])

    def _sc(self, tanya: str, alat: Any) -> str:
        k = alat("get_session_info")["safety_car_status"]
        return S("sc", tipe="sc" if k == 1 else "vsc" if k == 2 else "formasi" if k == 3 else None, kapan=tanya == "kapan")

    def _bendera(self, tanya: str, alat: Any) -> str:
        p = self.toolbox.state.player_car
        k = p.status.vehicle_fia_flags if p.status else -1
        x = self._lintas()
        if x and x.get("belakang") and x.get("jenis") == "balap" and (k == 2 or tanya == "biru"):
            return self._melap("", alat)   # menyebut siapa yang datang, bukan hanya warnanya
        if k < 0:
            return S("belum_ada")
        return S("bendera", warna={2: "biru", 3: "kuning"}.get(k)) if self.toolbox.state.session.safety_car_status == 0 or k in (2, 3) else self._sc("", alat)

    def _tikungan(self, _: str, alat: Any) -> str:
        w = [x for x in alat("get_lap_compare").get("worst_corners") or [] if x["time_loss_s"] > .02]
        return S("tikungan", t=w[0]["corner"], detik=float(w[0]["time_loss_s"]), dua=w[1]["corner"] if len(w) > 1 else None) if w else S("tikungan_kosong")

    def _ringkasan(self, _: str, alat: Any) -> str:
        return S("tiga", a=isi(self._posisi("", alat)), b=isi(self._lawan("", alat)), c=isi(self._pit("", alat)))
