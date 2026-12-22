$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .pg/PG_VERSION)) {
    if (Test-Path .env) { throw 'Existing .env detected. Use the configured database or move .env before initialization.' }
    $password = & .venv/Scripts/python -c 'import secrets; print(secrets.token_hex(32))'
    if (!$password) { throw 'Create the Python virtual environment first.' }
    $password | Set-Content -Encoding ascii .env
    initdb -D .pg -U twiggy --encoding=UTF8 --locale=C --auth=scram-sha-256 --pwfile=.env
    if ($LASTEXITCODE) { throw 'Could not initialize the local database.' }
    "DATABASE_URL=postgresql://twiggy:$password@127.0.0.1:55439/postgres" | Set-Content -Encoding ascii .env
}
pg_ctl -D .pg status
if ($LASTEXITCODE) { pg_ctl -D .pg -l postgres.log -o "-h 127.0.0.1 -p 55439" -w start }
