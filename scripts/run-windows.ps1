# Run FreeSky from the project venv. Extra arguments are passed through.
# Example: powershell -ExecutionPolicy Bypass -File scripts\run-windows.ps1 run --dry-run "open downloads"
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\freesky.exe"
if (-not (Test-Path $exe)) { throw "FreeSky is not installed yet. Run scripts\setup-windows.ps1 first." }
& $exe @args
exit $LASTEXITCODE
