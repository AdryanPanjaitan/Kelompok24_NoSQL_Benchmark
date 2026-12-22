@echo off
cd /d "%~dp0.."
docker start kelompok24-arangodb kelompok24-surrealdb || goto :gagal
timeout /t 15 /nobreak || goto :gagal
py scripts_v2\reset_records.py || goto :gagal
py scripts_v2\import_dataset.py || goto :gagal
py scripts_v2\verify_databases.py || goto :gagal
py scripts_v2\benchmark_resources.py --label query -- py scripts_v2\benchmark_query_complex.py || goto :gagal
py scripts_v2\benchmark_resources.py --label crud -- py scripts_v2\benchmark_crud.py || goto :gagal
echo.
echo SELESAI. Kirim folder results_v2.
pause
exit /b 0
:gagal
echo.
echo GAGAL. Screenshot layar ini lalu kirim.
pause
exit /b 1
