$ErrorActionPreference = 'Stop'
$raw = 'https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main'
$v = '?v=1.9.0'
$tmp = Join-Path $env:TEMP 'q1pr_install'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
Invoke-WebRequest "$raw/install.py$v" -OutFile (Join-Path $tmp 'install.py')
Invoke-WebRequest "$raw/resonance_monitor.py$v" -OutFile (Join-Path $tmp 'resonance_monitor.py')
$dir = if ($env:Q1PR_DIR) { $env:Q1PR_DIR } else { Join-Path $env:LOCALAPPDATA 'q1pro-resonance-monitor' }
try {
  & python (Join-Path $tmp 'install.py') --dir $dir @args
} finally {
  Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $tmp
}
