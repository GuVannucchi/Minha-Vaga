@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0registrar_agendamento.ps1"
if errorlevel 1 (
  echo Nao foi possivel registrar a tarefa. Confirme a janela do UAC e tente novamente.
  pause
  exit /b 1
)
echo.
echo O registro do agendamento foi iniciado. Confirme a janela do UAC, se aparecer.
pause
