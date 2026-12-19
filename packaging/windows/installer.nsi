Unicode true
; The standard 32-bit setup stub installs only the native x64 application.
Target x86-unicode
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
Name "Daymark Workbench"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\Daymark Workbench"
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\DaymarkWorkbench"
!define MUI_ICON "${DAYMARK_SETUP_ICON}"
!define MUI_UNICON "${DAYMARK_SETUP_ICON}"
VIProductVersion "${DAYMARK_VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName" "Daymark Workbench"
VIAddVersionKey /LANG=1033 "FileDescription" "Daymark Workbench Setup"
VIAddVersionKey /LANG=1033 "FileVersion" "${DAYMARK_VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${DAYMARK_VERSION}"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Daymark contributors"
BrandingText "Daymark Workbench ${DAYMARK_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Install Daymark for your Windows account. The local workspace and Worksheet need no separate Python install, account, or API key. Generative chat needs your own separately configured provider.$\r$\n$\r$\nThis setup does not install a model, background service or startup task."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_RUN_TEXT "Open Daymark Workbench"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchDaymark
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro RefuseIfRunning
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Local\DaymarkWorkbench.Desktop.v1")p.r0'
  ${If} $0 != 0
    System::Call 'kernel32::CloseHandle(p r0)'
    IfSilent +2
    MessageBox MB_ICONINFORMATION|MB_OK "Close the Daymark Workbench console window and try again. Your data will stay on this PC."
    SetErrorLevel 3
    Abort
  ${EndIf}
!macroend

Function .onInit
  ${IfNot} ${IsNativeAMD64}
    IfSilent +2
    MessageBox MB_ICONSTOP|MB_OK "Daymark Workbench requires an Intel or AMD x64 Windows PC. This installer does not support 32-bit or ARM64 PCs."
    SetErrorLevel 5
    Abort
  ${EndIf}
  SetShellVarContext current
  SetRegView 64
  !insertmacro RefuseIfRunning
FunctionEnd

Function un.onInit
  SetShellVarContext current
  SetRegView 64
  !insertmacro RefuseIfRunning
FunctionEnd

Section "Daymark Workbench"
  !include "${DAYMARK_INSTALL_FILES}"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\Daymark Workbench.lnk" "$INSTDIR\runtime\python.exe" '-I -B -X utf8 "$INSTDIR\app\launcher.py"' "$INSTDIR\daymark.ico"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Daymark Workbench"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${DAYMARK_VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\daymark.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "Publisher" "Daymark contributors"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Function LaunchDaymark
  ExecShell "open" "$SMPROGRAMS\Daymark Workbench.lnk"
FunctionEnd

Section "Uninstall"
  !include "${DAYMARK_UNINSTALL_FILES}"
  Delete "$SMPROGRAMS\Daymark Workbench.lnk"
  DeleteRegKey HKCU "${KEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
