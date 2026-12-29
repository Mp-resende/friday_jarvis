package com.example.jarvis

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.media.AudioManager
import android.media.session.MediaSession
import android.net.Uri
import android.net.http.SslCertificate
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.view.KeyEvent
import android.view.ViewGroup
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import java.security.MessageDigest

class MainActivity : ComponentActivity() {

    private lateinit var webView: WebView
    private val prefs by lazy { getSharedPreferences("jarvis_mobile_prefs", Context.MODE_PRIVATE) }
    private var pendingVoiceConnect = false
    private var isSwitchingHost = false

    private fun extractToken(url: String?): String {
        if (url.isNullOrBlank()) return ""
        return try {
            Uri.parse(url).getQueryParameter("token")?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }
    }

    private fun certSha256(cert: SslCertificate?): String? {
        if (cert == null) return null
        return try {
            val encoded: ByteArray? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                cert.x509Certificate?.encoded
            } else {
                @Suppress("DEPRECATION")
                SslCertificate.saveState(cert).getByteArray("x509-certificate")
            }
            encoded?.let { bytes ->
                MessageDigest.getInstance("SHA-256").digest(bytes)
                    .joinToString("") { "%02x".format(it) }
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun isPortOpen(urlStr: String, timeoutMs: Int): Boolean {
        return try {
            val uri = Uri.parse(urlStr)
            val host = uri.host ?: return false
            val port = if (uri.port > 0) uri.port else if (uri.scheme == "https") 443 else 80
            val socket = java.net.Socket()
            socket.connect(java.net.InetSocketAddress(host, port), timeoutMs)
            socket.close()
            true
        } catch (_: Exception) {
            false
        }
    }

    private var fileChooserCallback: ValueCallback<Array<Uri>>? = null
    private var mediaSession: MediaSession? = null

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uri = result.data?.data
        if (uri != null) {
            fileChooserCallback?.onReceiveValue(arrayOf(uri))
        } else {
            fileChooserCallback?.onReceiveValue(null)
        }
        fileChooserCallback = null
    }

    private val requestMultiplePermissionsLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { permissions ->
        val micGranted = permissions[Manifest.permission.RECORD_AUDIO] == true
        if (micGranted) {
            Toast.makeText(this, "Permissões configuradas com sucesso!", Toast.LENGTH_SHORT).show()
        }
        loadCurrentUrl()
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Força os botões de volume físico a controlarem sempre o volume de mídia (STREAM_MUSIC)
        volumeControlStream = AudioManager.STREAM_MUSIC

        // Se iniciado pelo widget
        if (intent?.getStringExtra("action") == "connect_voice") {
            pendingVoiceConnect = true
        }

        // Migração segura: remove URLs antigas inseguras em HTTP puro
        val savedUrl = prefs.getString("server_url", null)
        if (savedUrl != null && savedUrl.startsWith("http://")) {
            prefs.edit().remove("server_url").apply()
        }
        val savedToken = prefs.getString("api_token", "").orEmpty()
        if (savedToken.isEmpty() && !savedUrl.isNullOrBlank()) {
            val tok = extractToken(savedUrl)
            if (tok.isNotEmpty()) {
                prefs.edit().putString("api_token", tok).apply()
            }
        }

        val rootLayout = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0a1226"))
        }

        ViewCompat.setOnApplyWindowInsetsListener(rootLayout) { view, insets ->
            val systemBars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
            )
            // Aplica padding no topo (status bar + notch), laterais e base (barra de gestos/navegação do Android)
            view.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        webView = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
            setBackgroundColor(Color.parseColor("#0a1226"))

            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                mediaPlaybackRequiresUserGesture = false
                allowFileAccess = true
                cacheMode = WebSettings.LOAD_DEFAULT
                
                // Viewport estrito mobile
                useWideViewPort = false
                loadWithOverviewMode = false
                setSupportZoom(false)
                builtInZoomControls = false
                displayZoomControls = false
            }

