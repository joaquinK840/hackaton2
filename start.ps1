<#
.SYNOPSIS
    Levanta el proyecto completo: backend (API) + frontend (interfaz del administrador) y abre el navegador.

.DESCRIPTION
    - Frontend: http://localhost:<FrontendPort>                      (solo este equipo)
    - Backend : http://127.0.0.1:<BackendPort>                       (este equipo)
                http://192.168.137.1:<BackendPort>                   (red del punto de acceso, IP fija de Windows)
                http://<equipo>.mshome.net:<BackendPort>             (dominio automático de Windows en esa red)
                http://<Dominio>:<BackendPort>                       (dominio propio, por defecto rag.home.arpa)

    El backend NO escucha en otras redes del equipo (Wi-Fi externo, VPN, etc.).

    Mientras está en marcha, vigila los servicios:
      - si el punto de acceso se apaga, lo vuelve a encender;
      - si cambia la disponibilidad de la red del punto de acceso, reinicia el backend en las direcciones correctas;
      - si el backend o el frontend se caen, los reinicia.

    La primera vez pide permisos de administrador (UAC) para una configuración única:
      regla de firewall, desactivar el apagado automático del punto de acceso y registrar el dominio propio.

    Ctrl+C detiene todo.

.EXAMPLE
    .\start.ps1
.EXAMPLE
    .\start.ps1 -Dominio rag-ambiental.home.arpa -BackendPort 9000
.EXAMPLE
    .\start.ps1 -SinConfigurar -NoAbrirNavegador
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5500,
    [string]$Dominio = 'rag.home.arpa',
    [switch]$NoIniciarHotspot,
    [switch]$NoAbrirNavegador,
    [switch]$SinConfigurar,   # no pedir permisos de administrador
    [switch]$Configurar,      # forzar la configuración única aunque parezca hecha
    [switch]$SoloConfigurar   # uso interno: aplicar la configuración (como administrador) y salir
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root 'venv\Scripts\python.exe'
$FirewallRuleName = "RAG Ambiental - Backend $BackendPort"
$IcsRegistry = 'HKLM:\SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters'
$IcsSvcRegistry = 'HKLM:\SYSTEM\CurrentControlSet\Services\icssvc\Settings'
$HostsFile = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$HostsIcsFile = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts.ics'

function Write-Step([string]$msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "    $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "    $msg" -ForegroundColor Yellow }
function Write-Fail([string]$msg) { Write-Host "    $msg" -ForegroundColor Red }

# ================================================================ red / punto de acceso
function Get-HotspotIp {
    $ip = (Get-ItemProperty $IcsRegistry -ErrorAction SilentlyContinue).ScopeAddress
    if ($ip) { return $ip } else { return '192.168.137.1' }
}

function Test-HotspotReady([string]$ip) {
    # 'Preferred' = la IP ya es utilizable (justo al encender pasa unos segundos en 'Tentative')
    $addr = Get-NetIPAddress -IPAddress $ip -AddressFamily IPv4 -ErrorAction SilentlyContinue
    return [bool]($addr | Where-Object { $_.AddressState -eq 'Preferred' })
}

function Get-TetheringManager {
    # API WinRT del "Punto de acceso móvil" de Windows (Windows PowerShell 5.1)
    try {
        Add-Type -AssemblyName System.Runtime.WindowsRuntime
        $connProfile = [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]::GetInternetConnectionProfile()
        if (-not $connProfile) { return $null }
        return [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]::CreateFromConnectionProfile($connProfile)
    } catch { return $null }
}

function Wait-WinRt($operation, [Type]$resultType) {
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.Wait(-1) | Out-Null
    return $task.Result
}

function Start-Hotspot([string]$ip) {
    if (Test-HotspotReady $ip) { return $true }
    $manager = Get-TetheringManager
    if (-not $manager) {
        Write-Warn 'No se puede encender el punto de acceso: no hay una conexión a Internet que compartir.'
        return $false
    }
    try {
        $result = Wait-WinRt ($manager.StartTetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult])
        if ($result.Status -ne 'Success') {
            Write-Warn "No se pudo encender el punto de acceso: $($result.Status) $($result.AdditionalErrorMessage)"
        }
    } catch {
        Write-Warn "No se pudo encender el punto de acceso: $($_.Exception.Message)"
    }
    for ($i = 0; $i -lt 60 -and -not (Test-HotspotReady $ip); $i++) { Start-Sleep -Milliseconds 500 }
    return (Test-HotspotReady $ip)
}

