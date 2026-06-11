# Deploy script — reads .env and deploys to Cloud Run
# Run:  .\scripts\deploy.ps1

$ErrorActionPreference = "Stop"
$project = $env:GOOGLE_CLOUD_PROJECT
if (-not $project) {
    Write-Error "GOOGLE_CLOUD_PROJECT not set in .env or environment"
    exit 1
}

# Build --set-env-vars from .env
$envVars = @()
Get-Content ".env" | ForEach-Object {
    if ($_ -match "^\s*([^#=]+)=(.*)") {
        $key = $matches[1].Trim()
        $val = $matches[2].Trim().Trim('"')
        $envVars += "$key=$val"
    }
}

# Add MCP_TRANSPORT for Cloud Run (not in .env since it's Cloud Run-specific)
$envVars += "MCP_TRANSPORT=npx"

$envString = $envVars -join ","
Write-Host "Deploying to Cloud Run..."
Write-Host "Project: $project"
Write-Host "Region: us-central1"

gcloud run deploy complyr `
  --source . `
  --region us-central1 `
  --project $project `
  --allow-unauthenticated `
  --timeout 600 `
  --set-env-vars="$envString"
