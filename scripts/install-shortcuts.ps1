# Makes the teldown and teldownweb commands available from Win+R and any terminal.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$bin = Join-Path $root 'bin'

Write-Host ''
Write-Host 'Telegram Media Extractor: installing shortcuts'
Write-Host "Project folder: $root"
Write-Host ''

# 1. Put the bin folder on the user's PATH (Win+R and terminals look there).
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$parts = @($userPath -split ';' | Where-Object { $_ })
$stale = @($parts | Where-Object { $_ -ne $bin -and (Test-Path (Join-Path $_ 'teldown.cmd')) -and ((Get-Content (Join-Path $_ 'teldown.cmd') -Raw) -match 'telegram_downloader') })
$parts = @($parts | Where-Object { $stale -notcontains $_ })
if ($parts -notcontains $bin) { $parts += $bin }
[Environment]::SetEnvironmentVariable('Path', ($parts -join ';'), 'User')
foreach ($s in $stale) { Write-Host "Removed an older copy from PATH: $s" }
Write-Host "Added to your PATH: $bin"

# 2. Older launchers in the home folder win over PATH in Win+R; keep them as backups.
foreach ($name in 'teldown', 'teldownweb') {
  foreach ($ext in '.bat', '.cmd') {
    $old = Join-Path $env:USERPROFILE ($name + $ext)
    if (Test-Path $old) {
      $backup = "$old.bak"
      if (Test-Path $backup) { Remove-Item $backup -Force }
      Rename-Item $old ($name + $ext + '.bak')
      Write-Host "Kept your old launcher as a backup: $backup"
    }
  }
}

# 3. Prepare the Python environment now, so the first start is quick.
Push-Location $root
try {
  cmd /c "call scripts\prepare.cmd"
  if ($LASTEXITCODE -ne 0) { throw 'Setup of the Python environment failed (see above).' }
} finally { Pop-Location }

Write-Host ''
Write-Host 'Done. Press Win+R and type:'
Write-Host '  teldown      to download in a terminal window'
Write-Host '  teldownweb   to open the app in your browser'
Write-Host ''
Write-Host 'If Win+R says it cannot find them, sign out of Windows and back in once.'
