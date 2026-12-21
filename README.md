# web-launcher

Windows PC 한 대에서 띄우는 여러 웹 서비스를 파일 하나(`services.toml`)로 관리하는 런처입니다.

- 로그온하면 등록된 서비스를 전부 띄웁니다. 재부팅 후 따로 조작할 필요가 없습니다.
- 서비스가 죽으면 다시 띄웁니다. 시작 후 30초 안에 죽는 일이 연속 5번 생기면 멈추고 오류로 표시합니다.
- 서비스를 띄우기 전에 포트 중복과 사용 중인 포트를 검사합니다.
- 포털 `http://127.0.0.1:9000/` 한 화면에서 상태와 로그를 보고, 시작·중지·재시작합니다.
- 런처가 종료되면 서비스도 함께 종료됩니다. npm이 띄운 node 같은 하위 프로세스도 남지 않습니다.
- Python 3.11 이상의 표준 라이브러리만 씁니다. 설치할 패키지는 없습니다.

설계 문서: [intent](docs/sdlc/service-launcher/intent.md) · [spec](docs/sdlc/service-launcher/spec.md) · [plan](docs/sdlc/service-launcher/plan.md)

## 설치

1. Python 3.11 이상이 있는지 확인합니다.

   ```powershell
   py -3 --version
   ```

2. 이 저장소를 받습니다. 둘 중 하나를 고릅니다.
   - **git**: `git clone https://github.com/rikeey98/web-launcher.git C:\tools\web-launcher`
   - **ZIP**: GitHub에서 *Code → Download ZIP*으로 받습니다. 압축을 풀어 나온 `web-launcher-main` 폴더 안의 내용을 `C:\tools\web-launcher`에 둡니다.

   작업 스케줄러가 이 폴더 경로를 기억하므로, 다운로드 폴더가 아닌 계속 둘 위치에 놓으세요.

3. 그 폴더에서 설치 스크립트를 실행합니다.

   ```powershell
   cd C:\tools\web-launcher
   powershell -ExecutionPolicy Bypass -File install.ps1
   ```

   - 작업 스케줄러에 `LocalServiceLauncher` 작업 1건이 등록되고 바로 실행됩니다.
   - 처음 실행하면 `services.example.toml`이 `services.toml`로 복사되고, 예시 서비스 `hello`(포트 9001)가 뜹니다.
   - Python을 못 찾으면 `-Python C:\경로\python.exe`로 직접 지정합니다.

4. 브라우저 홈을 `http://127.0.0.1:9000/`으로 지정합니다.

## 서비스 추가

1. `services.toml`에 `[[service]]` 블록 하나를 더합니다. 필드 설명은 파일 맨 위 주석에 있습니다.

   ```toml
   [[service]]
   name = "dashboard"
   description = "설비 상태 대시보드"
   cwd = 'C:\work\dashboard'
   cmd = "npm run start"
   port = 9002          # 포털의 "다음 빈 포트"를 쓰면 됩니다
   ```

2. 포털에서 **목록 다시 읽기**를 누릅니다. 추가·삭제·변경된 서비스만 반영되고, 나머지는 그대로 돌아갑니다.

서비스가 지켜야 할 것은 두 가지입니다.

- `PORT` 환경변수의 포트로 뜹니다. 포트를 코드에 고정했다면 `services.toml`의 `port`를 그 값에 맞춥니다.
- 종료되지 않고 떠 있습니다.

`.exe`, `.bat`, `npm`, `python` 모두 같은 방식으로 등록합니다. `cmd`는 `cmd.exe`가 실행하므로 `%PORT%` 같은 환경변수도 쓸 수 있습니다. Python 서비스는 `"%LAUNCHER_PYTHON%" app.py`처럼 쓰면 PATH에 python이 없어도 런처와 같은 Python으로 실행됩니다.

새 서비스를 처음부터 만들 때는 [templates/python-http](templates/python-http/)를 복사해 시작하세요.

## 로그

- 서비스별 로그: `logs\<이름>.log` (stdout과 stderr를 합침, 5 MB마다 `.log.1`로 넘김)
- 런처 로그: `logs\_launcher.log`

포털 아래쪽에서 선택한 서비스의 최근 200줄을 볼 수 있습니다.

## 업데이트와 제거

```powershell
powershell -ExecutionPolicy Bypass -File update.ps1
```

- git으로 받았다면 `git pull` 후 런처를 재시작합니다.
- ZIP으로 받았다면 새 ZIP의 내용을 폴더에 덮어쓴 뒤 실행합니다.
- `services.toml`과 `logs`는 저장소에 들어 있지 않으므로 업데이트해도 그대로 남습니다.

```powershell
powershell -ExecutionPolicy Bypass -File uninstall.ps1
```

런처와 서비스를 멈추고 작업 스케줄러 등록을 지웁니다.

## 수동 실행과 테스트

```powershell
py -3 -m launcher                 # 콘솔에서 실행 (Ctrl+C로 종료)
py -3 -m unittest discover -s tests -t .
```
