# 런처를 작업 스케줄러에 등록합니다 (로그온 시 자동 실행). 관리자 권한은 필요 없습니다.
# 사용법: powershell -ExecutionPolicy Bypass -File install.ps1 [-Python C:\경로\python.exe]
param([string]$Python)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$TaskName = 'LocalServiceLauncher'
$PortalUrl = 'http://127.0.0.1:9000/'

# ZIP으로 받은 파일의 "인터넷에서 받음" 표시를 지웁니다.
Get-ChildItem -Path $Root -Recurse -File | Unblock-File

function Test-Python([string]$exe) {
    if (-not $exe -or -not (Test-Path $exe)) { return $false }
    $ok = & $exe -c "import sys; print(int(sys.version_info >= (3, 11)))" 2>$null
    return ($ok -eq '1')
}

function Find-Python {
    if ($Python) {
        if (Test-Python $Python) { return (Resolve-Path $Python).Path }
        throw "지정한 Python이 없거나 3.11 미만입니다: $Python"
    }
    $found = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $found += & py -3 -c "import sys; print(sys.executable)" 2>$null
    }
    foreach ($name in 'python', 'python3') {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        # WindowsApps의 python.exe는 스토어 바로가기라 건너뜁니다.
        if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*') {
            $found += & $cmd.Source -c "import sys; print(sys.executable)" 2>$null
        }
    }
    foreach ($exe in $found) { if (Test-Python $exe) { return $exe } }
    throw "Python 3.11 이상을 찾지 못했습니다. 설치 후 다시 실행하거나 -Python 으로 python.exe 경로를 지정하세요."
}

$exe = Find-Python
$pythonw = Join-Path (Split-Path $exe) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "pythonw.exe가 없습니다: $pythonw" }
$version = & $exe -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"
Write-Host "Python $version : $pythonw"

$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m launcher' -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
# 다시 설치하는 경우: 이전 런처가 9000 포트를 놓을 때까지 기다립니다.
$deadline = (Get-Date).AddSeconds(20)
while ((Get-NetTCPConnection -LocalPort 9000 -State Listen -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
}
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Principal $principal -Description "로컬 서비스 런처 ($Root)" -Force | Out-Null
Write-Host "작업 스케줄러 등록: $TaskName (로그온 시 실행, 실행 시간 제한 없음)"

Start-ScheduledTask -TaskName $TaskName
$deadline = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $deadline) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "${PortalUrl}api/status" -TimeoutSec 2 | Out-Null
        Write-Host "런처 실행 중: $PortalUrl  (브라우저 홈으로 지정해 두세요)"
        exit 0
    } catch { Start-Sleep -Milliseconds 500 }
}
Write-Warning "포털이 15초 안에 응답하지 않았습니다. $Root\logs\_launcher.log 를 확인하세요."
exit 1
