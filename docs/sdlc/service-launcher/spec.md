# Spec: 로컬 서비스 런처

Intent: [intent.md](intent.md)
Status: approved (2026-12-21, @yonghyun — C1·C3·C4·C5 기본안 수용)
Rules applied: 없음 (사내 정책 Skill 없음. 환경 제약은 intent의 "환경과 제약" 표를 따름)

## 요약

Python 표준 라이브러리만으로 만든 런처 하나가 `services.toml`을 읽어 서비스들을 자식 프로세스로 띄우고, 죽으면 다시 띄우고, `127.0.0.1:9000`에서 포털 한 페이지를 서빙한다. 런처는 Windows 작업 스케줄러가 로그인 시 `pythonw.exe`로 실행하므로 재부팅 후 로그인만 하면 전부 다시 뜬다. 서비스마다 Windows Job Object를 붙여, 런처가 어떻게 죽든 서비스와 그 하위 프로세스가 남지 않게 한다.

## 결정된 미결정 사항

| 항목 | 결정 | 근거 |
|---|---|---|
| 실행 시점 | 로그인 후 (작업 스케줄러 "로그온 시" 트리거) | 계정 암호 저장 불필요 |
| 트레이 아이콘 | 넣지 않음 | 의존성 0 유지. 포털이 브라우저 홈 |
| 목록 파일 형식 | TOML (`services.toml`) | `tomllib` 기본 내장, 주석 가능 |
| 포털 구현 | 표준 라이브러리 (`http.server` + 정적 HTML/JS) | 의존성 0 |
| Python 버전 | 3.11 이상 (개발 PC 3.12) | `tomllib`이 3.11부터 내장. → 우려 사항 C1 |
| 템플릿 폴더 | 제공 (`templates/python-http/`) | 작고, 중복 개발 방지 목표에 맞음 |

이 결정으로 intent의 `services.yaml`은 이 문서부터 `services.toml`로 부른다.

## 요구사항

### 목록

1. **[R1]** `services.toml`이 서비스의 유일한 목록이다. 항목 필드: `name`(고유, 필수), `description`, `cwd`(필수), `cmd`(필수, 명령줄 문자열), `port`(필수, 정수), `autostart`(기본 true), `url`(선택, 기본 `http://localhost:{port}/`), `env`(선택, 추가 환경변수 표).
2. **[R2]** 목록 파일에 문법 오류나 필수 필드 누락이 있으면 런처는 기존 상태를 유지하고 오류를 포털 상단에 보여준다. 시작 시점이면 서비스 없이 포털만 뜬다.

### 시작과 포트

3. **[R3]** 런처 시작 시 `autostart = true`인 서비스를 전부 띄운다.
4. **[R4]** 띄우기 직전 포트를 검사한다. (a) 목록 안에서 같은 포트를 쓰는 서비스는 둘 다 `error`(사유: 포트 중복, 상대 서비스 이름), (b) 이미 다른 프로그램이 그 포트를 쓰고 있으면 최대 10초 동안 풀리기를 기다린 뒤에도 쓰고 있을 때 해당 서비스만 `error`(사유: 포트 사용 중). 둘 다 띄우지 않는다. 기다리는 이유는 방금 중지한 이전 프로세스가 포트를 늦게 놓을 수 있어서다. 중지는 Job 안의 프로세스가 전부 끝난 뒤에 완료된다.
5. **[R5]** 서비스 프로세스에 `PORT` 환경변수로 목록의 포트를 넘긴다. 런처가 쓰는 `python.exe` 경로도 `LAUNCHER_PYTHON`으로 넘긴다 (PATH에 python이 없는 PC용).
6. **[R6]** 런처는 콘솔 창 없이 실행되고, 서비스도 콘솔 창을 띄우지 않는다.
7. **[R7]** `.exe`, `.bat`/`.cmd`, `npm ...`, `python ...` 명령을 모두 같은 방식으로 띄운다 (`cmd`는 `cmd.exe /c`를 거쳐 실행).

### 감시와 재시작

8. **[R8]** 서비스가 `stop` 요청 없이 종료되면 자동으로 다시 띄운다. 재시작 간격은 1초부터 두 배씩 늘려 최대 30초.
9. **[R9]** 시작 후 30초 안에 종료되면 "실패"로 센다. 연속 5회 실패하면 재시작을 멈추고 `error`로 둔다. 30초 넘게 살아 있으면 카운터를 0으로 되돌린다.
10. **[R10]** 사용자가 포털에서 중지한 서비스는 `stopped`이고 다시 띄우지 않는다. `error` 상태도 사용자가 시작을 누르기 전까지 그대로 둔다.

### 로그

11. **[R11]** 서비스의 stdout과 stderr를 합쳐 `logs/<name>.log`에 기록한다. 각 줄 앞에 시각을 붙이고, 런처의 시작·종료·재시작 이벤트도 같은 파일에 `[launcher]` 표시로 남긴다.
12. **[R12]** 로그 파일이 5 MB를 넘으면 `<name>.log.1`로 돌리고 새로 쓴다. 보관은 1개 (서비스당 최대 약 10 MB).
13. **[R13]** 런처 자신의 로그는 `logs/_launcher.log`에 같은 규칙으로 남긴다.

