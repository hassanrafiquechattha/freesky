# FreeSky Windows setup: free/local-first, no API key required.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Voice -Model qwen3-vl:8b-instruct
param(
  [switch]$Voice,
  [string]$Model = "qwen3-vl:8b-instruct",
  [ValidateSet("ollama", "lmstudio")]
  [string]$Local = "ollama"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) { $py = @("py", "-3") } else {
  $python = Get-Command python -ErrorAction SilentlyContinue
  if (-not $python) { throw "Python 3.10+ was not found. Install it from python.org, then run this again." }
  $py = @("python")
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
  & $py[0] $py[1..($py.Length-1)] -m venv .venv
  if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" }
}
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
$extra = if ($Voice) { ".[voice]" } else { "." }
& $venvPython -m pip install -e $extra
if ($LASTEXITCODE -ne 0) { throw "FreeSky install failed" }

& $venvPython -m freesky init --local $Local --model $Model
Write-Host ""
Write-Host "FreeSky is installed in .venv."
if ($Local -eq "ollama") {
  Write-Host "Next: install/start Ollama, then pull the vision model:"
  Write-Host "  ollama pull $Model"
} else {
  Write-Host "Next: start LM Studio's local server and load a vision model."
}
Write-Host "Then check everything:"
Write-Host "  .venv\Scripts\freesky.exe doctor"
Write-Host "Try a safe dry run:"
Write-Host "  .venv\Scripts\freesky.exe run --dry-run `"open the Wi-Fi settings`""
