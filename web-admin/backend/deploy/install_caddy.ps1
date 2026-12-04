<#
Cai Caddy tren may chu o truong: HTTPS cho web admin trong mang LAN (huong A), chuyen ve serve.py o 127.0.0.1:8000.
Huong dan day du: README.md cung thu muc.

Chay bang PowerShell "Run as administrator", tu bat ky dau:
    powershell -ExecutionPolicy Bypass -File web-admin\backend\deploy\install_caddy.ps1 -Address 192.168.1.10 -CaddyExe C:\Users\<ban>\Downloads\caddy.exe

-Address : IP tinh va/hoac ten may chu ma may admin go vao trinh duyet; nhieu dia chi cach nhau bang dau phay.
-CaddyExe: caddy.exe (Windows amd64) tai tu https://caddyserver.com/download hoac
           https://github.com/caddyserver/caddy/releases; bo qua khi chay lai ma khong doi phien ban Caddy.
Chay lai bat ky luc nao (doi dia chi, cap nhat Caddy): script ghi lai cau hinh va khoi dong lai dich vu.
#>
param(
    [Parameter(Mandatory = $true)][string]$Address,
    [string]$CaddyExe = ""
)

$ErrorActionPreference = "Stop"

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Can chay bang PowerShell 'Run as administrator'."
}

$ServiceName = "EduTrackCaddy"
$RuleName = "EduTrack Vision HTTPS (Caddy)"
# Moi file dich vu SYSTEM dung nam trong Program Files: nguoi dung thuong khong tao truoc, sua hay thay duoc (trong
# ProgramData thi tao duoc thu muc truoc trinh cai)
$Dir = Join-Path $env:ProgramFiles "Caddy"
$Exe = Join-Path $Dir "caddy.exe"
$Config = Join-Path $Dir "Caddyfile"
# Chung chi goc (khong co khoa) de chep sang may admin: moi nguoi doc duoc, chi admin sua duoc
$PublicCert = Join-Path $Dir "EduTrack-Caddy-root.crt"
# Khoa rieng cua CA, chung chi, log (EDUTRACK_DATA trong Caddyfile)
$Data = Join-Path $Dir "data"
$RootCert = Join-Path $Data "pki\authorities\local\root.crt"

$sites = @($Address -split "[,\s]+" | Where-Object { $_ })
if ($sites.Count -eq 0) { throw "-Address trong." }

# 1. caddy.exe vao Program Files
$service = Get-Service $ServiceName -ErrorAction SilentlyContinue
if ($service -and $service.Status -ne "Stopped") { Stop-Service $ServiceName }
if ($CaddyExe) {
    if (-not (Test-Path $CaddyExe)) { throw "Khong thay $CaddyExe" }
    New-Item -ItemType Directory -Force $Dir | Out-Null
    Copy-Item $CaddyExe $Exe -Force
}
if (-not (Test-Path $Exe)) { throw "Chua co $Exe : chay lai voi -CaddyExe <duong dan caddy.exe da tai>." }

# 2. Thu muc du lieu (khoa rieng cua CA nam o day; Program Files mac dinh cho Users doc): chi SYSTEM va Administrators,
#    theo SID de khong phu thuoc ngon ngu cua Windows
New-Item -ItemType Directory -Force $Data | Out-Null
icacls $Data /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Khong dat duoc quyen cho $Data" }

# 3. Caddyfile voi dia chi may chu va thu muc du lieu (UTF-8 khong BOM)
$template = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "Caddyfile"))
$content = $template.Replace('{$EDUTRACK_HOST}', ($sites -join ", "))
$content = $content.Replace('{$EDUTRACK_DATA}', $Data.Replace("\", "/"))
[IO.File]::WriteAllText($Config, $content, (New-Object Text.UTF8Encoding $false))
# Caddy ghi log ra stderr: voi Stop, PowerShell 5.1 dung script o dong log dau tien khi stderr bi chuyen huong (log,
# Task Scheduler). Ket qua xem bang ma thoat
$ErrorActionPreference = "Continue"
& $Exe validate --config $Config --adapter caddyfile
$ErrorActionPreference = "Stop"
if ($LASTEXITCODE -ne 0) { throw "Caddyfile khong hop le (loi o tren); dich vu chua duoc tao hay doi." }

# 4. Dich vu Windows, tu chay khi bat may, tu khoi dong lai khi loi
$bin = "`"$Exe`" run --config `"$Config`" --adapter caddyfile"
if ($service) {
    Set-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName" -Name ImagePath -Value $bin
} else {
    New-Service -Name $ServiceName -BinaryPathName $bin -DisplayName $RuleName -StartupType Automatic | Out-Null
}
sc.exe failure $ServiceName reset= 86400 actions= restart/5000/restart/5000/restart/60000 | Out-Null
Start-Service $ServiceName
# Caddy thoat ngay neu cong 80/443 da co chuong trinh khac (IIS...): cho cong 443 mo that
$deadline = (Get-Date).AddSeconds(20)
while (-not (Get-NetTCPConnection -State Listen -LocalPort 443 -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
}
if (-not (Get-NetTCPConnection -State Listen -LocalPort 443 -ErrorAction SilentlyContinue)) {
    throw "Caddy chua mo cong 443 (cong 80/443 bi chuong trinh khac chiem?): xem $Data\caddy.log"
}

# 5. Firewall: cong 80 (chuyen sang HTTPS) va 443, chi tu mang LAN cua may chu
Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Program $Exe -Protocol TCP `
    -LocalPort 80, 443 -RemoteAddress LocalSubnet -Profile Domain, Private | Out-Null
$public = @(Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq "Public" })
foreach ($p in $public) {
    Write-Host "Mang '$($p.Name)' dang la Public nen firewall chan: doi sang Private bang" -ForegroundColor Yellow
    Write-Host "    Set-NetConnectionProfile -InterfaceIndex $($p.InterfaceIndex) -NetworkCategory Private" -ForegroundColor Yellow
}

# 6. Chung chi goc: may chu tin ban trong thu muc da khoa, ban cong khai de chep sang may admin
$deadline = (Get-Date).AddSeconds(30)
while (-not (Test-Path $RootCert) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 1 }
if (-not (Test-Path $RootCert)) { throw "Caddy chua tao $RootCert : xem $Data\caddy.log" }
$cert = Import-Certificate -FilePath $RootCert -CertStoreLocation Cert:\LocalMachine\Root
Copy-Item $RootCert $PublicCert -Force

if (-not (Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue)) {
    Write-Host "Backend (serve.py) chua chay o 127.0.0.1:8000: Caddy se tra loi 502 toi khi no chay." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Xong. Web admin: https://$($sites[0])" -ForegroundColor Green
Write-Host "Chung chi goc cho may admin: $PublicCert"
Write-Host "  Van tay (Thumbprint): $($cert.Thumbprint)  <- so voi van tay khi cai tren may admin"
Write-Host "Tren moi may admin (PowerShell Run as administrator), sau khi chep file .crt sang:"
Write-Host "    Import-Certificate -FilePath .\EduTrack-Caddy-root.crt -CertStoreLocation Cert:\LocalMachine\Root"
Write-Host "Firebase console > Authentication > Settings > Authorized domains: them $($sites -join ', ')"
