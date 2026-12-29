# Libera a porta do Jarvis no firewall para o tablet, testa a conexao a partir dele pelo ADB e atualiza o app se preciso.
# Nunca desinstala o app: isso apagaria o endereco e o token salvos.
# Desfazer o firewall: Remove-NetFirewallRule -DisplayName 'Jarvis - tablet*'
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root 'KMS\logs\tablet.log'
$pkg = 'com.example.jarvis'
$latest = 13   # versionCode do jarvis.apk
$port = 8003

$tokenFile = Join-Path $root '.dashboard_token'
$token = if (Test-Path -LiteralPath $tokenFile) { "$(Get-Content -LiteralPath $tokenFile -Raw)".Trim() } else { '' }

function Say($text) {
    $text = ($text | Out-String -Width 300).Trim()
    if ($token) { $text = $text.Replace($token, '<token>').Replace([uri]::EscapeDataString($token), '<token>') }
    Write-Host $text
    Add-Content -LiteralPath $log -Value $text -Encoding UTF8
}
Set-Content -LiteralPath $log -Value "Verificacao em $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Encoding UTF8

# 1. Firewall: rede privada so para a propria rede local; Tailscale so para os aparelhos dele
try {
    Get-NetFirewallRule -DisplayName 'Jarvis - tablet*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $rule = @{ Direction = 'Inbound'; Action = 'Allow'; Protocol = 'TCP'; LocalPort = $port; ErrorAction = 'Stop' }
    $null = New-NetFirewallRule @rule -DisplayName 'Jarvis - tablet (Wi-Fi)' -Profile Private -RemoteAddress LocalSubnet
    $null = New-NetFirewallRule @rule -DisplayName 'Jarvis - tablet (Tailscale)' -Profile Any -RemoteAddress '100.64.0.0/10'
    Say "Firewall: porta $port liberada."
} catch { Say "Firewall: nao consegui liberar. $($_.Exception.Message)" }

# Uma regra de bloqueio do Python vence a liberacao. So avisa, nao apaga.
$blocks = Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -match 'python' }
foreach ($b in $blocks) { Say "BLOQUEIO: $($b.DisplayName) [$($b.Profile)] $(($b | Get-NetFirewallApplicationFilter).Program)" }

$ips = @()
foreach ($net in Get-NetConnectionProfile) {
    $ip = (Get-NetIPAddress -InterfaceIndex $net.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue).IPAddress | Select-Object -First 1
    Say "Rede: $($net.InterfaceAlias) | $($net.NetworkCategory) | $ip"
    if ($ip) { $ips += $ip }
}
$listen = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $_.LocalAddress }
Say "Jarvis escutando em: $($listen -join ', ')"

# 2. Tablet
$adb = 'D:\dev\android-sdk\platform-tools\adb.exe', "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $adb) { $cmd = Get-Command adb.exe -ErrorAction SilentlyContinue; if ($cmd) { $adb = $cmd.Source } }
if (-not $adb) { Say 'RESULTADO: adb nao encontrado neste PC.'; exit 1 }

& $adb start-server 2>$null
Start-Sleep -Seconds 4   # tempo para um aparelho ja pareado reconectar pelo Wi-Fi
$ids = @(& $adb devices | Select-String '^(\S+)\s+device$' | ForEach-Object { $_.Matches[0].Groups[1].Value })
$tablet = $null
foreach ($id in $ids) {
    $model = "$(& $adb -s $id shell getprop ro.product.model)".Trim()
    Say "Aparelho: $model"
    if (-not $tablet -and $model -match '^SM-X71') { $tablet = $id }
}
if (-not $tablet) {
    Say (& $adb devices)
    Say 'RESULTADO: o Tab S9 nao esta conectado ao adb.'
    exit 1
}

foreach ($ip in $ips) {
    $code = "$(& $adb -s $tablet shell "echo | nc -w 3 $ip $port >/dev/null 2>&1; echo `$?")".Trim()
    Say "Do tablet para ${ip}:$port -> $(if ($code -eq '0') { 'conecta' } else { "nao conecta (codigo $code)" })"
}

function Get-Version {
    $dump = (& $adb -s $tablet shell dumpsys package $pkg) -join "`n"
    if ($dump -match 'versionCode=(\d+)') { [int]$Matches[1] } else { 0 }
}
$installed = Get-Version
Say "Instalada: $installed. Mais atual: $latest."
if ($installed -ge $latest) { Say 'RESULTADO: ja esta na versao mais atual. Nada foi instalado.' }
else {
    Say (& $adb -s $tablet install -r (Join-Path $root 'jarvis.apk') 2>&1)
    if ((Get-Version) -ge $latest) { Say 'RESULTADO: atualizado.' } else { Say 'RESULTADO: a instalacao falhou.' }
}

# 3. Abre o Jarvis no tablet e anota os textos da tela dele e os erros do app (o token nunca vai para o registro)
foreach ($ip in $ips) {
    $ping = & curl.exe -sk -m 5 "https://${ip}:$port/api/ping" 2>&1
    Say "HTTPS no PC por ${ip}: $(if ($ping) { $ping } else { 'sem resposta' })"
}
& $adb -s $tablet logcat -c 2>$null
& $adb -s $tablet shell am force-stop $pkg
Say (& $adb -s $tablet shell monkey -p $pkg -c android.intent.category.LAUNCHER 1 2>&1 | Select-Object -Last 1)
Write-Host 'Abrindo o Jarvis no tablet. Deixe a tela dele ligada e nao toque por 15 segundos...'
Start-Sleep -Seconds 15
$focus = & $adb -s $tablet shell dumpsys window 2>$null | Select-String 'mCurrentFocus' | Select-Object -First 1
Say "Em primeiro plano: $focus"
if ("$focus" -match [regex]::Escape($pkg)) {
    $null = & $adb -s $tablet shell uiautomator dump /sdcard/jarvis_tela.xml 2>&1
    $xml = (& $adb -s $tablet shell cat /sdcard/jarvis_tela.xml) -join ''
    & $adb -s $tablet shell rm -f /sdcard/jarvis_tela.xml
    $texts = [regex]::Matches($xml, 'text="([^"]+)"') | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique -First 60
    Say "Textos na tela:`n$($texts -join "`n")"
}
$appId = "$(& $adb -s $tablet shell pidof $pkg)".Trim()
if ($appId) {
    $errors = & $adb -s $tablet logcat -d -v time "--pid=$appId" '*:W' | Select-Object -Last 40
    Say "Avisos do app:`n$($errors -join "`n")"
} else {
    Say 'O app fechou sozinho.'
    Say (& $adb -s $tablet logcat -d -v time -s 'AndroidRuntime:E' | Select-Object -Last 40)
}
Say 'RESULTADO: diagnostico concluido.'
