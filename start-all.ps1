# Start all 4 AI Tech Consultant services locally on Windows
$root = $PSScriptRoot

Write-Host "Starting Task 1 (Knowledge Brain) on http://127.0.0.1:8001 ..."
Start-Process -FilePath "python" -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8001" -WorkingDirectory "$root\task1-knowledge-brain"

Write-Host "Starting Task 2 (Inbox Agent) on http://127.0.0.1:8002 ..."
Start-Process -FilePath "node" -ArgumentList "node_modules/tsx/dist/cli.mjs","src/server.ts" -WorkingDirectory "$root\task2-inbox-agent"

Write-Host "Starting Task 3 (Meeting to Scope) on http://127.0.0.1:8003 ..."
Start-Process -FilePath "python" -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8003" -WorkingDirectory "$root\task3-meeting-to-scope"

Write-Host "Starting Frontend Dashboard on http://localhost:5173 ..."
Start-Process -FilePath "node" -ArgumentList "node_modules/vite/bin/vite.js","--host","127.0.0.1","--port","5173" -WorkingDirectory "$root\frontend"

Write-Host "All services launched. Open http://127.0.0.1:5173 in your browser."
