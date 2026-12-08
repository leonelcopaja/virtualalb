$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

python (Join-Path $PSScriptRoot 'app.py') detener
if ($LASTEXITCODE -ne 0) { throw 'El apagado seguro quedo pendiente. Revisa el mensaje de Python.' }

docker compose --project-name laboratorios-universitarios down
if ($LASTEXITCODE -ne 0) { throw 'La VM esta apagada, pero Compose no pudo detener sus propios contenedores.' }
Write-Host 'Laboratorio, plataforma y contenedores del proyecto detenidos.'
