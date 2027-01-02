; Tambahan untuk installer PitCall (electron-builder). Tanpa admin, hanya untuk akun yang memasang.
; LETAK_DATA, KUNCI_REG, dan BRANKAS didefinisikan bangun-installer.mjs.

; ---- menutup PitCall yang masih terbuka: diminta dulu supaya replay sempat ditutup, dipaksa hanya bila tidak juga selesai ----
; Lewat CIM, karena installer ini 32-bit dan Get-Process di sana tidak memberi letak program 64-bit.
!macro customCheckAppRunning
  System::Call 'kernel32::SetEnvironmentVariable(t "PITCALL_DIR", t "$INSTDIR\")'
  nsExec::Exec `"$PowerShellPath" -NoProfile -NonInteractive -C "if (@(Get-CimInstance Win32_Process | ? { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith($$env:PITCALL_DIR, 'OrdinalIgnoreCase') -and $$_.Name -notlike 'Uninstall*' }).Count) { exit 7 } else { exit 0 }"`
  Pop $R0
  ${if} $R0 == 7
    ${ifNot} ${isUpdated}
      MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "$(appRunning)" /SD IDOK IDOK +2
      Quit
    ${endIf}
    DetailPrint "$(appClosing)"
    nsExec::Exec `"$PowerShellPath" -NoProfile -NonInteractive -C "function P { @(Get-CimInstance Win32_Process | ? { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith($$env:PITCALL_DIR, 'OrdinalIgnoreCase') -and $$_.Name -notlike 'Uninstall*' }) }; function T($$n) { for ($$i = 0; $$i -lt $$n * 4 -and (P).Count; $$i++) { Start-Sleep -m 250 } }; P | % { Get-Process -Id $$_.ProcessId -ErrorAction SilentlyContinue } | ? { $$_.MainWindowHandle -ne 0 } | % { [void]$$_.CloseMainWindow() }; T 25; P | ? { $$_.Name -ne 'python.exe' } | % { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }; T 20; P | % { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }; T 3; exit (P).Count"`
    Pop $R0
    ${if} $R0 != 0
      MessageBox MB_OK|MB_ICONEXCLAMATION "$(appCannotBeClosed)" /SD IDOK
      Quit
    ${endIf}
  ${endIf}
!macroend

; ---- versi lama gagal dilepas saat memperbarui: beri tahu, tetapi jangan menampilkan apa pun saat pemasangan senyap ----
!macro customUnInstallCheck
  ${if} ${Errors}
    DetailPrint "Uninstaller tidak bisa dijalankan"
  ${elseif} $R0 != 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "$(uninstallFailed): $R0" /SD IDOK
    SetErrorLevel 2
    Quit
  ${endIf}
!macroend
!macro customUnInstallCheckCurrentUser
  !insertmacro customUnInstallCheck
!macroend

; ---- pintasan di Desktop: yang sudah ada dan bukan milik pemasangan ini tidak pernah ditimpa ----
; Pelepas versi lama menyuruh Windows memuat ulang semua ikon tepat saat exe-nya sudah tidak ada, jadi pintasannya digambar sebagai kertas kosong.
; Jadi pintasannya ditulis ulang sesudah exe-nya ada, lalu Windows diberi tahu (0x2000 berkas berubah, 1 berganti nama, 0x8000000 semua ikon).
!macro customInstall
  System::Call 'shell32::SHChangeNotify(i 0x2000, i 0x3005, w "$appExe", p 0)'
  ReadRegStr $R5 HKCU "${KUNCI_REG}" "Pintasan"
  ${if} $R5 == ""
    StrCpy $R5 "$DESKTOP\${SHORTCUT_NAME}.lnk"
    StrCpy $R6 2
    ${while} ${FileExists} "$R5"
      StrCpy $R5 "$DESKTOP\${SHORTCUT_NAME} ($R6).lnk"
      IntOp $R6 $R6 + 1
    ${endWhile}
    CreateShortCut "$R5" "$appExe" "" "$appExe" 0 "" "" "${APP_DESCRIPTION}"
    WinShell::SetLnkAUMI "$R5" "${APP_ID}"
    WriteRegStr HKCU "${KUNCI_REG}" "Pintasan" "$R5"
  ${elseif} ${FileExists} "$R5"
    ; diperbarui: yang sudah dihapus pemakai tidak dibuat lagi, dan nama "(2)" dilepas bila nama aslinya sudah kosong
    StrCpy $R6 "$DESKTOP\${SHORTCUT_NAME}.lnk"
    ${if} $R5 != $R6
    ${andIfNot} ${FileExists} "$R6"
      ClearErrors
      Rename "$R5" "$R6"
      ${ifNot} ${Errors}
        System::Call 'shell32::SHChangeNotify(i 1, i 0x3005, w "$R5", w "$R6")'
        StrCpy $R5 $R6
        WriteRegStr HKCU "${KUNCI_REG}" "Pintasan" "$R5"
      ${endIf}
      ClearErrors
    ${endIf}
    CreateShortCut "$R5" "$appExe" "" "$appExe" 0 "" "" "${APP_DESCRIPTION}"
    WinShell::SetLnkAUMI "$R5" "${APP_ID}"
  ${endIf}
  ${if} ${FileExists} "$newStartMenuLink"   ; saat memperbarui, electron-builder membiarkan yang lama apa adanya
    CreateShortCut "$newStartMenuLink" "$appExe" "" "$appExe" 0 "" "" "${APP_DESCRIPTION}"
    WinShell::SetLnkAUMI "$newStartMenuLink" "${APP_ID}"
    System::Call 'shell32::SHChangeNotify(i 0x2000, i 0x3005, w "$newStartMenuLink", p 0)'
  ${endIf}
  System::Call 'shell32::SHChangeNotify(i 0x2000, i 0x3005, w "$R5", p 0)'
  System::Call 'shell32::SHChangeNotify(i 0x8000000, i 0x3000, p 0, p 0)'   ; juga ikon yang disematkan di taskbar
  ClearErrors
!macroend

; ---- mencopot: data pemakai tetap ada kecuali pemakai sendiri memilih menghapusnya ----
!macro customUnInstall
  ${ifNot} ${isUpdated}
    ReadRegStr $R5 HKCU "${KUNCI_REG}" "Pintasan"
    ${if} $R5 != ""
      WinShell::UninstShortcut "$R5"
      Delete "$R5"
    ${endIf}
    DeleteRegKey HKCU "${KUNCI_REG}"
    RMDir /r "$LOCALAPPDATA\${APP_PACKAGE_NAME}-updater"
    ${GetParameters} $R0
    ClearErrors
    ${GetOptions} $R0 "/S" $R1
    ${if} ${Errors}
      StrCpy $R2 "Also delete your PitCall data: settings, lap history, replays, and your Gemini key?$\r$\n$\r$\nChoose No to keep it for the next time you install PitCall."
      ${if} $LANGUAGE == 1057
        StrCpy $R2 "Hapus juga data PitCall milikmu: setelan, riwayat lap, replay, dan key Gemini?$\r$\n$\r$\nPilih No untuk menyimpannya, supaya masih ada bila PitCall dipasang lagi."
      ${endIf}
      MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "$R2" IDNO simpan_data
        SetShellVarContext current
        RMDir /r "$APPDATA\${LETAK_DATA}"
        nsExec::Exec `"$SYSDIR\cmdkey.exe" "/delete:${BRANKAS}"`
        Pop $R1
      simpan_data:
    ${endIf}
  ${endIf}
!macroend
