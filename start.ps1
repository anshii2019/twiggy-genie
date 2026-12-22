$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Python dependency installation failed.' }
}
if (Test-Path .pg/PG_VERSION) { & ./local-postgres.ps1 }
if (!(Test-Path out/index.html)) {
    npm.cmd ci
    if ($LASTEXITCODE) { throw 'Node dependency installation failed.' }
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'Next.js build failed.' }
}
.venv/Scripts/python -m uvicorn main:app --port 8000 --no-access-log
