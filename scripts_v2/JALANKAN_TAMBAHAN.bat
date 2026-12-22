@echo off
cd /d "%~dp0.."
docker start kelompok24-arangodb kelompok24-surrealdb || goto :gagal
timeout /t 15 /nobreak
py scripts_v2\benchmark_tambahan.py || goto :gagal
echo.
echo SELESAI. Kirim results_v2\extra_results.json
pause
exit /b 0
:gagal
echo.
echo GAGAL. Screenshot layar ini lalu kirim.
pause
exit /b 1
