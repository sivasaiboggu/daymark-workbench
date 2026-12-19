# Run only in a clean, disposable x64 Windows account. No elevation is needed.
param([Parameter(Mandatory=$true)] [string] $Setup)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\Daymark Workbench'
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Daymark Workbench.lnk'
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\DaymarkWorkbench'
$uninstaller = Join-Path $root 'Uninstall.exe'
if ((Test-Path $root) -or (Test-Path $shortcut) -or (Test-Path $key)) {
  throw 'Use a fresh Windows user, not an existing Daymark install.'
}
$data = Join-Path $env:TEMP ('daymark-smoke-' + [Guid]::NewGuid().ToString('N'))
$env:DAYMARK_DATA = $data
$env:DAYMARK_CONTAINER = '1'

function Start-CheckedProcess([string] $Program, [string] $Arguments) {
  # NSIS starts a temporary child for uninstallation. -Wait waits on the tree.
  $p = Start-Process $Program -ArgumentList $Arguments -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "Process failed ($($p.ExitCode)): $Program" }
}

function Get-FreePort {
  $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
  $listener.Start()
  try { return $listener.LocalEndpoint.Port } finally { $listener.Stop() }
}

function Start-InstalledDaymark([int] $Port) {
  Start-Process $script:link.TargetPath -ArgumentList ($script:link.Arguments + " --no-browser --port $Port") -PassThru
}

function Wait-ForWorkspace([Diagnostics.Process] $Process, [int] $Port) {
  for ($i=0; $i -lt 55; $i++) {
    if ($Process.HasExited) { throw "The installed launcher exited: $($Process.ExitCode)." }
    try {
      return (Invoke-RestMethod "http://127.0.0.1:$Port/api/state" -TimeoutSec 2)
    } catch {
      Start-Sleep -Milliseconds 200
    }
  }
  throw 'The installed Daymark workspace did not respond.'
}

function Stop-InstalledDaymark([Diagnostics.Process] $Process) {
  if (!$Process.HasExited) {
    Stop-Process -Id $Process.Id
    if (!$Process.WaitForExit(5000)) { throw 'Daymark did not stop.' }
  }
}

Start-CheckedProcess (Resolve-Path $Setup).Path '/S'
if (!(Test-Path $shortcut) -or !(Test-Path $key) -or !(Test-Path $uninstaller)) {
  throw 'Install did not create the Start menu entry or uninstall registration.'
}
$script:link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
if ($script:link.TargetPath -ne (Join-Path $root 'runtime\python.exe') -or
    $script:link.Arguments -ne ('-I -B -X utf8 "' + (Join-Path $root 'app\launcher.py') + '"')) {
  throw 'Start menu entry points to an unexpected launcher.'
}

$port = Get-FreePort
$proc = Start-InstalledDaymark $port
try {
  $state = Wait-ForWorkspace $proc $port
  if ($state.bots.Count -ne 3) { throw 'Fresh workspace did not load its starters.' }
  $listener = @(Get-NetTCPConnection -State Listen -OwningProcess $proc.Id)
  if ($listener.Count -ne 1 -or $listener[0].LocalAddress -ne '127.0.0.1' -or
      $listener[0].LocalPort -ne $port) { throw 'Expected exactly one local loopback server.' }
  $url = "http://127.0.0.1:$port"
  $landing = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 4
  if ($landing.StatusCode -ne 200 -or $landing.Content -notmatch 'Daymark') { throw 'Installed web UI did not load.' }
  $reply = Invoke-RestMethod "$url/api/chat" -Method Post -ContentType application/json -TimeoutSec 6 -Headers @{'X-Daymark-Request'='1'} -Body '{"bot_id":1,"provider":"worksheet","text":"Make tea"}'
  if (!$reply.ok) { throw 'Local Worksheet failed.' }
} finally {
  Stop-InstalledDaymark $proc
}

$port = Get-FreePort
$proc = Start-InstalledDaymark $port
try {
  $state = Wait-ForWorkspace $proc $port
  if ($state.messages.Count -ne 2 -or $state.messages[0].content -ne 'Make tea' -or
      $state.messages[1].content -notmatch 'no AI model used') {
    throw 'Worksheet turn was not retained after restart.'
  }
} finally {
  Stop-InstalledDaymark $proc
}

$database = Join-Path $data 'workbench.sqlite3'
$jobs = Join-Path $data 'workbench-jobs.sqlite3'
$before = @{}
foreach ($db in @($database, $jobs)) { $before[$db] = (Get-FileHash -LiteralPath $db -Algorithm SHA256).Hash }
# A file outside the installer's known files should not be removed.
$sentinel = Join-Path $root 'user-note.txt'
'Keep my note' | Set-Content $sentinel -Encoding ascii
Start-CheckedProcess $uninstaller '/S'
if ((Test-Path $key) -or (Test-Path $shortcut) -or (Test-Path $uninstaller) -or
    (Test-Path (Join-Path $root 'runtime\python.exe'))) { throw 'Uninstall did not remove program and registration.' }
if ((Get-Content -LiteralPath $sentinel -Raw).Trim() -ne 'Keep my note') { throw 'Uninstall removed a user file.' }
foreach ($db in @($database, $jobs)) {
  if ((Get-FileHash -LiteralPath $db -Algorithm SHA256).Hash -ne $before[$db]) { throw 'Uninstall changed user workspace data.' }
}
Write-Output 'PASS: per-user install, Start menu target, bundled Python/SQLite, loopback UI, Worksheet, restart, uninstall and preserved user data.'
