# Renders the extra camera views after the side-view render has finished (it writes order.txt last).
$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
$blender = "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
while (-not (Test-Path "render\side_frames\order.txt")) { Start-Sleep -Seconds 60 }
foreach ($v in "side2", "front", "back", "top") {
    if (Test-Path "render\view_$v\order.txt") { "skip $v (done)"; continue }
    $t0 = Get-Date
    & $blender -b --factory-startup --python-exit-code 1 -P side.py -- --view $v --samples 64 --frames "render\view_$v" | Select-String "Error|Traceback"
    "{0} done in {1:N0} min, {2} frames" -f $v, ((Get-Date) - $t0).TotalMinutes, (Get-ChildItem "render\view_$v" -Filter *.jpg).Count
}
"ALL VIEWS DONE"
