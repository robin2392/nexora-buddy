<#
.SYNOPSIS
  Starts the local llama.cpp server for Nexora Buddy (foreground; Ctrl+C stops it).

.DESCRIPTION
  Settings come from environment variables, then from the project's .env file, then from the defaults below.
  Relative paths are resolved against the project root, so nothing here is machine specific.

    LLAMA_SERVER_EXE   llama-server.exe          (default ./LocalAI/llamma.cpp/llama-server.exe)
    LLAMA_MODEL_PATH   GGUF model                (default ./LocalAI/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf)
    LLM_MODEL          model alias served        (default gemma-4-e4b; hides the file path from clients)
    LLAMA_HOST         bind address              (default 127.0.0.1 - keep it on loopback)
    LLAMA_PORT         port                      (default 8081; 8080 is often used by hand-started servers)
    LLAMA_CTX          TOTAL context in tokens   (default 8192; each slot gets LLAMA_CTX / LLAMA_PARALLEL)
    LLAMA_PARALLEL     concurrent slots          (default 2)
    LLAMA_THREADS      CPU threads               (default: let llama.cpp choose)
    LLAMA_REASONING    on|off|auto               (default off: Gemma 4 otherwise spends tokens "thinking")

.PARAMETER CheckOnly
  Validate the configuration and print the command without starting the server.
#>
[CmdletBinding()]
param([switch]$CheckOnly)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

function Read-DotEnv([string]$Path) {
    $map = @{}
    if (Test-Path $Path) {
        foreach ($line in Get-Content $Path) {
            if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
                $value = $Matches[2]
                if ($value -match '^"(.*)"$' -or $value -match "^'(.*)'$") { $value = $Matches[1] }
                else { $value = ($value -replace '\s+#.*$', '').Trim() }
                $map[$Matches[1]] = $value
            }
        }
    }
    return $map
}

$DotEnv = Read-DotEnv (Join-Path $Root ".env")
function Get-Setting([string]$Name, [string]$Default) {
    $fromEnv = [Environment]::GetEnvironmentVariable($Name)
    if ($fromEnv) { return $fromEnv }
    if ($DotEnv.ContainsKey($Name) -and $DotEnv[$Name]) { return $DotEnv[$Name] }
    return $Default
}
function Resolve-ProjectPath([string]$Path) {
    if ([IO.Path]::IsPathRooted($Path)) { return $Path }
    return [IO.Path]::GetFullPath((Join-Path $Root $Path))
}
function Fail([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

$exe      = Resolve-ProjectPath (Get-Setting "LLAMA_SERVER_EXE" "./LocalAI/llamma.cpp/llama-server.exe")
$model    = Resolve-ProjectPath (Get-Setting "LLAMA_MODEL_PATH" "./LocalAI/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
$alias    = Get-Setting "LLM_MODEL" "gemma-4-e4b"
$hostAddr = Get-Setting "LLAMA_HOST" "127.0.0.1"
$port     = Get-Setting "LLAMA_PORT" "8081"
$ctx      = Get-Setting "LLAMA_CTX" "8192"
$parallel = Get-Setting "LLAMA_PARALLEL" "2"
$threads  = Get-Setting "LLAMA_THREADS" ""
$reason   = Get-Setting "LLAMA_REASONING" "off"

if (-not (Test-Path $exe -PathType Leaf)) {
    Fail "llama-server not found at '$exe'. Set LLAMA_SERVER_EXE (in the environment or .env) to your llama-server executable."
}
if (-not (Test-Path $model -PathType Leaf)) {
    Fail "Model file not found at '$model'. Set LLAMA_MODEL_PATH to your GGUF file."
}
if ($port -notmatch '^\d{2,5}$' -or [int]$port -lt 1 -or [int]$port -gt 65535) { Fail "LLAMA_PORT '$port' is not a valid port." }
foreach ($pair in @(@("LLAMA_CTX", $ctx), @("LLAMA_PARALLEL", $parallel))) {
    if ($pair[1] -notmatch '^\d+$' -or [int]$pair[1] -lt 1) { Fail "$($pair[0]) '$($pair[1])' must be a positive integer." }
}
if ($reason -notin @("on", "off", "auto")) { Fail "LLAMA_REASONING must be on, off or auto (got '$reason')." }
if ($hostAddr -ne "127.0.0.1" -and $hostAddr -ne "localhost" -and $hostAddr -ne "::1") {
    Write-Host "WARNING: LLAMA_HOST=$hostAddr exposes the model server beyond this machine and it has no authentication." -ForegroundColor Yellow
}

$busy = Get-NetTCPConnection -State Listen -LocalPort ([int]$port) -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busy) {
    $owner = (Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    Fail "Port $port is already in use by '$owner' (PID $($busy.OwningProcess)). Use another LLAMA_PORT or stop that process; if it is already a llama-server you can point LLM_BASE_URL at it instead."
}

$perSlot = [math]::Floor([int]$ctx / [int]$parallel)
$serverArgs = @("-m", $model, "--alias", $alias, "--host", $hostAddr, "--port", $port,
                "-c", $ctx, "-np", $parallel, "--jinja", "--offline", "--reasoning", $reason)
if ($reason -eq "off") { $serverArgs += @("--reasoning-budget", "0") }   # hard stop; --reasoning off alone is not always enough
if ($threads) { $serverArgs += @("-t", $threads) }

Write-Host "Nexora Buddy - local LLM server"
Write-Host "  executable : $exe"
Write-Host "  model      : $(Split-Path -Leaf $model)  (alias '$alias')"
Write-Host "  listen     : http://${hostAddr}:${port}/v1   offline mode, reasoning=$reason"
Write-Host "  context    : $ctx tokens total, $parallel slots => $perSlot tokens per request"

if ($CheckOnly) { Write-Host "Configuration OK (-CheckOnly: not starting the server)."; exit 0 }

Write-Host "Starting... (Ctrl+C to stop). Ready when http://${hostAddr}:${port}/health reports ok."
& $exe @serverArgs
exit $LASTEXITCODE
