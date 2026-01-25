# clean_repo.ps1
# Script to clear local repository for a clean start

$ErrorActionPreference = "SilentlyContinue"

$targets = @(
    ".pytest_cache",
    "logs",
    "build",
    "dist"
)

# IMPORTANT: data/, chats/, and memory_faiss/ are NOT removed by default 
# as they contain your agent's long-term memory and user project data.

Write-Host "--- Social Media Agent Repository Cleanup ---" -ForegroundColor Cyan

# 1. Remove specific directories
foreach ($target in $targets) {
    if (Test-Path $target) {
        Write-Host "Removing directory: $target" -ForegroundColor Yellow
        Remove-Item -Path $target -Recurse -Force
    }
}

# 2. Remove recursive __pycache__
Write-Host "Removing all __pycache__ directories..." -ForegroundColor Yellow
Get-ChildItem -Path . -Filter "__pycache__" -Recurse -Directory | Remove-Item -Recurse -Force

# 3. Remove egg-info files
Write-Host "Removing .egg-info directories..." -ForegroundColor Yellow
Get-ChildItem -Path . -Filter "*.egg-info" -Recurse -Directory | Remove-Item -Recurse -Force

# 4. Remove .pyc and .pyo files
Write-Host "Removing compiled Python files (*.pyc, *.pyo)..." -ForegroundColor Yellow
Get-ChildItem -Path . -Include *.pyc, *.pyo -Recurse | Remove-Item -Force

Write-Host "`nCleanup complete! Your environment is now in a clean state." -ForegroundColor Green
Write-Host "Note: Virtual environments (.venv) and .env files were NOT removed." -ForegroundColor Cyan
