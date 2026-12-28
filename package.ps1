# 360 Shrink and Share - builds the shareable install package (the GitHub release zip).
#   powershell -ExecutionPolicy Bypass -File package.ps1
# Output: dist\360 Shrink and Share <version>.zip (and the unzipped dist\build\ folder it was made from).
# Bundles a copy of this PC's Python 3.14 (python.org, signed python.exe) with everything in requirements.txt from the
# pylib folder (docs\WINDOWS-AND-MAC.md says how it's filled), in exactly the versions named there. Nothing is
# downloaded. No personal data:
# no log, presets, settings, install.json, samples, work files or photos (built-in presets only).
$ErrorActionPreference = 'Stop'
$App     = $PSScriptRoot
$Version = (Select-String -Path "$App\paths.py" -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
$PyHome  = 'C:\Program Files\Python314'
# the packages: the "pylib" folder named in this checkout's install.json (not committed), else the default data folder's
$PyLib   = "$env:LOCALAPPDATA\360 Shrink and Share\pylib"
if (Test-Path "$App\install.json") {
    $cfg = Get-Content "$App\install.json" -Raw | ConvertFrom-Json
    if ($cfg.pylib) { $PyLib = [Environment]::ExpandEnvironmentVariables($cfg.pylib) } }
$Name    = "360 Shrink and Share $Version"
$Dist    = "$App\dist"
$Stage   = "$Dist\build\$Name"
$Zip     = "$Dist\$Name.zip"

function Robo($from, $to, [string[]]$extra) {
    & robocopy $from $to /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy $from -> $to failed ($LASTEXITCODE)" }
}

if (Test-Path "$Dist\build") { Remove-Item "$Dist\build" -Recurse -Force }
New-Item -ItemType Directory -Force "$Stage\payload\app", "$Stage\payload\python\Lib\site-packages" | Out-Null

# --- Python runtime (no docs, headers, pip, tests, IDLE, Tk demos, compiled caches) -------------------------
Robo $PyHome "$Stage\payload\python" @('/XD', "$PyHome\Doc", "$PyHome\include", "$PyHome\libs", "$PyHome\Scripts",
    "$PyHome\Lib\site-packages", "$PyHome\tcl", "$PyHome\Lib\tkinter", "$PyHome\Lib\turtledemo", "$PyHome\Lib\test", "$PyHome\Lib\idlelib", "$PyHome\Lib\ensurepip", "$PyHome\Lib\venv",
    '__pycache__', 'idle_test', '/XF', 'NEWS.txt', '*.pdb', '_tkinter.pyd', 'tcl*.dll', 'tk*.dll')
Copy-Item "$App\packaging\python314._pth" "$Stage\payload\python\"      # isolated: ignores any other Python
$site = "$Stage\payload\python\Lib\site-packages"
# Every package this computer needs, in the version requirements.txt names. The same one wherever this is run from:
# what else is installed for this user doesn't matter
foreach ($line in Get-Content "$App\requirements.txt") {
    if ($line -notmatch '^([\w-]+)==([\d.]+)(?:;\s*sys_platform == "(\w+)")?\s*$') { continue }
    $pkg, $ver, $on = $Matches[1], $Matches[2], $Matches[3]
    if ($on -and $on -ne 'win32') { continue }
    $info = "$PyLib\$pkg-$ver.dist-info"
    if (-not (Test-Path $info)) { throw "$pkg $ver isn't in $PyLib. docs\WINDOWS-AND-MAC.md says how to put it there" }
    Robo $info "$site\$pkg-$ver.dist-info" @() }
foreach ($d in 'numpy', 'numpy.libs', 'PIL', 'av', 'av.libs', 'webview', 'proxy_tools', 'pythonnet', 'clr_loader', 'cffi', 'pycparser') {
    if (-not (Test-Path "$PyLib\$d")) { throw "$d isn't in $PyLib" }
    Robo "$PyLib\$d" "$site\$d" @('/XD', '__pycache__', 'tests', '/XF', '*.jar') }          # *.jar: pywebview's part for Android
Copy-Item "$PyLib\bottle.py", "$PyLib\clr.py", "$PyLib\typing_extensions.py", "$PyLib\_cffi_backend*.pyd" "$site\"
# (pylib\bin is left out: the app does not use those programs)

# --- the program ------------------------------------------------------------------------------------------
foreach ($f in 'app.pyw', 'batch.py', 'cliptime.py', 'contextmenu.py', 'desk.py', 'engine.py', 'geo.py', 'helpdocs.py', 'htmlpack.py',
               'icon.ico', 'insta360.py', 'jobs.py', 'mainwindow.py', 'mp4meta.py', 'osutil.py', 'paths.py', 'presets.py', 'selftest.py',
               'serve.py', 'settings.py', 'shrink360.py', 'stills.py', 'viewer.html') { Copy-Item "$App\$f" "$Stage\payload\app\" }
New-Item -ItemType Directory -Force "$Stage\payload\app\window" | Out-Null     # the window's page (1.7)
Copy-Item "$App\window\*" "$Stage\payload\app\window\"
New-Item -ItemType Directory -Force "$Stage\payload\app\docs" | Out-Null      # help files (1.4)
Copy-Item "$App\docs\QUICK-HELP.md", "$App\docs\REFERENCE.md" "$Stage\payload\app\docs\"
New-Item -ItemType Directory -Force "$Stage\payload\app\tools" | Out-Null      # the self-test's browser checks
foreach ($f in 'batchtest.py', 'browsertest.py', 'cdp.py', 'made_up_insta360.py') { Copy-Item "$App\tools\$f" "$Stage\payload\app\tools\" }
Copy-Item "$App\packaging\README-install.txt" "$Stage\payload\app\README.txt"
Copy-Item "$App\packaging\setup.py" "$Stage\payload\"
Copy-Item "$App\packaging\Install.cmd", "$App\packaging\READ ME FIRST.txt" "$Stage\"
Copy-Item "$App\LICENSE" "$Stage\LICENSE.txt"
Copy-Item "$App\LICENSE" "$Stage\payload\app\LICENSE.txt"

# --- leave-out check: nothing personal may be in the package ----------------------------------------------
# anywhere: data, settings, install records, private notes, Python start-up hooks, logs;
# outside the bundled Python (whose Tcl/Tk .msg files and licence .md files are upstream): photos, videos, notes, archives
$bad = Get-ChildItem $Stage -Recurse -File | Where-Object {
    $_.Name -match ('^(presets|settings|install|install-record|direct_url)\.json$|\.jsonl$|\.lnk$|\.private\.|' +
                    '^denylist\.txt$|^pyvenv\.cfg$|^(site|user)customize\.py$|\.(pth|pyc|log)$') -or
    ($_.FullName -notlike "$Stage\payload\python\*" -and
     $_.FullName -notin "$Stage\payload\app\docs\QUICK-HELP.md", "$Stage\payload\app\docs\REFERENCE.md" -and
     $_.Name -match '\.(md|msg|zip|7z|jpe?g|heic|heif|png|webp|dng|tiff?|insv|insp|360|lrv|mp4|mov|m4v|mkv|webm|avi)$') -or
    ($_.Extension -eq '.exe' -and $_.Name -notin 'python.exe', 'pythonw.exe') }
if ($bad) { throw "Unexpected files in the package: $($bad.FullName -join ', ')" }
foreach ($exe in 'python.exe', 'pythonw.exe') {
    $sig = Get-AuthenticodeSignature "$Stage\payload\python\$exe"
    if ($sig.Status -ne 'Valid') { throw "$exe is not validly signed ($($sig.Status))" }
}

# --- zip ----------------------------------------------------------------------------------------------------
if (Test-Path $Zip) { Remove-Item $Zip -Force }
# fixed dates, '/' names, no pip install records (tools\make_zip.py)
& "$PyHome\python.exe" -I "$App\tools\make_zip.py" "$Dist\build" $Zip
if ($LASTEXITCODE) { throw "make_zip.py failed" }
$mb = [math]::Round((Get-Item $Zip).Length / 1MB, 1)
$files = (Get-ChildItem $Stage -Recurse -File).Count
Write-Output "Package: $Zip ($mb MB, $files files)"
