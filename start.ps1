# Флорачек: запуск одной командой — PostgreSQL, веб-панель и Telegram-бот в Docker.
#
#   .\start.ps1           поднять всё (или двойной клик по start.cmd)
#   .\start.ps1 -Stop     остановить (данные базы сохраняются)
#   .\start.ps1 -Logs     смотреть логи бота и панели

param(
    [switch]$Stop,
    [switch]$Logs
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }
function Fail($text) { Say "`n✖ $text" Red; exit 1 }

# --- 1. Docker установлен? -----------------------------------------------------------
$dockerBin = "C:\Program Files\Docker\Docker\resources\bin"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    if (Test-Path "$dockerBin\docker.exe") { $env:PATH = "$dockerBin;$env:PATH" }
    else { Fail "Docker Desktop не установлен. Установите: winget install -e --id Docker.DockerDesktop" }
}

if ($Stop) { docker compose down; Say "Остановлено. Данные базы сохранены в томе pgdata." Green; exit 0 }
if ($Logs) { docker compose logs -f --tail 50 bot web; exit 0 }

# --- 2. Движок Docker запущен? --------------------------------------------------------
function Test-Engine { docker info *> $null; return $LASTEXITCODE -eq 0 }
if (-not (Test-Engine)) {
    $desktop = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $desktop)) { Fail "Не найден Docker Desktop: $desktop" }
    Say "Запускаю Docker Desktop…" Cyan
    Start-Process $desktop
    $deadline = (Get-Date).AddMinutes(3)
    while (-not (Test-Engine)) {
        if ((Get-Date) -gt $deadline) {
            Fail ("Docker не запустился за 3 минуты. Откройте Docker Desktop и посмотрите сообщение.`n" +
                  "  Если просит WSL: выполните  wsl --install --no-distribution  и перезагрузите компьютер.")
        }
        Start-Sleep -Seconds 3
        Write-Host "." -NoNewline
    }
    Say ""
}
Say "✔ Docker работает" Green

# --- 3. Настройки .env ----------------------------------------------------------------
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Say "Создан .env из .env.example — впишите в него TELEGRAM_BOT_TOKEN." Yellow
}
$envText = Get-Content .env -Raw -Encoding UTF8
if ($envText -notmatch '(?m)^POSTGRES_PASSWORD=\S+') {
    $chars = [char[]](48..57 + 65..90 + 97..122)
    $password = -join (1..24 | ForEach-Object { $chars | Get-Random })
    $envText = ($envText -replace '(?m)^POSTGRES_PASSWORD=.*\r?\n?', '').TrimEnd() +
        "`r`n`r`n# PostgreSQL в Docker`r`nPOSTGRES_PASSWORD=$password`r`n"
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot ".env"), $envText, (New-Object Text.UTF8Encoding $false))
    Say "✔ Пароль базы сгенерирован и записан в .env" Green
}
if ($envText -notmatch '(?m)^TELEGRAM_BOT_TOKEN=\S+') {
    Say "⚠ TELEGRAM_BOT_TOKEN в .env пуст — панель запустится, а бот нет." Yellow
}

# --- 4. Порт панели свободен? ---------------------------------------------------------
$port = if ($envText -match '(?m)^WEB_PORT=(\d+)') { [int]$Matches[1] } else { 8080 }
$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Where-Object { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName -notlike "*docker*" -and
                   (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName -ne "wslrelay" }
if ($busy) {
    $name = (Get-Process -Id $busy[0].OwningProcess).ProcessName
    Fail ("Порт $port занят процессом «$name» (PID $($busy[0].OwningProcess)).`n" +
          "  Скорее всего, бот запущен без Docker (python -m flowercheck.bot) — остановите его (Ctrl+C) и запустите скрипт снова.")
}

# --- 5. Поднимаем базу, панель и бота --------------------------------------------------
Say "Собираю и запускаю контейнеры (первый раз — несколько минут)…" Cyan
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Fail "docker compose не смог запустить сервисы — см. сообщение выше." }

Say "Жду панель…" Cyan
$url = "http://127.0.0.1:$port"
$deadline = (Get-Date).AddMinutes(2)
while ($true) {
    try { Invoke-WebRequest "$url/login" -UseBasicParsing -TimeoutSec 3 | Out-Null; break } catch {}
    if ((Get-Date) -gt $deadline) { Fail "Панель не ответила за 2 минуты. Логи: .\start.ps1 -Logs" }
    Start-Sleep -Seconds 2
}

Say ""
docker compose ps --format "table {{.Service}}\t{{.State}}\t{{.Status}}"
Say "`n✔ Флорачек запущен" Green
Say "  Панель:      $url   (первый вход: $url/register — станете администратором)"
Say "  База:        PostgreSQL на 127.0.0.1:$(if ($envText -match '(?m)^POSTGRES_PORT=(\d+)') { $Matches[1] } else { 5433 })"
Say "  Логи:        .\start.ps1 -Logs"
Say "  Остановить:  .\start.ps1 -Stop"
Start-Process $url
