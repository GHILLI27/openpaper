# Push this folder to github.com/GHILLI27/openpaper
# First create the empty repo "openpaper" on https://github.com/new
Set-Location $PSScriptRoot
if (-not (Test-Path ".git")) { git init | Out-Null }
git add -A
git commit -m "OpenPaper: open access research grant" | Out-Null
git branch -M main
git remote remove origin 2>$null
git remote add origin https://github.com/GHILLI27/openpaper.git
git push -u origin main
if ($LASTEXITCODE -eq 0) {
  Write-Host "DONE: https://github.com/GHILLI27/openpaper" -ForegroundColor Green
} else {
  Write-Host "PUSH FAILED. Send a screenshot of this window." -ForegroundColor Red
}
