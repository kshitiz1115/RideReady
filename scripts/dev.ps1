param(
  [ValidateSet('frontend', 'backend', 'services')]
  [string]$Target = 'frontend'
)

switch ($Target) {
  'frontend' { Push-Location (Join-Path $PSScriptRoot '..\frontend'); npm run dev }
  'backend' { Push-Location (Join-Path $PSScriptRoot '..\backend'); uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 }
  'services' { Push-Location (Join-Path $PSScriptRoot '..'); docker compose up -d postgres redis }
}
if ($?) { Pop-Location }
