# Start the backend and frontend dev servers (two windows).
# Frontend: http://localhost:5173 (proxies /api to the backend). Backend: http://127.0.0.1:8000
$root = Split-Path $PSScriptRoot -Parent
$node = 'E:\nocodb-mysql\nodejs.22.22.2_LTS'
if ((Get-Command npm.cmd -ErrorAction SilentlyContinue) -eq $null -and (Test-Path $node)) {
    $env:PATH = "$node;$env:PATH"
}

Start-Process powershell -ArgumentList '-NoExit', '-Command', `
    "Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn mltp.main:app --reload --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', `
    "`$env:PATH='$env:PATH'; Set-Location '$root\frontend'; npm.cmd run dev"