function Get-HotspotCredentials {
    $manager = Get-TetheringManager
    if (-not $manager) { return $null }
    try { return $manager.GetCurrentAccessPointConfiguration() } catch { return $null }
}

function Get-IcsDomain([string]$ip) {
    # Windows publica "<equipo>.mshome.net" en el DNS del punto de acceso (archivo hosts.ics)
    $line = Get-Content $HostsIcsFile -ErrorAction SilentlyContinue |
        Where-Object { $_ -match "^\s*$([regex]::Escape($ip))\s+(\S+\.mshome\.net)" } | Select-Object -First 1
    if ($line -and $line -match "^\s*\S+\s+(\S+)") { return $Matches[1] }
    return "$($env:COMPUTERNAME.ToLower()).mshome.net"
}

# ================================================================ configuración única (administrador)
function Test-IsAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-SetupStatus([string]$ip) {
    $hostsLine = "^\s*$([regex]::Escape($ip))\s+$([regex]::Escape($Dominio))(\s|$)"
    return [pscustomobject]@{
        Firewall = [bool](Get-NetFirewallRule -DisplayName $FirewallRuleName -ErrorAction SilentlyContinue)
        Domain   = [bool](Get-Content $HostsFile -ErrorAction SilentlyContinue | Where-Object { $_ -match $hostsLine })
        NoAutoOff = ((Get-ItemProperty $IcsSvcRegistry -ErrorAction SilentlyContinue).PeerlessTimeoutEnabled -eq 0)
    }
}

