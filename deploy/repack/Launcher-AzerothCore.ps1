# AzerothCore 3.3.5a game launcher window: Play button, server status, server list, shortcuts to the control panel.
# Adapted from D:\games\wow-forever\repack\Launcher.ps1 (WinForms GUI shell only).
# Removed: portal / public key / region group / hosts file / certificates / memory key injection / release updater,
# all of which belong to the 1.12 "Forever" client. 3.3.5a uses realmlist.wtf + authserver 3724 + worldserver 8085.
#   .\Launcher-AzerothCore.ps1 -SelfTest  -> build the window, print what it would show, close (no game, no server action)
param([switch]$SelfTest)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$here = $PSScriptRoot
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# --- settings ----------------------------------------------------------------------------------------------------------------------
$cfg = $null
$cfgFile = Join-Path $root 'config\server.json'
if (Test-Path $cfgFile) { try { $cfg = Get-Content $cfgFile -Raw | ConvertFrom-Json } catch { } }
$listFile = Join-Path $root 'config\launcher-servers.json'
function New-Server($name, $address, $authPort, $worldPort) {
    [pscustomobject]@{ name = $name; address = $address; authPort = [int]$authPort; worldPort = [int]$worldPort }
}
$ownServer = New-Server 'This PC (own server)' $(if ($cfg -and $cfg.host) { [string]$cfg.host } else { '127.0.0.1' }) `
    $(if ($cfg -and $cfg.authPort) { $cfg.authPort } else { 3724 }) `
    $(if ($cfg -and $cfg.worldPort) { $cfg.worldPort } else { 8085 })
