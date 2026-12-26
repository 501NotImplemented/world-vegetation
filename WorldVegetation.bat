@echo off
cd /d "%~dp0"
rem pythonw has no console, so an error at the start would not be seen
python -c "import worldveg.ui" && start "" pythonw -m worldveg.ui && exit /b 0
echo.
echo World Vegetation could not start, see the error above.
echo If it says "No module named", install what is missing and try again:
echo.
echo     python -m pip install -r requirements.txt
echo.
pause