function Invoke-Setup([string]$ip) {
    # 1. Firewall: solo el puerto del backend, solo en la IP del punto de acceso, solo desde su subred
    if (-not (Get-NetFirewallRule -DisplayName $FirewallRuleName -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName $FirewallRuleName -Direction Inbound -Action Allow -Protocol TCP `
            -LocalPort $BackendPort -LocalAddress $ip -RemoteAddress LocalSubnet -Profile Any | Out-Null
        Write-Ok "Firewall: permitido TCP $BackendPort en $ip"
    }
    # 2. Dominio propio: el DNS del punto de acceso responde con las entradas del archivo hosts
    $kept = @(Get-Content $HostsFile -ErrorAction SilentlyContinue |
        Where-Object { $_ -notmatch "\s$([regex]::Escape($Dominio))(\s|$)" })
    $kept += "$ip`t$Dominio`t# RAG Ambiental (start.ps1)"
    [IO.File]::WriteAllLines($HostsFile, [string[]]$kept, (New-Object Text.ASCIIEncoding))
    Write-Ok "Dominio: $Dominio -> $ip"
    # 3. Que Windows no apague el punto de acceso a los 5 minutos sin dispositivos conectados
    if (-not (Test-Path $IcsSvcRegistry)) { New-Item -Path $IcsSvcRegistry -Force | Out-Null }
    New-ItemProperty -Path $IcsSvcRegistry -Name PeerlessTimeoutEnabled -PropertyType DWord -Value 0 -Force | Out-Null
    try { Restart-Service icssvc -Force -ErrorAction Stop } catch { }
    Write-Ok 'Apagado automático del punto de acceso desactivado'
}

if ($SoloConfigurar) {
    try {
        Write-Step 'Configuración única (administrador)'
        Invoke-Setup (Get-HotspotIp)
        exit 0
    } catch {
        Write-Fail $_.Exception.Message
        Start-Sleep -Seconds 5
        exit 1
    }
}

# ================================================================ procesos
function Stop-ProcessTree([int]$processId) {
    # venv\Scripts\python.exe lanza un proceso hijo: hay que cerrar el árbol completo
    if ($processId -le 0) { return }
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$processId" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-ProcessTree $_.ProcessId }
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
}

function Wait-PortFree([int]$port) {
    for ($i = 0; $i -lt 20; $i++) {
        if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) { return }
        Start-Sleep -Milliseconds 250
    }
}

function Start-Backend([bool]$withLan) {
    $procArgs = @('backend\scripts\serve.py', '--port', "$BackendPort", '--host', '127.0.0.1')
    if ($withLan) { $procArgs += @('--host', $HotspotIp) }
    $p = Start-Process -FilePath $Python -ArgumentList $procArgs -WorkingDirectory $Root -NoNewWindow -PassThru
    $null = $p.Handle  # conserva el handle para poder leer ExitCode
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        if ($p.HasExited) { return $null }
        try {
            Invoke-RestMethod "http://127.0.0.1:$BackendPort/api/health" -TimeoutSec 2 | Out-Null
            return $p
        } catch { Start-Sleep -Milliseconds 500 }
    }
    Stop-ProcessTree $p.Id
    return $null
}

function Start-Frontend {
    $procArgs = @('-m', 'http.server', "$FrontendPort", '--bind', '127.0.0.1', '--directory', 'frontend')
    $p = Start-Process -FilePath $Python -ArgumentList $procArgs -WorkingDirectory $Root -NoNewWindow -PassThru
    $null = $p.Handle
    Start-Sleep -Seconds 1
    if ($p.HasExited) { return $null }
    return $p
}

function Show-Banner([bool]$lan) {
    Write-Host ''
    Write-Host '  ================================================================' -ForegroundColor Green
    Write-Host "   Frontend (administrador):   http://localhost:$FrontendPort"
    Write-Host "   Backend (este equipo):      http://127.0.0.1:$BackendPort      docs: /docs"
    if ($lan) {
        $setup = Get-SetupStatus $HotspotIp
        Write-Host '   Backend para los celulares conectados al punto de acceso:'
        Write-Host "     IP fija:                  http://${HotspotIp}:$BackendPort"
        Write-Host "     Dominio de Windows:       http://$(Get-IcsDomain $HotspotIp):$BackendPort"
        if ($setup.Domain) { Write-Host "     Dominio propio:           http://${Dominio}:$BackendPort" }
        $ap = Get-HotspotCredentials
        if ($ap) { Write-Host "   Red Wi-Fi: $($ap.Ssid)    Contraseña: $($ap.Passphrase)" }
    } else {
        Write-Host '   Backend en la red del punto de acceso: NO disponible' -ForegroundColor Yellow
    }
    Write-Host '   Ctrl+C para detener todo'
    Write-Host '  ================================================================' -ForegroundColor Green
    Write-Host ''
}

# ================================================================ 1. requisitos
Write-Step 'Verificando entorno'
if (-not (Test-Path $Python)) {
    throw "No existe $Python. Crea el entorno: python -m venv venv; venv\Scripts\pip install -r backend\requirements.txt"
}
if (Test-Path (Join-Path $Root 'backend\models\paraphrase-multilingual-MiniLM-L12-v2\config.json')) {
    Write-Ok 'Entorno virtual y modelo de embeddings listos'
} else {
    Write-Warn 'Modelo de embeddings no descargado: la carga de PDFs fallará.'
    Write-Warn 'Ejecuta una vez (con Internet): venv\Scripts\python backend\scripts\download_model.py'
}
foreach ($port in @($BackendPort, $FrontendPort)) {
    $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($busy) {
        $proc = Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue
        throw "El puerto $port ya está en uso por $($proc.ProcessName) (PID $($busy.OwningProcess)). ¿Hay otra ventana de start.bat abierta? Ciérrala o usa -BackendPort / -FrontendPort."
    }
}

# ================================================================ 2. configuración única
$HotspotIp = Get-HotspotIp
$setup = Get-SetupStatus $HotspotIp
if (-not $SinConfigurar -and ($Configurar -or -not ($setup.Firewall -and $setup.Domain -and $setup.NoAutoOff))) {
    Write-Step 'Configuración única: se pedirán permisos de administrador'
    $pending = @()
    if (-not $setup.Firewall) { $pending += 'regla de firewall' }
    if (-not $setup.Domain) { $pending += "dominio $Dominio" }
    if (-not $setup.NoAutoOff) { $pending += 'desactivar apagado automático del punto de acceso' }
    if ($pending) { Write-Ok "Pendiente: $($pending -join ', ')" }
    try {
        $setupArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -SoloConfigurar -BackendPort $BackendPort -Dominio $Dominio"
        $elevated = Start-Process powershell.exe -Verb RunAs -ArgumentList $setupArgs -Wait -PassThru
        if ($elevated.ExitCode -eq 0) { Write-Ok 'Configuración aplicada' } else { Write-Warn 'La configuración no se completó.' }
    } catch {
        Write-Warn 'Permisos de administrador rechazados: se continúa sin la configuración única.'
    }
    $setup = Get-SetupStatus $HotspotIp
}

# ================================================================ 3. punto de acceso
Write-Step 'Punto de acceso móvil'
if (Test-HotspotReady $HotspotIp) {
    Write-Ok "Activo en $HotspotIp"
} elseif ($NoIniciarHotspot) {
    Write-Warn 'Apagado (no se intenta encender por -NoIniciarHotspot).'
} else {
    Write-Ok 'Apagado: encendiendo...'
    if (Start-Hotspot $HotspotIp) { Write-Ok "Activo en $HotspotIp" }
}
$lanReady = Test-HotspotReady $HotspotIp
if (-not $lanReady) { Write-Warn 'El backend solo será accesible desde este equipo hasta que el punto de acceso esté activo.' }
if ($lanReady -and -not $setup.Firewall) { Write-Warn 'Sin regla de firewall: los celulares podrían no conectar.' }

# ================================================================ 4. configuración del frontend
$configJs = "// Generado por start.ps1 (se sobrescribe al arrancar). URL del backend para este equipo.`r`n" +
            "window.APP_CONFIG = { apiBase: `"http://127.0.0.1:$BackendPort/api`" };`r`n"
[IO.File]::WriteAllText((Join-Path $Root 'frontend\js\config.js'), $configJs, (New-Object Text.UTF8Encoding $false))

$env:CORS_ORIGINS = "http://127.0.0.1:$FrontendPort,http://localhost:$FrontendPort"
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONIOENCODING = 'utf-8'

# ================================================================ 5. arranque y vigilancia
$backend = $null
$frontend = $null
try {
    Write-Step 'Iniciando backend'
    $backend = Start-Backend $lanReady
    if (-not $backend -and $lanReady) {
        Write-Warn 'No arrancó en la red del punto de acceso; reintentando solo en este equipo.'
        $lanReady = $false
        Wait-PortFree $BackendPort
        $backend = Start-Backend $false
    }
    if (-not $backend) { throw 'El backend no pudo arrancar (revisa el error arriba).' }
    $backendLan = $lanReady

    Write-Step 'Iniciando frontend'
    $frontend = Start-Frontend
    if (-not $frontend) { throw 'El frontend no pudo arrancar (revisa el error arriba).' }

    Show-Banner $backendLan
    if (-not $NoAbrirNavegador) { Start-Process "http://localhost:$FrontendPort" }

    $nextHotspotTry = Get-Date
    $backendFailures = 0
    while ($true) {
        Start-Sleep -Seconds 3

        # -- punto de acceso
        $lanReady = Test-HotspotReady $HotspotIp
        if (-not $lanReady -and -not $NoIniciarHotspot -and (Get-Date) -ge $nextHotspotTry) {
            Write-Step 'El punto de acceso se apagó: encendiéndolo de nuevo'
            $lanReady = Start-Hotspot $HotspotIp
            $nextHotspotTry = (Get-Date).AddSeconds(30)
        }

        # -- backend: reiniciar si cambió la red o si se cayó
        $reason = $null
        if ($backend.HasExited) { $reason = "El backend se detuvo (código $($backend.ExitCode))" }
        elseif ($lanReady -ne $backendLan) {
            $reason = if ($lanReady) { 'Red del punto de acceso disponible' } else { 'Red del punto de acceso no disponible' }
        }
        if ($reason) {
            Write-Step "$reason`: reiniciando backend"
            if ($backend.Id) { Stop-ProcessTree $backend.Id }
            Wait-PortFree $BackendPort
            $backend = Start-Backend $lanReady
            if (-not $backend -and $lanReady) { $lanReady = $false; Wait-PortFree $BackendPort; $backend = Start-Backend $false }
            if (-not $backend) {
                $backendFailures++
                if ($backendFailures -ge 5) { throw 'El backend falló 5 veces seguidas.' }
                $backend = [pscustomobject]@{ Id = 0; HasExited = $true; ExitCode = 'no arrancó' }
                continue
            }
            $backendFailures = 0
            $backendLan = $lanReady
            Show-Banner $backendLan
        }

        # -- frontend
        if ($frontend.HasExited) {
            Write-Step 'El frontend se detuvo: reiniciando'
            Wait-PortFree $FrontendPort
            $frontend = Start-Frontend
            if (-not $frontend) { throw 'El frontend no pudo reiniciarse.' }
        }
    }
} finally {
    foreach ($p in @($frontend, $backend)) {
        if ($p -and $p.Id) { Stop-ProcessTree $p.Id }
    }
    Write-Host 'Servicios detenidos.'
}
