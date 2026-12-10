@echo off
rem Daily GBGB update, run by the Windows scheduled task "GBGB daily update".
rem Fetches the last 7 complete days (up to yesterday) from the GBGB API into
rem E:\NeoModelData\UKGH\gbgb.org.uk Files, then loads results and the last 7 days of Betfair/Betdaq
rem prices (tracker LiveData, read only; only days not yet loaded), builds, runs the name/dog checks and QA.
rem Mode lite: clear new-name pairs are decided automatically (verify them in review-ui).
rem Each run writes its own log to data\logs\update_<date>_<time>.log
setlocal
cd /d "%~dp0.."
if not exist "data\logs" mkdir "data\logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmm"') do set TS=%%i
".venv\Scripts\python.exe" -m gbgb.cli update --mode lite --fetch-days 7 > "data\logs\update_%TS%.log" 2>&1
exit /b %ERRORLEVEL%
