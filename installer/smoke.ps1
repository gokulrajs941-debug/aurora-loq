# Installs the app silently, checks that it runs, installs again over the running copy, then removes it.
$ErrorActionPreference = "Stop"
$setup = "$PSScriptRoot\..\dist\AuroraLOQ-Setup.exe"
$exe = "$env:LOCALAPPDATA\Programs\Aurora LOQ\Aurora LOQ.exe"
$note = "$env:LOCALAPPDATA\AuroraLOQ\running.json"
function Ask($path, $body = "{}") {
  $base, $key = (Get-Content $note -Raw | ConvertFrom-Json).url -split "/#"
  Invoke-RestMethod "$base$path" -Method Post -Headers @{ "X-Key" = $key } -Body $body -ContentType "application/json" -TimeoutSec 60
}
function WaitFor($what, $test) {
  foreach ($i in 1..60) { if (& $test) { return }; Start-Sleep 1 }
  throw "Timed out: $what"
}
function Install {
  $p = Start-Process $setup "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=$env:TEMP\setup.log" -PassThru
  $null = $p.Handle                          # keeps the exit code readable
  if (-not $p.WaitForExit(120000)) { Get-Content $env:TEMP\setup.log -Tail 40; throw "Installer hangs" }
  if ($p.ExitCode) { Get-Content $env:TEMP\setup.log -Tail 40; throw "Installer failed: $($p.ExitCode)" }
}
Install
WaitFor "first start" { Test-Path $note }
$first = (Get-Process "Aurora LOQ").Id
$info = Ask "/api/set" '{"mode":"system"}'
"version $($info.update.version), installed $($info.update.installed), error '$($info.error)', tray '$($info.tray_error)'"
if (-not $info.update.installed -or $info.error -or $info.tray_error) { throw "The app reports a problem" }
$said = (Ask "/api/ask" '{"text":"rainy night in Tokyo"}').said
"describe: $said"
if ($said -notmatch "rain") { throw "The language model doesn't work" }
$town = (Ask "/api/town" '{"name":"Chennai"}').settings.place
"town: $($town.name) $($town.lat) $($town.lon)"
if ($town.lat -ne 13.1) { throw "The town search doesn't work" }
Ask "/api/set" '{"mode":"sky"}' | Out-Null
Start-Sleep 6
$sky = (Ask "/api/set").sky
"sky: $($sky.weather), $($sky.temp) degrees, sun $($sky.sun) $($sky.error)"
if ($sky.error -or $null -eq $sky.temp) { throw "The weather doesn't work" }
Ask "/api/set" '{"mode":"rain"}' | Out-Null
Ask "/api/camera" '{"on":true}' | Out-Null
Start-Sleep 12
$cam = (Ask "/api/set").camera
"webcam without a camera: $($cam.error)"
if ($cam.error -match "module|DLL|onnx" -or $cam.on) { throw "The webcam part is not packed correctly" }
if (-not (Test-Path "$([Environment]::GetFolderPath('Startup'))\Aurora LOQ.lnk")) { throw "No startup shortcut" }

Install
WaitFor "restart after an update" { (Test-Path $note) -and (Get-Process "Aurora LOQ" -ErrorAction Ignore) -and (Get-Process "Aurora LOQ").Id -ne $first }
$all = @(Get-Process "Aurora LOQ")
if ($all.Count -ne 1) { throw "$($all.Count) copies are running" }
WaitFor "answer" { try { (Ask "/api/set").settings.mode -eq "rain" } catch { $false } }
"update over a running copy works and keeps the settings"

Start-Process "$env:LOCALAPPDATA\Programs\Aurora LOQ\unins000.exe" "/VERYSILENT"
WaitFor "uninstall" { -not (Test-Path $exe) -and -not (Get-Process "Aurora LOQ" -ErrorAction Ignore) }
"uninstall works"
