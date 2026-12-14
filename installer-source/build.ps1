$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$flags=@('/nologo','/target:winexe','/platform:x64','/optimize+','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll')
& $csc @flags /define:REMOVE /out:Uninstall.exe Setup.cs
if($LASTEXITCODE){throw 'uninstaller'}
Copy-Item ../IsaacGesturePortable-test.zip payload.zip -Force
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z=[IO.Compression.ZipFile]::Open((Join-Path $PSScriptRoot 'payload.zip'),'Update')
try{
foreach($file in @('Uninstall.exe','使用说明.txt','../isaac-gesture/isaac_gesture_bridge/main.lua','../isaac-gesture/isaac_gesture_bridge/metadata.xml')){
[IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z,(Resolve-Path $file).Path,[IO.Path]::GetFileName($file)) | Out-Null
}
}finally{$z.Dispose()}
& $csc @flags /resource:payload.zip,payload /out:../IsaacGesture_Setup.exe Setup.cs
if($LASTEXITCODE){throw 'installer'}
(Get-FileHash ../IsaacGesture_Setup.exe).Hash | Set-Content ../SHA256.txt -Encoding ASCII
