<#
.SYNOPSIS
  Lance SmartMall, le jumeau numérique réseau : vérifie l'environnement, démarre le serveur local, ouvre le navigateur.

.DESCRIPTION
  Un seul serveur (scripts/smartmall_server.py) sert le viewer, le rejeu et, si la VM répond, le direct.
  Connexion à la VM : variables SMARTMALL_VM et SMARTMALL_VM_CLE, ou fichier local non suivi smartmall.local.json
  (modèle : smartmall.example.json). Python : SMARTMALL_PYTHON, "python" de smartmall.local.json, sinon .venv du projet
  (requirements-models.txt : les versions du modèle figé), sinon python du PATH.
  Journal du serveur : .smartmall\serveur.log (non suivi).

.EXAMPLE
  .\smartmall.ps1                  # direct si la VM répond, sinon rejeu
.EXAMPLE
  .\smartmall.ps1 -Regie           # direct avec la régie opérateur
.EXAMPLE
  .\smartmall.ps1 -Mode rejeu      # rejeu seul, sans VM
.EXAMPLE
  .\smartmall.ps1 -Etat            # état du serveur et de la session
.EXAMPLE
  .\smartmall.ps1 -Arreter         # arrête proprement la session de la VM, puis le serveur
#>
[CmdletBinding()]
param(
  [ValidateSet('auto', 'direct', 'rejeu')][string]$Mode = 'auto',
  [switch]$Regie,
  [int]$Port = 8767,
  [switch]$SansNavigateur,
  [switch]$Etat,
  [switch]$Arreter
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$StateDir = Join-Path $Root '.smartmall'
$StateFile = Join-Path $StateDir 'serveur.json'

function Say([string]$t) { Write-Host "  $t" }
function Ok([string]$t) { Write-Host "  [ok] $t" -ForegroundColor Green }
function Warn([string]$t) { Write-Host "  [!] $t" -ForegroundColor Yellow }
function Fail([string]$t, [int]$code = 1) { Write-Host "  [x] $t" -ForegroundColor Red; exit $code }

# ---------------------------------------------------------------- configuration
$cfg = @{}
$cfgFile = Join-Path $Root 'smartmall.local.json'
if (Test-Path $cfgFile) {
  try { (Get-Content $cfgFile -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $cfg[$_.Name] = $_.Value } }
  catch { Fail "smartmall.local.json illisible : $($_.Exception.Message)" }
}
function Pick($envName, $key) { $v = [Environment]::GetEnvironmentVariable($envName); if ($v) { $v } elseif ($cfg[$key]) { [string]$cfg[$key] } else { $null } }
$Vm = Pick 'SMARTMALL_VM' 'vm'
$Key = Pick 'SMARTMALL_VM_CLE' 'cle'
$Py = Pick 'SMARTMALL_PYTHON' 'python'
if (-not $Py) { $v = Join-Path $Root '.venv\Scripts\python.exe'; if (Test-Path $v) { $Py = $v } }
if (-not $Py) { $c = Get-Command python -ErrorAction SilentlyContinue; if ($c) { $Py = $c.Source } }

function Get-Session([int]$p) {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://127.0.0.1:$p/api/session"
    $bytes = $r.RawContentStream.ToArray()
    return ([Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json)
  } catch { return $null }
}
function Test-Port([int]$p) {
  $c = New-Object Net.Sockets.TcpClient
  try { $c.Connect('127.0.0.1', $p); return $true } catch { return $false } finally { $c.Close() }
}
function Read-State { if (Test-Path $StateFile) { try { return (Get-Content $StateFile -Raw | ConvertFrom-Json) } catch { } } return $null }
# Native programs (python, ssh) write to stderr on ordinary failures: under 'Stop', Windows PowerShell 5.1 would turn that
# into a terminating error. Run them with 'Continue', keep their output, return their exit code.
function Invoke-Native([scriptblock]$Block, [ref]$Output) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $o = & $Block 2>&1 | ForEach-Object { "$_" }; if ($Output) { $Output.Value = $o } } finally { $ErrorActionPreference = $old }
  return $LASTEXITCODE
}
function Ssh-Args { $a = @('-o', 'BatchMode=yes', '-o', 'ConnectTimeout=6'); if ($Key) { $a += @('-i', $Key) }; return $a + @($Vm) }

