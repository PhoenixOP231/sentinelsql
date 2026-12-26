param(
    [string]$OutDir = "d:\text to sql with guardrails\dist-hf-space"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$HfReadme = Join-Path $RepoRoot "deploy\huggingface\README.md"

if (Test-Path $OutDir) {
    Remove-Item -Recurse -Force $OutDir
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

# Copy strictly runtime backend files (no .env, .venv, data/, *.db, tests, caches)
Copy-Item -Recurse -Force (Join-Path $BackendDir "app") (Join-Path $OutDir "app")
Get-ChildItem -Path (Join-Path $OutDir "app") -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Get-ChildItem -Path (Join-Path $OutDir "app") -Recurse -File -Filter "*.pyc" | Remove-Item -Force

Copy-Item -Force (Join-Path $BackendDir "pyproject.toml") (Join-Path $OutDir "pyproject.toml")
if (Test-Path (Join-Path $BackendDir "requirements.txt")) {
    Copy-Item -Force (Join-Path $BackendDir "requirements.txt") (Join-Path $OutDir "requirements.txt")
}
Copy-Item -Force (Join-Path $BackendDir "Dockerfile.huggingface") (Join-Path $OutDir "Dockerfile")
Copy-Item -Force (Join-Path $BackendDir ".dockerignore") (Join-Path $OutDir ".dockerignore")
Copy-Item -Force $HfReadme (Join-Path $OutDir "README.md")

Write-Output "Prepared clean Hugging Face Space bundle at: $OutDir"
Get-ChildItem $OutDir | Select-Object Name, Length
