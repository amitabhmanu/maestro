# Runs scripts/youtube_topic_search.py until every Topic channel is read, waiting for YouTube's
# quota reset (08:00 UTC, 13:30 IST) whenever the day's cap is reached. Safe to start again after a
# restart: the helper resumes from its ledger. Start detached from the repository folder:
#   Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-File','scripts\youtube_topic_search.ps1'
param([int]$DailyCap = 8000)
$ErrorActionPreference = 'Continue'
$env:PYTHONUTF8 = 1
Set-Location (Split-Path $PSScriptRoot -Parent)
$state = 'C:\Users\Amitabh\projects\maestro\data\gaps\topic'
$log = Join-Path $state 'run.log'
"$(Get-Date -f s) start, pid $PID, cap $DailyCap" | Add-Content $log
while ($true) {
  uv run python scripts/youtube_topic_search.py --daily-cap $DailyCap 2>&1 | ForEach-Object { "$_" } | Out-File -Append -Encoding utf8 $log
  $code = $LASTEXITCODE
  "$(Get-Date -f s) helper exit $code" | Add-Content $log
  if ($code -eq 0) { "$(Get-Date -f s) ALL DONE" | Add-Content $log; break }
  if ($code -ne 3) { Start-Sleep -Seconds 900; continue }  # an error: try again in 15 minutes
  $now = (Get-Date).ToUniversalTime()
  $reset = $now.Date.AddHours(8).AddMinutes(10)
  if ($reset -le $now) { $reset = $reset.AddDays(1) }
  "$(Get-Date -f s) waiting for the quota reset at $($reset.ToLocalTime().ToString('s'))" | Add-Content $log
  # Short naps against the wall clock: one long sleep stops counting while the PC sleeps.
  while ((Get-Date).ToUniversalTime() -lt $reset) { Start-Sleep -Seconds 300 }
}
