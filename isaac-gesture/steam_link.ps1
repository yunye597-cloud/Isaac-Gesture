param([switch]$Remove)
$ErrorActionPreference='Stop'
$path=Join-Path ([Environment]::GetFolderPath('Startup')) 'Isaac Gesture Bridge.lnk'
if($Remove){
    if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}
    try {
        $evt=[Threading.EventWaitHandle]::OpenExisting('Local\IsaacGestureQuitWatcher')
        $null=$evt.Set()
        $evt.Dispose()
    } catch [Threading.WaitHandleCannotBeOpenedException] {}
    exit
}
$watch=Join-Path $PSScriptRoot 'follow_game.ps1'
$exe=Join-Path $PSHOME 'powershell.exe'
$arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+$watch+'" -Resident'
$link=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
$link.TargetPath=$exe
$link.Arguments=$arguments
$link.WorkingDirectory=$PSScriptRoot
$link.Description='Isaac Gesture Bridge - wait for game and enabled mod'
$link.WindowStyle=7
$link.Save()
Start-Process -FilePath $exe -ArgumentList $arguments -WindowStyle Hidden
