# Talep Kontrol Windows GUI - isolated session owner + WebView2.
param([hashtable]$BackgroundUpdatePlan)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
# Borderless, resizable native WinForms host. WM_NCHITTEST is used only for
# edge/corner resize; windows security policies and browser settings unchanged.
Add-Type -ReferencedAssemblies @('System.Windows.Forms','System.Drawing') -TypeDefinition @'
using System;
using System.Drawing;
using System.Windows.Forms;
using System.Runtime.InteropServices;
public class TalepDesktopWindow : Form {
    public bool EnableEdgeResize { get; set; }
    private const int WM_NCHITTEST = 0x0084;
    protected override void WndProc(ref Message m) {
        base.WndProc(ref m);
        if (m.Msg != WM_NCHITTEST || !EnableEdgeResize || WindowState != FormWindowState.Normal || m.Result != (IntPtr)1) return;
        Point pos = PointToClient(Cursor.Position);
        int grip = 9;
        bool left = pos.X >= 0 && pos.X < grip;
        bool right = pos.X >= ClientSize.Width-grip && pos.X < ClientSize.Width;
        bool top = pos.Y >= 0 && pos.Y < grip;
        bool bottom = pos.Y >= ClientSize.Height-grip && pos.Y < ClientSize.Height;
        if (left && top) m.Result = (IntPtr)13;
        else if (right && top) m.Result = (IntPtr)14;
        else if (left && bottom) m.Result = (IntPtr)16;
        else if (right && bottom) m.Result = (IntPtr)17;
        else if (left) m.Result = (IntPtr)10;
        else if (right) m.Result = (IntPtr)11;
        else if (top) m.Result = (IntPtr)12;
        else if (bottom) m.Result = (IntPtr)15;
    }
    [DllImport("user32.dll")] public static extern bool ReleaseCapture();
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam);
}
'@
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$TempDir = Join-Path $env:LOCALAPPDATA 'TalepKontrol\Desktop'
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null
$script:SessionId = [Guid]::NewGuid().ToString('N')
$script:SessionToken = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
$script:SessionState = Join-Path $TempDir ('session-' + $script:SessionId + '.json')
$SdkState = Join-Path $TempDir ('webview-' + $script:SessionId + '.status')
$Log = Join-Path $env:TEMP 'YEDAS_TalepKontrol_STARTUP.log'
$IconFile = Join-Path $Root 'assets\brand\talep-kontrol.ico'
$IconPngFile = Join-Path $Root 'assets\brand\talep-kontrol.ico.png'
$LogoFile = Join-Path $Root 'assets\brand\talep-kontrol-banner.png'
# Keep the taskbar identity on Talep Kontrol instead of the PowerShell host.
try {
    Add-Type -Namespace TalepKontrol -Name AppUserModel -MemberDefinition @'
        [System.Runtime.InteropServices.DllImport("shell32.dll", CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
        public static extern int SetCurrentProcessExplicitAppUserModelID(string appID);
'@ -ErrorAction SilentlyContinue
    [void][TalepKontrol.AppUserModel]::SetCurrentProcessExplicitAppUserModelID('YEDAS.TalepKontrol')
} catch {}
function Set-TalepWindowIcon([System.Windows.Forms.Form]$form) {
    # Prefer .ico; fall back to PNG→HICON when GDI+ rejects PNG-compressed ICO entries.
    try {
        if (Test-Path -LiteralPath $IconFile) {
            $form.Icon = New-Object System.Drawing.Icon($IconFile, 256, 256)
            return
        }
    } catch {
        try {
            if (Test-Path -LiteralPath $IconFile) {
                $form.Icon = New-Object System.Drawing.Icon($IconFile)
                return
            }
        } catch {}
    }
    try {
        if (-not (Test-Path -LiteralPath $IconPngFile)) { return }
        if (-not ('TalepKontrol.NativeIcon' -as [type])) {
            Add-Type -Namespace TalepKontrol -Name NativeIcon -MemberDefinition @'
                [System.Runtime.InteropServices.DllImport("user32.dll", CharSet=System.Runtime.InteropServices.CharSet.Auto)]
                public static extern bool DestroyIcon(System.IntPtr handle);
'@
        }
        $bmp = [System.Drawing.Image]::FromFile($IconPngFile)
        try {
            $square = New-Object System.Drawing.Bitmap(256, 256)
            try {
                $g = [System.Drawing.Graphics]::FromImage($square)
                try {
                    $g.Clear([System.Drawing.Color]::Transparent)
                    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                    $g.DrawImage($bmp, 0, 0, 256, 256)
                } finally { $g.Dispose() }
                $handle = $square.GetHicon()
                try {
                    $tmp = [System.Drawing.Icon]::FromHandle($handle)
                    $form.Icon = $tmp.Clone()
                } finally {
                    [void][TalepKontrol.NativeIcon]::DestroyIcon($handle)
                }
            } finally { $square.Dispose() }
        } finally { $bmp.Dispose() }
    } catch {}
}
$script:svcProc = $null
$script:sdkProc = $null
$script:web = $null
$script:ready = $false
$script:bootError = ''
$script:sdkPath = ''
$script:webStarted = $false
$script:started = [DateTime]::UtcNow
$script:serverPort = 0
$script:serverPid = 0
$script:closed = $false
$script:tickCount = 0
$script:loaderFrame = 0
$script:brandStream = $null
$script:brandMaster = $null
$script:brandRockBitmap = $null
$script:brandLayout = @{ Left = 0; Top = 0; Width = 320; Height = 150 }
# HTML «İletim Direkleri» opening style — splash background only (logo rock stays separate).
$script:splashBgBitmap = $null
$script:detailCycle = 0
$script:statusCount = 0
$script:navigationReady = $false
$script:bootPageReady = $false
$script:uiSwapDone = $false
$script:allowClose = $false
$script:closePromptPending = $false

function New-Label([string]$txt,[int]$size,[System.Drawing.Color]$color) {
    $label=New-Object System.Windows.Forms.Label
    $label.Text=$txt
    $label.ForeColor=$color
    $label.Font=New-Object System.Drawing.Font('Segoe UI',$size,[System.Drawing.FontStyle]::Regular,[System.Drawing.GraphicsUnit]::Point)
    # Grayscale GDI+ glyph edges avoid ClearType/RGB subpixel halos
    # on a transparent window; use at native pixel scale for sharp text.
    $label.UseCompatibleTextRendering=$true
    $label.AutoSize=$false
    $label.BackColor=[Drawing.Color]::Transparent
    return $label
}
function Show-Error([string]$txt){
    $script:ready=$true
    $timer.Stop()
    try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | '+$txt) -Encoding UTF8 } catch {}
    $loading.Text='Başlatma tamamlanamadı'
    # Keep the small window readable; the complete error is preserved in the log.
    if($txt -match 'WebView2.*(Erişim engellendi|E_ACCESSDENIED|0x80070005)'){
        $detail.Text='Windows uygulama bileşenine erişim engellendi. Hata günlüğünü açarak ayrıntıları inceleyin.'
    }elseif($txt.Length -gt 135){
        $detail.Text=$txt.Substring(0,132)+'...'
    }else{$detail.Text=$txt}
    $detail.Visible=$true
    foreach($dot in $dots){$dot.Visible=$false}
    $progress.Visible=$false
    $openLog.Visible=$true
    $retry.Visible=$true
}
function Get-SessionService {
    if (!(Test-Path -LiteralPath $script:SessionState)) { return $null }
    try {
        $s = Get-Content -LiteralPath $script:SessionState -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($s.sessionId -ne $script:SessionId) { return $null }
        return $s
    } catch { return $null }
}
function Get-Health([int]$port){
    try {
        $req=[Net.HttpWebRequest]::Create('http://127.0.0.1:'+$port+'/api/health')
        $req.Timeout=750
        $resp=$req.GetResponse()
        try {
            $reader=New-Object IO.StreamReader($resp.GetResponseStream())
            try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
        } finally {$resp.Dispose()}
    } catch {return $null}
}
function Stop-OwnedProcess([int]$pidToStop,[string]$scriptName){
    if($pidToStop -le 0) {return}
    try {
        $cim=Get-CimInstance Win32_Process -Filter ('ProcessId='+$pidToStop) -ErrorAction Stop
        $cmd=[string]$cim.CommandLine
        $checkPath=Join-Path $Root $scriptName
        if ($cmd.Contains($checkPath) -and $cmd.Contains('server.py')) {
            Stop-Process -Id $pidToStop -Force -ErrorAction SilentlyContinue
        }
    } catch {}
}
function Stop-LocalService {
    if($script:closed) {return}
    $script:closed=$true
    try {$timer.Stop()} catch {}
    $s=Get-SessionService
    if($s -and $s.port -ge 8765 -and $s.port -le 8769 -and $s.pid -gt 0){
        $port=[int]$s.port;$pidToStop=[int]$s.pid
        $h=Get-Health $port
        if($h -and $h.sessionId -eq $script:SessionId -and [int]$h.servicePid -eq $pidToStop){
            try {
                $request=[Net.HttpWebRequest]::Create('http://127.0.0.1:'+$port+'/api/shutdown')
                $request.Method='POST'
                $request.Timeout=1200
                $request.Headers.Add('X-Talep-Session-Token',$script:SessionToken)
                $response=$request.GetResponse();$response.Dispose()
            }catch{}
            # End only this session's process if graceful shutdown fails.
            $deadline=[DateTime]::UtcNow.AddSeconds(3)
            while([DateTime]::UtcNow -lt $deadline){
                try { $p=[Diagnostics.Process]::GetProcessById($pidToStop);$p.Refresh();if($p.HasExited){break} }
                catch {break}
                [System.Threading.Thread]::Sleep(120)
            }
            Stop-OwnedProcess $pidToStop 'startup_runner.py'
        } else {
            # Initialization might have been cancelled before /api/health became ready.
            # Only terminate the recorded PID if the exact packaged runner is verified.
            Stop-OwnedProcess $pidToStop 'startup_runner.py'
        }
    }
    foreach($p in @($script:svcProc,$script:sdkProc)){
        if($p){try {$p.Refresh();if(!$p.HasExited){$p.Kill()}}catch{};try{$p.Dispose()}catch{}}
    }
    foreach($path in @($script:SessionState,$SdkState)) {try {Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue} catch{}}
}
try {
    $window=New-Object TalepDesktopWindow
    $window.Text='Talep Kontrol'
    $window.StartPosition='CenterScreen'
    # Compact centered splash; ready application opens in a normal resizable window.
    $window.Width=550
    $window.Height=400
    $window.MinimumSize=New-Object System.Drawing.Size(500,370)
    # A real Windows transparency key: the compact loading form is a cut-out
    # over the desktop. All splash surfaces use this exact key color.
    # This is switched OFF before the opaque, interactive WebView workspace.
    # Near-black chroma key instead of bright magenta: no pink halos
    # from antialiased fonts against the transparency color.
    $script:splashKey=[Drawing.Color]::FromArgb(1,2,3)
    $window.BackColor=$script:splashKey
    $window.AllowTransparency=$true
    $window.TransparencyKey=$script:splashKey
    $window.FormBorderStyle=[System.Windows.Forms.FormBorderStyle]::None
    $window.KeyPreview=$true
    $window.WindowState=[System.Windows.Forms.FormWindowState]::Normal
    $window.ForeColor=[System.Drawing.Color]::White
    # The desktop window is an ordinary taskbar application, never an always-on-top overlay.
    $window.ShowInTaskbar=$true
    $window.TopMost=$false
    Set-TalepWindowIcon $window
    # The splash is intentionally compact. The real window MUST resize the
    # entire WebView host: explicitly calculate every container's bounds.
    # Relying on a nested TableLayoutPanel left the host at the splash size
    # on certain Windows DPI/PowerShell/WinForms combinations.
    $script:workspaceMode=$false
    # Pseudo-maximize keeps the custom borderless window INSIDE the monitor's
    # WorkingArea; unlike native Maximized it does not cover the taskbar.
    $script:workspaceExpanded=$false
    $script:restoreBounds=$null
    $window.Padding=New-Object System.Windows.Forms.Padding(0)
    $layout=New-Object System.Windows.Forms.Panel
    $layout.Dock=[System.Windows.Forms.DockStyle]::None
    $layout.Margin=New-Object System.Windows.Forms.Padding(0)
    $layout.Padding=New-Object System.Windows.Forms.Padding(0)
    $window.Controls.Add($layout)

    $hostPanel=New-Object System.Windows.Forms.Panel
    $hostPanel.Dock=[System.Windows.Forms.DockStyle]::None
    $hostPanel.Margin=New-Object System.Windows.Forms.Padding(0)
    $hostPanel.Padding=New-Object System.Windows.Forms.Padding(0)
    $layout.Controls.Add($hostPanel)

    $titleBar=New-Object System.Windows.Forms.Panel
    $titleBar.Dock=[System.Windows.Forms.DockStyle]::None
    $titleBar.Margin=New-Object System.Windows.Forms.Padding(0)
    # Flat in-app command rail (not a Windows frame or a drawn outer border).
    $titleBar.BackColor=[Drawing.Color]::FromArgb(16,45,65)
    $layout.Controls.Add($titleBar)
    $titleBar.BringToFront()
    $script:layout=$layout
    $script:hostPanel=$hostPanel
    $script:titleBar=$titleBar

    function Sync-DesktopContentBounds {
        # Native WinForms form bounds are the source of truth; never reuse
        # splash dimensions when the application transitions to its workspace.
        if (!$window -or $window.IsDisposed -or !$script:layout) { return }
        $cw=[Math]::Max(1,[int]$window.ClientSize.Width)
        $ch=[Math]::Max(1,[int]$window.ClientSize.Height)
        # No painted frame, margin or Windows-style border. The WebView fills
        # every available pixel beneath the 40 px integrated control strip.
        $lx=0; $ly=0
        $lw=$cw
        $lh=$ch
        $barHeight=if($script:workspaceMode){40}else{0}
        $hostHeight=[Math]::Max(1,$lh-$barHeight)
        $script:layout.SetBounds($lx,$ly,$lw,$lh)
        $script:titleBar.SetBounds(0,0,$lw,$barHeight)
        $script:titleBar.Visible=$script:workspaceMode
        $script:hostPanel.SetBounds(0,$barHeight,$lw,$hostHeight)
        if($script:web -and !$script:web.IsDisposed){
            if($script:workspaceMode){
                $script:web.SetBounds(0,0,$lw,$hostHeight)
            } else {
                # Keep WebView alive at usable viewport dimensions but wholly
                # OUTSIDE the splash host. The browser loader (and its scrollbar)
                # must never peek through transparent splash areas.
                $script:web.SetBounds(-2400,0,1200,800)
            }
        }
        if($splash -and !$splash.IsDisposed){
            $splash.SetBounds(0,0,$lw,$hostHeight)
        }
        if($script:workspaceMode){
            $window.BackColor=[Drawing.Color]::FromArgb(16,45,65)
        }
    }

    $captionText=New-Label 'Talep Kontrol' 11 ([Drawing.Color]::FromArgb(229,242,247))
    $captionText.Font=New-Object System.Drawing.Font('Segoe UI',11,[Drawing.FontStyle]::Bold)
    $captionText.TextAlign='MiddleLeft'
    $captionText.Left=45;$captionText.Top=0;$captionText.Height=40;$captionText.Width=390
    $titleBar.Controls.Add($captionText)
    $captionIcon=New-Object System.Windows.Forms.PictureBox
    $captionIcon.SizeMode='Zoom';$captionIcon.Left=14;$captionIcon.Top=8;$captionIcon.Width=24;$captionIcon.Height=24
    $captionIcon.BackColor=[Drawing.Color]::Transparent
    $captionIconFile=Join-Path $Root 'assets\brand\talep-kontrol.ico.png'
    if(Test-Path -LiteralPath $captionIconFile){$captionIcon.Image=[Drawing.Image]::FromFile($captionIconFile)}
    $titleBar.Controls.Add($captionIcon)

    function New-CaptionButton([string]$label,[string]$hint){
        $b=New-Object System.Windows.Forms.Button
        $b.Text=$label
        $b.Width=40;$b.Height=34
        $b.FlatStyle=[System.Windows.Forms.FlatStyle]::Flat
        $b.FlatAppearance.BorderSize=0
        $b.BackColor=[Drawing.Color]::FromArgb(16,45,65)
        $b.ForeColor=[Drawing.Color]::FromArgb(219,236,244)
        $b.Font=New-Object System.Drawing.Font('Segoe UI',12)
        $b.TabStop=$false
        $b.AccessibleName=$hint
        $b.Cursor=[System.Windows.Forms.Cursors]::Hand
        return $b
    }
    $minButton=New-CaptionButton ([string][char]0x2212) 'Simge durumuna küçült'
    $maxButton=New-CaptionButton ([string][char]0x2922) 'Büyüt / önceki boyut'
    $exitButton=New-CaptionButton ([string][char]0x00D7) 'Kapat'
    foreach($b in @($minButton,$maxButton,$exitButton)){$titleBar.Controls.Add($b)}
    $minButton.Add_Click({$window.WindowState=[System.Windows.Forms.FormWindowState]::Minimized})
    function Set-WorkspaceExpanded {
        if (!$script:workspaceMode -or $script:workspaceExpanded) { return }
        # Monitor-local WorkingArea excludes taskbars on every edge and supports
        # multi-monitor setups. Do not use FormWindowState.Maximized here.
        if ($window.WindowState -ne [System.Windows.Forms.FormWindowState]::Normal) {
            $window.WindowState=[System.Windows.Forms.FormWindowState]::Normal
        }
        $script:restoreBounds=$window.Bounds
        $work=[System.Windows.Forms.Screen]::FromControl($window).WorkingArea
        $script:workspaceExpanded=$true
        $window.Bounds=$work
        $maxButton.Text=[string][char]0x2921
        Sync-DesktopContentBounds
    }
    function Restore-WorkspaceExpanded([bool]$forDrag=$false) {
        if (!$script:workspaceExpanded) { return }
        $oldExpanded=$window.Bounds
        $previous=$script:restoreBounds
        $script:workspaceExpanded=$false
        if ($null -eq $previous -or $previous.Width -lt 500 -or $previous.Height -lt 370) {
            $available=[System.Windows.Forms.Screen]::FromControl($window).WorkingArea
            $previous=New-Object System.Drawing.Rectangle -ArgumentList @(
                [int]($available.Left+80),[int]($available.Top+50),
                [int][Math]::Min(1200,$available.Width),[int][Math]::Min(800,$available.Height))
        }
        if ($forDrag) {
            # Behave like Windows: dragging a maximized custom title bar first
            # restores the prior size under the cursor, then begins moving it.
            $cursor=[System.Windows.Forms.Cursor]::Position
            $work=[System.Windows.Forms.Screen]::FromPoint($cursor).WorkingArea
            $width=[Math]::Min([int]$previous.Width,[int]$work.Width)
            $height=[Math]::Min([int]$previous.Height,[int]$work.Height)
            $ratio=[Math]::Max(0,[Math]::Min(1,([double]($cursor.X-$oldExpanded.Left)/[Math]::Max(1,$oldExpanded.Width))))
            $grab=[int]($ratio*$width)
            $x=[Math]::Max($work.Left,[Math]::Min(($work.Right-$width),($cursor.X-$grab)))
            $y=[Math]::Max($work.Top,[Math]::Min(($work.Bottom-$height),($cursor.Y-20)))
            $previous=New-Object System.Drawing.Rectangle -ArgumentList @([int]$x,[int]$y,[int]$width,[int]$height)
        }
        $window.WindowState=[System.Windows.Forms.FormWindowState]::Normal
        $window.Bounds=$previous
        $maxButton.Text=[string][char]0x2922
        Sync-DesktopContentBounds
    }
    $script:toggleSize={
        if ($script:workspaceExpanded) {
            Restore-WorkspaceExpanded
        } else {
            Set-WorkspaceExpanded
        }
    }
    $maxButton.Add_Click({& $script:toggleSize})
    $window.Add_Resize({
        # Minimize remains native; restore/maximize is driven by our custom
        # state so native FormBorderStyle.None never hides the Windows taskbar.
        $maxButton.Text=if($script:workspaceExpanded){[string][char]0x2921}else{[string][char]0x2922}
    })
    $exitButton.Add_Click({$window.Close()})
    $minButton.Add_MouseEnter({$minButton.BackColor=[Drawing.Color]::FromArgb(49,76,96)})
    $minButton.Add_MouseLeave({$minButton.BackColor=[Drawing.Color]::FromArgb(16,45,65)})
    $maxButton.Add_MouseEnter({$maxButton.BackColor=[Drawing.Color]::FromArgb(49,76,96)})
    $maxButton.Add_MouseLeave({$maxButton.BackColor=[Drawing.Color]::FromArgb(16,45,65)})
    $exitButton.Add_MouseEnter({$exitButton.BackColor=[Drawing.Color]::FromArgb(157,66,80)})
    $exitButton.Add_MouseLeave({$exitButton.BackColor=[Drawing.Color]::FromArgb(16,45,65)})
    $titleBar.Add_Resize({
        $exitButton.Left=[Math]::Max(0,$titleBar.ClientSize.Width-44);$exitButton.Top=3
        $maxButton.Left=[Math]::Max(0,$exitButton.Left-40);$maxButton.Top=3
        $minButton.Left=[Math]::Max(0,$maxButton.Left-40);$minButton.Top=3
        $captionText.Width=[Math]::Max(120,$minButton.Left-48)
    })
    $moveHost={param($sender,$e)
        if($e.Button -ne [System.Windows.Forms.MouseButtons]::Left){return}
        if ($script:workspaceExpanded) { Restore-WorkspaceExpanded -forDrag $true }
        [void][TalepDesktopWindow]::ReleaseCapture()
        [void][TalepDesktopWindow]::SendMessage($window.Handle,0xA1,[IntPtr]2,[IntPtr]0)
    }
    $titleBar.Add_MouseDown($moveHost)
    $captionText.Add_MouseDown($moveHost)
    $captionIcon.Add_MouseDown($moveHost)
    $titleBar.Add_DoubleClick({& $script:toggleSize})
    $captionText.Add_DoubleClick({& $script:toggleSize})

    $window.Add_KeyDown({param($sender,$e)
        # F11 is no longer a forced full-screen shortcut.
        if($e.KeyCode -eq [System.Windows.Forms.Keys]::F11){$e.Handled=$true;$e.SuppressKeyPress=$true}
    })
    $splash=New-Object System.Windows.Forms.Panel
    $splash.Dock=[System.Windows.Forms.DockStyle]::None
    $splash.AutoScroll=$false
    $hostPanel.AutoScroll=$false
    # Opaque navy stage during splash so «İletim Direkleri» + Transparent labels
    # composite over the HTML-model background (not the chroma-key cut-out).
    # TransparencyKey is cleared when the workspace opens.
    $splash.BackColor=[Drawing.Color]::FromArgb(11,32,50)
    $hostPanel.Controls.Add($splash)
    # Recalculate at every window state/size change, including edge dragging.
    $window.Add_Resize({Sync-DesktopContentBounds})
    $window.Add_ClientSizeChanged({Sync-DesktopContentBounds})
    $window.Add_Shown({Sync-DesktopContentBounds})
    Sync-DesktopContentBounds

    # Opening background: only HTML «İletim Direkleri» (not the 20-style random set).
    # Design space matches Talep_Kontrol_20_Acilis_Modeli.html W=960 H=540; logo rock stays on top.
    $splashBg=New-Object System.Windows.Forms.PictureBox
    $splashBg.SizeMode='Normal'
    $splashBg.BackColor=[Drawing.Color]::FromArgb(11,32,50)
    $splashBg.Dock=[System.Windows.Forms.DockStyle]::None
    $splash.Controls.Add($splashBg)
    $splashBg.SendToBack()
    function Get-SplashClamp01([double]$v){
        if($v -lt 0){return 0.0}
        if($v -gt 1){return 1.0}
        return $v
    }
    function Get-SplashEase([double]$t){
        $n=Get-SplashClamp01 $t
        return $n*$n*(3.0-2.0*$n)
    }
    function Get-SplashPhase([double]$t,[double]$start,[double]$end){
        $span=$end-$start
        if([Math]::Abs($span) -lt 1e-9){return 0.0}
        return (Get-SplashEase (($t-$start)/$span))
    }
    function Get-SplashMix([double]$a,[double]$b,[double]$t){
        return $a+($b-$a)*$t
    }
    function Get-SplashTint([string]$name,[double]$alpha){
        $a=[int][Math]::Round(255.0*(Get-SplashClamp01 $alpha))
        switch($name){
            'blue'  { return [Drawing.Color]::FromArgb($a,62,149,227) }
            'azure' { return [Drawing.Color]::FromArgb($a,92,187,246) }
            'cyan'  { return [Drawing.Color]::FromArgb($a,69,221,236) }
            'mint'  { return [Drawing.Color]::FromArgb($a,98,235,203) }
            'ice'   { return [Drawing.Color]::FromArgb($a,188,246,255) }
            default { return [Drawing.Color]::FromArgb($a,62,149,227) }
        }
    }
    function Add-SplashPolyPath([Drawing.Graphics]$g,[Drawing.PointF[]]$pts,[string]$tint,[double]$alpha,[double]$width,[bool]$closed){
        if($null -eq $pts -or $pts.Length -lt 2 -or $alpha -le 0.002){return}
        $pen=New-Object Drawing.Pen((Get-SplashTint $tint $alpha),[single][Math]::Max(0.5,$width))
        $pen.LineJoin=[Drawing.Drawing2D.LineJoin]::Round
        $pen.StartCap=[Drawing.Drawing2D.LineCap]::Round
        $pen.EndCap=[Drawing.Drawing2D.LineCap]::Round
        try {
            if($closed){ $g.DrawPolygon($pen,$pts) } else { $g.DrawLines($pen,$pts) }
        } finally { $pen.Dispose() }
    }
    function Add-SplashBeacon([Drawing.Graphics]$g,[single]$x,[single]$y,[double]$strength,[string]$tint){
        if($strength -le 0.002){return}
        foreach($spec in @(@(13.0,0.08,$tint),@(6.0,0.23,$tint),@(2.8,1.0,'ice'))){
            $r=[double]$spec[0]; $a=[double]$spec[1]*$strength; $tn=[string]$spec[2]
            if($a -le 0.002){continue}
            $br=New-Object Drawing.SolidBrush((Get-SplashTint $tn $a))
            try { $g.FillEllipse($br,[single]($x-$r),[single]($y-$r),[single](2.0*$r),[single](2.0*$r)) }
            finally { $br.Dispose() }
        }
    }
    function Get-SplashTracePoints([Drawing.PointF[]]$pts,[double]$fraction){
        $frac=Get-SplashClamp01 $fraction
        if($null -eq $pts -or $pts.Length -lt 1){ return ,@() }
        if($frac -le 0){ return ,@($pts[0]) }
        $dist=0.0
        for($i=1;$i -lt $pts.Length;$i++){
            $dx=[double]$pts[$i].X-[double]$pts[$i-1].X
            $dy=[double]$pts[$i].Y-[double]$pts[$i-1].Y
            $dist+=[Math]::Sqrt($dx*$dx+$dy*$dy)
        }
        $left=$dist*$frac
        $drawn=New-Object System.Collections.Generic.List[Drawing.PointF]
        [void]$drawn.Add($pts[0])
        for($i=1;$i -lt $pts.Length -and $left -gt 0;$i++){
            $ax=[double]$pts[$i-1].X; $ay=[double]$pts[$i-1].Y
            $bx=[double]$pts[$i].X; $by=[double]$pts[$i].Y
            $leg=[Math]::Sqrt(($ax-$bx)*($ax-$bx)+($ay-$by)*($ay-$by))
            if($leg -le 1e-9){continue}
            $q=[Math]::Min(1.0,$left/$leg)
            [void]$drawn.Add((New-Object Drawing.PointF([single](Get-SplashMix $ax $bx $q),[single](Get-SplashMix $ay $by $q))))
            $left-=$leg
        }
        return ,$drawn.ToArray()
    }
    function Update-SplashIletimDirekleri {
        # Port of transmissionTowers() from Talep_Kontrol_20_Acilis_Modeli.html (iletim-direkleri only).
        if($script:ready -or $script:uiSwapDone){return}
        $w=[Math]::Max(1,[int]$splash.ClientSize.Width)
        $h=[Math]::Max(1,[int]$splash.ClientSize.Height)
        if(-not $script:splashBgBitmap -or $script:splashBgBitmap.Width -ne $w -or $script:splashBgBitmap.Height -ne $h){
            if($script:splashBgBitmap){
                if($splashBg.Image -and [object]::ReferenceEquals($splashBg.Image,$script:splashBgBitmap)){
                    $splashBg.Image=$null
                }
                try { $script:splashBgBitmap.Dispose() } catch {}
            }
            $script:splashBgBitmap=New-Object Drawing.Bitmap($w,$h,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
            $splashBg.Image=$script:splashBgBitmap
        }
        $splashBg.SetBounds(0,0,$w,$h)
        $elapsed=([DateTime]::UtcNow-$script:started).TotalSeconds
        if($elapsed -lt 0){$elapsed=0}
        # HTML model duration = 1600ms; hold completed frame after first play.
        $t=Get-SplashClamp01 ($elapsed/1.6)
        $g=[Drawing.Graphics]::FromImage($script:splashBgBitmap)
        try {
            $g.Clear([Drawing.Color]::FromArgb(11,32,50))
            $g.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias
            $g.PixelOffsetMode=[Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            # Soft stage glow (HTML .stage radial), then 960×540 design mapped into panel.
            $glow=New-Object Drawing.Drawing2D.GraphicsPath
            try {
                $glow.AddEllipse([single]($w*0.08),[single]($h*0.10),[single]($w*0.84),[single]($h*0.72))
                $glowBrush=New-Object Drawing.Drawing2D.PathGradientBrush($glow)
                try {
                    $glowBrush.CenterColor=[Drawing.Color]::FromArgb(90,22,57,88)
                    $glowBrush.SurroundColors=@([Drawing.Color]::FromArgb(0,11,32,50))
                    $g.FillPath($glowBrush,$glow)
                } finally { $glowBrush.Dispose() }
            } finally { $glow.Dispose() }
            $designW=960.0; $designH=540.0
            $s=[Math]::Min($w/$designW,$h/$designH)
            $ox=($w-$designW*$s)/2.0
            $oy=($h-$designH*$s)/2.0
            $g.TranslateTransform([single]$ox,[single]$oy)
            $g.ScaleTransform([single]$s,[single]$s)
            $towers=@(
                @{ X=168.0; BaseY=402.0; Height=247.0 },
                @{ X=780.0; BaseY=432.0; Height=272.0 },
                @{ X=873.0; BaseY=391.0; Height=173.0 }
            )
            $armX=New-Object 'double[]' 3
            $armYArr=New-Object 'double[]' 3
            for($i=0;$i -lt 3;$i++){
                $tx=[double]$towers[$i].X; $base=[double]$towers[$i].BaseY; $height=[double]$towers[$i].Height
                $build=Get-SplashPhase $t (0.02+$i*0.1) (0.67+$i*0.075)
                if($build -le 0.002){
                    $armX[$i]=$tx; $armYArr[$i]=$base
                    continue
                }
                $ty=$base-$height*$build
                $stump=@(
                    (New-Object Drawing.PointF([single]($tx-47),[single]$base)),
                    (New-Object Drawing.PointF([single]($tx-21),[single]($base-$height*0.57*$build))),
                    (New-Object Drawing.PointF([single]($tx-9),[single]($ty+12))),
                    (New-Object Drawing.PointF([single]$tx,[single]$ty)),
                    (New-Object Drawing.PointF([single]($tx+9),[single]($ty+12))),
                    (New-Object Drawing.PointF([single]($tx+21),[single]($base-$height*0.57*$build))),
                    (New-Object Drawing.PointF([single]($tx+47),[single]$base))
                )
                $stumpTint=if($i -eq 1){'mint'}else{'blue'}
                Add-SplashPolyPath $g $stump $stumpTint (0.56*$build) 1.75 $true
                for($n=1;$n -lt 6;$n++){
                    $low=Get-SplashMix $base $ty ($n/6.0)
                    $high=Get-SplashMix $base $ty (($n+1)/6.0)
                    $width=Get-SplashMix 46.0 7.0 ($n/6.0)
                    $upper=Get-SplashMix 46.0 7.0 (($n+1)/6.0)
                    $lattice=@(
                        (New-Object Drawing.PointF([single]($tx-$width),[single]$low)),
                        (New-Object Drawing.PointF([single]($tx+$width),[single]$low)),
                        (New-Object Drawing.PointF([single]($tx-$upper),[single]$high)),
                        (New-Object Drawing.PointF([single]($tx+$upper),[single]$high)),
                        (New-Object Drawing.PointF([single]($tx-$width),[single]$low))
                    )
                    Add-SplashPolyPath $g $lattice 'azure' (0.43*$build) 1.0 $false
                }
                $armY=$ty+$height*0.2*$build
                $armSpanTarget=69.0
                if($i -eq 2){ $armSpanTarget=45.0 }
                $armW=Get-SplashMix 0.0 $armSpanTarget $build
                $armPts=@(
                    (New-Object Drawing.PointF([single]($tx-$armW),[single]($armY+12))),
                    (New-Object Drawing.PointF([single]$tx,[single]($armY-7))),
                    (New-Object Drawing.PointF([single]($tx+$armW),[single]($armY+12))),
                    (New-Object Drawing.PointF([single]($tx-$armW),[single]($armY+12)))
                )
                Add-SplashPolyPath $g $armPts 'cyan' (0.86*$build) 1.2 $false
                $basePts=@(
                    (New-Object Drawing.PointF([single]($tx-68),[single]$base)),
                    (New-Object Drawing.PointF([single]($tx+69),[single]$base))
                )
                Add-SplashPolyPath $g $basePts 'blue' (0.42*$build) 1.0 $false
                Add-SplashBeacon $g ([single]$tx) ([single]$ty) (0.62*$build) 'cyan'
                $armX[$i]=$tx; $armYArr[$i]=$armY+12.0
            }
            foreach($yOffset in @(0,1,2)){
                for($i=0;$i -lt 2;$i++){
                    $ax=$armX[$i]; $ay=$armYArr[$i]
                    $bx=$armX[$i+1]; $by=$armYArr[$i+1]
                    $wire=New-Object 'Drawing.PointF[]' 34
                    $sagAmp=35.0
                    if($i -ne 0){ $sagAmp=21.0 }
                    for($k=0;$k -lt 34;$k++){
                        $q=$k/33.0
                        $sag=[Math]::Sin([Math]::PI*$q)*$sagAmp+$yOffset*10.0
                        $wire[$k]=New-Object Drawing.PointF(
                            [single](Get-SplashMix $ax $bx $q),
                            [single]((Get-SplashMix $ay $by $q)+$sag)
                        )
                    }
                    $frac=Get-SplashPhase $t (0.39+$i*0.13) (0.91+$i*0.07)
                    $drawn=Get-SplashTracePoints $wire $frac
                    if($drawn -and $drawn.Length -ge 2){
                        Add-SplashPolyPath $g $drawn 'cyan' 0.47 1.15 $false
                    }
                }
            }
        } finally { $g.Dispose() }
        $splashBg.Invalidate()
    }
    Update-SplashIletimDirekleri

    # Logo/banner panel: Halit «sağa sola dönen» rock — code-driven (not the cyan dots).
    # Static banner is the brand source; GIF asset remains packaged but is not the driver.
    $brand=New-Object System.Windows.Forms.PictureBox
    $brand.SizeMode='Normal';$brand.Width=320;$brand.Height=156
    $brand.BackColor=[System.Drawing.Color]::Transparent
    $animatedLogo=Join-Path $Root 'assets\brand\talep-kontrol-acilis.gif'
    $brandFile=$LogoFile
    if(-not (Test-Path -LiteralPath $brandFile -PathType Leaf) -and (Test-Path -LiteralPath $animatedLogo -PathType Leaf)){
        $brandFile=$animatedLogo
    }
    if(Test-Path -LiteralPath $brandFile){
        $b=[IO.File]::ReadAllBytes($brandFile)
        $script:brandStream=New-Object IO.MemoryStream(,$b)
        $loaded=[Drawing.Image]::FromStream($script:brandStream)
        # Freeze first frame if a multi-frame GIF was the only available source.
        $script:brandMaster=New-Object Drawing.Bitmap($loaded.Width,$loaded.Height,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $gMaster=[Drawing.Graphics]::FromImage($script:brandMaster)
        try {
            $gMaster.Clear([Drawing.Color]::Transparent)
            $gMaster.DrawImage($loaded,0,0,$loaded.Width,$loaded.Height)
        } finally { $gMaster.Dispose() }
        try { $loaded.Dispose() } catch {}
    }
    function Update-SplashBrandRock {
        # Prominent brand rock (±5.5°) with smooth ease-in-out — continuous timer, no harmonic snap.
        if($script:ready -or $script:uiSwapDone){return}
        if(-not $script:brandMaster){return}
        $w=[Math]::Max(1,[int]$script:brandLayout.Width)
        $h=[Math]::Max(1,[int]$script:brandLayout.Height)
        if(-not $script:brandRockBitmap -or $script:brandRockBitmap.Width -ne $w -or $script:brandRockBitmap.Height -ne $h){
            if($script:brandRockBitmap){
                if($brand.Image -and [object]::ReferenceEquals($brand.Image,$script:brandRockBitmap)){
                    $brand.Image=$null
                }
                try { $script:brandRockBitmap.Dispose() } catch {}
            }
            $script:brandRockBitmap=New-Object Drawing.Bitmap($w,$h,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
            $brand.Image=$script:brandRockBitmap
        }
        $elapsed=([DateTime]::UtcNow-$script:started).TotalSeconds
        if($elapsed -lt 0){$elapsed=0}
        # ~3.0s cycle: first shared more-visible rock pace (not the soft 3.4s).
        $period=3.0
        $phase=($elapsed/$period)*(2.0*[Math]::PI)
        # Pure sine → natural ease-in-out at turnarounds (no 3rd-harmonic snap).
        $wave=[Math]::Sin($phase)
        # Prominent amplitude (first shared ±5.5° feel); livelier via fluid continuous draw.
        $angle=5.5*$wave
        # Sub-pixel sway inside the draw transform (avoids integer Left jitter).
        $swayX=10.0*$wave
        $g=[Drawing.Graphics]::FromImage($script:brandRockBitmap)
        try {
            $g.Clear([Drawing.Color]::Transparent)
            $g.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias
            $g.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $g.PixelOffsetMode=[Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $g.TranslateTransform(($w/2.0)+$swayX,($h/2.0))
            $g.RotateTransform([single]$angle)
            # Margin so ±5.5° corners stay inside the panel.
            $pad=0.90
            $src=$script:brandMaster
            $scale=[Math]::Min(($w*$pad)/[double]$src.Width,($h*$pad)/[double]$src.Height)
            $dw=$src.Width*$scale
            $dh=$src.Height*$scale
            $g.DrawImage($src,[single](-$dw/2.0),[single](-$dh/2.0),[single]$dw,[single]$dh)
        } finally { $g.Dispose() }
        $brand.Left=[int]$script:brandLayout.Left
        $brand.Top=[int]$script:brandLayout.Top
        $brand.Invalidate()
    }
    if($script:brandMaster){
        $script:brandLayout=@{ Left=0; Top=0; Width=$brand.Width; Height=$brand.Height }
        Update-SplashBrandRock
    }
    $splash.Controls.Add($brand)
    $brand.BringToFront()
    $splashBg.SendToBack()
    $splashClose=New-Object System.Windows.Forms.Button
    $splashClose.Text='X'
    $splashClose.AccessibleName='Açılış ekranını kapat'
    $splashClose.Size=New-Object Drawing.Size(25,25)
    $splashClose.FlatStyle='Flat'
    $splashClose.BackColor=[Drawing.Color]::Transparent
    $splashClose.ForeColor=[Drawing.Color]::White
    $splashClose.FlatAppearance.BorderSize=0
    $splashClose.FlatAppearance.MouseOverBackColor=[Drawing.Color]::Transparent
    $splashClose.FlatAppearance.MouseDownBackColor=[Drawing.Color]::Transparent
    $splashClose.Add_Click({$window.Close()})
    $brand.Controls.Add($splashClose)
    $splashClose.BringToFront()
    $loading=New-Label 'Talep Kontrol hazırlanıyor' 15 ([Drawing.Color]::White)
    $loading.Font=New-Object System.Drawing.Font('Segoe UI',15,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Point)
    $loading.BackColor=[Drawing.Color]::Transparent
    $loading.TextAlign='MiddleCenter';$loading.Height=40;$splash.Controls.Add($loading)
    $detail=New-Label 'Çalışma alanınız hazırlanıyor' 11 ([Drawing.Color]::FromArgb(0,205,234))
    $detail.BackColor=[Drawing.Color]::Transparent
    $detail.TextAlign='MiddleCenter';$detail.Height=58;$splash.Controls.Add($detail)
    # Three compact cyan dots (Halit: smaller/less prominent than SPLASH-ANIM-001).
    # Keep soft brightness + mild lift + size pulse; logo rock stays separate.
    $script:dotFonts=@(
        (New-Object System.Drawing.Font('Segoe UI',11,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Point)),
        (New-Object System.Drawing.Font('Segoe UI',13,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Point)),
        (New-Object System.Drawing.Font('Segoe UI',15,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Point))
    )
    $script:dotsLayoutTop=0
    $script:dotsLayoutLeft=0
    $script:dotsGap=28
    $script:dotBox=26
    $dots=@()
    for($i=0;$i -lt 3;$i++){
        $dot=New-Label ([string][char]0x25CF) 13 ([Drawing.Color]::FromArgb(0,150,175))
        $dot.BackColor=[Drawing.Color]::Transparent
        $dot.Width=$script:dotBox;$dot.Height=$script:dotBox;$dot.TextAlign='MiddleCenter'
        $dot.Font=$script:dotFonts[1]
        $splash.Controls.Add($dot)
        $dots+=,$dot
    }
    # Kept for the error path, hidden during normal loading.
    $progress=New-Object System.Windows.Forms.ProgressBar
    $progress.Style='Blocks';$progress.Width=210;$progress.Height=3;$progress.Visible=$false
    $splash.Controls.Add($progress)
    $openLog=New-Object System.Windows.Forms.Button
    $openLog.Text='Hata günlüğünü aç';$openLog.Width=180;$openLog.Height=36
    $openLog.FlatStyle='Flat';$openLog.BackColor=[Drawing.Color]::FromArgb(235,239,244)
    $openLog.ForeColor=[Drawing.Color]::Black;$openLog.Visible=$false
    $openLog.Add_Click({if(Test-Path -LiteralPath $Log){Start-Process -FilePath 'notepad.exe' -ArgumentList ('"'+$Log+'"')}})
    $splash.Controls.Add($openLog)
    $retry=New-Object System.Windows.Forms.Button
    $retry.Text='Tekrar Dene';$retry.Width=125;$retry.Height=36;$retry.Visible=$false
    $retry.BackColor=[Drawing.Color]::FromArgb(235,239,244);$retry.ForeColor=[Drawing.Color]::Black
    $retry.Add_Click({$window.Close();Start-Process -FilePath 'wscript.exe' -ArgumentList ('"'+(Join-Path $Root 'ACILIS.vbs')+'"') -WindowStyle Hidden})
    $splash.Controls.Add($retry)
    $window.Add_Resize({
        $w=$splash.ClientSize.Width;$h=$splash.ClientSize.Height
        if($w -le 0 -or $h -le 0){return}
        if(-not $script:ready){ Update-SplashIletimDirekleri }
        $brand.Width=[Math]::Min(340,[Math]::Max(260,$w-56))
        $brand.Height=156
        $script:brandLayout=@{
            Left=[int](($w-$brand.Width)/2)
            Top=[Math]::Max(16,[int](($h-390)/2)+18)
            Width=$brand.Width
            Height=$brand.Height
        }
        $brand.Left=[int]$script:brandLayout.Left
        $brand.Top=[int]$script:brandLayout.Top
        # Close control sits on the upper-right of the logo panel (axis-aligned).
        $splashClose.Left=[Math]::Max(0,$brand.Width-$splashClose.Width-4)
        $splashClose.Top=4
        $splashClose.BringToFront()
        $splashBg.SendToBack()
        if(-not $script:ready){ Update-SplashBrandRock }
        $loading.Width=[Math]::Min(475,$w-36)
        $loading.Left=[int](($w-$loading.Width)/2)
        $loading.Top=$brand.Bottom+2
        $loading.Height=32
        $detail.Width=[Math]::Min(480,$w-42)
        $detail.Left=[int](($w-$detail.Width)/2)
        $detail.Top=$loading.Bottom+1
        $detail.Height=51
        $span=($script:dotsGap*($dots.Count-1))+$script:dotBox
        $script:dotsLayoutLeft=[int](($w-$span)/2)
        $script:dotsLayoutTop=$detail.Bottom+10
        for($i=0;$i -lt $dots.Count;$i++){
            $dots[$i].Width=$script:dotBox;$dots[$i].Height=$script:dotBox
            $dots[$i].Left=$script:dotsLayoutLeft+($script:dotsGap*$i)
            $dots[$i].Top=$script:dotsLayoutTop
        }
        $progress.Left=[int](($w-$progress.Width)/2)
        $progress.Top=$detail.Bottom+10
        $openLog.Left=[int](($w-315)/2)
        $openLog.Top=$script:dotsLayoutTop+$script:dotBox+10
        $retry.Left=$openLog.Right+10
        $retry.Top=$openLog.Top
    })

    # Show the workspace only after the HTML application's initial data boot
    # completes; NavigationCompleted alone means only that HTML was fetched.
    function Show-TalepUpdateResult([string]$result) {
        $json = ConvertTo-Json -InputObject $result -Compress
        [void]$script:web.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('talep-update-result',{detail:$json}));")
    }
    $updateTimer=New-Object System.Windows.Forms.Timer
    $updateTimer.Interval=500
    $updateTimer.Add_Tick({
        if (!$script:updateCheck.Process.HasExited) { return }
        $updateTimer.Stop()
        try {
            $result='kontrol_basarisiz'
            $st=$null
            if (Test-Path -LiteralPath $script:updateCheck.Status -PathType Leaf) {
                try { $st = Get-Content -LiteralPath $script:updateCheck.Status -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $st=$null }
            }
            if ($script:updateCheck.Process.ExitCode -eq 0 -and $st -and $st.result) {
                $result=[string]$st.result
            } elseif ($st -and $st.result) {
                $result=[string]$st.result
            }
            # Periodic checks: only notify when action is needed / failed (not every "guncel").
            if ($result -in @('guncelleme_hazir','paket_bozuk','yayin_yok','servis_acik','kontrol_basarisiz','guncellendi')) {
                if ($st -and ($st.error -or $st.remoteReleaseId -or $st.result)) {
                    $payload = (@{
                        result=[string]$result
                        error=[string]$st.error
                        remoteReleaseId=[string]$st.remoteReleaseId
                        localReleaseId=[string]$st.localReleaseId
                    } | ConvertTo-Json -Compress)
                    [void]$script:web.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('talep-update-result',{detail:$payload}));")
                } else {
                    Show-TalepUpdateResult $result
                }
            }
        } catch {
            try { Show-TalepUpdateResult 'kontrol_basarisiz' } catch {}
        } finally {
            $script:updateCheck.Process.Dispose()
            Remove-Item -LiteralPath $script:updateCheck.Status -Force -ErrorAction SilentlyContinue
            $script:updateCheck=$null
        }
    })
    function Open-TalepWorkspace {
        # Halit: native splash must not wait for JS source sync.
        # Health already OK before WebView starts; NavigationCompleted is enough
        # to reveal the workspace. In-page #loadingScreen owns progressive stages.
        if($script:uiSwapDone -or !$script:navigationReady){return}
        $script:uiSwapDone=$true
        $script:ready=$true
        $timer.Stop()
        try {
            $window.SuspendLayout()
            $window.TransparencyKey=[Drawing.Color]::Empty
            $window.BackColor=[Drawing.Color]::FromArgb(16,45,65)
            $script:workspaceMode=$true
            $splash.Visible=$false
            try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | Workspace opened (navigationReady; bootPageReady='+$script:bootPageReady+')') -Encoding UTF8 } catch {}
            $screen=[System.Windows.Forms.Screen]::FromControl($window).WorkingArea
            $desiredW=[int][Math]::Min(1600,[Math]::Max(1,$screen.Width*0.92))
            $desiredH=[int][Math]::Min(960,[Math]::Max(1,$screen.Height*0.90))
            $minW=[int][Math]::Min(860,$desiredW)
            $minH=[int][Math]::Min(600,$desiredH)
            $window.MinimumSize=New-Object System.Drawing.Size($minW,$minH)
            $window.WindowState=[System.Windows.Forms.FormWindowState]::Normal
            # A normal-size workspace starts centered; pseudo-maximize uses
            # Screen.WorkingArea when requested via the custom titlebar control.
            $script:workspaceExpanded=$false
            $script:restoreBounds=$null
            $window.MaximizedBounds=$screen
            $window.Size=New-Object System.Drawing.Size($desiredW,$desiredH)
            $window.Location=New-Object System.Drawing.Point(([int]($screen.Left+($screen.Width-$desiredW)/2)),([int]($screen.Top+($screen.Height-$desiredH)/2)))
            $window.EnableEdgeResize=$true
            $window.Text='Talep Kontrol'
            Sync-DesktopContentBounds
            $script:web.BringToFront()
            $titleBar.BringToFront()
            $window.ResumeLayout($true)
            $titleBar.PerformLayout()
            $script:web.PerformLayout()
            $window.Invalidate($true)
            $window.Activate()
            try {
                if ($env:TALEP_UPDATE_RESULT) {
                    if ($env:TALEP_UPDATE_ERROR -or $env:TALEP_UPDATE_RESULT -in @('paket_bozuk','kontrol_basarisiz','guncelleme_hazir','servis_acik')) {
                        $launchPayload = (@{
                            result=[string]$env:TALEP_UPDATE_RESULT
                            error=[string]$env:TALEP_UPDATE_ERROR
                        } | ConvertTo-Json -Compress)
                        [void]$script:web.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('talep-update-result',{detail:$launchPayload}));")
                    } else {
                        Show-TalepUpdateResult $env:TALEP_UPDATE_RESULT
                    }
                }
                if ($BackgroundUpdatePlan) {
                    $script:BackgroundUpdatePlan = $BackgroundUpdatePlan
                    $script:StartTalepBgUpdateCheck = {
                        if ($script:updateCheck -and $script:updateCheck.Process -and !$script:updateCheck.Process.HasExited) { return }
                        $statusPath = Join-Path $script:BackgroundUpdatePlan.WorkDir ('update-bg-'+[guid]::NewGuid().ToString('N')+'.json')
                        $argList = New-Object System.Collections.Generic.List[string]
                        foreach ($a in @($script:BackgroundUpdatePlan.Args)) { [void]$argList.Add([string]$a) }
                        for ($i=0; $i -lt $argList.Count; $i++) {
                            if ($argList[$i] -eq '--status-file' -and ($i+1) -lt $argList.Count) {
                                $argList[$i+1] = '"'+$statusPath+'"'
                            }
                        }
                        [void]$argList.Add('--check-only')
                        $process=Start-Process -FilePath $script:BackgroundUpdatePlan.Python -ArgumentList $argList.ToArray() `
                            -WorkingDirectory $script:BackgroundUpdatePlan.WorkDir -WindowStyle Hidden -PassThru
                        $script:updateCheck=@{Process=$process; Status=$statusPath}
                        $updateTimer.Start()
                    }
                    & $script:StartTalepBgUpdateCheck
                    if (-not $script:packageWatchTimer) {
                        $script:packageWatchTimer = New-Object System.Windows.Forms.Timer
                        $script:packageWatchTimer.Interval = 600000  # 10 dk: oturumda ağ Aktif değişimini yakala
                        $script:packageWatchTimer.Add_Tick({ try { & $script:StartTalepBgUpdateCheck } catch {} })
                        $script:packageWatchTimer.Start()
                    }
                }
            } catch {
                Show-TalepUpdateResult 'kontrol_basarisiz'
            }
        } catch {
            $window.ResumeLayout($true)
            Show-Error ('Ana pencere açılamadı: '+$_.Exception.Message)
        }
    }

    $window.Add_Shown({$window.Width=$window.Width+1;$window.Width=$window.Width-1})
    $timer=New-Object System.Windows.Forms.Timer
    # ~25 fps keeps color/lift easing fluid without heavy GDI churn.
    $timer.Interval=40
    $timer.Add_Tick({
        if($script:ready){return}
        $script:tickCount++
        # HTML «İletim Direkleri» background + first-version logo rock (not the three dots).
        Update-SplashIletimDirekleri
        Update-SplashBrandRock
        # Time-based phase (2.6s cycle): smoother than tick-count sine steps.
        $elapsed=([DateTime]::UtcNow-$script:started).TotalSeconds
        if($elapsed -lt 0){$elapsed=0}
        $period=2.6
        $twoPi=2.0*[Math]::PI
        for($i=0;$i -lt $dots.Count;$i++){
            $phase=(($elapsed/$period)*$twoPi)-($i*($twoPi/3.0))
            $s=[Math]::Sin($phase)
            # Smoothstep on normalized sine → softer attack/release than raw sine.
            $t=0.5+0.5*$s
            $ease=$t*$t*(3.0-2.0*$t)
            # Motion 1 — brightness: muted teal → brand cyan (0,205,234).
            $r=[int](28+(0-28)*$ease)
            $g=[int](118+(205-118)*$ease)
            $b=[int](138+(234-138)*$ease)
            if($r -lt 0){$r=0};if($r -gt 255){$r=255}
            if($g -lt 0){$g=0};if($g -gt 255){$g=255}
            if($b -lt 0){$b=0};if($b -gt 255){$b=255}
            $dots[$i].ForeColor=[Drawing.Color]::FromArgb($r,$g,$b)
            # Motion 2 — mild vertical lift (subtle; logo rock carries presence).
            $lift=[int][Math]::Round(-3.0*$ease)
            $dots[$i].Top=$script:dotsLayoutTop+$lift
            # Motion 3 — size pulse via cached fonts (no per-tick Font alloc).
            $fi=0
            if($ease -ge 0.66){$fi=2}elseif($ease -ge 0.33){$fi=1}
            if(-not [object]::ReferenceEquals($dots[$i].Font,$script:dotFonts[$fi])){
                $dots[$i].Font=$script:dotFonts[$fi]
            }
            if($script:dotsLayoutLeft -ge 0){
                $dots[$i].Left=$script:dotsLayoutLeft+($script:dotsGap*$i)
            }
        }
        # Health / bootstrap checks ~every 800ms (was every 6×140ms).
        if($script:tickCount%20 -ne 0){return}
        # Splash opens on NavigationCompleted (not JS ready). Keep a longer
        # ceiling for slow Python/WebView2/network bootstrap only.
        if(([DateTime]::UtcNow-$script:started).TotalMinutes -gt 15){Show-Error 'Başlatma zaman aşımına uğradı. Ağ, Python ve WebView2 bileşenlerini kontrol edin.';return}
        if($script:svcProc -and $script:svcProc.HasExited -and $script:svcProc.ExitCode -ne 0){
            Show-Error ('Yerel hizmet başlatılamadı (kod '+$script:svcProc.ExitCode+'). Hata günlüğünü inceleyin.');return
        }
        if($script:sdkProc -and $script:sdkProc.HasExited -and $script:sdkProc.ExitCode -ne 0){
            $err='Windows WebView2 bileşenleri hazırlanamadı.'
            if(Test-Path -LiteralPath $SdkState){$err=(Get-Content -LiteralPath $SdkState -Raw).Trim()}
            Show-Error ($err+' Kurumsal ağda gereken paketlere erişim için BT desteği gerekebilir.');return
        }
        if(!$script:sdkPath -and (Test-Path -LiteralPath $SdkState)){
            $line=(Get-Content -LiteralPath $SdkState -Raw -Encoding UTF8).Trim()
            if($line.StartsWith('FAILED|')){Show-Error $line.Substring(7);return}
            if($line.StartsWith('OK|')){$script:sdkPath=$line.Substring(3).Trim()}
        }
        if(!$script:serverPort){
            $s=Get-SessionService
            if($s){
                if($s.error){Show-Error ('Yerel hizmet: '+[string]$s.error);return}
                if($s.port -ge 8765 -and $s.port -le 8769 -and $s.pid -gt 0){
                    $health=Get-Health ([int]$s.port)
                    if($health -and $health.ok -and $health.app -eq 'Talep Kontrol' -and $health.sessionId -eq $script:SessionId -and [int]$health.servicePid -eq [int]$s.pid){
                        $script:serverPort=[int]$s.port;$script:serverPid=[int]$s.pid
                    }
                }
            }
        }
        if(!$script:sdkPath){$detail.Text='Windows uygulama penceresi hazırlanıyor...';return}
        if(!$script:serverPort){$detail.Text='Veri ve raporlama hizmeti başlatılıyor...';return}
        if($script:webStarted){return}
        $script:webStarted=$true
        try{
            $env:PATH=$script:sdkPath+';'+$env:PATH
            Add-Type -Path (Join-Path $script:sdkPath 'Microsoft.Web.WebView2.Core.dll')
            Add-Type -Path (Join-Path $script:sdkPath 'Microsoft.Web.WebView2.WinForms.dll')
            try {
                $browserVersion=[Microsoft.Web.WebView2.Core.CoreWebView2Environment]::GetAvailableBrowserVersionString()
                if([string]::IsNullOrWhiteSpace($browserVersion)){throw 'Runtime bulunamadi.'}
            } catch { throw 'Microsoft Edge WebView2 Runtime bulunamadi veya yuklenemedi. BT tarafindan WebView2 Runtime kurulumu/onarimi gerekiyor.' }
            # Without a custom user data path WebView2 may try writing beside
            # powershell.exe (Program Files / Windows), leading to E_ACCESSDENIED.
            $webUserData=Join-Path $env:LOCALAPPDATA 'TalepKontrol\WebView2UserData'
            New-Item -ItemType Directory -Path $webUserData -Force -ErrorAction Stop | Out-Null
            $probe=Join-Path $webUserData ('write-check-'+$script:SessionId+'.tmp')
            try{[IO.File]::WriteAllText($probe,'ok');Remove-Item -LiteralPath $probe -Force}
            catch{throw ('WebView2 kullanıcı veri klasörüne yazılamıyor: '+$webUserData+' ('+$_.Exception.Message+')')}
            $script:web=New-Object Microsoft.Web.WebView2.WinForms.WebView2
            $creation=New-Object Microsoft.Web.WebView2.WinForms.CoreWebView2CreationProperties
            $creation.UserDataFolder=$webUserData
            $script:web.CreationProperties=$creation
            $script:web.Dock=[System.Windows.Forms.DockStyle]::None
            $hostPanel.Controls.Add($script:web)
            # Keep splash on top only until first successful navigation, then swap.
            $script:web.BringToFront();$splash.BringToFront()
            Sync-DesktopContentBounds
            $script:web.Add_CoreWebView2InitializationCompleted({param($sender,$e)
                if(!$e.IsSuccess){
                    $why='Bilinmeyen hata'
                    if($e.InitializationException){$why=$e.InitializationException.Message}
                    Show-Error ('WebView2 başlatılamadı: '+$why+'. Kullanıcı veri klasörü: '+(Join-Path $env:LOCALAPPDATA 'TalepKontrol\WebView2UserData')+'. Sorun sürerse kurumsal BT ile WebView2 çalışma izinlerini kontrol edin.')
                    return
                }
                try {$sender.CoreWebView2.Settings.AreDefaultContextMenusEnabled=$false} catch{}
                # Teknik Referanslar: TEDAŞ şartname sitesi X-Frame-Options:SAMEORIGIN gönderir.
                # Uygulama içi iframe için trusted ancestor = localhost GUI origin.
                try {
                    $frameAncestor='http://127.0.0.1:'+$script:serverPort
                    $sender.CoreWebView2.Add_FrameNavigationStarting({param($core,$nav)
                        try {
                            $uri=[string]$nav.Uri
                            if($uri -and ($uri.StartsWith('https://www.tedas.gov.tr',[StringComparison]::OrdinalIgnoreCase) -or $uri.StartsWith('https://tedas.gov.tr',[StringComparison]::OrdinalIgnoreCase))){
                                $nav.AdditionalAllowedFrameAncestors=$frameAncestor
                            }
                        } catch {}
                    })
                } catch {
                    try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | FrameNavigationStarting wire skipped: '+$_.Exception.Message) -Encoding UTF8 } catch {}
                }
                # Optional page messages: ready is no longer a splash gate; boot-error
                # only kills splash if workspace has not opened yet.
                try {
                    $sender.CoreWebView2.Add_WebMessageReceived({param($core,$msg)
                        try {
                            $expected='http://127.0.0.1:'+$script:serverPort+'/'
                            if(!$msg.Source.StartsWith($expected,[System.StringComparison]::OrdinalIgnoreCase)){return}
                            $data=([string]$msg.WebMessageAsJson | ConvertFrom-Json)
                            if($data.type -eq 'talep-ui-ready'){
                                $script:bootPageReady=$true
                                Open-TalepWorkspace
                            } elseif($data.type -eq 'talep-ui-boot-error') {
                                if(-not $script:uiSwapDone){
                                    Show-Error ('Veri hazırlama tamamlanamadı: '+[string]$data.message)
                                } else {
                                    try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | In-page boot error after workspace open: '+[string]$data.message) -Encoding UTF8 } catch {}
                                }
                            } elseif($data.type -eq 'talep-package-apply') {
                                # Dilim A: shutdown → apply Aktif ZIP → relaunch AUTO_BASLAT.
                                try {
                                    $userRoot = Join-Path $env:LOCALAPPDATA 'TalepKontrol'
                                    $workDir = Join-Path $userRoot 'Temp'
                                    New-Item -ItemType Directory -Force -Path $workDir | Out-Null
                                    $helper = Join-Path $workDir ('apply-relaunch-'+[guid]::NewGuid().ToString('N')+'.ps1')
                                    $installDir = $Root
                                    $autoBaslat = Join-Path $Root 'AUTO_BASLAT.ps1'
                                    $updater = Join-Path $Root 'otomatik_guncelleyici.py'
                                    $cfgPath = Join-Path $Root 'config.json'
                                    $helperBody = @"
`$ErrorActionPreference = 'Continue'
`$log = Join-Path '$userRoot' 'Guncelleme\guncelleme.log'
function W(`$t){ try { Add-Content -LiteralPath `$log -Value ((Get-Date -Format s)+' | APPLY | '+`$t) -Encoding UTF8 } catch {} }
W 'Banner apply: servis kapanisi bekleniyor'
Start-Sleep -Seconds 2
`$deadline = (Get-Date).AddSeconds(45)
while((Get-Date) -lt `$deadline){
  `$busy = `$false
  foreach(`$p in 8765..8769){
    try { `$c = New-Object Net.Sockets.TcpClient; `$c.Connect('127.0.0.1',`$p); `$c.Close(); `$busy = `$true; break } catch {}
  }
  if(-not `$busy){ break }
  Start-Sleep -Milliseconds 400
}
`$cfgPath = '$cfgPath'
`$install = '$installDir'
`$userData = '$userRoot'
`$updater = '$updater'
`$auto = '$autoBaslat'
try {
  `$cfg = Get-Content -LiteralPath `$cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
  `$shareActive = [string]`$cfg.update_share
  `$shareRoot = Split-Path -Parent `$shareActive
  `$py = `$null
  foreach(`$tag in @('amd64','arm64','win32')){
    `$c = Join-Path `$install ('_runtime\python313-'+`$tag+'\python.exe')
    if(Test-Path -LiteralPath `$c){ `$py = `$c; break }
  }
  if(-not `$py){
    `$c = Join-Path `$env:LOCALAPPDATA 'Programs\TalepKontrol\Python313\python.exe'
    if(Test-Path -LiteralPath `$c){ `$py = `$c }
  }
  if(-not `$py){ foreach(`$cmd in @(Get-Command python.exe -ErrorAction SilentlyContinue)){ if(`$cmd.Source -and `$cmd.Source -notlike '*\WindowsApps\*'){ `$py = [string]`$cmd.Source; break } } }
  if(-not `$py){ throw 'Python bulunamadi' }
  `$status = Join-Path '$workDir' ('apply-status-'+[guid]::NewGuid().ToString('N')+'.json')
  `$args = @('"' + `$updater + '"','--share-root','"' + `$shareRoot + '"','--install-dir','"' + `$install + '"','--user-data','"' + `$userData + '"','--status-file','"' + `$status + '"')
  W ('Banner apply: kurulum basliyor share='+`$shareRoot)
  `$p = Start-Process -FilePath `$py -ArgumentList `$args -WorkingDirectory '$workDir' -WindowStyle Hidden -Wait -PassThru
  W ('Banner apply: updater exit='+`$p.ExitCode)
} catch { W ('Banner apply hata: '+`$_.Exception.Message) }
W 'Banner apply: AUTO_BASLAT yeniden aciliyor'
Start-Process -FilePath (Join-Path `$PSHOME 'powershell.exe') -ArgumentList @('-NoLogo','-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + `$auto + '"')) -WorkingDirectory (Split-Path -Parent `$auto) -WindowStyle Hidden
"@
                                    Set-Content -LiteralPath $helper -Value $helperBody -Encoding UTF8
                                    $psExe = Join-Path $PSHOME 'powershell.exe'
                                    Start-Process -FilePath $psExe -ArgumentList @('-NoLogo','-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$helper+'"')) -WorkingDirectory $workDir -WindowStyle Hidden | Out-Null
                                    try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | package-apply helper started') -Encoding UTF8 } catch {}
                                    $script:allowClose = $true
                                    $script:closePromptPending = $false
                                    $window.BeginInvoke([Action]{ $window.Close() }) | Out-Null
                                } catch {
                                    try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | package-apply failed: '+$_.Exception.Message) -Encoding UTF8 } catch {}
                                }
                            } elseif($data.type -eq 'talep-close-allow') {
                                # Dilim A2: sayfa kapanışı onayladı (veya in-flight bitti).
                                $script:allowClose = $true
                                $script:closePromptPending = $false
                                $window.BeginInvoke([Action]{ $window.Close() }) | Out-Null
                            } elseif($data.type -eq 'talep-close-cancel') {
                                $script:closePromptPending = $false
                                try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | close cancelled by UI') -Encoding UTF8 } catch {}
                            }
                        }catch{
                            try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | UI message: '+$_.Exception.Message) -Encoding UTF8 } catch {}
                        }
                    })
                } catch { Show-Error ('WebView2 olay bağlantısı kurulamadı: '+$_.Exception.Message) }
            })
            $script:web.Add_NavigationCompleted({param($sender,$e)
                if($e.IsSuccess){
                    $script:navigationReady=$true
                    # Reveal workspace immediately — do not wait for JS full load.
                    Open-TalepWorkspace
                } else {
                    Show-Error ('Uygulama ekranı yüklenemedi: '+$e.WebErrorStatus)
                }
            })
            $script:web.Source=[Uri]('http://127.0.0.1:'+$script:serverPort+'/')
            $detail.Text='Talep Kontrol çalışma alanı açılıyor...'
            try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | WebView navigating http://127.0.0.1:'+$script:serverPort+'/') -Encoding UTF8 } catch {}
        }catch{Show-Error ('Uygulama penceresi açılamadı: '+$_.Exception.Message)}
    })
    $window.Add_Shown({
        try{
            $env:TALEP_LAUNCHER_NO_BROWSER='1'
            $env:TALEP_GUI_SESSION=$script:SessionId
            $env:TALEP_GUI_SHUTDOWN_TOKEN=$script:SessionToken
            $env:TALEP_GUI_STATUS=$script:SessionState
            $pythonBootstrap=Join-Path $Root 'PYTHON_BOOTSTRAP.ps1'
            $sdkPrepare=Join-Path $Root 'WEBVIEW2_HAZIRLA.ps1'
            if(!(Test-Path $pythonBootstrap) -or !(Test-Path $sdkPrepare)){throw 'Kurulum dosyaları eksik.'}
            $psExe=Join-Path $PSHOME 'powershell.exe'
            $script:svcProc=Start-Process -FilePath $psExe -ArgumentList ('-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -File "'+$pythonBootstrap+'"') -WorkingDirectory $Root -WindowStyle Hidden -PassThru
            $script:sdkProc=Start-Process -FilePath $psExe -ArgumentList ('-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -File "'+$sdkPrepare+'" -State "'+$SdkState+'"') -WorkingDirectory $Root -WindowStyle Hidden -PassThru
            $script:started=[DateTime]::UtcNow;$timer.Start()
        }catch{Show-Error ('Başlatma bileşeni çalıştırılamadı: '+$_.Exception.Message)}
    })
    $window.Add_FormClosing({
        param($sender,$e)
        if($script:allowClose -or $script:closed){
            Stop-LocalService
            return
        }
        # Dilim A2: uyarı / in-flight overlay WebView'de; host kapanmayı iptal eder.
        $e.Cancel = $true
        if($script:closePromptPending){
            # İkinci kapat denemesi: UI asılı kaldıysa zorla çıkış.
            $force=[System.Windows.Forms.MessageBox]::Show(
                'Kapanış onayı bekleniyor veya sayfa yanıt vermiyor. Yine de kapatılsın mı?',
                'Talep Kontrol',
                [System.Windows.Forms.MessageBoxButtons]::YesNo,
                [System.Windows.Forms.MessageBoxIcon]::Warning,
                [System.Windows.Forms.MessageBoxDefaultButton]::Button2)
            if($force -eq [System.Windows.Forms.DialogResult]::Yes){
                $script:allowClose = $true
                $script:closePromptPending = $false
                $window.BeginInvoke([Action]{ $window.Close() }) | Out-Null
            }
            return
        }
        $script:closePromptPending = $true
        try {
            if($script:web -and $script:web.CoreWebView2){
                [void]$script:web.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('talep-close-request'));")
            } else {
                $ans=[System.Windows.Forms.MessageBox]::Show(
                    'Talep Kontrol kapatılacak. Devam edilsin mi?',
                    'Talep Kontrol',
                    [System.Windows.Forms.MessageBoxButtons]::YesNo,
                    [System.Windows.Forms.MessageBoxIcon]::Question,
                    [System.Windows.Forms.MessageBoxDefaultButton]::Button2)
                if($ans -eq [System.Windows.Forms.DialogResult]::Yes){
                    $script:allowClose = $true
                    $window.BeginInvoke([Action]{ $window.Close() }) | Out-Null
                }
                $script:closePromptPending = $false
            }
        } catch {
            $script:closePromptPending = $false
            try { Add-Content -LiteralPath $Log -Value ((Get-Date -Format s)+' | GUI | close prompt failed: '+$_.Exception.Message) -Encoding UTF8 } catch {}
        }
    })
    $window.Add_FormClosed({
        $updateTimer.Stop()
        $updateTimer.Dispose()
        if ($script:packageWatchTimer) {
            $script:packageWatchTimer.Stop()
            $script:packageWatchTimer.Dispose()
            $script:packageWatchTimer=$null
        }
        if ($script:updateCheck) {
            # The check may finish writing its durable marker after close.
            $script:updateCheck.Process.Dispose()
        }
        try{if($script:web){$script:web.Dispose()}}catch{}
        try{if($brand.Image){$brand.Image=$null}}catch{}
        try{if($script:brandRockBitmap){$script:brandRockBitmap.Dispose();$script:brandRockBitmap=$null}}catch{}
        try{if($script:brandMaster){$script:brandMaster.Dispose();$script:brandMaster=$null}}catch{}
        try{if($script:brandStream){$script:brandStream.Dispose();$script:brandStream=$null}}catch{}
        try{if($window.Icon){$window.Icon.Dispose()}}catch{}
        if($script:dotFonts){foreach($f in $script:dotFonts){try{if($f){$f.Dispose()}}catch{}}}
    })
    [System.Windows.Forms.Application]::Run($window)
} catch {
    Stop-LocalService
    [System.Windows.Forms.MessageBox]::Show(('Talep Kontrol açılamadı: '+$_.Exception.Message),'Talep Kontrol',[System.Windows.Forms.MessageBoxButtons]::OK,[System.Windows.Forms.MessageBoxIcon]::Error)|Out-Null
    exit 91
}
