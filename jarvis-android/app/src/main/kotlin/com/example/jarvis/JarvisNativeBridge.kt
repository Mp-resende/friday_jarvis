package com.example.jarvis

import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings
import android.view.WindowManager
import android.webkit.JavascriptInterface
import androidx.activity.ComponentActivity

class JarvisNativeBridge(private val activity: ComponentActivity) {

    private val mainHandler = Handler(Looper.getMainLooper())

    companion object {
        var isVoiceLive: Boolean = false
            private set
        var currentVoiceStatus: String = "Voz Desconectada"
            private set
    }

    private fun enforceMediaAudioMode() {
        activity.runOnUiThread {
            try {
                val audioManager = activity.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
                audioManager?.let { am ->
                    // Cenário A 2: força o modo para MODE_NORMAL (canal multimídia padrão STREAM_MUSIC)
                    am.mode = AudioManager.MODE_NORMAL
                    @Suppress("DEPRECATION")
                    am.isSpeakerphoneOn = false
                }
                // Botões físicos de volume passam a controlar mídia (🎵), não a chamada (📞)
                activity.volumeControlStream = AudioManager.STREAM_MUSIC
            } catch (_: Exception) {}
        }
    }

    @JavascriptInterface
    fun setAudioModeNormal() {
        enforceMediaAudioMode()
    }

    @JavascriptInterface
    fun onVoiceStateChanged(isLive: Boolean) {
        isVoiceLive = isLive
        if (isLive) {
            currentVoiceStatus = "Voz Conectada"
            VoiceForegroundService.startService(activity)
            checkOverlayPermissionAsync()

            // Aplica e re-enforça MODE_NORMAL para evitar que o Chromium WebRTC imponha MODE_IN_COMMUNICATION
            enforceMediaAudioMode()
            mainHandler.postDelayed({ enforceMediaAudioMode() }, 500)
            mainHandler.postDelayed({ enforceMediaAudioMode() }, 1500)
            mainHandler.postDelayed({ enforceMediaAudioMode() }, 3000)
        } else {
            currentVoiceStatus = "Voz Desconectada"
            VoiceForegroundService.stopService(activity)
            DynamicIslandService.hide(activity)
            enforceMediaAudioMode()
        }
    }

    @JavascriptInterface
    fun updateVoiceStatus(status: String) {
        currentVoiceStatus = status
        DynamicIslandService.updateStatus(activity, status)
    }

    @JavascriptInterface
    fun checkOverlayPermission(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Settings.canDrawOverlays(activity)
        } else {
            true
        }
    }

    @JavascriptInterface
    fun requestOverlayPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(activity)) {
            val intent = Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:${activity.packageName}")
            )
            activity.startActivity(intent)
        }
    }

    private fun checkOverlayPermissionAsync() {
        activity.runOnUiThread {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(activity)) {
                // Solicita de forma amigável se o usuário quiser a ilha flutuante
                requestOverlayPermission()
            }
        }
    }

    @JavascriptInterface
    fun vibrate(type: String) {
        try {
            val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val vibratorManager = activity.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                vibratorManager?.defaultVibrator
            } else {
                @Suppress("DEPRECATION")
                activity.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            } ?: return

            if (!vibrator.hasVibrator()) return

            when (type) {
                "listening" -> {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        vibrator.vibrate(VibrationEffect.createOneShot(35, VibrationEffect.DEFAULT_AMPLITUDE))
                    } else {
                        @Suppress("DEPRECATION")
                        vibrator.vibrate(35)
                    }
                }
                "speaking" -> {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        vibrator.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 25, 45, 25), -1))
                    } else {
                        @Suppress("DEPRECATION")
                        vibrator.vibrate(longArrayOf(0, 25, 45, 25), -1)
                    }
                }
                "success" -> {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        vibrator.vibrate(VibrationEffect.createOneShot(60, VibrationEffect.DEFAULT_AMPLITUDE))
                    } else {
                        @Suppress("DEPRECATION")
                        vibrator.vibrate(60)
                    }
                }
            }
        } catch (_: Exception) {}
    }

    @JavascriptInterface
    fun setKeepScreenOn(enabled: Boolean) {
        activity.runOnUiThread {
            if (enabled) {
                activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            } else {
                activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
        }
    }

    @JavascriptInterface
    fun checkForUpdate() {
        val prefs = activity.getSharedPreferences("jarvis_mobile_prefs", Context.MODE_PRIVATE)
        val currentUrl = prefs.getString("server_url", null)
        if (currentUrl.isNullOrBlank()) {
            activity.runOnUiThread {
                android.widget.Toast.makeText(activity, "Configure o servidor antes de verificar atualizações.", android.widget.Toast.LENGTH_SHORT).show()
            }
            return
        }
        AppUpdater.checkForUpdate(activity, currentUrl, silentIfUpToDate = false)
    }

    @JavascriptInterface
    fun isNativeApp(): Boolean = true
}
