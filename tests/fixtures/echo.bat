@echo off
echo bat starting on %PORT%
"%PYTHON%" "%~dp0http_service.py" --say from-bat
