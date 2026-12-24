# Trae un Python propio para ALPHA, sin instalar nada en Windows.
#
# Es el paquete oficial de Python (python.org lo publica en nuget.org): un ZIP
# con el interprete entero. Se descomprime en la carpeta de ALPHA del usuario.
# No pide permisos de administrador, no toca el registro ni el PATH, y se quita
# borrando la carpeta.
param([Parameter(Mandatory = $true)][string]$Destino)

$ErrorActionPreference = 'Stop'
$Version = '3.12.10'
$Huella = '0EB85C2DFCCCCF1B17352DE4C397F69194035B7D37149EACC16F1147D93DE3B8'
$Origen = "https://www.nuget.org/api/v2/package/python/$Version"

try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
# Se monta al lado de donde va a quedar, no en la carpeta temporal: mover una
# carpeta de un disco a otro falla, y asi el ultimo paso es solo cambiarle el nombre.
$Padre = Split-Path -Parent $Destino
if (-not (Test-Path -LiteralPath $Padre)) { New-Item -ItemType Directory -Force -Path $Padre | Out-Null }
$Obra = Join-Path $Padre ('python-obra-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $Obra | Out-Null
try {
    $Zip = Join-Path $Obra 'python.zip'
    # Descarga y huella con .NET, no con las ordenes de PowerShell: en algunos PC
    # (y siempre que lo lanza un PowerShell 7) Get-FileHash no se encuentra.
    $Red = New-Object System.Net.WebClient
    try { $Red.DownloadFile($Origen, $Zip) } finally { $Red.Dispose() }
    # Se comprueba que es exactamente el archivo esperado antes de ejecutar nada suyo.
    $Cuenta = [System.Security.Cryptography.SHA256]::Create()
    $Lee = [System.IO.File]::OpenRead($Zip)
    try { $Sale = [System.BitConverter]::ToString($Cuenta.ComputeHash($Lee)).Replace('-', '') }
    finally { $Lee.Dispose(); $Cuenta.Dispose() }
    if ($Sale -ne $Huella) { throw "La descarga de Python no es la esperada (huella $Sale)." }

    $Nuevo = Join-Path $Obra 'python'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $Paquete = [IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        foreach ($Entrada in $Paquete.Entries) {
            if (-not $Entrada.FullName.StartsWith('tools/') -or -not $Entrada.Name) { continue }
            $Relativa = [Uri]::UnescapeDataString($Entrada.FullName.Substring(6)).Replace('/', '\')
            $Sitio = Join-Path $Nuevo $Relativa
            $Carpeta = Split-Path -Parent $Sitio
            if (-not (Test-Path -LiteralPath $Carpeta)) { New-Item -ItemType Directory -Force -Path $Carpeta | Out-Null }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($Entrada, $Sitio, $true)
        }
    } finally { $Paquete.Dispose() }

    & (Join-Path $Nuevo 'python.exe') -I -c "import ssl, sqlite3, venv, ensurepip, struct, sys; assert struct.calcsize('P') == 8"
    if ($LASTEXITCODE -ne 0) { throw 'El Python descargado no arranca en este PC.' }

    if (Test-Path -LiteralPath $Destino) { Remove-Item -LiteralPath $Destino -Recurse -Force }
    Move-Item -LiteralPath $Nuevo -Destination $Destino
    Write-Output "Python $Version listo en $Destino"
} catch {
    Write-Output ("No se ha podido traer Python: " + $_.Exception.Message)
    exit 1
} finally {
    Remove-Item -LiteralPath $Obra -Recurse -Force -ErrorAction SilentlyContinue
}
exit 0
