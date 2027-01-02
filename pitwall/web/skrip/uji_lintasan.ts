/** Uji bentuk lintasan tanpa peramban: sumber mana yang dipakai dan kapan ia boleh berganti.
 *  Pakai: node skrip/uji_lintasan.ts */
import { strict as sama } from "node:assert";
import { serap, trekSekarang, ulangTrek } from "../src/lintasan/bentuk.ts";

const L = 5000, di = (d: number, geser = 0): [number, number] => { const u = (2 * Math.PI * d) / L; return [(960 + geser) * Math.cos(u), (600 + geser) * Math.sin(u)]; };
const garis = (dari = 0, geser = (_: number) => 0) => Array.from({ length: 180 }, (_, i) => dari + (i * (L - dari)) / 180).map((d) => di(d, geser(d)));
const snap = (d: number, o: [number, number][] = [], lain: object = {}) => { const [x, z] = di(d); return { connected: true, session: { session_uid: "1", track_id: 5, track_length: L, ...lain }, cars: [{ car_index: 0, is_player: true, x, z, lap_distance: d, lap_num: 2, pit_status: 0 }], track_outline: o } as never; };
const tunggu = () => new Promise((r) => setTimeout(r, 20));
const melenceng = () => Math.max(...trekSekarang()!.titik.map(([x, , z]) => Math.abs(Math.hypot(x / 960, z / 600) - 1) * 600));

// database: yang separuh dilewati walau paling cepat, yang utuh dipakai
const jejak = (dari: number) => { const t = Array.from({ length: (L - dari) / 2 }, (_, i) => di(dari + i * 2)); return { x: t.map((p) => p[0]), z: t.map((p) => p[1]) }; };
let diminta: string[] = [];
globalThis.fetch = (async (u: string) => { diminta.push(u); return { ok: true, json: async () => (u.includes("/trace") ? jejak(u.includes("/1/") ? 400 : 0) : [{ id: 1, track_id: 5, is_valid: 1, is_pit_lap: 0, lap_time_ms: 80000, trace_complete: false }, { id: 2, track_id: 5, is_valid: 1, is_pit_lap: 0, lap_time_ms: 90000, trace_complete: true }]) }; }) as never;
serap(snap(2600), true); await tunggu();
sama.equal(trekSekarang()?.sumber, "database"); sama.ok(diminta.some((u) => u.includes("/2/trace")) && !diminta.some((u) => u.includes("/1/trace")));
sama.ok(melenceng() < 3);

// dibuka di tengah lap dengan database: bentuk database bertahan sampai outline yang utuh datang
for (let d = 2600; d < L; d += 20) serap(snap(d), true);
sama.equal(trekSekarang()?.sumber, "database");
const pit = garis(0, (d) => (d > 4700 ? 30 : 0));
serap(snap(10, pit), true); sama.equal(trekSekarang()?.sumber, "live"); sama.ok(melenceng() > 15);

// outline yang lebih benar menggantikan sekali; jalur balap yang sedikit lain tidak
let v = trekSekarang()!.versi; serap(snap(20, garis()), true); sama.ok(trekSekarang()!.versi > v && melenceng() < 3);
v = trekSekarang()!.versi;
for (let lap = 0; lap < 5; lap++) for (let d = 0; d < L; d += 500) serap(snap(d, garis(0, (q) => 3 * Math.sin(q / 300 + lap))), true);
sama.equal(trekSekarang()!.versi, v);

// outline separuh yang terlanjur tampil juga diganti
ulangTrek(); serap(snap(10, garis(2500)), false); v = trekSekarang()!.versi; serap(snap(20, garis()), false); sama.ok(trekSekarang()!.versi > v && melenceng() < 3);

// ganti sirkuit mengosongkan semuanya
serap(snap(10, [], { track_id: 9, track_length: 3600, session_uid: "2" }), false); sama.notEqual(trekSekarang()?.sumber, "live");
console.log("lintasan: lolos");
