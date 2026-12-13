<#
Bat demo tren mot may, chay nhu may chu o truong: web (web-admin/backend/serve.py: API + web admin da build,
127.0.0.1:8000) va camera AI (moi camera tren trang Quan ly camera tru cac camera trong -Skip, mac dinh "Camera 201":
camera do tu bat tay o cua so rieng, script in lenh), moi dich vu mot cua so PowerShell rieng. Co Caddy (web-admin/backend/deploy) thi may khac vao qua https://<IP may nay>: script kiem tra Caddy
dang chay, dung IP hien tai va mang khong de Public.
Huong dan day du: camera-ai/docs/five_camera_test.md.

Chay tu bat ky dau (may nay chan .ps1 mac dinh nen can -ExecutionPolicy Bypass):
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1                     # bat 2 dich vu
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons            # + bat dau 5 tiet thu toi 23:59
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons -End 21:30
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Skip @()           # chay ca Camera 201
    powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Stop               # tat 2 dich vu

Ket thuc tiet tren web (nut "Ket thuc") truoc khi -Stop: tat camera AI giua tiet thi tiet van "running" toi khi job bao
cao tu dong (30 phut sau gio ket thuc) va bao cao chi co mot phan.
#>
param(
    [switch]$Lessons,
    [string]$End = "23:59",
    [switch]$Stop,
    [switch]$NoBrowser,
    # camera bo qua: camera AI cua script khong chay va khong cho chung; tu bat tay (lenh in o cuoi)
    [string[]]$Skip = @("Camera 201")
)

$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Repo "camera-ai\venv\Scripts\python.exe"
$EdgeData = Join-Path $Repo "edge-data"
$Dist = Join-Path $Repo "web-admin\frontend\dist\index.html"
$PidFile = Join-Path $env:TEMP "pcv-demo-pids.json"
$Port = 8000
# localhost, khong phai 127.0.0.1: Firebase mac dinh chi cho dang nhap Google tu localhost
$WebUrl = "http://localhost:$Port"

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
        Write-Host "Khong thay $PidFile (demo khong bat bang script nay?): dong tay cac cua so EduTrack." -ForegroundColor Yellow
        exit 1
    }
    $started = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($svc in $started.PSObject.Properties) {
        # /T: ca cay tien trinh (cua so PowerShell, python va tien trinh con cua chung). Qua cmd: PowerShell 5.1 coi dong
        # stderr cua chuong trinh ngoai la loi khi ErrorActionPreference = Stop
        & cmd.exe /c "taskkill /PID $($svc.Value) /T /F >nul 2>&1"
        Write-Host ("Da tat {0} (PID {1})" -f $svc.Name, $svc.Value)
    }
    Remove-Item $PidFile
    if (Test-Port $Port) { Write-Host "Cong $Port van con mo: dong tay cua so do." -ForegroundColor Yellow }
    exit 0
}

