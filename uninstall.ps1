# 런처를 멈추고 작업 스케줄러 등록을 지웁니다. services.toml과 logs는 남겨 둡니다.
# 사용법: powershell -ExecutionPolicy Bypass -File uninstall.ps1
$ErrorActionPreference = 'Stop'
$TaskName = 'LocalServiceLauncher'

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "런처를 멈추고 작업 '$TaskName'을(를) 지웠습니다. 띄웠던 서비스도 함께 종료됐습니다."
} else {
    Write-Host "등록된 작업 '$TaskName'이(가) 없습니다."
}
