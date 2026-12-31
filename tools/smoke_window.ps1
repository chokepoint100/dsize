# Opens the built portable dsize the way a double-click does and checks the real window (used by the GitHub tests).
#   powershell -File tools\smoke_window.ps1 -App <unzipped dsize folder> -Shots <folder for screenshots>
# Checks: dsize's own window opens, has the right title, its text is readable for screen readers (UI Automation),
# 'terminal look' changes it live, the assistant window follows, quit closes both, and a broken bundled terminal falls back.
param([Parameter(Mandatory)][string]$App, [string]$Shots = "shots")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
$App = (Resolve-Path $App).Path
# a double-click comes from Explorer, but this script may itself run inside Windows Terminal
foreach ($v in "WT_SESSION", "WT_PROFILE_ID") { if (Test-Path "env:$v") { Write-Host "clearing $v"; Remove-Item "env:$v" } }
New-Item -ItemType Directory -Force $Shots | Out-Null
$data = Join-Path $env:LOCALAPPDATA "dsize"
$demo = Join-Path $env:TEMP "smoke_demo"
foreach ($n in "Photos", "Videos", "Music", "Documents", "Old backups") {
    New-Item -ItemType Directory -Force "$demo\$n" | Out-Null
    [IO.File]::WriteAllBytes("$demo\$n\sample.bin", (New-Object byte[] (Get-Random -Min 2000000 -Max 30000000)))
}
$uia = [Windows.Automation.AutomationElement]
$scope = [Windows.Automation.TreeScope]
function Find-Window([string]$title = "") {
    $c = New-Object Windows.Automation.PropertyCondition($uia::ClassNameProperty, "CASCADIA_HOSTING_WINDOW_CLASS")
    foreach ($w in $uia::RootElement.FindAll($scope::Children, $c)) {
        $p = Get-Process -Id $w.Current.ProcessId
        if ($p.Path -like "$App\terminal\*" -and ($w.Current.Name -match "assistant") -eq ($title -eq "assistant")) { return $w }
    }
}
function Wait-For([string]$what, [scriptblock]$test, [int]$seconds = 40) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) { $r = & $test; if ($r) { Write-Host "OK   $what"; return $r }; Start-Sleep -Milliseconds 300 }
    [Windows.Forms.SendKeys]::SendWait("terminal test{ENTER}")      # if dsize is up elsewhere, it says why
    Start-Sleep 2
    Shot "failed"
    Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='cmd.exe' or Name='WindowsTerminal.exe'" |
        ForEach-Object { Write-Host "$($_.ProcessId) < $($_.ParentProcessId)  $($_.CommandLine)" }
    Get-ChildItem $data -ErrorAction SilentlyContinue | ForEach-Object { Write-Host $_.Name }
    if (Test-Path "$data\settings.json") { Write-Host (Get-Content "$data\settings.json" -Raw) }
    Get-Process | Where-Object MainWindowTitle | ForEach-Object { Write-Host "window: $($_.Name) - $($_.MainWindowTitle)" }
    Write-Host "text: $(Window-Text)"
    throw "FAILED: $what"
}
function Find-Text([string]$title = "") {
    $w = Find-Window $title; if (-not $w) { return }
    $c = New-Object Windows.Automation.PropertyCondition($uia::ClassNameProperty, "TermControl")
    $w.FindFirst($scope::Descendants, $c)
}
function Window-Text([string]$title = "") {
    $t = Find-Text $title; if (-not $t) { return "" }
    $t.GetCurrentPattern([Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(-1)
}
function Shot([string]$name) {
    $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object Drawing.Bitmap $b.Width, $b.Height
    [Drawing.Graphics]::FromImage($bmp).CopyFromScreen(0, 0, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path (Resolve-Path $Shots) "$name.png"))
}
function Type-Line([string]$text) {
    (Find-Text).SetFocus(); Start-Sleep -Milliseconds 300
    [Windows.Forms.SendKeys]::SendWait($text + "{ENTER}"); Start-Sleep -Milliseconds 1500
}
function Start-Dsize { Start-Process cmd.exe -ArgumentList "/c", "`"`"$App\dsize.cmd`" `"$demo`"`"" -WorkingDirectory $env:TEMP -PassThru }

$start = Start-Dsize
$w = Wait-For "dsize's own window opens" { Find-Window }
Wait-For "dsize runs in it, and a screen reader can read it" { (Window-Text) -match "Old backups" } | Out-Null
if ($w.Current.Name -notmatch "DSIZE - disk space auditor") { throw "FAILED: title is '$($w.Current.Name)'" }
Write-Host "OK   title: $($w.Current.Name)"
$r = $w.Current.BoundingRectangle; $area = [Windows.Forms.Screen]::PrimaryScreen.WorkingArea
if ($r.Left -lt -10 -or $r.Top -lt -10 -or $r.Right -gt $area.Right + 10 -or $r.Bottom -gt $area.Bottom + 10) { throw "FAILED: window $r is partly off the screen $area" }
Write-Host "OK   the window fits the screen: $r in $area"
Wait-For "the first console closes" { $start.HasExited } | Out-Null
Start-Sleep 2
Type-Line "terminal test"
Wait-For "it knows it is dsize's own window" { (Window-Text) -match "this window\s+dsize's own window" } | Out-Null
Wait-For "its window handle is found (icon)" { (Window-Text) -match "window found\s+yes" } | Out-Null
Type-Line "ls"
Shot "look-1-deepsea"
$i = 2
foreach ($look in "ink", "plum", "contrast", "deepsea") { Type-Line "terminal look $look"; Type-Line "ls"; Start-Sleep 1; Shot "look-$i-$look"; $i++ }
$set = Get-Content "$App\terminal\settings\settings.json" -Raw | ConvertFrom-Json
if ($set.theme -ne "DSIZE Deep Sea") { throw "FAILED: theme is $($set.theme)" }
Write-Host "OK   terminal look is saved"

# the assistant: a second window with the help of the command in use, never more than one, closes with dsize
Type-Line "help asst on"
$a = Wait-For "the assistant window opens" { Find-Window "assistant" }
Wait-For "dsize says so" { (Window-Text) -match "The assistant window is open" } | Out-Null
$r = $a.Current.BoundingRectangle
if ($r.Left -lt -10 -or $r.Top -lt -10 -or $r.Right -gt $area.Right + 10 -or $r.Bottom -gt $area.Bottom + 10) { throw "FAILED: assistant $r is partly off the screen $area" }
Write-Host "OK   the assistant fits the screen: $r in $area"
$back = $false
try { $back = (Find-Text).Current.HasKeyboardFocus } catch {}
Write-Host "INFO typing goes on in the main window: $back"
Type-Line "top 5"
Wait-For "it shows the help of top" { (Window-Text "assistant") -match "dsize assistant\s+top" } | Out-Null
Type-Line "dupes"
Wait-For "it follows to dupes" { (Window-Text "assistant") -match "dsize assistant\s+dupes" } | Out-Null
(Find-Text "assistant").SetFocus(); Start-Sleep 1
Shot "assistant"
$bmp = [Drawing.Bitmap]::FromFile((Join-Path (Resolve-Path $Shots) "assistant.png")); $hits = 0
$r = (Find-Window "assistant").Current.BoundingRectangle
foreach ($x in 1..20) { foreach ($y in 1..20) {
    $c = $bmp.GetPixel([int]($r.Left + $r.Width * $x / 21), [int]($r.Top + $r.Height * $y / 21))
    if ($c.R -eq 0x0B -and $c.G -eq 0x3B -and $c.B -eq 0x2A) { $hits++ } } }
$c = $bmp.GetPixel([int]($r.Left + $r.Width / 2), [int]($r.Top + $r.Height - 20)); $bmp.Dispose()
if ($hits -lt 150) { throw "FAILED: only $hits of 400 points have the assistant's green page colour (near the bottom: $c)" }
Write-Host "OK   the assistant has its own page colour ($hits of 400 points)"
Type-Line "help asst off"
Wait-For "help asst off closes it" { -not (Find-Window "assistant") } | Out-Null
Type-Line "help asst on"
Wait-For "it opens again" { Find-Window "assistant" } | Out-Null
Start-Sleep 2
Type-Line "quit"; Type-Line "y"
Wait-For "the assistant closes with dsize" { -not (Find-Window "assistant") } | Out-Null
Wait-For "quit closes the window" { -not (Find-Window) } | Out-Null

# a bundled terminal that can't start: dsize must open anyway, in the PC's terminal or the console
Rename-Item "$App\terminal\TerminalApp.dll" "TerminalApp.off"
$start = Start-Dsize
Wait-For "a broken bundled terminal is noticed" { (Test-Path "$data\settings.json") -and ((Get-Content "$data\settings.json" -Raw) -match '"terminal_fail"') } | Out-Null
Wait-For "dsize still runs without it" { Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -like "*dsize.py*" } | Out-Null
Start-Sleep 5
Shot "fallback"
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -like "*dsize.py*" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Rename-Item "$App\terminal\TerminalApp.off" "TerminalApp.dll"
Write-Host "All window checks passed."
