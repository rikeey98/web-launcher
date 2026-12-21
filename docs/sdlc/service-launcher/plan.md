# Plan: 로컬 서비스 런처

Spec: [spec.md](spec.md)
Status: approved (2026-12-21, @yonghyun) — 저장소: github.com/rikeey98/web-launcher (공개)

전제: Python 3.11+ 표준 라이브러리만 쓴다. 테스트도 `unittest`로 하며 pytest를 쓰지 않는다 (폐쇄망 반입 불필요).

## 변경 파일

모두 새 파일이다 (빈 저장소에서 시작).

### 런처 패키지 `launcher/`

- `launcher/__main__.py`: 진입점. `pythonw -m launcher [--config services.toml] [--portal-port 9000]`. 로그 설정, 포털 포트 선점 확인(R21), 설정 로드, `Supervisor` 시작, 포털 서빙, 종료 시 정리(R14).
- `launcher/config.py`: `ServiceSpec`(frozen dataclass: name, description, cwd, cmd, port, autostart, url, env). `load(path) -> list[ServiceSpec]`, 실패 시 `ConfigError`(줄 번호·항목 이름 포함)(R1, R2). `diff(old, new) -> ConfigDiff(added, removed, restart, meta_only)`(R16). 상대 `cwd`는 설정 파일 기준으로 해석한다.
- `launcher/ports.py`: `is_port_free(port)`는 127.0.0.1과 0.0.0.0에 `SO_EXCLUSIVEADDRUSE`로 bind를 시도한다(R4b). `find_duplicates(specs) -> dict[name, other_name]`(R4a). `next_free_port(used, lo=9001, hi=9999)`(R20).
- `launcher/winjob.py`: `ctypes` kernel32/ntdll 래퍼. `Job()`은 `KILL_ON_JOB_CLOSE`가 걸린 Job을 만든다. 메서드는 `assign(proc_handle)`, `terminate()`, `close()`. `resume_process(proc_handle) -> bool`은 `NtResumeProcess`를 쓴다(R14, R15, C2).
- `launcher/logfile.py`: `RotatingWriter(path, max_bytes=5MB, backups=1)`. 스레드 안전하게 한 줄씩 쓰고 줄 앞에 시각을 붙인다(R11, R12). `tail(path, n) -> str`은 큰 파일도 끝에서부터 읽는다.
- `launcher/service.py`: `Service`가 서비스 1건의 상태 기계를 맡는다(spec "서비스 상태" 다이어그램). `start()`, `stop()`, `restart()`, `snapshot()`.
  - 감시 스레드와 출력 읽기 스레드를 하나씩 둔다.
  - 생성자 인자 `min_uptime=30`, `max_failures=5`, `backoff=(1, 30)`는 테스트에서 줄일 수 있게 한다(R8–R10).
  - 실행 순서: `CREATE_SUSPENDED | CREATE_NO_WINDOW`로 띄우고, Job에 넣은 뒤 재개한다. 재개에 실패하면 일반 실행으로 떨어지고 로그에 남긴다(R5, R6, R7, C2).
  - 출력은 줄 단위로 UTF-8 디코드를 먼저 시도하고, 실패하면 `mbcs`로 디코드한다.
- `launcher/supervisor.py`: `Supervisor`가 `dict[name, Service]`를 가진다.
  - `apply(specs)`는 시작할 때와 다시 읽기 공용이다. diff를 반영하고, 띄우기 전에 포트 중복·사용 중을 검사한다(R3, R4, R16).
  - `restart_all()`은 stopped는 건너뛴다.
  - `status()`는 요약과 목록을 만든다(R17, R20).
  - `shutdown()`은 전체 stop 후 Job을 닫는다.
  - 포트 검사는 매 시작마다 한다. 재시작 때 포트가 이미 사용 중이면 실패 1회로 센다.
- `launcher/portal.py`: `ThreadingHTTPServer` 핸들러. spec "인터페이스" 표의 경로를 처리하고, POST는 Origin을 검사한다(R17–R19, C5). `127.0.0.1`에만 bind한다.
- `launcher/static/index.html`: 포털 한 페이지(HTML+CSS+JS 인라인, CDN 없음). 3초 폴링, 서비스 행 클릭 시 로그 패널 전환, 이름 링크는 새 탭(R17–R19).

### 배포 (GitHub)

이 PC에서 개발해 GitHub 저장소에 올린다. 사내 PC에서는 그 저장소를 받아(`git clone` 또는 ZIP 다운로드) 실행한다. 이 때문에 아래가 추가된다.

