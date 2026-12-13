$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== Installation de l'Agent PDRC ===" -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python est introuvable. Installe Python 3.11 ou 3.12, puis rouvre PowerShell."
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Fichier .env créé à partir de .env.example. Complète-le si tu veux activer Groq ou les courriels." -ForegroundColor Yellow
}
Write-Host "Installation terminée." -ForegroundColor Green
Write-Host "Active ensuite l'environnement : .\.venv\Scripts\Activate.ps1"
Write-Host "Lance les tests : python -m pytest"
Write-Host "Démarre l'application : streamlit run app.py"