$script:servers = New-Object System.Collections.ArrayList
[void]$script:servers.Add($ownServer)
$script:selectedName = $ownServer.name
if (Test-Path $listFile) {
    try {
        $j = Get-Content $listFile -Raw | ConvertFrom-Json
        foreach ($e in @($j.servers)) {
            if ($e.name -and $e.address) {
                [void]$script:servers.Add((New-Server ([string]$e.name) ([string]$e.address) `
                    $(if ($e.authPort) { $e.authPort } else { 3724 }) $(if ($e.worldPort) { $e.worldPort } else { 8085 })))
            }
        }
        if ($j.selected) { $script:selectedName = [string]$j.selected }
    } catch { }
}
function Save-Servers {
    $extra = @($script:servers | Select-Object -Skip 1)
    $o = [ordered]@{ selected = $script:selectedName; servers = $extra }
    New-Item -ItemType Directory -Force (Split-Path $listFile) | Out-Null
    ($o | ConvertTo-Json -Depth 4) | Set-Content $listFile -Encoding ASCII
}
function Current-Server {
    $m = $script:servers | Where-Object { $_.name -eq $script:selectedName } | Select-Object -First 1
    if ($m) { $m } else { $script:servers[0] }
}
function Server-IsLocal($srv) { $srv.address -eq '127.0.0.1' -or $srv.address -eq 'localhost' }

# --- colours / fonts -----------------------------------------------------------------------------------------------------------------
$cBg = [Drawing.Color]::FromArgb(20, 22, 34)
$cPanel = [Drawing.Color]::FromArgb(30, 33, 50)
$cGold = [Drawing.Color]::FromArgb(224, 176, 72)
$cGoldDark = [Drawing.Color]::FromArgb(138, 104, 40)
$cText = [Drawing.Color]::FromArgb(226, 222, 210)
$cMute = [Drawing.Color]::FromArgb(140, 140, 150)
$cGreen = [Drawing.Color]::FromArgb(90, 200, 120)
$cRed = [Drawing.Color]::FromArgb(220, 90, 80)
$cAmber = [Drawing.Color]::FromArgb(230, 180, 60)
$fTitle = New-Object Drawing.Font('Georgia', 22, [Drawing.FontStyle]::Bold)
$fSub = New-Object Drawing.Font('Segoe UI', 9)
$fBody = New-Object Drawing.Font('Segoe UI', 10)
$fBtn = New-Object Drawing.Font('Segoe UI', 16, [Drawing.FontStyle]::Bold)
$fSmall = New-Object Drawing.Font('Segoe UI', 8.5)

# --- helpers ---------------------------------------------------------------------------------------------------------------------------
function Test-Port([string]$h, [int]$port) {
    $c = New-Object Net.Sockets.TcpClient
    try {
        $iar = $c.BeginConnect($h, $port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(250)) { try { $c.EndConnect($iar); return $true } catch { return $false } }
        return $false
    } catch { return $false } finally { $c.Close() }
}
function New-Label([string]$text, [int]$x, [int]$y, [int]$w, $font, $color) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $text; $l.Location = New-Object Drawing.Point($x, $y); $l.Size = New-Object Drawing.Size($w, 22)
    $l.Font = $font; $l.ForeColor = $color; $l.BackColor = [Drawing.Color]::Transparent
    $l
}
function New-Button([string]$text, [int]$x, [int]$y, [int]$w, [int]$h, $font) {
    $b = New-Object Windows.Forms.Button
    $b.Text = $text; $b.Location = New-Object Drawing.Point($x, $y); $b.Size = New-Object Drawing.Size($w, $h)
    $b.Font = $font; $b.FlatStyle = 'Flat'; $b.Cursor = 'Hand'; $b.UseVisualStyleBackColor = $false
    $b.FlatAppearance.BorderColor = $cGoldDark; $b.FlatAppearance.BorderSize = 1
    $b.BackColor = $cPanel; $b.ForeColor = $cText
    $b
}

# --- window ------------------------------------------------------------------------------------------------------------------------------
$form = New-Object Windows.Forms.Form
$form.Text = 'AzerothCore 3.3.5a'
$form.ClientSize = New-Object Drawing.Size(520, 440)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedSingle'
$form.MaximizeBox = $false
$form.BackColor = $cBg
$form.ForeColor = $cText

$head = New-Object Windows.Forms.Panel
$head.Location = New-Object Drawing.Point(0, 0); $head.Size = New-Object Drawing.Size(520, 110)
$head.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'ClearTypeGridFit'
    $r = New-Object Drawing.Rectangle(0, 0, 520, 110)
    $br = New-Object Drawing.Drawing2D.LinearGradientBrush($r, [Drawing.Color]::FromArgb(44, 40, 70), $cBg, 90)
    $g.FillRectangle($br, $r); $br.Dispose()
    $pts = New-Object 'System.Collections.Generic.List[Drawing.PointF]'
    for ($i = 0; $i -lt 16; $i++) {
        $rad = if ($i % 2 -eq 0) { 38.0 } else { 16.0 }
        $a = [Math]::PI * $i / 8 - [Math]::PI / 2
        $pts.Add((New-Object Drawing.PointF([single](56 + $rad * [Math]::Cos($a)), [single](55 + $rad * [Math]::Sin($a)))))
    }
    $gb = New-Object Drawing.SolidBrush($cGold)
    $g.FillPolygon($gb, $pts.ToArray())
    $ib = New-Object Drawing.SolidBrush($cBg)
    $g.FillEllipse($ib, 44, 43, 24, 24)
    $f = New-Object Drawing.Font('Georgia', 12, [Drawing.FontStyle]::Bold)
    $g.DrawString('A', $f, $gb, 48, 45)
    $f.Dispose(); $ib.Dispose()
    $g.DrawString('AzerothCore', $fTitle, $gb, 102, 22)
    $sb = New-Object Drawing.SolidBrush($cMute)
    $g.DrawString('3.3.5a  |  zhCN  |  Playerbots', $fSub, $sb, 106, 66)
    $sb.Dispose(); $gb.Dispose()
    $pen = New-Object Drawing.Pen($cGoldDark, 2)
    $g.DrawLine($pen, 0, 108, 520, 108); $pen.Dispose()
})
$form.Controls.Add($head)

$lblPlayingOn = New-Label 'Server' 24 126 60 $fBody $cMute
$cmbServer = New-Object Windows.Forms.ComboBox
$cmbServer.DropDownStyle = 'DropDownList'; $cmbServer.FlatStyle = 'Flat'; $cmbServer.Font = $fBody
$cmbServer.BackColor = $cPanel; $cmbServer.ForeColor = $cText
$cmbServer.Location = New-Object Drawing.Point(88, 123); $cmbServer.Size = New-Object Drawing.Size(250, 28)
$btnAdd = New-Button 'Add...' 346 122 70 28 $fSmall
$btnRemove = New-Button 'Remove' 424 122 72 28 $fSmall
$form.Controls.AddRange(@($lblPlayingOn, $cmbServer, $btnAdd, $btnRemove))
function Fill-Servers {
    $cmbServer.Items.Clear()
    foreach ($x in $script:servers) { [void]$cmbServer.Items.Add($x.name) }
    $i = $cmbServer.Items.IndexOf($script:selectedName)
    $cmbServer.SelectedIndex = $(if ($i -ge 0) { $i } else { 0 })
}

$card = New-Object Windows.Forms.Panel
$card.Location = New-Object Drawing.Point(24, 164); $card.Size = New-Object Drawing.Size(472, 104); $card.BackColor = $cPanel
$form.Controls.Add($card)
$lblSrvName = New-Label 'Server' 16 12 100 $fBody $cMute
$lblSrv = New-Label '...' 120 12 340 $fBody $cText
$lblLoginName = New-Label 'Login' 16 40 100 $fBody $cMute
$lblLogin = New-Label '...' 120 40 340 $fBody $cText
$lblVerName = New-Label 'Core' 16 68 100 $fBody $cMute
$lblVer = New-Label 'AzerothCore 3.3.5a (Playerbots)' 120 68 340 $fBody $cText
foreach ($c in $lblSrvName, $lblSrv, $lblLoginName, $lblLogin, $lblVerName, $lblVer) { $card.Controls.Add($c) }

$btnPlay = New-Button 'PLAY' 24 304 472 58 $fBtn
$btnPlay.BackColor = $cGold; $btnPlay.ForeColor = [Drawing.Color]::FromArgb(30, 22, 6); $btnPlay.FlatAppearance.BorderColor = $cGold
$btnStart = New-Button 'Start server' 24 372 112 34 $fSmall
$btnPanel = New-Button 'Control panel' 144 372 112 34 $fSmall
$btnConfig = New-Button 'Check config' 264 372 112 34 $fSmall
$btnPatch = New-Button 'zhCN patch' 384 372 112 34 $fSmall
$form.Controls.AddRange(@($btnPlay, $btnStart, $btnPanel, $btnConfig, $btnPatch))
$lblNote = New-Label 'Keep this window open while you play.' 24 412 472 $fSmall $cMute
$form.Controls.Add($lblNote)

# --- state ---------------------------------------------------------------------------------------------------------------------------------
$script:playProc = $null
$script:playLog = Join-Path ([IO.Path]::GetTempPath()) ('azerothcore-play-' + $PID + '.log')
$script:startedServer = $false

function Refresh-Status {
    $srv = Current-Server
    $isLocal = Server-IsLocal $srv
    $btnStart.Visible = $isLocal
    $btnRemove.Visible = ($srv.name -ne $ownServer.name)
    $login = Test-Port $srv.address $srv.authPort
    $world = Test-Port $srv.address $srv.worldPort
    if ($login -and $world) { $lblSrv.Text = 'Online'; $lblSrv.ForeColor = $cGreen }
    elseif ($login -or $world) { $lblSrv.Text = 'Starting...'; $lblSrv.ForeColor = $cAmber }
    else { $lblSrv.Text = $(if ($script:startedServer) { 'Starting... (the first start takes a few minutes)' } else { 'Offline' }); $lblSrv.ForeColor = $(if ($script:startedServer) { $cAmber } else { $cRed }) }
    $lblLogin.Text = $(if ($login) { "Ready ($($srv.address):$($srv.authPort))" } else { 'Not available yet' }); $lblLogin.ForeColor = $(if ($login) { $cGreen } else { $cMute })
    if ($login -and $world) { $script:startedServer = $false }
    $btnStart.Enabled = $isLocal -and -not ($login -or $world) -and -not $script:startedServer
    $running = ($script:playProc -and -not $script:playProc.HasExited)
    $btnPlay.Enabled = (-not $running)
    $btnPlay.Text = $(if ($running) { 'GAME RUNNING' } else { 'PLAY' })
    if ($running -and (Test-Path $script:playLog)) {
        try {
            $line = Get-Content $script:playLog -ErrorAction Stop | Where-Object { $_ -match '\S' } | Select-Object -Last 1
            if ($line) { $lblNote.Text = $line }
        } catch { }
    } elseif (-not $running) {
        $lblNote.Text = 'Keep this window open while you play.'
        if ($script:playProc -and $script:playProc.ExitCode -ne 0) {
            $why = $null
            try { $why = Get-Content ($script:playLog + '.err') -ErrorAction Stop | Where-Object { $_ -match '\S' } | Select-Object -First 1 } catch { }
            if (-not $why) { try { $why = Get-Content $script:playLog -ErrorAction Stop | Where-Object { $_ -match '\S' } | Select-Object -Last 1 } catch { } }
            if ($why) { $lblNote.Text = 'Could not start the game: ' + $why; $lblNote.ForeColor = $cRed }
        } else { $lblNote.ForeColor = $cMute }
    }
}

function Show-AddServer {
    $d = New-Object Windows.Forms.Form
    $d.Text = 'Add a server'; $d.ClientSize = New-Object Drawing.Size(440, 270); $d.StartPosition = 'CenterParent'
    $d.FormBorderStyle = 'FixedDialog'; $d.MaximizeBox = $false; $d.MinimizeBox = $false; $d.BackColor = $cBg; $d.ForeColor = $cText
    $fields = @(
        @('Name', 'e.g. Friend''s server', ''),
        @('Address', 'IP address or host name', ''),
        @('Login port', 'authserver (default 3724)', '3724'),
        @('World port', 'worldserver (default 8085)', '8085'))
    $boxes = @{}
    $y = 18
    foreach ($f in $fields) {
        $d.Controls.Add((New-Label $f[0] 18 ($y + 3) 100 $fBody $cMute))
        $t = New-Object Windows.Forms.TextBox
        $t.Location = New-Object Drawing.Point(124, $y); $t.Size = New-Object Drawing.Size(296, 26); $t.Font = $fBody
        $t.BackColor = $cPanel; $t.ForeColor = $cText; $t.BorderStyle = 'FixedSingle'; $t.Text = $f[2]
        $d.Controls.Add($t); $boxes[$f[0]] = $t
        $d.Controls.Add((New-Label $f[1] 124 ($y + 28) 296 $fSmall $cMute))
        $y += 54
    }
    $ok = New-Button 'Add server' 124 236 140 34 $fBody
    $ok.BackColor = $cGold; $ok.ForeColor = [Drawing.Color]::FromArgb(30, 22, 6)
    $cancel = New-Button 'Cancel' 280 236 140 34 $fBody
    $d.Controls.AddRange(@($ok, $cancel))
    $d.AcceptButton = $ok; $d.CancelButton = $cancel
    $script:addResult = $null
    $ok.Add_Click({
        $n = $boxes['Name'].Text.Trim(); $ad = $boxes['Address'].Text.Trim()
        $ap = 0; $wp = 0
        $err = $null
        if (-not $n) { $err = 'Give the server a name.' }
        elseif ($script:servers | Where-Object { $_.name -eq $n }) { $err = 'A server with that name already exists.' }
        elseif (-not $ad -or $ad -match '[\s/]') { $err = 'Enter the IP address or host name of the server.' }
        elseif (-not [int]::TryParse($boxes['Login port'].Text, [ref]$ap) -or $ap -lt 1 -or $ap -gt 65535) { $err = 'Login port must be 1-65535.' }
        elseif (-not [int]::TryParse($boxes['World port'].Text, [ref]$wp) -or $wp -lt 1 -or $wp -gt 65535) { $err = 'World port must be 1-65535.' }
        if ($err) { [Windows.Forms.MessageBox]::Show($err, 'Add a server') | Out-Null; return }
        $script:addResult = New-Server $n $ad $ap $wp
        $d.DialogResult = 'OK'
    }.GetNewClosure())
    [void]$d.ShowDialog($form)
    $script:addResult
}
$btnAdd.Add_Click({
    $n = Show-AddServer
    if ($n) {
        [void]$script:servers.Add($n); $script:selectedName = $n.name; Save-Servers; Fill-Servers; Refresh-Status
    }
})
$btnRemove.Add_Click({
    $srv = Current-Server
    if ($srv.name -eq $ownServer.name) { return }
    $a = [Windows.Forms.MessageBox]::Show("Remove '" + $srv.name + "' from the list?", 'AzerothCore 3.3.5a', 'YesNo', 'Question')
    if ($a -eq 'Yes') {
        $script:servers.Remove($srv); $script:selectedName = $ownServer.name; Save-Servers; Fill-Servers; Refresh-Status
    }
})
$cmbServer.Add_SelectedIndexChanged({
    if ($cmbServer.SelectedItem -and $cmbServer.SelectedItem -ne $script:selectedName) {
        $script:selectedName = [string]$cmbServer.SelectedItem; try { Save-Servers } catch { }
        Refresh-Status
    }
})

$btnPlay.Add_Click({
    $srv = Current-Server
    if (-not (Test-Port $srv.address $srv.authPort)) {
        $a = [Windows.Forms.MessageBox]::Show('The server does not seem to be online. Start the game anyway?', 'AzerothCore 3.3.5a', 'YesNo', 'Question')
        if ($a -ne 'Yes') { return }
    }
    Remove-Item $script:playLog -ErrorAction SilentlyContinue
    try {
        $script:playProc = Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\Play-AzerothCore.ps1`"", '-Realmlist', $srv.address `
            -RedirectStandardOutput $script:playLog -RedirectStandardError ($script:playLog + '.err') -PassThru -WindowStyle Hidden
        $null = $script:playProc.Handle
    } catch { [Windows.Forms.MessageBox]::Show($_.Exception.Message, 'AzerothCore 3.3.5a') | Out-Null }
    Refresh-Status
})
$btnStart.Add_Click({
    try {
        Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\Start-AzerothCore.ps1`"" -WindowStyle Minimized
        $script:startedServer = $true
    } catch { [Windows.Forms.MessageBox]::Show($_.Exception.Message, 'AzerothCore 3.3.5a') | Out-Null }
    Refresh-Status
})
$btnPanel.Add_Click({ Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\Menu-AzerothCore.ps1`"" })
$btnConfig.Add_Click({ Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\Check-Config.ps1`"" })
$btnPatch.Add_Click({ Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\Apply-ZhCNPatch.ps1`"", '-CheckOnly' -WindowStyle Minimized })

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 2500
$timer.Add_Tick({ try { Refresh-Status } catch { } })
$form.Add_Shown({ Fill-Servers; Refresh-Status; $timer.Start() })
$form.Add_FormClosing({
    $timer.Stop()
    Remove-Item $script:playLog, ($script:playLog + '.err') -ErrorAction SilentlyContinue
})

if ($SelfTest) {
    $form.Show(); Fill-Servers; Refresh-Status
    "server: $($lblSrv.Text); login: $($lblLogin.Text); core: $($lblVer.Text); servers: $($cmbServer.Items.Count)"
    $form.Close()
    return
}
[void]$form.ShowDialog()
