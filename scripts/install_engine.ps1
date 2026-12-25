# Builds EffectCraft's command-line engine from source at the pinned commit, with Saymotion's security updates.
# Usage (PowerShell): .\scripts\install_engine.ps1 [-Dir $HOME\.saymotion\engine] [-WithApp]
param([string]$Dir = "$HOME\.saymotion\engine", [switch]$WithApp)
$ErrorActionPreference = "Stop"
$envFile = Join-Path $PSScriptRoot "engine.env"
$cfg = @{}; Get-Content $envFile | Where-Object { $_ -match '^\s*([A-Z_]+)=(.*)$' } | ForEach-Object { $cfg[$Matches[1]] = $Matches[2].Trim('"') }
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { throw "Install Rust first: https://rustup.rs (1.95 or newer)" }
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$src = Join-Path $Dir "effectcraft"
if (-not (Test-Path (Join-Path $src ".git"))) { git clone --filter=blob:none $cfg.EFFECTCRAFT_REPO $src }
Push-Location $src
git fetch --quiet origin $cfg.EFFECTCRAFT_COMMIT; git checkout --quiet --force $cfg.EFFECTCRAFT_COMMIT
foreach ($c in $cfg.SECURITY_UPDATES.Split(" ")) { cargo update --quiet -p $c }
Write-Host "Building effectcraft-cli (the first build takes a while)..."
cargo build --release -p effectcraft-cli
if ($WithApp) { cargo build --release -p effectcraft }
Pop-Location
Write-Host "`nDone. Engine: $src\target\release\effectcraft-cli.exe"
Write-Host "Saymotion finds it there automatically."
