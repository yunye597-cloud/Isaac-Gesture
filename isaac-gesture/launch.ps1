param([switch]$Live, [switch]$Tests, [switch]$ControlsOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.python-path.txt')) { throw 'Run install.bat first.' }
$runtime = (Get-Content -LiteralPath '.python-path.txt' -Raw).Trim()
if (-not (Test-Path -LiteralPath $runtime)) { throw 'Python path changed. Run install.bat again.' }
$options = @()
if ($Live) { $options += '--live' }
if ($Tests) { $options += '--tests' }
if ($ControlsOnly) { $options += '--controls-only' }
if (-not $Tests) {
    $windowed = Join-Path (Split-Path -Parent $runtime) 'pythonw.exe'
    $arguments = @('run.py') + $options
    if (Test-Path -LiteralPath $windowed) {
        Start-Process -FilePath $windowed -WorkingDirectory $PSScriptRoot -ArgumentList $arguments
    } else {
        Start-Process -FilePath $runtime -WorkingDirectory $PSScriptRoot -ArgumentList $arguments -WindowStyle Hidden
    }
    exit 0
}
& $runtime run.py @options
exit $LASTEXITCODE
