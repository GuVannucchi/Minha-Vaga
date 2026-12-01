$ErrorActionPreference = 'Stop'
$taskName = 'Minha vaga - Atualizar emails'
$taskDir = Split-Path -Parent $PSCommandPath
$runner = Join-Path $taskDir 'rodar_minha_vaga.cmd'
$script = Join-Path $taskDir 'minha_vaga.py'
$envFile = Join-Path $taskDir '.env'

if (!(Test-Path -LiteralPath $runner) -or !(Test-Path -LiteralPath $script) -or !(Test-Path -LiteralPath $envFile)) {
    throw 'Falta rodar_minha_vaga.cmd, minha_vaga.py ou .env na pasta do agente.'
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principalCheck = [Security.Principal.WindowsPrincipal]::new($identity)
if (!$principalCheck.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
    $elevatedProcess = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $arguments -Wait -PassThru
    exit $elevatedProcess.ExitCode
}

$cmdExe = Join-Path $env:WINDIR 'System32\cmd.exe'
$action = New-ScheduledTaskAction -Execute $cmdExe -Argument ('/d /c ""' + $runner + '""') -WorkingDirectory $taskDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User (whoami)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Busca novos emails não lidos de candidatura e atualiza as notificações do Discord.' -Force | Out-Null

$task = Get-ScheduledTask -TaskName $taskName
$task.Actions | Select-Object Execute, Argument, WorkingDirectory | Format-List
Write-Host 'Agendamento registrado para executar no logon.'
