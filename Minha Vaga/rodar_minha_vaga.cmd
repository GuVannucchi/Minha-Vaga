@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONIOENCODING=utf-8"
python.exe -u "%~dp0minha_vaga.py" --pasta ALL --limite 0 --nao-lidos --marcar-como-lido --saida "%~dp0resultados.txt" > "%~dp0ultima-execucao.log" 2>&1
exit /b %errorlevel%