- **사용자 파일과 배포 파일 분리**: 저장소에는 `services.example.toml`만 넣고, 실제 목록 `services.toml`과 `logs/`는 `.gitignore`로 뺀다. 런처는 `services.toml`이 없으면 예시를 복사해 만든다. 그래야 업데이트(`git pull`이나 ZIP 덮어쓰기)가 사용자 목록을 덮지 않는다.
- `.gitignore` (new): `services.toml`, `logs/`, `__pycache__/`.
- `.gitattributes` (new): `*.ps1`, `*.bat`, `*.cmd`는 `eol=crlf`. Windows가 LF `.bat`을 잘못 읽는 문제를 막는다.
- **ZIP 다운로드의 "인터넷에서 받은 파일" 표시**: 이 표시가 있으면 실행 정책 때문에 `install.ps1`이 막힐 수 있다. README의 설치 명령을 `powershell -ExecutionPolicy Bypass -File install.ps1`로 하고, `install.ps1`은 시작할 때 폴더 전체에 `Unblock-File`을 실행한다.
- **설치 위치**: 작업 스케줄러는 설치한 폴더 경로를 기억한다. README에서 다운로드 폴더가 아닌 고정 위치(예: `C:\tools\web-luncher`)에 풀고 설치하라고 안내한다.
- `update.ps1` (new): 런처 작업 중지 → `git pull`(git 폴더일 때만, 아니면 ZIP 덮어쓰기 안내 출력) → 작업 재시작. 어느 경우든 `services.toml`과 `logs/`는 건드리지 않는다.
- 저장소 루트의 `README.md`가 사내 PC 기준 설치 절차서가 된다: 받기 → 압축 풀기 → Python 3.11+ 확인 → install → 브라우저 홈을 `http://127.0.0.1:9000`으로 지정.

### 운영 파일

- `services.example.toml`: 예시 목록. 템플릿 서비스 1건(`autostart = true`, 포트 9001). 런처가 처음 실행될 때 `services.toml`로 복사한다.
- `install.ps1`: `Register-ScheduledTask`로 현재 사용자 로그온 트리거 작업 `LocalServiceLauncher`를 만든다(R22, C4). 관리자 권한은 필요 없다.
  - 동작: `pythonw.exe -m launcher`, 작업 폴더는 저장소 루트. `pythonw.exe`는 `py -3`(3.11 미만이면 중단) 또는 `python`의 위치에서 찾는다.
  - 설정: `ExecutionTimeLimit = 0`(무제한), `RestartCount 3 / RestartInterval 1분`, `MultipleInstances IgnoreNew`, 배터리 관련 중지 끔.
  - 마지막에 작업을 즉시 한 번 실행한다.
- `uninstall.ps1`: 작업을 멈추고 지운다.
- `templates/python-http/app.py`: `PORT`를 읽어 "hello" 페이지를 서빙하는 표준 라이브러리 서버(R23).
- `templates/python-http/README.md`: 폴더 복사 → `services.toml`에 항목 추가 → 포털에서 다시 읽기, 세 단계.

### 테스트 `tests/`

- `tests/fixtures/http_service.py`: `PORT`에 bind해 떠 있는다. `--crash-after N`이면 N초 뒤 exit 1.
- `tests/fixtures/spawner.py`: 손자 프로세스를 띄우고 그 PID를 파일에 쓴 뒤 대기(트리 종료 확인용).
- `tests/fixtures/echo.bat`: .bat 서비스 확인용. `python http_service.py`를 호출한다.
- `tests/test_config.py`, `test_ports.py`, `test_logfile.py`, `test_winjob.py`, `test_service.py`, `test_supervisor.py`, `test_portal.py`, `test_e2e.py`(실제 `python -m launcher`를 띄워 HTTP로 조작하고 강제 종료).
- 각 테스트는 임시 폴더와 임의 포트를 쓴다. 9000은 쓰지 않는다.

### 문서

- `CLAUDE.md`: 명령(테스트 실행, 수동 실행), 규칙(표준 라이브러리만, 3.11+, 상태 변경은 Service 잠금 안에서), 구조.
- `README.md`: 설치·서비스 추가·제거 사용법. 짧게 쓴다.

## 순서

각 단계가 끝날 때마다 `python -m unittest discover -s tests`가 통과하는 상태를 유지한다.