### 종료

14. **[R14]** 런처가 정상 종료하든 강제 종료되든, 띄운 서비스와 그 하위 프로세스(npm이 띄운 node 등)가 하나도 남지 않는다.
15. **[R15]** 포털에서 서비스를 중지하면 그 서비스의 하위 프로세스까지 종료된다.

### 목록 변경

16. **[R16]** 포털의 "다시 읽기"는 런처 재시작 없이 차이만 반영한다. 추가된 서비스는 `autostart`면 띄우고, 삭제된 서비스는 중지 후 목록에서 뺀다. `cmd`·`cwd`·`port`·`env`가 바뀐 서비스는 실행 중이었을 때만 재시작한다. `description`·`url`·`autostart`만 바뀌면 재시작하지 않는다. 오류 상태인 서비스는 설정이 바뀌거나 포트 중복이 풀리면 autostart일 때 다시 띄운다.

### 포털

17. **[R17]** 포털은 `127.0.0.1:9000` 한 페이지다. 요약(실행 중·중지·오류 개수, 다음 빈 포트), 서비스 목록(이름, 설명, 명령, 포트, 상태, 오류 사유), 선택한 서비스의 최근 로그 200줄, 상단 버튼(다시 읽기, 전체 재시작)을 보여준다.
18. **[R18]** 서비스 행에서 이름을 누르면 서비스의 `url`을 새 탭으로 연다. 시작·중지·재시작 버튼이 있다.
19. **[R19]** 상태와 로그는 3초마다 자동 갱신된다.
20. **[R20]** "다음 빈 포트"는 9001~9999 중 목록에 없고 지금 아무도 쓰지 않는 가장 작은 포트다.
21. **[R21]** 포트 9000을 이미 누가 쓰고 있으면 런처는 `_launcher.log`에 기록하고 종료한다. 런처가 두 개 뜨는 것을 막는 장치를 겸한다.

### 설치와 템플릿

22. **[R22]** `install.ps1` 한 번 실행으로 작업 스케줄러에 "로그온 시 `pythonw.exe launcher.py` 실행" 작업 1건을 등록한다. `uninstall.ps1`은 그 작업을 지운다. 관리자 권한이 필요 없다.
23. **[R23]** `templates/python-http/`에 `PORT` 환경변수를 읽어 뜨는 최소 Python 웹 서비스와, 그걸 `services.toml`에 넣는 예시 항목을 제공한다.

### 범위 밖

- 인증, 다중 사용자, 원격 접속 (포털은 127.0.0.1에만 바인딩)
- 사용자가 "중지"한 상태를 런처 재시작·재부팅 너머로 기억하기 (재부팅 후에는 `autostart`만 따른다. → C3)
- 헬스체크 URL 호출, 메트릭, 알림
- 트레이 아이콘, 다른 PC, 컨테이너
- 포털에서 `services.toml` 편집 (파일은 편집기로 고친다)

## 설계

### 폴더 구조

```
web-luncher/
  launcher.py          진입점. 설정 로드 → 매니저 시작 → 포털 서빙
  launcher/            (패키지: config, supervisor, jobobject, portal, logs)
  portal/index.html    포털 한 페이지 (JS 포함, 외부 CDN 없음)
  services.toml        서비스 목록 (사용자 편집)
  logs/                서비스별 로그 (런처가 생성)
  install.ps1 / uninstall.ps1
  templates/python-http/
```

### 프로세스 모델

