# Chạy CHAY-DEMO.bat như người dùng bấm đúp, mở bản desktop, đăng nhập và chụp màn hình.
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
New-Item -ItemType Directory -Force anh-ci | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
"@
[W]::SetProcessDPIAware() | Out-Null
function Chup($ten) {
  $r = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $b = New-Object System.Drawing.Bitmap $r.Width, $r.Height
  [System.Drawing.Graphics]::FromImage($b).CopyFromScreen($r.Location, [System.Drawing.Point]::Empty, $r.Size)
  $b.Save("$PWD\anh-ci\$ten.png")
}
Start-Process cmd -ArgumentList "/c", "CHAY-DEMO.bat > anh-ci\may-chu.log 2>&1" -WindowStyle Minimized
$dem = 0
while ($true) {
  try { Invoke-WebRequest http://127.0.0.1:8000 -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch {}
  if (++$dem -gt 150) { Get-Content anh-ci\may-chu.log; throw "CHAY-DEMO.bat không chạy được" }
  Start-Sleep 2
}
Get-Content anh-ci\may-chu.log -Encoding utf8
python -m pip install -q playwright
Start-Process python -ArgumentList "tests/ci/kich_ban.py", "chuan-bi" -NoNewWindow -RedirectStandardError anh-ci\kich-ban.log
for ($i = 0; $i -lt 90 -and -not (Test-Path anh-ci\san-sang.txt); $i++) { Start-Sleep 1 }

$app = Start-Process app\build\windows\x64\runner\UAV-desktop\uav_dieu_khien.exe -PassThru
Start-Sleep 8
$app.Refresh()
[W]::ShowWindow($app.MainWindowHandle, 3) | Out-Null
[W]::SetForegroundWindow($app.MainWindowHandle) | Out-Null
Start-Sleep 2
Chup "desktop-dang-nhap"
$mk = (Select-String -Path server\.env -Pattern '^ADMIN_PASS=(.*)$').Matches[0].Groups[1].Value.Trim()
$truoc = [int](python tests/ci/kich_ban.py dem-phien)
foreach ($phim in "{TAB}", "{TAB}", "admin", "{TAB}", $mk, "{ENTER}") {
  [System.Windows.Forms.SendKeys]::SendWait($phim); Start-Sleep -Milliseconds 500
}
Start-Sleep 5
Chup "desktop"
if ([int](python tests/ci/kich_ban.py dem-phien) -le $truoc) { throw "Bản desktop chưa đăng nhập được" }
python tests/ci/kich_ban.py tinh-huong
1..20 | ForEach-Object { Start-Sleep -Milliseconds 700; Chup "desktop-canh-bao-$_" }
Start-Sleep 4
New-Item anh-ci\dung.txt | Out-Null
$app.Refresh()
if ($app.HasExited) { throw "Bản desktop tự tắt" }
Stop-Process $app
python tests/ci/kich_ban.py kiem-tra
if ($LASTEXITCODE) { exit 1 }
