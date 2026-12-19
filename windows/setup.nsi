; The Windows NSIS distribution ships only the standard x86 installer stub.
; Either installer deploys the same x64 launcher and embedded interpreter.
!if /FileExists "${NSISDIR}\Stubs\zlib-amd64-unicode"
  Target amd64-unicode
!else
  Unicode true
!endif
RequestExecutionLevel user
Name "VNED 2"
OutFile "..\VNED-Setup-2.0.0.exe"
InstallDir "$LOCALAPPDATA\Programs\VNED"
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "LogicLib.nsh"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\VNED"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "payload\LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro register EXT LABEL
  WriteRegStr HKCU "Software\Classes\VNED.${EXT}" "" "${LABEL}"
  WriteRegStr HKCU "Software\Classes\VNED.${EXT}\DefaultIcon" "" '"$INSTDIR\vned.exe",0'
  WriteRegStr HKCU "Software\Classes\VNED.${EXT}\shell\open\command" "" '"$INSTDIR\vned.exe" --open -- "%1"'
  WriteRegStr HKCU "Software\Classes\.${EXT}\OpenWithProgids" "VNED.${EXT}" ""
  ReadRegStr $0 HKCR ".${EXT}" ""
  ${If} $0 == ""
    WriteRegStr HKCU "Software\Classes\.${EXT}" "" "VNED.${EXT}"
  ${EndIf}
!macroend
!macro unregister EXT
  ReadRegStr $0 HKCU "Software\Classes\.${EXT}" ""
  ${If} $0 == "VNED.${EXT}"
    DeleteRegValue HKCU "Software\Classes\.${EXT}" ""
  ${EndIf}
  DeleteRegValue HKCU "Software\Classes\.${EXT}\OpenWithProgids" "VNED.${EXT}"
  DeleteRegKey /ifempty HKCU "Software\Classes\.${EXT}\OpenWithProgids"
  DeleteRegKey /ifempty HKCU "Software\Classes\.${EXT}"
  DeleteRegKey HKCU "Software\Classes\VNED.${EXT}"
!macroend

Section "VNED"
  SetRegView 64
  SetOutPath "$INSTDIR"
  File /r "payload\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\VNED.lnk" "$INSTDIR\vned.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\App Paths\vned.exe" "" "$INSTDIR\vned.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "VNED Language and Runtime"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "2.0.0"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  !insertmacro register vned "VNED program"
  !insertmacro register vn "VNED source"
  !insertmacro register vnedpack "VNED source package"
  !insertmacro register vfdn "VNED for download.net package inspector"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
Section "Uninstall"
  SetRegView 64
  !insertmacro unregister vned
  !insertmacro unregister vn
  !insertmacro unregister vnedpack
  !insertmacro unregister vfdn
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\App Paths\vned.exe"
  DeleteRegKey HKCU "${UNKEY}"
  Delete "$SMPROGRAMS\VNED.lnk"
  !include "remove.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
