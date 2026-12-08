@echo off
setlocal
cd /d "%~dp0"

rem Usa o lancador "py" do Windows quando existir; senao, "python".
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")

rem Garante que o icone existe (procura nas subpastas se tiver sido movido).
if not exist "minha-vaga.ico" (
  for /r "%~dp0" %%F in (minha-vaga.ico) do (
    if exist "%%F" if not exist "minha-vaga.ico" copy /y "%%F" "minha-vaga.ico" >nul
  )
)
if not exist "minha-vaga.ico" (
  echo ERRO: minha-vaga.ico nao foi encontrado. Coloque o arquivo na pasta do projeto.
  goto erro
)

echo [1/4] Fechando o app, se estiver aberto...
taskkill /f /im "Minha Vaga.exe" >nul 2>nul

echo [2/4] Instalando dependencias (pyinstaller e pywebview)...
%PY% -m pip install pyinstaller pywebview pywin32
if errorlevel 1 goto erro

echo [3/4] Gerando o executavel...
if exist "Minha Vaga.spec" (
  %PY% -m PyInstaller --noconfirm --clean "Minha Vaga.spec"
) else (
  %PY% -m PyInstaller --noconfirm --clean --onefile --windowed --hidden-import win32timezone --name "Minha Vaga" --icon "minha-vaga.ico" --add-data "ui/index.html;ui" --add-data "ui/app.js;ui" --add-data "ui/styles.css;ui" --add-data "ui/fonts/*.ttf;ui/fonts" --add-data "minha-vaga.ico;." dashboard.py
)
if errorlevel 1 goto erro

echo [4/4] Copiando para a pasta do projeto (ao lado do .env)...
copy /y "dist\Minha Vaga.exe" "Minha Vaga.exe" >nul
if errorlevel 1 goto erro

echo.
echo Pronto! "Minha Vaga.exe" foi atualizado.
pause
exit /b 0

:erro
echo.
echo Algo deu errado. Leia a mensagem acima.
pause
exit /b 1
