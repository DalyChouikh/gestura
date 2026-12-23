# Installs the setup that was just built and uses the app the way people do: close it, start it again, update it,
# remove it. Windows only, on a computer that is nobody's.
$ErrorActionPreference = "Stop"
$setup = (Get-Item dist/*-setup.exe).FullName
$app = "$env:LOCALAPPDATA\Programs\Gestura\Gestura.exe"
$settings = "$env:LOCALAPPDATA\Gestura\settings.json"
$quiet = "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"

function Check($what, $ok) {
    if (-not $ok) { Get-Content "$env:LOCALAPPDATA\Gestura\logs\*" -Tail 40 -ErrorAction SilentlyContinue; throw "NOT TRUE: $what" }
    Write-Output "ok: $what"
}
function Wait-For($seconds, $condition) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) { if (& $condition) { return $true }; Start-Sleep -Milliseconds 200 }
    return $false
}
function Install { (Start-Process $setup $quiet -Wait -PassThru).ExitCode }
function Shown($process) { $process.Refresh(); -not $process.HasExited -and $process.MainWindowHandle -ne 0 }

Check "the setup installs" ((Install) -eq 0 -and (Test-Path $app))

$first = Start-Process $app -PassThru
Check "the window opens" (Wait-For 60 { Shown $first })
Start-Sleep 2
[void]$first.CloseMainWindow()
Check "closing hides the window" (Wait-For 10 { -not (Shown $first) })
Start-Sleep 3
Check "and Gestura stays, beside the clock" (-not $first.HasExited)

$second = Start-Process $app -PassThru
Check "starting it again starts no second one" ($second.WaitForExit(30000))
Check "but shows the first" (Wait-For 10 { Shown $first })
[void]$first.CloseMainWindow()
Check "it hides again" (Wait-For 10 { -not (Shown $first) })

Check "an update installs over the running app" ((Install) -eq 0)
Check "which had to end for it" ($first.WaitForExit(5000))

'{"version": 1, "interface": {"stay_when_closed": false}}' | Set-Content $settings -Encoding ascii
$third = Start-Process $app -PassThru
Check "it opens after the update" (Wait-For 60 { Shown $third })
Start-Sleep 2
[void]$third.CloseMainWindow()
Check "with Quit chosen, closing ends the process" ($third.WaitForExit(9000))
Check "without an error" ($third.ExitCode -eq 0)
Check "and nothing of it is left" (-not (Get-Process Gestura -ErrorAction SilentlyContinue))

Remove-Item $settings
$fourth = Start-Process $app -PassThru
Check "it opens once more" (Wait-For 60 { Shown $fourth })
Start-Sleep 2
[void]$fourth.CloseMainWindow()
Check "and hides" (Wait-For 10 { -not (Shown $fourth) })
$remove = Get-Item "$env:LOCALAPPDATA\Programs\Gestura\unins000.exe"
Start-Process $remove.FullName $quiet -Wait
Check "it can be removed from there" (Wait-For 20 { -not (Test-Path (Split-Path $app)) })
Check "which ends it" ($fourth.WaitForExit(5000))
