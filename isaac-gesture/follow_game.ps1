param([switch]$StartGame,[switch]$Resident,[switch]$Check)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$runtime=(Get-Content -LiteralPath '.python-path.txt' -Raw).Trim()
$gui=Join-Path (Split-Path -Parent $runtime) 'pythonw.exe'
if(Test-Path -LiteralPath $gui){$runtime=$gui}
function Find-Isaac {
    Get-Process -Name 'isaac-ng','isaac' -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $_.Path) 'savedatapath.txt'))
    } | Select-Object -First 1
}
function Get-GameLog($Game) {
    $dir=Split-Path -Parent $Game.Path
    $line=Get-Content -LiteralPath (Join-Path $dir 'savedatapath.txt') | Where-Object {$_ -like 'Save Data Path:*'} | Select-Object -First 1
    if($line){return Join-Path ($line.Substring(15).Trim()) 'log.txt'}
}
function Read-Bridge($File,$State) {
    if(!$File -or !(Test-Path -LiteralPath $File)){return}
    $stream=[IO.File]::Open($File,'Open','Read',[IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
    try {
        if($stream.Length -lt $State.pos){$State.pos=0;$State.on=$false;$State.tail=''}
        if($stream.Length -eq $State.pos){return}
        $stream.Position=$State.pos
        $reader=[IO.StreamReader]::new($stream)
        $chunk=$State.tail+$reader.ReadToEnd()
        $State.pos=$stream.Position
        foreach($m in [regex]::Matches($chunk,'ISAAC_GESTURE_BRIDGE_(ON|OFF)')){
            $State.on=($m.Groups[1].Value -eq 'ON')
        }
        $State.tail=$chunk.Substring([Math]::Max(0,$chunk.Length-22))
    } finally {$stream.Dispose()}
}
if($Check){
    $tmp=[IO.Path]::GetTempFileName()
    try {
        $s=@{pos=0;on=$false;tail=''}
        [IO.File]::AppendAllText($tmp,'ISAAC_GESTURE_BRIDGE_ON')
        Read-Bridge $tmp $s
        if(!$s.on){throw 'Failed ON'}
        [IO.File]::AppendAllText($tmp,'ISAAC_GESTURE_BRIDGE_OFF')
        Read-Bridge $tmp $s
        if($s.on){throw 'Failed OFF'}
        Write-Output 'PASS: bridge log activation and unload'
    } finally {Remove-Item -LiteralPath $tmp}
    exit
}
if($StartGame -and !(Find-Isaac)){Start-Process 'steam://rungameid/250900'}
$created=$false
$mutex=[Threading.Mutex]::new($true,'Local\IsaacGestureWatcher',[ref]$created)
if(!$created){exit}
$stop=[Threading.EventWaitHandle]::new($false,'ManualReset','Local\IsaacGestureStop')
$quit=[Threading.EventWaitHandle]::new($false,'ManualReset','Local\IsaacGestureQuitWatcher')
$deadline=[datetime]::Now.AddMinutes(3)
$game=$null
$child=$null
try {
    while(!$quit.WaitOne(0)){
        if(!$game){
            $game=Find-Isaac
            if(!$game){
                if(!$Resident -and [datetime]::Now -gt $deadline){break}
                Start-Sleep -Milliseconds 1000
                continue
            }
            $file=Get-GameLog $game
            $started=$game.StartTime.AddSeconds(-1)
            $state=@{pos=0;on=$false;tail=''}
            $launched=$false
        }
        if($game.HasExited){
            $null=$stop.Set()
            if(!$Resident){break}
            $game=$null
            continue
        }
        try {
            if($file -and (Test-Path -LiteralPath $file) -and (Get-Item -LiteralPath $file).LastWriteTime -ge $started){
                Read-Bridge $file $state
            }
        } catch [IO.IOException] { }
        if(!$state.on){
            $null=$stop.Set()
            $launched=$false
        } elseif(!$launched -and (!$child -or $child.HasExited)){
            $null=$stop.Reset()
            $style=@{}
            if($runtime -ne $gui){$style.WindowStyle='Hidden'}
            $child=Start-Process -FilePath $runtime -ArgumentList @('run.py','--live','--watcher',"$PID") -WorkingDirectory $PSScriptRoot @style -PassThru
            $launched=$true
        }
        Start-Sleep -Milliseconds 350
    }
} finally {
    $null=$stop.Set()
    $stop.Dispose()
    $quit.Dispose()
    $mutex.Dispose()
}
