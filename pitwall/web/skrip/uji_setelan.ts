/** Setelan lama (masih bertanda "rancangan") kembali ke bawaan sekali saja; setelan baru tidak pernah disentuh. Pakai: node skrip/uji_setelan.ts */
const muat = async (isi: object | null, n: number) => {
  const S: Record<string, string> = isi ? { "pitwall-setelan": JSON.stringify(isi) } : {};
  Object.assign(globalThis, { localStorage: { getItem: (k: string) => S[k] ?? null, setItem: (k: string, v: string) => { S[k] = v; } } });
  return { m: await import(`../src/susunan/setelan.ts?${n}`) as typeof import("../src/susunan/setelan.ts"), S };
};
let gagal = 0; const cek = (n: string, v: boolean) => { if (!v) gagal++; console.log(v ? "ok   " : "GAGAL", n); };
const a = await muat({ rancangan: "tiga", panggung: "spion", kecerahan: .4, kenal: true }, 1);
cek("setelan lama kembali ke bawaan, perkenalan tidak terulang", a.m.setelan().panggung === "otomatis" && a.m.setelan().kecerahan === 1 && a.m.setelan().kenal);
a.m.ubah({ kecerahan: .7 }); const b = await muat(JSON.parse(a.S["pitwall-setelan"]), 2);
cek("sesudah itu pilihan pemakai diingat", b.m.setelan().kecerahan === .7);
cek("tanpa setelan tersimpan memakai bawaan", (await muat(null, 3)).m.setelan().kecerahan === 1);
process.exitCode = gagal ? 1 : 0;
