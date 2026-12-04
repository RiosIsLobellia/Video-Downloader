# Gera dist\Nocturne-<versão>-windows.zip: Nocturne.exe + ffmpeg, pronto para descompactar e usar.
# Requisitos: pip install pyinstaller yt-dlp customtkinter, e o ffmpeg instalado (winget install Gyan.FFmpeg).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = (Select-String -Path app.py -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
# o ffmpeg "essentials" (gyan.dev) tem tudo que o app usa e é metade do "full": baixe, extraia e coloque
# bin\ffmpeg.exe e LICENSE em vendor\ffmpeg\ (fora do git). Sem essa pasta, usa o ffmpeg do PATH.
if (Test-Path vendor\ffmpeg\ffmpeg.exe) {
    $ffmpeg, $ffmpegLicense = "vendor\ffmpeg\ffmpeg.exe", "vendor\ffmpeg\LICENSE"
} else {
    $ffmpeg = (Get-Command ffmpeg -ErrorAction Stop).Source
    $ffmpegLicense = Join-Path (Split-Path (Split-Path $ffmpeg)) "LICENSE"
}

$ErrorActionPreference = "Continue"  # o PyInstaller escreve o log no stderr; no PowerShell 5.1 isso viraria erro
python -m PyInstaller app.py --noconfirm --clean --onedir --windowed --name Nocturne `
    --icon assets\icon.ico --add-data "assets;assets" `
    --exclude-module PIL._avif --exclude-module PIL._webp --exclude-module PIL._imagingcms `
    --collect-data customtkinter 2>&1 | Select-Object -Last 3
if ($LASTEXITCODE) { throw "PyInstaller falhou" }
$ErrorActionPreference = "Stop"

$out = "dist\Nocturne"
Copy-Item $ffmpeg $out
Copy-Item $ffmpegLicense "$out\FFMPEG-LICENSE.txt"
Remove-Item "$out\_internal\assets\src" -Recurse -ErrorAction SilentlyContinue  # só servem para gerar os assets

# prova que o pacote funciona sozinho: baixa, corta e converte usando só o que está em dist
$report = Join-Path $env:TEMP "nocturne-selftest.txt"
Start-Process "$out\Nocturne.exe" -ArgumentList "--selftest", "`"$report`"" -Wait
Get-Content $report
if ((Get-Content $report -Tail 1) -ne "OK") { throw "selftest falhou" }

$zip = "dist\Nocturne-$version-windows.zip"
Compress-Archive -Path $out -DestinationPath $zip -Force
"pronto: $zip ($([math]::Round((Get-Item $zip).Length / 1MB)) MB)"
