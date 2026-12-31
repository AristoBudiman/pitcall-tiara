# Saksi dari luar saat uji desktop: mencatat bila jendela aplikasi aktif atau menyentuh layar utama menurut Windows. Pakai: saksi.ps1 -Exe <berkas> -Berhenti <berkas penanda> [-Nama proses,proses]  (-Nama: proses lain yang ikut diawasi, misalnya installer)
param([string]$Exe, [string]$Berhenti, [int]$Detik = 300, [string]$Nama = '')
Add-Type @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class Saksi {
  [StructLayout(LayoutKind.Sequential)] public struct R { public int L, T, Rr, B; }
  delegate bool F(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(F f, IntPtr p);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public static uint Aktif() { uint p; GetWindowThreadProcessId(GetForegroundWindow(), out p); return p; }
  public static List<string> Lihat(HashSet<uint> milik) { var h = new List<string>(); EnumWindows((w, _) => { uint p; GetWindowThreadProcessId(w, out p); R r; if (milik.Contains(p) && IsWindowVisible(w) && GetWindowRect(w, out r) && r.Rr > r.L && r.B > r.T) { var n = new StringBuilder(80); var c = new StringBuilder(80); GetWindowText(w, n, 80); GetClassName(w, c, 80); string q; try { q = System.Diagnostics.Process.GetProcessById((int)p).ProcessName; } catch { q = "?"; } h.Add(r.L + "," + r.T + "," + r.Rr + "," + r.B + "," + (q + " " + c + " " + n).Replace(",", " ")); } return true; }, IntPtr.Zero); return h; }
}
'@
[void][Saksi]::SetProcessDPIAware(); Add-Type -AssemblyName System.Windows.Forms; $u = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$n = 0; $tampak = 0; $aktif = 0; $sentuh = @{}; $akhir = (Get-Date).AddSeconds($Detik)
while ((Get-Date) -lt $akhir -and -not (Test-Path $Berhenti)) {
  $m = New-Object 'System.Collections.Generic.HashSet[uint32]'
  foreach ($p in [System.Diagnostics.Process]::GetProcessesByName([IO.Path]::GetFileNameWithoutExtension($Exe))) { try { if ($p.MainModule.FileName -eq $Exe) { [void]$m.Add([uint32]$p.Id) } } catch {} }
  foreach ($q in ($Nama -split ',' | Where-Object { $_ })) { foreach ($p in [System.Diagnostics.Process]::GetProcessesByName($q)) { [void]$m.Add([uint32]$p.Id) } }
  $n++; if ($m.Count) { if ($m.Contains([Saksi]::Aktif())) { $aktif++ }
    foreach ($k in [Saksi]::Lihat($m)) { $tampak++; $a = $k.Split(',')[0..3] | ForEach-Object { [int]$_ }; if ($a[0] -lt $u.Right -and $a[2] -gt $u.Left -and $a[1] -lt $u.Bottom -and $a[3] -gt $u.Top) { $sentuh[$k] = 1 } } }
  Start-Sleep -Milliseconds 60
}
"saksi: $n kali dilihat, jendela tampak $tampak kali, aktif $aktif kali, menyentuh layar utama: $($sentuh.Keys -join ' ; ')"