# ---------------------------------------------------------------- -Etat
if ($Etat) {
  $s = Read-State
  $p = if ($s) { [int]$s.port } else { $Port }
  $x = Get-Session $p
  if (-not $x) { Say "Aucun serveur SmartMall sur le port $p."; exit 0 }
  Say "Serveur SmartMall : http://127.0.0.1:$p/"
  Say "Session : $($x.texte)$(if ($x.message) { ' - ' + $x.message })"
  Say "Régie opérateur : $(if ($x.regie) { 'active' } else { 'non' })"
  exit 0
}

# ---------------------------------------------------------------- -Arreter
if ($Arreter) {
  $s = Read-State
  if (-not $s) { Say 'Aucun serveur lancé par ce script.'; exit 0 }
  $x = Get-Session ([int]$s.port)
  if ($x -and $x.vm -and $x.phase -notin @('arretee', 'sans_vm', 'vm_indisponible', 'connexion', 'echec')) {
    Say 'Arrêt de la session de la VM (fin de la fenêtre en cours, démontage du réseau émulé)...'
    $rc = Invoke-Native { & $Py -X utf8 (Join-Path $Root 'scripts\live_server_7_2.py') --vm $Vm --cle $Key commande arreter }
    if ($rc -ne 0) { Warn "la commande d'arrêt a échoué (code $rc) ; le collecteur tourne peut-être encore" }
    else {
      $sa = Ssh-Args
      $gone = $false
      for ($i = 0; $i -lt 50; $i++) {
        if ((Invoke-Native { & ssh @sa "pgrep -f '[l]ive_vm_7_2.py marche'" }) -eq 1) { $gone = $true; break }
        Start-Sleep -Seconds 3
      }
      if ($gone) {
        $left = $null; [void](Invoke-Native { & ssh @sa 'echo $(ip netns list | wc -l) $(sudo -n ovs-vsctl list-br 2>/dev/null | wc -l)' } ([ref]$left))
        Ok "collecteur arrêté ; namespaces et bridges restants : $left"
      } else { Warn "le collecteur tourne encore après 150 s" }
    }
  }
  $proc = Get-Process -Id ([int]$s.pid) -ErrorAction SilentlyContinue
  if ($proc) { Stop-Process -Id $proc.Id -Force; Ok "serveur arrêté (processus $($proc.Id))" } else { Say 'Le serveur était déjà arrêté.' }
  Remove-Item $StateFile -ErrorAction SilentlyContinue
  exit 0
}

# ---------------------------------------------------------------- checks
Write-Host 'SmartMall · lancement'
if (-not $Py) { Fail 'Python introuvable : définir SMARTMALL_PYTHON ou "python" dans smartmall.local.json.' }
if ((Invoke-Native { & $Py -c "import sys; assert sys.version_info >= (3, 10), sys.version; import numpy, sklearn, joblib" }) -ne 0) { Fail "Python $Py : version 3.10 ou plus avec numpy, scikit-learn et joblib requise." }
Ok "Python : $Py"
# the frozen artefacts were serialised with the versions of their manifest: say so when they differ (never hidden)
$ver = $null
[void](Invoke-Native { & $Py -c "import json, sys, numpy, sklearn, joblib; m = json.load(open(r'$Root\data\results\enterprise_6_3\fige\manifeste.json', encoding='utf-8'))['versions']; h = {'python': sys.version.split()[0], 'numpy': numpy.__version__, 'scikit-learn': sklearn.__version__, 'joblib': joblib.__version__}; print(' ; '.join(k + ' ' + h[k] + ' au lieu de ' + m[k] for k in m if h[k] != m[k]))" } ([ref]$ver))
if ($ver) { Warn "versions différentes du modèle figé : $ver (voir requirements-models.txt)" } else { Ok 'versions du modèle figé (Python, numpy, scikit-learn, joblib)' }

