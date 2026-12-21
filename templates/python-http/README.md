# python-http 템플릿

`PORT` 환경변수의 포트로 뜨는 최소 웹 서비스입니다. 표준 라이브러리만 씁니다.

1. 이 폴더를 복사합니다. 예: `C:\work\my-monitor`
2. `app.py`의 `do_GET`을 원하는 내용으로 바꿉니다.
3. `services.toml`에 항목을 추가합니다. 포트는 포털의 "다음 빈 포트"를 씁니다.

   ```toml
   [[service]]
   name = "my-monitor"
   description = "무엇을 보는 서비스인지 한 줄"
   cwd = 'C:\work\my-monitor'
   cmd = '"%LAUNCHER_PYTHON%" app.py'
   port = 9005
   ```

4. 포털에서 **목록 다시 읽기**를 누릅니다.

`print(..., flush=True)`로 출력한 내용은 런처의 `logs\my-monitor.log`에 쌓입니다.
