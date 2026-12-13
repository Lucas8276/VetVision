<#
Publica la demo local (python -m app, puerto 8000) por un tunel de Cloudflare, usando el dominio que Cloudflare ya gestiona.
El equipo conecta HACIA AFUERA: no se abre ningun puerto ni se suben datos; las imagenes que se suban a la demo se guardan en
data/app/ de ESTA maquina.

MODO RECOMENDADO (con token, sin certificado ni login por linea de comandos):
  1) Cloudflare > Zero Trust > Networks > Tunnels > Create a tunnel > Cloudflared > nombre «vetvision-demo».
  2) Copia el TOKEN que muestra el panel (es un secreto: no lo pegues en chats, en el repositorio ni en capturas).
  3) En «Public hostname» agrega: subdominio demo, dominio vetvision.com.ar, servicio HTTP, URL localhost:8000.
  4) En una terminal de esta maquina, con `python -m app` corriendo:
         powershell -ExecutionPolicy Bypass -File scripts\demo_tunel.ps1 -ModoToken
     El script te pide el token sin mostrarlo y no lo guarda en disco.

MODO CON CERTIFICADO (alternativo, requiere `cloudflared tunnel login` exitoso):
         powershell -ExecutionPolicy Bypass -File scripts\demo_tunel.ps1 -Dominio demo.vetvision.com.ar

IMPORTANTE: la aplicacion no tiene inicio de sesion. Antes de compartir el enlace, protegela con Cloudflare Access
(Zero Trust > Access > Applications > Add > Self-hosted > el mismo dominio > politica «Allow» solo para los correos que
corresponda, con codigo de un solo uso). Sin eso, cualquiera con el enlace puede subir imagenes.
#>
param(
    [switch]$ModoToken,
    [string]$Dominio = "demo.vetvision.com.ar",
    [string]$Nombre = "vetvision-demo",
    [int]$Puerto = 8000
)
$ErrorActionPreference = "Stop"
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")

if ((Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count -eq 0) {
    throw "No hay nada escuchando en el puerto ${Puerto}: ejecuta primero 'python -m app'."
}

if ($ModoToken) {
    $seguro = Read-Host "Pega el token del tunel (no se muestra)" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($seguro)
    try { $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    if ([string]::IsNullOrWhiteSpace($token)) { throw "Token vacio." }
    # Si se pego el comando completo (cloudflared ... service install <token>) o con comillas/saltos de linea,
    # se extrae solo el token: es base64 y empieza con «eyJ».
    $m = [regex]::Match($token, 'eyJ[A-Za-z0-9_\-+/=]+')
    if (-not $m.Success) { throw "Lo pegado no parece un token de tunel (deberia empezar con eyJ). Copia solo la cadena larga del panel." }
    $token = $m.Value
    Write-Host ("Token leido: {0} caracteres (un token normal tiene unos 150 a 300)." -f $token.Length) -ForegroundColor DarkGray
    Write-Host "Conectando el tunel... (Ctrl+C para cerrarlo)" -ForegroundColor Yellow
    $env:TUNNEL_TOKEN = $token          # cloudflared lo lee de la variable de entorno: no queda en la linea de comandos
    & cloudflared tunnel --no-autoupdate run
    return
}

$dir = Join-Path $env:USERPROFILE ".cloudflared"
if (-not (Test-Path (Join-Path $dir "cert.pem"))) { throw "Falta el certificado: usa -ModoToken, o ejecuta 'cloudflared tunnel login' hasta que termine bien." }
$existe = (& cloudflared tunnel list 2>$null) -match "\s$Nombre\s"
if (-not $existe) { & cloudflared tunnel create $Nombre }
$id = ((& cloudflared tunnel list -o json | ConvertFrom-Json) | Where-Object { $_.name -eq $Nombre } | Select-Object -First 1).id
if (-not $id) { throw "No se pudo obtener el id del tunel '$Nombre'." }
& cloudflared tunnel route dns --overwrite-dns $Nombre $Dominio
$cfg = @"
tunnel: $id
credentials-file: $(Join-Path $dir "$id.json")
ingress:
  - hostname: $Dominio
    service: http://127.0.0.1:$Puerto
  - service: http_status:404
"@
Set-Content -Path (Join-Path $dir "config.yml") -Value $cfg -Encoding ascii
Write-Host "Tunel '$Nombre' ($id) listo para https://$Dominio. Ctrl+C para cerrarlo." -ForegroundColor Green
& cloudflared tunnel run $Nombre
