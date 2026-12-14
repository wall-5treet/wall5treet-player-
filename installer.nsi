Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!define NAME "Wall5Treet Player"
!ifndef VERSION
!define VERSION "0.0"
!endif
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Wall5TreetPlayer"
Name "${NAME}"
OutFile "Wall5Treet Player Setup.exe"
InstallDir "$PROGRAMFILES64\${NAME}"
; Starts without administrator rights and then asks for them itself (see .onInit), so that
; the updater in versions up to 1.6.2, which cannot start an administrator program, still works.
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
!define MUI_ICON "app/icon.ico"
!define MUI_UNICON "app/icon.ico"
!define MUI_LICENSEPAGE_TEXT_TOP "Wall5Treet Player is free software. You may share it."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Run ${NAME}"
!define MUI_FINISHPAGE_RUN_FUNCTION RunPlayer
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro EXT e
  WriteRegStr HKLM "Software\Classes\.${e}\OpenWithProgids" "Wall5Treet.Media" ""
  WriteRegStr HKLM "Software\Classes\Applications\${NAME}.exe\SupportedTypes" ".${e}" ""
!macroend
!macro UNEXT e
  DeleteRegValue HKLM "Software\Classes\.${e}\OpenWithProgids" "Wall5Treet.Media"
!macroend
!macro OLDEXT e
  DeleteRegValue HKCU "Software\Classes\.${e}\OpenWithProgids" "Wall5Treet.Media"
!macroend
!macro ALL m
  !insertmacro ${m} mp4
  !insertmacro ${m} mkv
  !insertmacro ${m} avi
  !insertmacro ${m} mov
  !insertmacro ${m} wmv
  !insertmacro ${m} flv
  !insertmacro ${m} webm
  !insertmacro ${m} mpg
  !insertmacro ${m} mpeg
  !insertmacro ${m} ts
  !insertmacro ${m} 3gp
  !insertmacro ${m} vob
  !insertmacro ${m} m4v
  !insertmacro ${m} mp3
  !insertmacro ${m} m4a
  !insertmacro ${m} aac
  !insertmacro ${m} flac
  !insertmacro ${m} wav
  !insertmacro ${m} ogg
  !insertmacro ${m} wma
!macroend

Var OldDir      ; where an earlier, one-user version is installed
Var Elevated    ; "1" when this copy was started by the first one to do the installing

Function RunPlayer
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\${NAME}.exe"'   ; as the normal user, not as administrator
FunctionEnd

Function FindOld
  StrCpy $OldDir "$LOCALAPPDATA\Programs\${NAME}"
  ReadRegStr $0 HKCU "${UNKEY}" "DisplayIcon"
  ${If} $0 != ""
    ${GetParent} $0 $OldDir
  ${EndIf}
FunctionEnd

; Remove the one-user copy. Only the player's own files are named; settings are kept.
Function RemoveOld
  ${If} $OldDir == $INSTDIR
    Return
  ${EndIf}
  ${IfNot} ${FileExists} "$OldDir\Uninstall.exe"
    Return
  ${EndIf}
  SetShellVarContext current
  Delete "$DESKTOP\${NAME}.lnk"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  RMDir /r "$OldDir\runtime"
  RMDir /r "$OldDir\vlc"
  RMDir /r "$OldDir\licenses"
  RMDir /r "$OldDir\__pycache__"
  Delete "$OldDir\${NAME}.exe"
  Delete "$OldDir\wall5treet.py"
  Delete "$OldDir\effects.py"
  Delete "$OldDir\launcher.c"
  Delete "$OldDir\dsp.c"
  Delete "$OldDir\dsp.dll"
  Delete "$OldDir\wall5treet.pyc"
  Delete "$OldDir\effects.pyc"
  Delete "$OldDir\vlc.pyc"
  Delete "$OldDir\LICENSE"
  Delete "$OldDir\icon.ico"
  Delete "$OldDir\Uninstall.exe"
  RMDir "$OldDir"
  !insertmacro ALL OLDEXT
  DeleteRegKey HKCU "Software\Classes\Wall5Treet.Media"
  DeleteRegKey HKCU "Software\Classes\Applications\${NAME}.exe"
  DeleteRegKey HKCU "${UNKEY}"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
FunctionEnd

