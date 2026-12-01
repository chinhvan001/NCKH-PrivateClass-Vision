<#
Bat demo tren mot may: backend web (127.0.0.1:5000), web admin (Vite, 127.0.0.1:5173) va camera AI (moi camera
tren trang Quan ly camera, lich giam sat ca ngay), moi dich vu mot cua so PowerShell rieng.
Huong dan day du: camera-ai/docs/five_camera_test.md.

Chay tu bat ky dau (may nay chan .ps1 mac dinh nen can -ExecutionPolicy Bypass):
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1                     # bat 3 dich vu
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons            # + bat dau 5 tiet thu toi 23:59
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons -End 21:30
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Stop               # tat 3 dich vu

Ket thuc tiet tren web (nut "Ket thuc") truoc khi -Stop: tat camera AI giua tiet thi tiet van "running" toi khi job bao
cao tu dong (30 phut sau gio ket thuc) va bao cao chi co mot phan.
#>
param(
    [switch]$Lessons,
    [string]$End = "23:59",
    [switch]$Stop,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Repo "camera-ai\venv\Scripts\python.exe"
$EdgeData = Join-Path $Repo "edge-data"
$PidFile = Join-Path $env:TEMP "pcv-demo-pids.json"
$WebUrl = "http://localhost:5173"

function Test-Port([int]$Port) {
    return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
}

function Wait-Until([string]$What, [int]$Seconds, [scriptblock]$Ready) {
    Write-Host -NoNewline "  Cho $What "
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Ready) { Write-Host "OK" -ForegroundColor Green; return $true }
        Write-Host -NoNewline "."
        Start-Sleep -Seconds 2
    }
    Write-Host "qua $Seconds s, xem cua so cua no" -ForegroundColor Yellow
    return $false
}

function Start-ServiceWindow([string]$Title, [string]$Dir, [string]$Command) {
    # -EncodedCommand: khong lo dau nhay hay khoang trang trong duong dan
    $script = "`$Host.UI.RawUI.WindowTitle = '$Title'; Set-Location -LiteralPath '$Dir'; $Command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    return Start-Process powershell -PassThru -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -EncodedCommand $encoded"
}

if ($Stop) {
    if (-not (Test-Path $PidFile)) {
        Write-Host "Khong thay $PidFile (demo khong bat bang script nay?): dong tay 3 cua so EduTrack." -ForegroundColor Yellow
        exit 1
    }
    $started = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($svc in $started.PSObject.Properties) {
        # /T: ca cay tien trinh (cua so PowerShell, python/node va tien trinh con cua chung). Qua cmd: PowerShell 5.1
        # coi dong stderr cua chuong trinh ngoai la loi khi ErrorActionPreference = Stop
        & cmd.exe /c "taskkill /PID $($svc.Value) /T /F >nul 2>&1"
        Write-Host ("Da tat {0} (PID {1})" -f $svc.Name, $svc.Value)
    }
    Remove-Item $PidFile
    foreach ($port in 5000, 5173) {
        if (Test-Port $port) { Write-Host "Cong $port van con mo: dong tay cua so do." -ForegroundColor Yellow }
    }
    exit 0
}

Write-Host "== Kiem tra truoc khi bat ==" -ForegroundColor Cyan
$missing = @()
foreach ($path in $Python, (Join-Path $Repo "web-admin\backend\.env"), (Join-Path $Repo "web-admin\frontend\src\firebase.js"),
        (Join-Path $Repo "web-admin\frontend\node_modules"), (Join-Path $Repo "camera-ai\config\settings.json")) {
    if (-not (Test-Path $path)) { $missing += $path }
}
if ($missing) {
    Write-Host "Thieu:" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "  $_" }
    Write-Host "(web-admin\frontend\node_modules: cd web-admin\frontend; npm ci)"
    exit 1
}
foreach ($port in 5000, 5173) {
    if (Test-Port $port) {
        Write-Host "Cong $port dang duoc dung: demo da chay? Tat bang -Stop hoac dong cua so cu truoc." -ForegroundColor Red
        exit 1
    }
}