1. **설정과 포트**: `config.py`, `ports.py`와 테스트. 외부 효과가 없는 부분부터 만든다.
2. **OS 기반부**: `winjob.py`, `logfile.py`와 테스트. Job 테스트는 `spawner.py`로 손자까지 죽는지 확인한다.
3. **Service**: 상태 기계, 띄우기·감시·백오프·실패 카운트, 로그 연결. 강제 종료 후 재시작, 연속 실패 후 error, stop 후 재시작하지 않음, .bat·cmd 문자열 실행을 테스트한다.
4. **Supervisor**: apply/diff 반영, 포트 오류, restart_all, status 요약과 다음 빈 포트.
5. **포털**: `portal.py`, `static/index.html`. HTTP 테스트로 API 각 경로, 404, Origin 거부를 확인한다. 화면은 브라우저로 직접 확인한다.
6. **진입점**: `__main__.py`, 포트 9000 중복 실행 방지, 정상 종료 정리. `test_e2e.py`로 런처를 `TerminateProcess`해도 서비스·손자 PID가 남지 않는지 확인한다.
7. **운영 파일과 문서**: `services.example.toml`, `.gitignore`, `.gitattributes`, `install.ps1`/`uninstall.ps1`/`update.ps1`, 템플릿, `CLAUDE.md`, `README.md`.
8. **GitHub에 올리기**: 저장소를 만들고 push한다. 이 PC의 깨끗한 폴더에 ZIP을 받아 README 절차만으로 설치되는지 확인한다.
9. **완료 기준 수동 점검 (사내 PC)**: README 절차로 설치 → 로그오프/로그온(재부팅 대체) → 포털 확인. npm 서비스 1건을 등록한다. 결과를 아래 증명 체크리스트에 기록한다.

## 위험

- **작업 스케줄러 기본 실행 시간 제한(72시간)**: 기본값이면 3일 뒤 런처가 죽는다. `ExecutionTimeLimit`을 0으로 명시하고, install 후 `Get-ScheduledTask`로 값을 확인한다.
- **파이프 버퍼 막힘**: 출력을 읽지 않으면 서비스가 쓰기에서 멈춘다. 서비스마다 읽기 스레드를 두고, 로그 쓰기에 실패해도 읽기는 계속한다.
- **출력 인코딩 혼재(UTF-8 / cp949)**: 줄 단위로 UTF-8을 먼저 시도하고 실패하면 mbcs로 디코드한다. 그래도 깨지면 `errors="replace"`. 로그 파일은 항상 UTF-8로 쓴다.
- **`NtResumeProcess` 비공개 API(C2)**: 실패하면 일반 실행으로 떨어지고, Job 밖 손자가 생길 틈은 수용한다. e2e 테스트가 npm 형태(cmd → 자식 → 손자)를 덮는다.
- **포트 검사와 실제 bind 사이 경합**: 검사 직후 다른 프로그램이 포트를 잡을 수 있다. 이때는 서비스가 바로 죽고 실패 카운트로 처리된다. 수용한다.
- **런처 자신이 이미 Job 안에서 실행됨**: 작업 스케줄러가 런처를 Job에 넣을 수 있다. Windows 8부터 중첩 Job을 지원하므로 문제없지만, e2e와 수동 점검(8단계)에서 확인한다.
- **pythonw에서 `sys.stdout`이 None**: print나 기본 로깅 핸들러가 조용히 사라지거나 예외를 낸다. 모든 로그는 `logfile` 핸들러로만 남기고, 처리되지 않은 예외는 `sys.excepthook`으로 `_launcher.log`에 기록한다.
- **사내 PC의 GitHub 접근**: 사내 PC가 GitHub에 직접 접속하지 못하면 ZIP을 다른 경로로 반입해야 한다. 그래서 git은 필수가 아니게 만든다. ZIP만으로 설치·업데이트가 되고, 의존성이 0이라 ZIP 하나로 충분하다.
- **공개 저장소일 때 노출**: 런처 코드와 예시만 올라간다. 실제 서비스 목록(`services.toml`)과 로그는 `.gitignore`로 빠지므로 사내 경로나 서비스명은 올라가지 않는다. 커밋 전에 `git status`로 확인한다.
- **재부팅 검증은 자동화하지 않음**: 수동 점검으로 확인하며 로그오프/로그온으로 대체한다. 수용한다.

## 증명

완료를 보고할 때 실행한 명령과 실제 출력을 함께 첨부한다.

- [x] `py -3 -m unittest discover -s tests -t .` 전부 통과 (41개, 2026-12-21 이 PC)
- [x] 같은 포트 두 서비스 → 둘 다 error, 프로세스 생성 없음: `test_supervisor` (R4, 완료 기준 2)
- [x] 서비스 PID를 `taskkill /F` → 재시작되어 새 PID: `test_service` (R8, 완료 기준 3)
- [x] 연속 실패 5회 → error, 더 이상 재시작 없음: `test_service` (R9)
- [x] 포털에서 stop 후 재시작되지 않음: `test_service`, `test_portal` (R10)
- [x] 런처를 강제 종료 → 서비스·손자 PID 모두 사라짐: `test_e2e` (R14, 완료 기준 7)
- [x] .bat, `cmd /c` 체인, python 서비스가 같은 방식으로 관리됨: `test_service` (R7, 완료 기준 8). npm은 회사 PC에서 수동 확인.
- [x] `services.toml`에 항목 추가 후 `/api/reload` → 그 서비스만 뜨고 다른 PID는 그대로: `test_supervisor`, `test_e2e` (R16, 완료 기준 6)
- [x] 로그 5 MB 초과 시 `.log.1` 생성, 그 이상 쌓이지 않음: `test_logfile` (R12)
- [x] 포털 화면에 이름·설명·포트·상태가 보이고, 버튼과 로그 전환이 동작함: 브라우저로 직접 확인하고 스크린샷 (R17–R19, 완료 기준 4, 5)
- [ ] install 후 로그오프/로그온 → 자동 시작 서비스가 전부 running: 수동 (R22, 완료 기준 1)
- [x] `Get-ScheduledTask LocalServiceLauncher`에서 실행 시간 제한 무제한, 재시작 3회 확인
- [x] GitHub ZIP을 새 폴더에 받아 README 절차만으로 설치·실행됨 (이 PC, 관리자 권한 없이 등록됨. 확인 후 uninstall)
- [x] `services.toml`을 고친 뒤 `update.ps1`(또는 ZIP 덮어쓰기)을 해도 목록과 로그가 유지됨

