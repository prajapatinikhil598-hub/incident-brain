@echo off
setlocal
for /f "usebackq tokens=1,* delims==" %%A in ("%~dp0..\.env") do (
    if "%%A"=="GEMINI_API_KEY_2" set "GEMINI_API_KEY=%%B"
)
call "%APPDATA%\npm\gemini.cmd" %*
