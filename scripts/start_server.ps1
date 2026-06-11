# Start Complyr server with proper environment
# Run this from PowerShell:  .\scripts\start_server.ps1

$ErrorActionPreference = "Stop"

# Load .env manually so env vars are available to the process
Get-Content ".env" | ForEach-Object {
    if ($_ -match "^\s*([^#=]+)=(.*)") {
        $key = $matches[1].Trim()
        $val = $matches[2].Trim().Trim('"')
        Set-Item -Path "env:$key" -Value $val
    }
}

Write-Host "Starting Complyr server on http://localhost:8080"
Write-Host "Environment:"
Write-Host "  GOOGLE_GENAI_USE_VERTEXAI = $env:GOOGLE_GENAI_USE_VERTEXAI"
Write-Host "  GOOGLE_CLOUD_PROJECT     = $env:GOOGLE_CLOUD_PROJECT"
Write-Host "  MONGODB_URI              = $env:MONGODB_URI"

.\.venv\Scripts\activate.ps1
uvicorn complyr.server:app --host 0.0.0.0 --port 8080