$os = Get-CimInstance Win32_OperatingSystem
$freeGb = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
Write-Host ("RAM trong: {0} GB / {1} GB" -f $freeGb, [math]::Round($os.TotalVisibleMemorySize / 1MB, 1))
$heavy = Get-Process -Name Code, studio64, qemu-system-x86_64, Discord, vmmem, brave, chrome -ErrorAction SilentlyContinue |
    Group-Object Name | ForEach-Object {
        [pscustomobject]@{ Name = $_.Name; MB = [math]::Round(($_.Group | Measure-Object WorkingSet64 -Sum).Sum / 1MB) }
    } | Where-Object { $_.MB -gt 200 } | Sort-Object MB -Descending
if ($heavy) {
    Write-Host "Dang mo (nen dong neu khong trinh dien):"
    $heavy | ForEach-Object { Write-Host ("  {0,-20} {1,6} MB" -f $_.Name, $_.MB) }
}
if ($freeGb -lt 4) {
    Write-Host "Con duoi 4 GB RAM trong: camera AI co the bi day xuong o dia va cham (duoi 3 khung/giay)." -ForegroundColor Yellow
}

Write-Host "== Bat dich vu ==" -ForegroundColor Cyan
$startTime = Get-Date
$backend = Start-ServiceWindow "EduTrack backend" (Join-Path $Repo "web-admin\backend") "& '$Python' app.py"
$web = Start-ServiceWindow "EduTrack web admin" (Join-Path $Repo "web-admin\frontend") "npm run dev -- --host 127.0.0.1"
$camera = Start-ServiceWindow "EduTrack camera AI" (Join-Path $Repo "camera-ai") "& '$Python' -m src.main --settings config/settings.json"
@{ backend = $backend.Id; web = $web.Id; camera_ai = $camera.Id } | ConvertTo-Json | Set-Content $PidFile

$null = Wait-Until "backend (cong 5000)" 60 { Test-Port 5000 }
$null = Wait-Until "web admin (cong 5173)" 60 { Test-Port 5173 }
$cameras = @(Get-ChildItem (Join-Path $EdgeData "cameras") -Filter *.json -ErrorAction SilentlyContinue | ForEach-Object { $_.BaseName })
Write-Host ("Camera tren web: {0}" -f ($cameras -join ", "))
# Camera AI ghi heartbeat khi bat edge node va 30 s/lan: moi camera co heartbeat moi tuc da chay
$camerasUp = Wait-Until "camera AI ($($cameras.Count) camera)" 180 {
    $fresh = @($cameras | Where-Object {
        $hb = Join-Path $EdgeData "edge_nodes\$_.json"
        (Test-Path $hb) -and ((Get-Item $hb).LastWriteTime -gt $startTime)
    })
    $fresh.Count -eq $cameras.Count
}

if ($Lessons) {
    $helper = Join-Path $Repo "backups\start-test-lessons.py"
    if (-not (Test-Path $helper)) {
        Write-Host "Khong thay $helper (chi co tren may chay thu): bat dau tiet tren web." -ForegroundColor Yellow
    } elseif (-not $camerasUp) {
        Write-Host "Camera AI chua san sang: chua bat dau tiet. Doi it phut roi chay lai voi -Lessons sau khi -Stop," -ForegroundColor Yellow
        Write-Host "hoac tu chay: cd web-admin\backend; ..\..\camera-ai\venv\Scripts\python ..\..\backups\start-test-lessons.py --end $End"
    } else {
        Write-Host "== Bat dau 5 tiet thu (toi $End) ==" -ForegroundColor Cyan
        $env:PYTHONIOENCODING = "utf-8"
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        $ErrorActionPreference = "Continue"  # canh bao Python ra stderr khong lam dung script
        Push-Location (Join-Path $Repo "web-admin\backend")
        try {
            # stderr van hien (vd gio ket thuc sai), tru canh bao cua thu vien Firestore
            & $Python $helper --end $End 2>&1 | ForEach-Object { "$_" } |
                Where-Object { $_ -notmatch "UserWarning|return query\.where" }
        }
        finally { Pop-Location }
    }
}

if (-not $NoBrowser) { Start-Process $WebUrl }
Write-Host ""
Write-Host "Demo dang chay. Web admin: $WebUrl" -ForegroundColor Green
Write-Host "Moi dich vu mot cua so 'EduTrack ...' (log hien o do). Tat het:"
Write-Host "  powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Stop"
