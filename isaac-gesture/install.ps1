param([string]$PythonPath = '')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$candidates = @()
if ($PythonPath) { $candidates += $PythonPath }
if (Test-Path -LiteralPath '.python-path.txt') {
    $candidates += (Get-Content -LiteralPath '.python-path.txt' -Raw).Trim()
}
if (Get-Command py -ErrorAction SilentlyContinue) {
    $candidates += (& py -0p 2>$null | ForEach-Object { if ($_ -match '([A-Za-z]:\\.*python.exe)\s*$') { $matches[1] } })
}
if (Get-Command python -ErrorAction SilentlyContinue) { $candidates += (Get-Command python).Source }
$candidates += @(Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe", 'C:\Python*\python.exe' -ErrorAction SilentlyContinue | ForEach-Object FullName)
$chosen = $null
foreach ($candidate in ($candidates | Select-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
    & $candidate -c 'import sys,struct; sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,12) and struct.calcsize("P")==8))' 2>$null
    if ($LASTEXITCODE -eq 0) { $chosen = $candidate; break }
}
if (-not $chosen) {
    throw 'No compatible existing Python found. Run: powershell -ExecutionPolicy Bypass -File install.ps1 -PythonPath "C:\path\python.exe" (Python 3.10-3.12 x64). This installer never downloads Python.'
}
Write-Host "Using existing Python: $chosen"
& $chosen -m pip --version
if ($LASTEXITCODE -ne 0) { throw 'The selected Python needs pip. Select an existing Python with pip.' }
& $chosen -m pip install --target '.deps' --upgrade -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check network/proxy, then run install.bat again.' }
& $chosen download_model.py
if ($LASTEXITCODE -ne 0) { throw 'Model check/download failed.' }
Set-Content -LiteralPath '.python-path.txt' -Value $chosen -Encoding UTF8
& $chosen run.py --tests
if ($LASTEXITCODE -ne 0) { throw 'Core tests failed.' }
& $chosen run.py --check
if ($LASTEXITCODE -ne 0) { throw 'Model inference check failed.' }
Write-Host 'Installation verified. Start with start_debug.bat, then start_game.bat.'
