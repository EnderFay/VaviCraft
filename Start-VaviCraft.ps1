[CmdletBinding()]
param(
    [ValidateRange(1024,65535)][int]$Port = 8000,
    [switch]$OpenBrowser,
    [switch]$CheckOnly,
    [switch]$SkipDocker
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$backendRoot = Join-Path $projectRoot 'backend'
$pythonPath = Join-Path $backendRoot 'venv\Scripts\python.exe'
$serverUrl = "http://127.0.0.1:$Port"

function Get-VaviCraftHealth {
    try { return Invoke-RestMethod -Uri "$serverUrl/health" -TimeoutSec 2 }
    catch { return $null }
}

function Test-DockerReady {
    try {
        $kind = (& docker info --format '{{.OSType}}' 2>$null | Out-String).Trim()
        return ($LASTEXITCODE -eq 0 -and $kind -eq 'linux')
    } catch { return $false }
}

function Test-LocalPort {
    $socket = New-Object System.Net.Sockets.TcpClient
    try {
        $attempt = $socket.ConnectAsync('127.0.0.1', $Port)
        return ($attempt.Wait(500) -and $socket.Connected)
    } catch { return $false }
    finally { $socket.Dispose() }
}

if (!(Test-Path -LiteralPath $pythonPath)) {
    throw 'Не найден backend\venv. Создайте окружение по инструкции README.md. Скрипт ничего не устанавливает автоматически.'
}
& $pythonPath -c "import fastapi, uvicorn, pydantic_settings, docker, httpx" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw 'Не хватает зависимостей. Из backend выполните: .\venv\Scripts\python.exe -m pip install -r requirements.txt'
}
Write-Host 'Python и зависимости: готовы.' -ForegroundColor Green

$health = Get-VaviCraftHealth
$isVaviCraft = $null -ne $health -and (
    ($health.PSObject.Properties.Name -contains 'service' -and $health.service -eq 'vavicraft') -or
    ($health.PSObject.Properties.Name -contains 'message' -and $health.message -like 'VaviCraft*')
)
$dockerAvailable = $null -ne (Get-Command docker -ErrorAction SilentlyContinue)
$dockerReady = $false
if (!$SkipDocker -and $dockerAvailable) { $dockerReady = Test-DockerReady }

if ($CheckOnly) {
    Write-Host "Docker CLI найден: $dockerAvailable; Linux-движок готов: $dockerReady"
    Write-Host "VaviCraft уже отвечает: $isVaviCraft"
    Write-Host "Адрес: $serverUrl/app/"
    Write-Host 'Проверка завершена. Программы не запускались, запросы к AI не отправлялись.'
    return
}

if (!$SkipDocker -and !$dockerReady) {
    $desktopPaths = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe'),
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')
    )
    $desktopPath = $desktopPaths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($desktopPath) {
        Write-Host 'Запускаем установленный Docker Desktop. Ожидание до 60 секунд...'
        Start-Process -FilePath $desktopPath -WindowStyle Hidden
        for ($dockerAttempt = 0; $dockerAttempt -lt 30; $dockerAttempt++) {
            Start-Sleep -Seconds 2
            if ($dockerAvailable -and (Test-DockerReady)) { $dockerReady = $true; break }
            if ($dockerAttempt % 5 -eq 4) { Write-Host 'Docker ещё запускается...' }
        }
    }
    if (!$dockerReady) {
        Write-Warning 'Docker пока не готов. Backend будет запущен; для запуска сайтов включите Docker Desktop в режиме Linux containers.'
    }
}

if ($isVaviCraft) {
    Write-Host "VaviCraft уже запущен: $serverUrl/app/" -ForegroundColor Green
    if ($OpenBrowser) { Start-Process "$serverUrl/app/" }
    return
}
if (Test-LocalPort) {
    throw "Порт $Port занят другой программой. Запустите скрипт с -Port 8001. Существующий процесс не остановлен."
}

Write-Host "VaviCraft: $serverUrl/app/" -ForegroundColor Green
Write-Host 'Оставьте эту консоль открытой. Остановка: Ctrl + C. Ollama нужна только при выборе локального провайдера.'
if ($OpenBrowser) { Start-Process "$serverUrl/app/" }
Push-Location -LiteralPath $backendRoot
try { & $pythonPath -m uvicorn app.main:app --host 127.0.0.1 --port $Port }
finally { Pop-Location }
