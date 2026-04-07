# Start all backend servers. Press Ctrl-C to stop.

$ErrorActionPreference = "Stop"

$backendDir = Join-Path $PSScriptRoot "backend"
Set-Location $backendDir
$voiceAgentDir = Join-Path $backendDir "feature\voice-agent"

$procs = New-Object System.Collections.Generic.List[System.Diagnostics.Process]
$stopping = $false

function Stop-Servers {
  if ($script:stopping) { return }
  $script:stopping = $true

  Write-Host "Stopping servers..."

  foreach ($p in $script:procs) {
    try {
      if ($null -ne $p -and -not $p.HasExited) {
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
      }
    } catch {
      # Best-effort shutdown.
    }
  }
}

$cancelHandler = [System.ConsoleCancelEventHandler]{
  param($sender, $e)
  $e.Cancel = $true
  Stop-Servers
}

[Console]::add_CancelKeyPress($cancelHandler)

try {
  $procs.Add((Start-Process -FilePath "python" -ArgumentList @("-m","app") -NoNewWindow -PassThru))
  $procs.Add((Start-Process -FilePath "python" -ArgumentList @("-m","main_server") -NoNewWindow -PassThru))
  $procs.Add((Start-Process -FilePath "python" -ArgumentList @("-m","finance_agent_server") -NoNewWindow -PassThru))
  $procs.Add((Start-Process -FilePath "python" -ArgumentList @("server.py") -WorkingDirectory $voiceAgentDir -NoNewWindow -PassThru))

  Wait-Process -Id ($procs | ForEach-Object { $_.Id })
}
finally {
  Stop-Servers
  [Console]::remove_CancelKeyPress($cancelHandler)
}