## 변경 기록

구현 중 계획과 달라지는 점을 여기에 적는다.

- 2026-12-21: spec의 폴더 구조와 두 군데 다르다.
  - `launcher.py` + `launcher/` 패키지는 `launcher/__main__.py`로 합쳤다. 같은 이름의 모듈과 패키지가 한 폴더에 있으면 import가 헷갈린다.
  - `portal/index.html`은 `launcher/static/index.html`로 옮겼다. 패키지 하나만 복사하면 되게 하려는 것이다.
  - 동작은 바뀌지 않는다.
- 2026-12-21: GitHub 배포 요구가 추가되어 "배포 (GitHub)" 절과 8단계를 넣었다. 저장소에는 `services.example.toml`만 넣고, `services.toml`은 런처가 처음 실행될 때 만든다. spec의 R1("`services.toml`이 유일한 목록")은 그대로 유지된다.
- 2026-12-21 (구현 중):
  - **`NoDefaultCurrentDirectoryInExePath` 제거**: 서비스 환경에서 이 변수를 뺀다. 이 변수가 켜진 셸에서 런처를 띄우면 `cmd = "run.bat"`이 작업 폴더의 파일을 찾지 못한다. 작업 스케줄러에서 띄울 때와 같게 동작하게 하려는 것이다.
  - **`LAUNCHER_PYTHON` 환경변수 추가 (spec R5 보강)**: 런처가 쓰는 `python.exe` 경로를 서비스에 넘긴다. 사내 PC에서 PATH에 python이 없어도 `"%LAUNCHER_PYTHON%" app.py`로 쓸 수 있다.
  - **포트 중복이 풀리면 다시 시도 (spec R16 보강)**: 다시 읽기로 포트 중복이 풀리면, 설정이 바뀌지 않은 쪽이라도 오류 상태이고 autostart면 다시 띄운다. 오류 상태이던 서비스는 설정이 바뀌면 autostart일 때 다시 띄운다.
  - **포털 Host 헤더 검사 (spec C5 보강)**: Origin 검사에 더해 Host 헤더도 검사한다. DNS 리바인딩으로 외부 페이지가 API를 읽는 것을 막는다.
  - **포털 소켓 배타 바인딩**: `ThreadingHTTPServer`의 기본 `SO_REUSEADDR`를 끄고 `SO_EXCLUSIVEADDRUSE`를 쓴다. Windows에서는 기본값이면 런처 두 개가 같은 포트에 붙어 R21이 깨진다.
  - **`.ps1` 파일은 UTF-8 BOM**: Windows PowerShell 5.1이 한글을 깨뜨리지 않게 하려는 것이다.
  - **install/update에서 이전 런처 종료 대기**: `Stop-ScheduledTask`는 프로세스가 끝나기 전에 돌아온다. 그래서 새 런처가 9000을 못 잡고 R21에 따라 종료하는 일이 ZIP 설치 점검에서 재현됐다. 두 스크립트 모두 9000 포트가 풀릴 때까지 최대 20초 기다린 뒤 시작하고, update는 포털 응답까지 확인한다.
- 2026-12-21 (사내 PC 설치 후): **재시작 시 "포트 사용 중" 오류 (spec R4 보강)**. 중지가 `cmd.exe`만 기다리고, 포트를 잡은 손자 프로세스(npm 아래 node 등)가 끝나기를 기다리지 않았다. 또 시작할 때 포트 검사를 한 번만 해서 바로 오류로 만들었다. 이 PC에서는 재현되지 않았다. 수정 내용: 중지는 Job의 활성 프로세스 수가 0이 될 때까지 기다린다(`Job.active_processes`). 시작할 때 포트가 차 있으면 최대 10초(`port_grace`) 동안 다시 검사한다.
