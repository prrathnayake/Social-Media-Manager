# hard_reset.ps1
# DANGER: This script completely wipes all application data (Memory, Projects, Logs).
# Use this ONLY if you want to start as a brand-new application.

$ErrorActionPreference = "SilentlyContinue"

Write-Host "`n!!! WARNING: TOTAL DATA RESET !!!" -ForegroundColor Red
Write-Host "This will permanently delete:" -ForegroundColor Yellow
Write-Host " - All Project Data (Memory, Research, RAG)"
Write-Host " - All Conversation History"
Write-Host " - All Audit Logs and LLM Gateway Logs"
Write-Host " - All Test Caches and Temp Files"
Write-Host "`nYour .env and Virtual Environment (venv) will be preserved." -ForegroundColor Cyan

$choice = Read-Host "`nAre you ABSOLUTELY sure you want to proceed? (Type 'RESET' to confirm)"

if ($choice -ne "RESET") {
    Write-Host "`nReset aborted. No files were deleted." -ForegroundColor Green
    exit
}

$targets = @(
    "data",
    "chats",
    "logs",
    "memory_faiss",
    ".pytest_cache",
    "build",
    "dist"
)

Write-Host "`nStarting Hard Reset..." -ForegroundColor Red

foreach ($target in $targets) {
    if (Test-Path $target) {
        Write-Host "Deleting: $target" -ForegroundColor Yellow
        Remove-Item -Path $target -Recurse -Force
    }
}

# Recursive pycache purge
Get-ChildItem -Path . -Filter "__pycache__" -Recurse -Directory | Remove-Item -Recurse -Force
Get-ChildItem -Path . -Filter "*.egg-info" -Recurse -Directory | Remove-Item -Recurse -Force
Get-ChildItem -Path . -Include *.pyc, *.pyo -Recurse | Remove-Item -Force

Write-Host "`nSUCCESS: The application has been hard-reset." -ForegroundColor Green
Write-Host "The next time you run 'agent.py', it will be a completely fresh instance." -ForegroundColor White
