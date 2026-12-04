# Озвучивает заказы из dataset.json синтезатором речи Windows (русский голос Irina)
# и сохраняет их в evaluation\audio\NN.wav — для проверки всего конвейера «голос → счёт».
# Запуск из корня проекта:  powershell -File evaluation\make_audio.ps1

Add-Type -AssemblyName System.Speech
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$audioDir = Join-Path $here "audio"
New-Item -ItemType Directory -Force $audioDir | Out-Null

$cases = Get-Content (Join-Path $here "dataset.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq "ru-RU" } | Select-Object -First 1
if (-not $voice) { throw "Russian TTS voice not found (Settings > Time & language > Speech)" }
$synth.SelectVoice($voice.VoiceInfo.Name)
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)

foreach ($case in $cases) {
    $path = Join-Path $audioDir ("{0:D2}.wav" -f [int]$case.id)
    # Кавычки-«ёлочки» задаём кодами: Windows PowerShell 5.1 читает скрипт без BOM в кодировке ANSI
    $text = $case.text.Replace([string][char]0x00AB, '').Replace([string][char]0x00BB, '').Replace('"', '')
    $synth.SetOutputToWaveFile($path, $format)
    $synth.Speak($text)
    $synth.SetOutputToNull()
    Write-Output ("{0:D2}.wav  {1}" -f [int]$case.id, $text)
}
$synth.Dispose()
