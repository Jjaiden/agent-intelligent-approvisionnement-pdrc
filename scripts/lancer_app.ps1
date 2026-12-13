$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) { throw "Environnement .venv absent. Lance scripts\installer_windows.ps1 d'abord." }
. .\.venv\Scripts\Activate.ps1
streamlit run app.py