            // Ponte nativa (Vibração, Fone Bluetooth, Segundo Plano, Auto-Update)
            addJavascriptInterface(JarvisNativeBridge(this@MainActivity), "JarvisNative")

            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest) {
                    runOnUiThread {
                        val configuredHost = Uri.parse(prefs.getString("server_url", "") ?: "").host
                        val originHost = request.origin?.host
                        val allowedOrigin = configuredHost != null && configuredHost == originHost
                        val micGranted = ContextCompat.checkSelfPermission(
                            this@MainActivity,
                            Manifest.permission.RECORD_AUDIO
                        ) == PackageManager.PERMISSION_GRANTED
                        if (allowedOrigin && micGranted) {
                            request.grant(request.resources)
                        } else {
                            request.deny()
                            if (!micGranted) requestPermissions()
                        }
                    }
                }

                override fun onShowFileChooser(
                    webView: WebView?,
                    filePathCallback: ValueCallback<Array<Uri>>?,
                    fileChooserParams: FileChooserParams?
                ): Boolean {
                    fileChooserCallback?.onReceiveValue(null)
                    fileChooserCallback = filePathCallback
                    val chooseIntent = fileChooserParams?.createIntent() ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                        type = "image/*"
                    }
                    try {
                        fileChooserLauncher.launch(chooseIntent)
                    } catch (_: Exception) {
                        fileChooserCallback?.onReceiveValue(null)
                        fileChooserCallback = null
                        return false
                    }
                    return true
                }
            }

            webViewClient = object : WebViewClient() {
                override fun onReceivedSslError(
                    view: WebView?,
                    handler: SslErrorHandler?,
                    error: SslError?
                ) {
                    val fp = certSha256(error?.certificate)
                    val pinned = prefs.getString("trusted_cert_sha256", null)
                    if (fp != null && pinned != null && fp.equals(pinned, ignoreCase = true)) {
                        handler?.proceed()
                        return
                    }
                    if (fp == null || isFinishing || isDestroyed) {
                        handler?.cancel()
                        return
                    }
                    runOnUiThread {
                        val host = Uri.parse(error?.url ?: "").host ?: "servidor local"
                        AlertDialog.Builder(this@MainActivity)
                            .setTitle("Certificado HTTPS não verificado")
                            .setMessage("O servidor ($host) apresentou um certificado autoassinado.\n\nSHA-256: $fp\n\nDeseja confiar e fixar este certificado?")
                            .setPositiveButton("Confiar e fixar") { _, _ ->
                                prefs.edit().putString("trusted_cert_sha256", fp).apply()
                                handler?.proceed()
                            }
                            .setNegativeButton("Cancelar") { _, _ ->
                                handler?.cancel()
                            }
                            .setOnCancelListener { handler?.cancel() }
                            .show()
                    }
                }

                override fun onPageFinished(view: WebView?, url: String?) {
                    super.onPageFinished(view, url)
                    if (pendingVoiceConnect) {
                        pendingVoiceConnect = false
                        webView.evaluateJavascript("setTimeout(() => window.Voice && window.Voice.connect(), 800)", null)
                    }
                }

                override fun onReceivedError(
                    view: WebView?,
                    request: WebResourceRequest?,
                    error: WebResourceError?
                ) {
                    if (request?.isForMainFrame == true && !isSwitchingHost) {
                        val wifiUrl = prefs.getString("wifi_url", "").orEmpty()
                        val tailscaleUrl = prefs.getString("tailscale_url", "").orEmpty()
                        val currentUrl = prefs.getString("server_url", wifiUrl).orEmpty()
                        val fallbackUrl = if (currentUrl == wifiUrl && tailscaleUrl.isNotBlank()) tailscaleUrl else wifiUrl

                        if (fallbackUrl.isBlank() || fallbackUrl == currentUrl) {
                            showConnectionDialog("Não foi possível conectar ao Jarvis no PC. Verifique o endereço e o token.")
                            return
                        }

                        isSwitchingHost = true
                        Thread {
                            if (isPortOpen(fallbackUrl, 600)) {
                                runOnUiThread {
                                    val modeName = if (fallbackUrl == wifiUrl) "Wi-Fi Local" else "Tailscale Remoto"
                                    Toast.makeText(this@MainActivity, "Alternando para $modeName...", Toast.LENGTH_SHORT).show()
                                    prefs.edit().putString("server_url", fallbackUrl).apply()
                                    webView.loadUrl(fallbackUrl)
                                    isSwitchingHost = false
                                }
                            } else {
                                runOnUiThread {
                                    isSwitchingHost = false
                                    showConnectionDialog("Não foi possível conectar ao Jarvis no PC (Wi-Fi e Tailscale indisponíveis). Verifique se o PC está ligado.")
                                }
                            }
                        }.start()
                    }
                }
            }

            setOnLongClickListener {
                showConnectionDialog("Configuração de Endereço do Jarvis")
                true
            }
        }

        rootLayout.addView(webView)
        setContentView(rootLayout)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    finish()
                }
            }
        })

        setupHeadsetMediaSession()
        requestPermissions()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val action = intent.getStringExtra("action")
        if (action == "connect_voice") {
            webView.evaluateJavascript("window.Voice && window.Voice.connect()", null)
        } else if (action == "toggle_mic") {
            webView.evaluateJavascript("window.Voice && window.Voice.toggleMic()", null)
        }
    }

    private fun setupHeadsetMediaSession() {
        try {
            mediaSession = MediaSession(this, "JarvisHeadsetMediaSession").apply {
                setCallback(object : MediaSession.Callback() {
                    override fun onMediaButtonEvent(mediaButtonIntent: Intent): Boolean {
                        val keyEvent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            mediaButtonIntent.getParcelableExtra(Intent.EXTRA_KEY_EVENT, KeyEvent::class.java)
                        } else {
                            @Suppress("DEPRECATION")
                            mediaButtonIntent.getParcelableExtra(Intent.EXTRA_KEY_EVENT)
                        }
                        if (keyEvent?.action == KeyEvent.ACTION_UP) {
                            runOnUiThread {
                                webView.evaluateJavascript("window.Voice && window.Voice.toggleLive()", null)
                            }
                            return true
                        }
                        return super.onMediaButtonEvent(mediaButtonIntent)
                    }
                })
                isActive = true
            }
        } catch (_: Exception) {}
    }

    private fun requestPermissions() {
        val permissionsToRequest = mutableListOf(
            Manifest.permission.RECORD_AUDIO,
            Manifest.permission.CAMERA
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                permissionsToRequest.add(Manifest.permission.POST_NOTIFICATIONS)
            }
        }

        val allGranted = permissionsToRequest.all {
            ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED
        }

        if (allGranted) {
            loadCurrentUrl()
        } else {
            requestMultiplePermissionsLauncher.launch(permissionsToRequest.toTypedArray())
        }
    }

    private fun loadCurrentUrl() {
        val wifiUrl = prefs.getString("wifi_url", "").orEmpty()
        val tailscaleUrl = prefs.getString("tailscale_url", "").orEmpty()
        val currentUrl = prefs.getString("server_url", "").orEmpty()
        if (currentUrl.isBlank() && wifiUrl.isBlank() && tailscaleUrl.isBlank()) {
            showConnectionDialog("Configure o endereço HTTPS e o token de acesso do Jarvis.")
            return
        }

        Thread {
            val useWifi = wifiUrl.isNotBlank() && isPortOpen(wifiUrl, 400)
            val bestUrl = when {
                useWifi -> wifiUrl
                tailscaleUrl.isNotBlank() -> tailscaleUrl
                else -> currentUrl
            }
            runOnUiThread {
                val currentSaved = prefs.getString("server_url", null)
                if (currentSaved != bestUrl) {
                    val modeName = if (useWifi) "Wi-Fi Local" else "Tailscale Remoto"
                    Toast.makeText(this, "Conectado via $modeName", Toast.LENGTH_SHORT).show()
                }
                prefs.edit().putString("server_url", bestUrl).apply()
                webView.loadUrl(bestUrl)
                AppUpdater.checkForUpdate(this, bestUrl, silentIfUpToDate = true)
            }
        }.start()
    }

    override fun onResume() {
        super.onResume()
        // Reforça o stream de mídia: o WebView/Chromium pode alterar o stream ativo
        // ao reproduzir áudio (e o sistema voltaria a mostrar "Volume da chamada").
        volumeControlStream = AudioManager.STREAM_MUSIC
        webView.onResume()
        webView.resumeTimers()
        // Oculta a ilha dinâmica quando a tela do app volta ao primeiro plano
        DynamicIslandService.hide(this)
    }

    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        // Ao minimizar o app com a voz ativa, exibe a Ilha Dinâmica flutuante
        if (JarvisNativeBridge.isVoiceLive) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && android.provider.Settings.canDrawOverlays(this)) {
                DynamicIslandService.show(this, JarvisNativeBridge.currentVoiceStatus)
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                try {
                    val pipParams = android.app.PictureInPictureParams.Builder()
                        .setAspectRatio(android.util.Rational(16, 9))
                        .build()
                    enterPictureInPictureMode(pipParams)
                } catch (_: Exception) {}
            }
        }
    }

    override fun onPause() {
        super.onPause()
        webView.resumeTimers()
    }

    override fun onDestroy() {
        mediaSession?.release()
        super.onDestroy()
    }

    private fun showConnectionDialog(message: String) {
        val currentUrl = prefs.getString("server_url", "").orEmpty()
        val savedWifi = prefs.getString("wifi_url", "").orEmpty()
        val savedTs = prefs.getString("tailscale_url", "").orEmpty()
        val savedToken = prefs.getString("api_token", "").orEmpty()

        val wifiInput = EditText(this).apply {
            setText(savedWifi.ifBlank { currentUrl })
            hint = "URL Wi-Fi (ex: https://192.168.x.x:8003/)"
            textSize = 13f
        }

        val tsInput = EditText(this).apply {
            setText(savedTs)
            hint = "URL Tailscale opcional (ex: https://100.x.x.x:8003/)"
            textSize = 13f
        }

        val tokenInput = EditText(this).apply {
            setText(savedToken)
            hint = "Token do painel (.dashboard_token)"
            textSize = 13f
        }

        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(50, 20, 50, 20)
            addView(wifiInput)
            addView(tsInput)
            addView(tokenInput)
        }

        AlertDialog.Builder(this)
            .setTitle("⚙️ Conexão Friday Jarvis")
            .setMessage(message)
            .setView(container)
            .setPositiveButton("Conectar") { _, _ ->
                val rawWifi = wifiInput.text.toString().trim()
                val rawTs = tsInput.text.toString().trim()
                var tok = tokenInput.text.toString().trim()
                if (tok.isEmpty()) tok = extractToken(rawWifi).ifEmpty { extractToken(rawTs) }

                fun withToken(u: String): String {
                    if (u.isBlank()) return ""
                    val clean = u.substringBefore("?")
                    return if (tok.isNotEmpty()) "$clean?token=${Uri.encode(tok)}" else u
                }

                val wifiFinal = withToken(rawWifi)
                val tsFinal = withToken(rawTs)
                val activeUrl = wifiFinal.ifBlank { tsFinal }
                if (activeUrl.startsWith("https://")) {
                    prefs.edit()
                        .putString("wifi_url", wifiFinal)
                        .putString("tailscale_url", tsFinal)
                        .putString("api_token", tok)
                        .putString("server_url", activeUrl)
                        .apply()
                    webView.loadUrl(activeUrl)
                } else {
                    Toast.makeText(this, "Informe uma URL HTTPS válida.", Toast.LENGTH_SHORT).show()
                }
            }
            .setNegativeButton("Cancelar", null)
            .show()
    }
}
