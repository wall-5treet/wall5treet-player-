Unicode true
!include "MUI2.nsh"
!define NAME "Wall5Treet Player"
!ifndef VERSION
!define VERSION "0.0"
!endif
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Wall5TreetPlayer"
Name "${NAME}"
OutFile "Wall5Treet Player Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\${NAME}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
!define MUI_ICON "app/icon.ico"
!define MUI_UNICON "app/icon.ico"
!define MUI_LICENSEPAGE_TEXT_TOP "Wall5Treet Player is free software. You may share it."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${NAME}.exe"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro EXT e
  WriteRegStr HKCU "Software\Classes\.${e}\OpenWithProgids" "Wall5Treet.Media" ""
  WriteRegStr HKCU "Software\Classes\Applications\${NAME}.exe\SupportedTypes" ".${e}" ""
!macroend
!macro UNEXT e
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

Section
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
  WriteRegStr HKCU "Software\Classes\Wall5Treet.Media" "" "Media file"
  WriteRegStr HKCU "Software\Classes\Wall5Treet.Media\DefaultIcon" "" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "Software\Classes\Wall5Treet.Media\shell\open\command" "" '"$INSTDIR\${NAME}.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\Applications\${NAME}.exe\shell\open\command" "" '"$INSTDIR\${NAME}.exe" "%1"'
  !insertmacro ALL EXT
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "Wall5Treet Corporations"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

Section "Uninstall"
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
  DeleteRegKey HKCU "Software\Classes\Wall5Treet.Media"
  DeleteRegKey HKCU "Software\Classes\Applications\${NAME}.exe"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
