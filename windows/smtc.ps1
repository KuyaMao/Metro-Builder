# Metro Builder: controls the Spotify desktop app through Windows' media session (the same controls as the volume flyout / media keys).
# Reads one command per line on stdin and answers one JSON line each:
#   state | toggle | play | pause | next | prev | shuffle on|off | repeat none|list|track | seek <seconds>
# With -Cmd it runs one command and exits (used by the build check).
param([string]$Cmd = '')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
function Out-Json($o) { [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress -Depth 4)); [Console]::Out.Flush() }
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
  function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); [void]$task.Wait(4000); if (-not $task.IsCompleted) { throw 'timeout' }; $task.Result }
  [void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
  [void][Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
  $MgrT = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
  $mgr = Await ($MgrT::RequestAsync()) $MgrT
} catch { Out-Json @{ ok = $false; err = 'media-session: ' + $_.Exception.Message }; if ($Cmd) { exit 0 }; while ($null -ne [Console]::In.ReadLine()) { Out-Json @{ ok = $false; err = 'media-session unavailable' } }; exit 0 }

# keyboard fallback for shuffle / repeat when Spotify doesn't expose them to Windows: Ctrl+S / Ctrl+R in the Spotify window
Add-Type -Namespace MB -Name K -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h, int c);
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
'@
function Send-SpotifyKey([byte]$vk) {
  $p = Get-Process -Name Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } | Select-Object -First 1
  if (-not $p) { return $false }
  $back = [MB.K]::GetForegroundWindow(); $h = $p.MainWindowHandle
  [MB.K]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [MB.K]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)  # an Alt tap lets this process bring a window forward
  if ([MB.K]::IsIconic($h)) { [void][MB.K]::ShowWindowAsync($h, 4) }
  [void][MB.K]::SetForegroundWindow($h); Start-Sleep -Milliseconds 220
  [MB.K]::keybd_event(0x11, 0, 0, [UIntPtr]::Zero); [MB.K]::keybd_event($vk, 0, 0, [UIntPtr]::Zero); [MB.K]::keybd_event($vk, 0, 2, [UIntPtr]::Zero); [MB.K]::keybd_event(0x11, 0, 2, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 120
  [MB.K]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [MB.K]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero); [void][MB.K]::SetForegroundWindow($back)
  return $true
}

$lastKey = ''; $lastArt = $null
function Get-Session { $mgr.GetSessions() | Where-Object { $_.SourceAppUserModelId -match 'Spotify' } | Select-Object -First 1 }
function Get-State {
  $s = Get-Session
  $running = [bool](Get-Process -Name Spotify -ErrorAction SilentlyContinue)
  if (-not $s) { return @{ ok = $true; app = $running; session = $false } }
  $pi = $s.GetPlaybackInfo(); $c = $pi.Controls
  $mp = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
  $key = "$($mp.Title)|$($mp.Artist)"
  if ($key -ne $script:lastKey) {
    $script:lastKey = $key; $script:lastArt = $null
    try {
      if ($mp.Thumbnail) {
        $st = Await ($mp.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
        $n = [uint32]$st.Size; $rd = [Windows.Storage.Streams.DataReader]::new($st.GetInputStreamAt(0))
        [void](Await ($rd.LoadAsync($n)) ([uint32])); $b = New-Object byte[] $n; $rd.ReadBytes($b)
        $script:lastArt = 'data:' + $(if ($st.ContentType) { $st.ContentType } else { 'image/jpeg' }) + ';base64,' + [Convert]::ToBase64String($b); $rd.Dispose(); $st.Dispose()
      }
    } catch { $script:lastArt = $null }
  }
  $tl = $s.GetTimelineProperties()
  $shuf = $pi.IsShuffleActive; $rep = $pi.AutoRepeatMode
  return @{ ok = $true; app = $true; session = $true; title = $mp.Title; artist = $mp.Artist; album = $mp.AlbumTitle; art = $script:lastArt; key = $key;
    playing = ($pi.PlaybackStatus.ToString() -eq 'Playing'); pos = $tl.Position.TotalSeconds; dur = $tl.EndTime.TotalSeconds;
    shuffle = $(if ($null -ne $shuf) { [bool]$shuf } else { $null }); repeat = $(if ($null -ne $rep) { $rep.ToString() } else { $null });
    canShuffle = [bool]$c.IsShuffleEnabled; canRepeat = [bool]$c.IsRepeatEnabled; canNext = [bool]$c.IsNextEnabled; canPrev = [bool]$c.IsPreviousEnabled }
}
function Run($line) {
  $w = ($line.Trim() -split '\s+', 2); $op = $w[0]; $arg = if ($w.Count -gt 1) { $w[1] } else { '' }
  if ($op -eq 'state' -or $op -eq '') { return Get-State }
  $s = Get-Session
  if (-not $s) { return @{ ok = $false; err = 'no-session'; app = [bool](Get-Process -Name Spotify -ErrorAction SilentlyContinue) } }
  $r = $false; $via = 'session'
  switch ($op) {
    'toggle' { $r = Await ($s.TryTogglePlayPauseAsync()) ([bool]) }
    'play' { $r = Await ($s.TryPlayAsync()) ([bool]) }
    'pause' { $r = Await ($s.TryPauseAsync()) ([bool]) }
    'next' { $r = Await ($s.TrySkipNextAsync()) ([bool]) }
    'prev' { $r = Await ($s.TrySkipPreviousAsync()) ([bool]) }
    'seek' { $r = Await ($s.TryChangePlaybackPositionAsync([long]([double]$arg * 10000000))) ([bool]) }
    'shuffle' {
      if ($s.GetPlaybackInfo().Controls.IsShuffleEnabled) { $r = Await ($s.TryChangeShuffleActiveAsync($arg -eq 'on')) ([bool]) }
      if (-not $r) { $r = Send-SpotifyKey 0x53; $via = 'keys' } }
    'repeat' {
      if ($s.GetPlaybackInfo().Controls.IsRepeatEnabled) { $m = switch ($arg) { 'track' { [Windows.Media.MediaPlaybackAutoRepeatMode]::Track } 'list' { [Windows.Media.MediaPlaybackAutoRepeatMode]::List } default { [Windows.Media.MediaPlaybackAutoRepeatMode]::None } }; $r = Await ($s.TryChangeAutoRepeatModeAsync($m)) ([bool]) }
      if (-not $r) { $r = Send-SpotifyKey 0x52; $via = 'keys' } }
    default { return @{ ok = $false; err = 'unknown command' } }
  }
  return @{ ok = [bool]$r; via = $via }
}
if ($Cmd) { try { Out-Json (Run $Cmd) } catch { Out-Json @{ ok = $false; err = $_.Exception.Message } }; exit 0 }
while ($null -ne ($line = [Console]::In.ReadLine())) { if (-not $line.Trim()) { continue }; try { Out-Json (Run $line) } catch { Out-Json @{ ok = $false; err = $_.Exception.Message } } }
