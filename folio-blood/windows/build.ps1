param(
    [string]$Sdk,
    [string]$Destination = "$PSScriptRoot\..\Folio.exe"
)
$ErrorActionPreference='Stop'
if (!$Sdk) {
    $Sdk = Join-Path $env:TEMP ('folio-sdk-' + [guid]::NewGuid())
    $url='https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3405.78/microsoft.web.webview2.1.0.3405.78.nupkg'
    Invoke-WebRequest $url -OutFile "$Sdk.zip"
    if ((Get-FileHash "$Sdk.zip").Hash -ne 'D035807B2AABA871E8C014759626F566E96934E6CE6F0587056EE81D5228C373') { throw 'SDK digest mismatch' }
    Expand-Archive "$Sdk.zip" $Sdk
}
$Sdk=(Resolve-Path $Sdk).Path
$lib="$Sdk\lib\net462"
$cs="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
Add-Type -AssemblyName System.Drawing
$bmp = [Drawing.Bitmap]::new(64,64)
$graphics = [Drawing.Graphics]::FromImage($bmp)
$graphics.Clear([Drawing.Color]::FromArgb(18,53,54))
$graphics.SmoothingMode = 'AntiAlias'
$ink=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(255,192,128))
$graphics.FillPolygon($ink,[Drawing.Point[]]@('8,14','29,21','29,55','8,47'))
$graphics.FillPolygon($ink,[Drawing.Point[]]@('34,21','56,14','56,47','34,55'))
$ico = [Drawing.Icon]::FromHandle($bmp.GetHicon())
$iconFile=Join-Path $env:TEMP ('folio-'+[guid]::NewGuid()+'.ico')
$stream=[IO.File]::Create($iconFile)
$ico.Save($stream)
$stream.Dispose()
$ico.Dispose()
$graphics.Dispose()
$ink.Dispose()
$bmp.Dispose()
$argsList=@('/nologo','/target:winexe','/platform:x64','/optimize+',"/out:$Destination","/win32icon:$iconFile",
    "/resource:$PSScriptRoot\..\Folio.html,Folio.html","/resource:$Sdk\runtimes\win-x64\native\WebView2Loader.dll,WebView2Loader.dll")
foreach ($name in 'Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll') {
    $argsList+="/reference:$lib\$name"
    $argsList+="/resource:$lib\$name,$name"
}
foreach ($notice in Get-ChildItem "$PSScriptRoot\..\licenses\*.txt") {
    $argsList+="/resource:$($notice.FullName),$($notice.Name)"
}
& $cs @argsList "$PSScriptRoot\Folio.cs"
if ($LASTEXITCODE) { throw 'Windows build failed' }
