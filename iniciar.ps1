$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Invoke-ProjectPython {
    & python (Join-Path $PSScriptRoot 'app.py') @args
    if ($LASTEXITCODE -ne 0) { throw "Fallo app.py $args. Codigo $LASTEXITCODE." }
}

python --version
if ($LASTEXITCODE -ne 0) { throw 'No se encontro Python 3.12.' }
Invoke-ProjectPython verificar
docker info --format '{{.OSType}}' | ForEach-Object {
    if ($_ -ne 'linux') { throw 'Docker Desktop debe usar el motor de contenedores Linux.' }
}
if ($LASTEXITCODE -ne 0) { throw 'Abre Docker Desktop y espera a que inicie el motor Linux.' }
Invoke-ProjectPython configurar-red

if (-not (Test-Path -LiteralPath '.env' -PathType Leaf)) {
    $jsonKey = python -c 'import secrets; print(secrets.token_hex(16))'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar JSON_SECRET_KEY.' }
    $stopKey = python -c 'import secrets; print(secrets.token_hex(32))'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar LAB_STOP_KEY.' }
    @("JSON_SECRET_KEY=$jsonKey", "LAB_STOP_KEY=$stopKey") | Set-Content -LiteralPath '.env' -Encoding Ascii
}

Invoke-ProjectPython usuarios
docker compose --project-name laboratorios-universitarios up -d
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose no pudo iniciar Guacamole.' }

$deadline = (Get-Date).AddSeconds(120)
$ready = $false
while ((Get-Date) -lt $deadline) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8080/guacamole/' -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) { throw 'Guacamole no respondio. Ejecuta docker compose logs guacamole.' }
Write-Host 'Abre http://127.0.0.1:5000. Para detenerlo, abre otra consola y ejecuta detener.ps1.'
Invoke-ProjectPython servir
