param(
    [string]$Sdk = "$HOME\AppData\Local\Android\Sdk",
    [string]$Java = 'C:\Program Files\Android\Android Studio\jbr',
    [string]$Key = "$HOME\.android\debug.keystore",
    [string]$Destination = "$PSScriptRoot\..\Folio.apk"
)
$ErrorActionPreference='Stop'
$env:JAVA_HOME=$Java
$tools="$Sdk\build-tools\36.0.0"
$env:Path="$Java\bin;$tools;$env:Path"
$android="$Sdk\platforms\android-37.0\android.jar"
$build=Join-Path $env:TEMP ("folio-apk-"+[guid]::NewGuid())
New-Item -ItemType Directory -Path "$build\assets","$build\classes" | Out-Null
Copy-Item "$PSScriptRoot\..\Folio.html" "$build\assets"
function Invoke-Checked([string]$tool) {
    & $tool @args
    if ($LASTEXITCODE -ne 0) { throw "$tool failed ($LASTEXITCODE)" }
}
Push-Location $build
try {
    Invoke-Checked aapt2.exe compile --dir "$PSScriptRoot\res" -o resources.zip
    Invoke-Checked aapt2.exe link -I $android --manifest "$PSScriptRoot\AndroidManifest.xml" -A assets -o base.apk resources.zip
    Invoke-Checked javac.exe --release 17 -classpath $android -d classes "$PSScriptRoot\MainActivity.java"
    Invoke-Checked jar.exe cf app.jar -C classes .
    Invoke-Checked d8.bat --lib $android --min-api 26 --output . app.jar
    Invoke-Checked jar.exe uf base.apk classes.dex
    Invoke-Checked zipalign.exe -f 4 base.apk aligned.apk
    Invoke-Checked apksigner.bat sign --ks $Key --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android --v4-signing-enabled false --out signed.apk aligned.apk
    Invoke-Checked apksigner.bat verify --verbose signed.apk
    Invoke-Checked zipalign.exe -c 4 signed.apk
    Copy-Item signed.apk $Destination -Force
} finally { Pop-Location }
