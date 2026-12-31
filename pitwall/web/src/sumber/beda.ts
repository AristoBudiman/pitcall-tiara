/** Pasangan server/beda.py: menerapkan selisih ke snapshot tanpa mengubah objek lama. */
type J = unknown;
export function terapkan<T = J>(a: J, d: J): T {
  if (d === null || typeof d !== "object" || Array.isArray(d)) return d as T;
  const o = d as Record<string, J>;
  if ("=" in o) return o["="] as T;
  if ("#" in o) { const isi = o["#"] as Record<string, J>; return (a as J[]).map((x, i) => (i in isi ? terapkan(x, isi[i]) : x)) as T; }
  const out: Record<string, J> = { ...(a as Record<string, J>) };
  for (const k of (o["~"] as string[] | undefined) ?? []) delete out[k];
  for (const k in o) if (k !== "~") out[k] = terapkan(out[k], o[k]);
  return out as T;
}