Function .onInit
  SetRegView 64
  StrCpy $Elevated "0"
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/ELEVATED" $R1
  ${IfNot} ${Errors}
    StrCpy $Elevated "1"
  ${EndIf}
  Call FindOld
  ${If} $INSTDIR == $OldDir          ; old updaters ask for the old folder
    StrCpy $INSTDIR "$PROGRAMFILES64\${NAME}"
  ${EndIf}
  UserInfo::GetAccountType
  Pop $0
  ${If} $0 == "Admin"
  ${OrIf} $Elevated == "1"
    Return
  ${EndIf}

  ; not an administrator yet: close the old player, then start again with permission
  ${If} ${FileExists} "$OldDir\${NAME}.exe"
    in_use:
    ClearErrors
    FileOpen $1 "$OldDir\${NAME}.exe" a
    ${If} ${Errors}
      MessageBox MB_RETRYCANCEL "Please close Wall5Treet Player, then click Retry." /SD IDCANCEL IDRETRY in_use
      Abort
    ${EndIf}
    FileClose $1
  ${EndIf}
  StrCpy $R2 "/ELEVATED"
  ${If} ${Silent}
    StrCpy $R2 "$R2 /S"
  ${EndIf}
  ClearErrors
  ExecShellWait "runas" "$EXEPATH" "$R2 /D=$INSTDIR"
  ${If} ${Errors}
    MessageBox MB_OK|MB_ICONEXCLAMATION "Wall5Treet Player was not installed, because administrator permission was not given." /SD IDOK
    Abort
  ${EndIf}
  ReadRegStr $0 HKLM "${UNKEY}" "DisplayVersion"
  ${If} $0 == "${VERSION}"
    ReadRegStr $0 HKLM "${UNKEY}" "DisplayIcon"
    ${GetParent} $0 $INSTDIR
    Call RemoveOld
  ${EndIf}
  Quit
FunctionEnd

Function un.onInit
  SetRegView 64
  UserInfo::GetAccountType
  Pop $0
  ${If} $0 != "Admin"
    ${GetParameters} $R0
    ClearErrors
    ${GetOptions} $R0 "/ELEVATED" $R1
    ${If} ${Errors}
      StrCpy $R2 "/ELEVATED"
      ${If} ${Silent}
        StrCpy $R2 "$R2 /S"
      ${EndIf}
      ExecShell "runas" "$INSTDIR\Uninstall.exe" "$R2"
      Quit
    ${EndIf}
  ${EndIf}
FunctionEnd

Section
  SetShellVarContext all
  ; remove the previous version's program files first; stop if it is still running
  retry:
  ClearErrors
  Delete "$INSTDIR\runtime\pythonw.exe"
  Delete "$INSTDIR\${NAME}.exe"
  IfErrors 0 closed
  MessageBox MB_RETRYCANCEL "Please close Wall5Treet Player, then click Retry." /SD IDCANCEL IDRETRY retry
  Abort
  closed:
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\vlc"
  Delete "$INSTDIR\dsp.dll"
  ; earlier versions installed readable source files
  Delete "$INSTDIR\wall5treet.py"
  Delete "$INSTDIR\effects.py"
  Delete "$INSTDIR\dsp.c"
  Delete "$INSTDIR\launcher.c"
  RMDir /r "$INSTDIR\__pycache__"
  SetOutPath "$INSTDIR"
  File /r "dist/Wall5Treet Player/*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  DetailPrint "Preparing the video engine..."
  nsExec::Exec '"$INSTDIR\vlc\vlc-cache-gen.exe" "$INSTDIR\vlc\plugins"'
  Pop $0
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
  WriteRegStr HKLM "Software\Classes\Wall5Treet.Media" "" "Media file"
  WriteRegStr HKLM "Software\Classes\Wall5Treet.Media\DefaultIcon" "" "$INSTDIR\icon.ico"
  WriteRegStr HKLM "Software\Classes\Wall5Treet.Media\shell\open\command" "" '"$INSTDIR\${NAME}.exe" "%1"'
  WriteRegStr HKLM "Software\Classes\Applications\${NAME}.exe\shell\open\command" "" '"$INSTDIR\${NAME}.exe" "%1"'
  !insertmacro ALL EXT
  WriteRegStr HKLM "${UNKEY}" "DisplayName" "${NAME}"
  WriteRegStr HKLM "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNKEY}" "Publisher" "Wall5Treet Corporations"
  WriteRegStr HKLM "${UNKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKLM "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  ${If} $Elevated == "0"      ; run directly as administrator: tidy up here
    Call RemoveOld
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetShellVarContext all
  nsExec::Exec '"$INSTDIR\${NAME}.exe" --unregister'   ; remove the right-click entries
  Pop $0
  Delete "$DESKTOP\${NAME}.lnk"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\licenses"
  RMDir /r "$INSTDIR\vlc"
  Delete "$INSTDIR\vlc.pyc"
  Delete "$INSTDIR\${NAME}.exe"
  Delete "$INSTDIR\wall5treet.py"
  Delete "$INSTDIR\launcher.c"
  Delete "$INSTDIR\effects.py"
  Delete "$INSTDIR\dsp.c"
  Delete "$INSTDIR\dsp.dll"
  Delete "$INSTDIR\wall5treet.pyc"
  Delete "$INSTDIR\effects.pyc"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  !insertmacro ALL UNEXT
  DeleteRegKey HKLM "Software\Classes\Wall5Treet.Media"
  DeleteRegKey HKLM "Software\Classes\Applications\${NAME}.exe"
  DeleteRegKey HKLM "${UNKEY}"
SectionEnd