Write-Host "== Kiem tra truoc khi bat ==" -ForegroundColor Cyan
$missing = @()
foreach ($path in $Python, (Join-Path $Repo "web-admin\backend\.env"), $Dist, (Join-Path $Repo "camera-ai\config\settings.json")) {
    if (-not (Test-Path $path)) { $missing += $path }
}
if ($missing) {
    Write-Host "Thieu:" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "  $_" }
    Write-Host "(dist\index.html: cd web-admin\frontend; npm run build)"
    exit 1
}
$newest = Get-ChildItem (Join-Path $Repo "web-admin\frontend\src") -Recurse -File |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($newest.LastWriteTime -gt (Get-Item $Dist).LastWriteTime) {
    Write-Host "Ban build web admin cu hon $($newest.Name): cd web-admin\frontend; npm run build" -ForegroundColor Yellow
}
if (Test-Port $Port) {
    Write-Host "Cong $Port dang duoc dung: demo da chay? Tat bang -Stop hoac dong cua so cu truoc." -ForegroundColor Red
    exit 1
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
$web = Start-ServiceWindow "EduTrack web" (Join-Path $Repo "web-admin\backend") "& '$Python' serve.py"
$skipArgs = ($Skip | ForEach-Object { "--skip-camera '$($_ -replace "'", "''")'" }) -join " "
$camera = Start-ServiceWindow "EduTrack camera AI" (Join-Path $Repo "camera-ai") "& '$Python' -m src.main --settings config/settings.json $skipArgs"
@{ web = $web.Id; camera_ai = $camera.Id } | ConvertTo-Json | Set-Content $PidFile

$null = Wait-Until "web (cong $Port)" 60 { Test-Port $Port }
$onWeb = @(Get-ChildItem (Join-Path $EdgeData "cameras") -Filter *.json -ErrorAction SilentlyContinue | ForEach-Object { $_.BaseName })
$cameras = @($onWeb | Where-Object { $_ -notin $Skip })
$skipped = @($onWeb | Where-Object { $_ -in $Skip })
Write-Host ("Camera tren web: {0}" -f ($onWeb -join ", "))
if ($skipped) { Write-Host ("Bo qua (tu bat tay): {0}" -f ($skipped -join ", ")) -ForegroundColor Yellow }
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

# May khac vao qua Caddy (chi khi da chay web-admin\backend\deploy\install_caddy.ps1 tren may nay)
$caddy = Get-Service EduTrackCaddy -ErrorAction SilentlyContinue
$urls = @()
if ($caddy) {
    Write-Host "== May khac vao qua Caddy ==" -ForegroundColor Cyan
    if ($caddy.Status -ne "Running") {
        Write-Host "Dich vu EduTrackCaddy dang $($caddy.Status). PowerShell admin: Start-Service EduTrackCaddy" -ForegroundColor Yellow
    }
    # Dong dia chi trong Caddyfile ma trinh cai ghi: "192.168.1.10, TEN-MAY {"
    $config = Get-Content (Join-Path $env:ProgramFiles "Caddy\Caddyfile") -Raw
    $sites = @([regex]::Matches($config, '(?m)^([^\s#{}][^{}\r\n]*?)[ \t]*\{[ \t]*\r?$') |
        ForEach-Object { $_.Groups[1].Value -split "[,\s]+" } | Where-Object { $_ })
    # IP cua card mang ra internet (bo qua card ao cua Hyper-V, VirtualBox...)
    $ips = @(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | ForEach-Object { $_.IPv4Address.IPAddress })
    $urls = @($sites | Where-Object { $_ -in $ips -or $_ -notmatch '^[\d.]+$' } | ForEach-Object { "https://$_" })
    if (-not @($sites | Where-Object { $_ -in $ips })) {
        Write-Host "Caddy dang phuc vu $($sites -join ', ') nhung IP may nay gio la $($ips -join ', ')." -ForegroundColor Yellow
        if ($ips) {
            Write-Host "May khac vao bang IP thi chay (PowerShell admin, o thu muc repo):" -ForegroundColor Yellow
            Write-Host "  powershell -ExecutionPolicy Bypass -File web-admin\backend\deploy\install_caddy.ps1 -Address `"$($ips[0]), $env:COMPUTERNAME`""
            Write-Host "  roi them $($ips[0]) vao Firebase console > Authentication > Settings > Authorized domains"
        }
    }
    foreach ($p in @(Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq "Public" })) {
        Write-Host "Mang '$($p.Name)' dang la Public nen firewall chan may khac. PowerShell admin:" -ForegroundColor Yellow
        Write-Host "  Set-NetConnectionProfile -InterfaceIndex $($p.InterfaceIndex) -NetworkCategory Private"
    }
}

if (-not $NoBrowser) { Start-Process $WebUrl }
Write-Host ""
Write-Host "Demo dang chay. Web admin tren may nay: $WebUrl" -ForegroundColor Green
foreach ($u in $urls) { Write-Host "  may khac (da cai chung chi goc): $u" -ForegroundColor Green }
foreach ($c in $Skip) {
    Write-Host "Bat tay $c (cua so PowerShell moi, o thu muc camera-ai):" -ForegroundColor Yellow
    Write-Host "  & '$Python' -m src.main --settings config/settings.json --camera '$c'"
}
Write-Host "Moi dich vu mot cua so 'EduTrack ...' (log hien o do). Tat het:"
Write-Host "  powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Stop"