# a SmartMall server already running is reused; another program on the port moves us to the next free one
$running = Get-Session $Port
if ($running) {
  Ok "serveur SmartMall déjà actif sur le port $Port ($($running.texte)) : réutilisé"
  if ($Regie -and -not $running.regie) { Warn 'il tourne sans régie : .\smartmall.ps1 -Arreter puis relancer avec -Regie' }
  if (-not $SansNavigateur) { Start-Process "http://127.0.0.1:$Port/#vue=3d$(if ($running.vm) { '&direct=1' })" }
  exit 0
}
if (Test-Port $Port) {
  $free = ($Port + 1)..($Port + 20) | Where-Object { -not (Test-Port $_) } | Select-Object -First 1
  if (-not $free) { Fail "port $Port occupé par un autre programme, et aucun port libre jusqu'à $($Port + 20)." }
  Warn "port $Port occupé par un autre programme : port $free utilisé"
  $Port = $free
}

# direct or replay
$direct = $false
if ($Mode -ne 'rejeu') {
  if (-not $Vm) {
    if ($Mode -eq 'direct') { Fail 'aucune VM configurée (SMARTMALL_VM ou smartmall.local.json).' }
    Warn 'aucune VM configurée : rejeu seul'
  } elseif (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
    if ($Mode -eq 'direct') { Fail 'client ssh introuvable.' }
    Warn 'client ssh introuvable : rejeu seul'
  } elseif ($Key -and -not (Test-Path $Key)) {
    Fail "clé SSH introuvable : $Key"
  } else {
    $sa = Ssh-Args
    $why = $null
    if ((Invoke-Native { & ssh @sa true } ([ref]$why)) -eq 0) { $direct = $true; Ok "VM joignable : $Vm" }
    elseif ($Mode -eq 'direct') { $direct = $true; Warn "VM injoignable pour l'instant ($($why | Select-Object -Last 1)) : le serveur réessaiera toutes les 5 s" }
    else { Warn "VM injoignable ($($why | Select-Object -Last 1)) : rejeu seul (relancer quand la VM répond)" }
  }
}
if ($Regie -and -not $direct) { Warn 'régie opérateur indisponible sans le direct' }

# ---------------------------------------------------------------- start
New-Item -ItemType Directory -Force $StateDir | Out-Null
$log = Join-Path $StateDir 'serveur.log'
$err = Join-Path $StateDir 'serveur.err.log'
$argv = @('-X', 'utf8', '-u', (Join-Path $Root 'scripts\smartmall_server.py'), '--port', "$Port", '--quiet')
if ($direct) { $argv += @('--vm', $Vm); if ($Key) { $argv += @('--cle', $Key) }; if ($Regie) { $argv += '--regie' } } else { $argv += '--rejeu' }
$quoted = $argv | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }
$p = Start-Process -FilePath $Py -ArgumentList $quoted -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput $log -RedirectStandardError $err
$ready = $null
for ($i = 0; $i -lt 120 -and -not $ready; $i++) {
  if ($p.HasExited) {
    Write-Host ''
    Get-Content $err -Tail 15 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "    $_" }
    Fail "le serveur s'est arrêté au démarrage (code $($p.ExitCode)). Journal : $err"
  }
  Start-Sleep -Milliseconds 500
  $ready = Get-Session $Port
}
if (-not $ready) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Fail "le serveur ne répond pas après 60 s. Journal : $err" }
[ordered]@{ pid = $p.Id; port = $Port; mode = $(if ($direct) { 'direct' } else { 'rejeu' }); regie = [bool]($Regie -and $direct); debut = (Get-Date).ToString('s') } |
  ConvertTo-Json | Set-Content -Path $StateFile -Encoding UTF8
$url = "http://127.0.0.1:$Port/#vue=3d$(if ($direct) { '&direct=1' })"
Ok "serveur prêt (processus $($p.Id)) : $($ready.texte)"
Say "Viewer : $url"
Say "État : .\smartmall.ps1 -Etat    Arrêt : .\smartmall.ps1 -Arreter    Journal : $log"
if (-not $SansNavigateur) { Start-Process $url }
