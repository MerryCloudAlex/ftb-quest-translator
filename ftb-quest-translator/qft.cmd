@echo off
setlocal

rem Run this helper from any working directory; paths are relative to this file.
set "ROOT=%~dp0"
set "PYTHON=%ROOT%.venv\Scripts\python.exe"

rem The current development setup may keep .venv in the parent directory.
if not exist "%PYTHON%" set "PYTHON=%ROOT%..\.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo ERROR: Python virtual environment was not found.
    echo Expected .venv\Scripts\python.exe in this folder or its parent.
    exit /b 1
)

set "ACTION=%~1"
set "NAME=%~2"

if /I "%NAME:~-5%"==".snbt" set "NAME=%NAME:~0,-5%"

if /I "%ACTION%"=="extract" goto extract
if /I "%ACTION%"=="translate" goto translate
if /I "%ACTION%"=="restore" goto restore
goto help

:check_name
if "%NAME%"=="" (
    echo ERROR: Specify a file name, for example: ore_processing
    exit /b 2
)
for %%I in ("%NAME%") do if not "%%~nxI"=="%NAME%" (
    echo ERROR: Specify only the file name, without a directory path.
    exit /b 2
)
exit /b 0

:extract
call :check_name
if errorlevel 1 exit /b %errorlevel%
if not exist "%ROOT%input\%NAME%.snbt" (
    echo ERROR: Source file not found: input\%NAME%.snbt
    exit /b 2
)
if not exist "%ROOT%extracted" mkdir "%ROOT%extracted"
"%PYTHON%" -m ftb_quest_translator.cli extract "%ROOT%input\%NAME%.snbt" -o "%ROOT%extracted"
exit /b %errorlevel%

:translate
call :check_name
if errorlevel 1 exit /b %errorlevel%
if not exist "%ROOT%extracted\%NAME%.translation.json" (
    echo ERROR: Extracted file not found. Run: qft.cmd extract %NAME%
    exit /b 2
)
if not exist "%ROOT%translations" mkdir "%ROOT%translations"
"%PYTHON%" -m ftb_quest_translator.cli translate "%ROOT%extracted\%NAME%.translation.json" -o "%ROOT%translations\%NAME%.ru.json"
exit /b %errorlevel%

:restore
call :check_name
if errorlevel 1 exit /b %errorlevel%
if not exist "%ROOT%extracted\%NAME%.template.snbt" (
    echo ERROR: Template not found. Run: qft.cmd extract %NAME%
    exit /b 2
)
if not exist "%ROOT%translations\%NAME%.ru.json" (
    echo ERROR: Translation not found. Run: qft.cmd translate %NAME%
    exit /b 2
)
if not exist "%ROOT%output" mkdir "%ROOT%output"
"%PYTHON%" -m ftb_quest_translator.cli restore "%ROOT%extracted\%NAME%.template.snbt" "%ROOT%translations\%NAME%.ru.json" -o "%ROOT%output\%NAME%.ru.snbt"
exit /b %errorlevel%

:help
echo FTB Quest Translator helper
echo.
echo Usage:
echo   qft.cmd extract   ^<name^>   Extract strings from input\^<name^>.snbt
echo   qft.cmd translate ^<name^>   Translate extracted strings using ProxyAPI
echo   qft.cmd restore   ^<name^>   Restore translations into output\^<name^>.ru.snbt
echo.
echo Example:
echo   qft.cmd extract ore_processing
echo   qft.cmd translate ore_processing
echo   qft.cmd restore ore_processing
echo.
echo The .snbt extension is optional. Translation sends requests to the paid API.
exit /b 0