- 런처는 스레드 기반이다. 서비스마다 감시 스레드 1개 + 로그 읽기 스레드 1개, 포털은 `ThreadingHTTPServer`. 모든 상태 변경은 서비스 객체의 잠금 안에서 일어난다.
- 서비스 실행: `subprocess.Popen(["cmd.exe", "/c", cmd], cwd=cwd, env=os.environ + env + PORT, stdout=PIPE, stderr=STDOUT, stdin=DEVNULL, creationflags=CREATE_NO_WINDOW | CREATE_SUSPENDED)`. 바로 Job에 넣은 뒤 재개한다 (C2).
- **Job Object** (`ctypes`로 `kernel32` 직접 호출): 서비스마다 Job을 만들고 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`를 건다. 프로세스를 띄운 직후 Job에 넣는다. 런처가 강제 종료되면 OS가 Job 핸들을 닫고 하위 프로세스까지 전부 죽인다 (R14). 서비스 중지는 `TerminateJobObject` (R15).
- 띄운 직후 Job에 넣기 전 짧은 틈에 생긴 손자 프로세스는 Job 밖에 남을 수 있다. → 우려 사항 C2.

### 서비스 상태

```
stopped ──start──▶ starting ──(프로세스 생성)──▶ running
running ──(예기치 않은 종료)──▶ backoff ──(대기 후)──▶ starting
backoff ──(연속 5회 실패)──▶ error
running/backoff ──stop──▶ stopped
error ──start──▶ starting (카운터 초기화)
(포트 검사 실패) ──▶ error
```

포털에 보이는 상태는 세 가지로 묶는다: `running`(running), `stopped`(stopped), `error`(error, 포트 오류). `starting`·`backoff`는 "실행 중(재시작 대기)"로 보인다.

### 데이터

- 영속 데이터는 `services.toml`(사용자 소유)과 `logs/`뿐이다. 런처는 상태 파일을 쓰지 않는다.
- 개인정보 없음. 로그에는 서비스가 출력한 내용이 그대로 들어간다.

### 인터페이스 (포털 HTTP API, 127.0.0.1:9000)

| 메서드 | 경로 | 응답 |
|---|---|---|
| GET | `/` | `portal/index.html` |
| GET | `/api/status` | `{summary:{running,stopped,error,next_free_port}, config_error, services:[{name,description,cmd,port,url,status,reason,pid,restarts}]}` |
| GET | `/api/services/{name}/log?lines=200` | `text/plain`, 최근 N줄 |
| POST | `/api/services/{name}/start` · `/stop` · `/restart` | `{ok, status}` / 없는 이름은 404 |
| POST | `/api/reload` | `{ok, added, removed, restarted, error}` |
| POST | `/api/restart-all` | 실행 중·오류인 서비스를 전부 재시작. `stopped`는 건드리지 않음 |

POST는 `Origin`이 없거나 `http://127.0.0.1:9000`/`http://localhost:9000`일 때만 받는다 (다른 사이트에서 브라우저를 통해 서비스를 조작하는 것 방지). 모든 요청은 `Host`가 `127.0.0.1:9000`/`localhost:9000`일 때만 받는다 (DNS 리바인딩 방지).

### 실패 동작

| 상황 | 동작 |
|---|---|
| `services.toml` 문법 오류 (시작 시) | 서비스 없이 포털만 뜸, 상단에 오류 표시 |
| `services.toml` 문법 오류 (다시 읽기) | 기존 상태 유지, 오류 표시 |
| `cwd` 없음 / 명령 실행 불가 | 즉시 종료로 감지 → 실패 카운트 → 5회 후 `error` |
| 포트 중복·사용 중 | 띄우지 않고 `error` + 사유 |
| 서비스가 포트를 안 열고 떠 있음 | 감지하지 않음 (헬스체크 범위 밖) |
| 로그 디스크 쓰기 실패 | 해당 줄 버리고 `_launcher.log`에 1회 기록, 서비스는 계속 |
| 포트 9000 사용 중 | 런처 종료 (R21) |
| 런처 자체 크래시 | Job Object로 서비스 정리. 재실행은 다음 로그인 때 (→ C4) |

## 우려 사항

- **C1. 회사 PC의 Python 버전.** `tomllib`은 3.11부터다. 회사 PC가 3.10 이하라면 TOML을 직접 파싱하거나 JSON으로 바꿔야 한다. → **@yonghyun**, Build 전에 회사 PC의 `python --version` 확인.
- **C2. Job에 넣기 전 틈.** `Popen` 후 Job에 넣는 사이(수 ms)에 `cmd.exe`가 손자를 띄우면 그 손자는 Job 밖이다. 막으려면 `CREATE_SUSPENDED`로 띄우고 Job에 넣은 뒤 주 스레드를 재개해야 하는데, `subprocess`가 스레드 핸들을 주지 않아 `ctypes`로 `NtResumeProcess`를 써야 한다. 표준 라이브러리 범위지만 비공개 API다. → **설계 판단 (Build 담당)**: 기본은 suspended + `NtResumeProcess`, 실패 시 일반 방식으로 떨어지고 로그에 남김. 완료 기준 "프로세스가 하나도 남지 않는다" 테스트로 확인.
- **C3. 중지 상태 기억.** intent는 "사용자가 중지한 서비스는 다시 띄우지 않는다"고만 한다. 이 spec은 런처 실행 동안만 기억하고, 재부팅 후에는 `autostart`를 따른다. 오래 꺼두고 싶으면 `autostart = false`로 바꾼다. → **@yonghyun**, 이 해석이 맞는지 확인.
- **C4. 런처 자체가 죽었을 때.** 런처가 크래시하면 서비스도 같이 죽고(Job), 다음 로그인까지 아무것도 안 뜬다. 작업 스케줄러의 "실패 시 다시 시작"(1분 간격, 3회)을 켜면 완화된다. 다만 R21 때문에 정상 중복 실행은 스스로 종료하므로 충돌은 없다. → **@yonghyun**, 켤지 결정 (기본안: 켬).
- **C5. 포털 인증 없음.** 127.0.0.1 바인딩 + Origin 검사로 같은 PC의 다른 사용자나 악성 웹페이지만 막는다. 같은 PC에서 돌아가는 다른 프로그램은 API를 호출할 수 있다. 단일 사용자 PC라 수용 가능하다고 본다. → **@yonghyun**.

## intent 미결정 사항 정리

6건 모두 위 "결정된 미결정 사항" 표에서 정했다. Python 버전만 회사 PC 확인이 남아 C1로 옮겼다.
