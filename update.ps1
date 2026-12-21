# 런처를 새 버전으로 바꾸고 다시 시작합니다. services.toml과 logs는 건드리지 않습니다.
# git clone으로 받았으면 git pull을 합니다.
# ZIP으로 받았으면 먼저 새 ZIP의 내용을 이 폴더에 덮어쓴 뒤 이 스크립트를 실행하세요.
# 사용법: powershell -ExecutionPolicy Bypass -File update.ps1
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$TaskName = 'LocalServiceLauncher'

if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
    throw "등록된 작업 '$TaskName'이(가) 없습니다. install.ps1을 먼저 실행하세요."
}

Stop-ScheduledTask -TaskName $TaskName
# Stop-ScheduledTask는 프로세스가 끝나기 전에 돌아옵니다. 9000 포트가 풀릴 때까지 기다립니다.
$deadline = (Get-Date).AddSeconds(20)
while ((Get-NetTCPConnection -LocalPort 9000 -State Listen -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
}
if (Test-Path (Join-Path $Root '.git')) {
    git -C $Root pull --ff-only
    if ($LASTEXITCODE -ne 0) { Write-Warning "git pull 실패. 기존 버전으로 다시 시작합니다." }
} else {
    Write-Host "ZIP 설치: 새 ZIP 내용을 덮어쓴 상태로 보고 다시 시작합니다."
}
Get-ChildItem -Path $Root -Recurse -File | Unblock-File
Start-ScheduledTask -TaskName $TaskName
$deadline = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $deadline) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:9000/api/status' -TimeoutSec 2 | Out-Null
        Write-Host "런처를 다시 시작했습니다: http://127.0.0.1:9000/"
        exit 0
    } catch { Start-Sleep -Milliseconds 500 }
}
Write-Warning "포털이 15초 안에 응답하지 않았습니다. $Root\logs\_launcher.log 를 확인하세요."
exit 1
