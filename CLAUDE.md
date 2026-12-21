# web-launcher

Windows 전용 로컬 서비스 런처. 설계는 `docs/sdlc/service-launcher/{intent,spec,plan}.md`를 따른다. 동작을 바꾸면 spec을, 구조를 바꾸면 plan의 "변경 기록"을 함께 고친다.

## 명령

- 테스트: `py -3 -m unittest discover -s tests -t .` (실제 프로세스를 띄움, 약 30초)
- 수동 실행: `py -3 -m launcher --portal-port 9100 --config <임시>\services.toml`. 9000은 설치된 런처가 쓰고 있을 수 있다.
- Bash 도구에서 `python`은 스토어 바로가기일 수 있으니 `py -3.12`를 쓴다.

## 규칙

- **표준 라이브러리만 쓴다 (Python 3.11+).** 사내 PC가 폐쇄망이라 패키지마다 반입 절차가 필요하다. 테스트도 `unittest`만 쓴다.
- Service의 상태 변경은 `Service._lock` 안에서만 한다. 감시 스레드는 `_gen`이 바뀌면 손을 떼고 빠져나간다.
- 서비스는 반드시 Job Object 안에서 띄운다 (`CREATE_SUSPENDED` → Job 할당 → `NtResumeProcess`). 이 순서가 "런처가 죽으면 서비스도 남지 않는다"를 보장한다.
- `pythonw`에서는 `sys.stdout`/`sys.stderr`가 None이다. print를 쓰지 말고 logging을 쓴다. 기본 동작이 stderr에 쓰는 API(`BaseHTTPRequestHandler.log_message` 등)는 재정의한다.
- `.ps1`은 UTF-8 **BOM**으로 저장한다. Windows PowerShell 5.1은 BOM이 없으면 한글을 cp949로 읽어 깨진다.
- `services.toml`과 `logs/`는 사용자 파일이라 커밋하지 않는다. 예시는 `services.example.toml`에 둔다.

## 구조

- `launcher/config.py`: TOML 읽기와 diff
- `launcher/ports.py`: 포트 검사
- `launcher/winjob.py`: Job Object
- `launcher/logfile.py`: 로그 파일
- `launcher/service.py`: 서비스 1건의 상태 기계
- `launcher/supervisor.py`: 전체 관리와 다시 읽기
- `launcher/portal.py`, `launcher/static/index.html`: 포털
- `launcher/__main__.py`: 진입점
