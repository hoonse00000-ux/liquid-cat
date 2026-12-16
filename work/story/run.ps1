# usage: run.ps1 -Shots 1,2,3 -Tag t1 -Samples 32 -Pct 50 [-Sheet] [-Ext png]
param([string[]]$Shots, [string]$Tag = 't', [int]$Samples = 32, [int]$Pct = 50, [switch]$Sheet, [string]$Ext = 'png', [string]$OutDir = '')
$s = $PSScriptRoot
$b = "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
if ($OutDir -eq '') { $OutDir = "$s\renders" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$outs = @()
foreach ($sh in $Shots) {
    $o = "$OutDir\${Tag}_$sh.$Ext"
    $t = Get-Date
    & $b -b --factory-startup "$s\story.blend" --python-exit-code 1 -P "$s\shot.py" -- $sh $o $Samples $Pct | Select-String -Pattern "RENDER |Error|Traceback|line \d+" | ForEach-Object { $_.Line }
    "{0} done in {1:N0}s" -f $sh, ((Get-Date) - $t).TotalSeconds
    $outs += $o
}
if ($Sheet) {
    & $b -b --factory-startup --python-exit-code 1 -P "$s\sheet.py" -- "$OutDir\sheet_$Tag.png" 2 900 @outs | Select-String "SHEET|Error"
}
