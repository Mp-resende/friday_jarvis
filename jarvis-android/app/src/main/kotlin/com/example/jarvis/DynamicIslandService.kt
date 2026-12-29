package com.example.jarvis

import android.annotation.SuppressLint
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.PixelFormat
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

class DynamicIslandService : Service() {

    private var windowManager: WindowManager? = null
    private var islandView: View? = null
    private var isExpanded = false

    companion object {
        const val ACTION_SHOW = "ACTION_SHOW_DYNAMIC_ISLAND"
        const val ACTION_HIDE = "ACTION_HIDE_DYNAMIC_ISLAND"
        const val ACTION_UPDATE_STATUS = "ACTION_UPDATE_STATUS"
        const val EXTRA_STATUS = "EXTRA_STATUS"

        var isRunning = false
            private set

        fun show(context: Context, status: String = "Voz Ativa") {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(context)) {
                return
            }
            val intent = Intent(context, DynamicIslandService::class.java).apply {
                action = ACTION_SHOW
                putExtra(EXTRA_STATUS, status)
            }
            context.startService(intent)
        }

        fun hide(context: Context) {
            val intent = Intent(context, DynamicIslandService::class.java).apply {
                action = ACTION_HIDE
            }
            context.startService(intent)
        }

        fun updateStatus(context: Context, status: String) {
            if (!isRunning) return
            val intent = Intent(context, DynamicIslandService::class.java).apply {
                action = ACTION_UPDATE_STATUS
                putExtra(EXTRA_STATUS, status)
            }
            context.startService(intent)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_SHOW -> {
                val status = intent.getStringExtra(EXTRA_STATUS) ?: "Voz Ativa"
                createOrUpdateIsland(status)
            }
            ACTION_HIDE -> {
                removeIsland()
                stopSelf()
            }
            ACTION_UPDATE_STATUS -> {
                val status = intent.getStringExtra(EXTRA_STATUS) ?: "Voz Ativa"
                updateStatusText(status)
            }
        }
        return START_NOT_STICKY
    }

    @SuppressLint("ClickableViewAccessibility", "InflateParams")
    private fun createOrUpdateIsland(status: String) {
        if (islandView != null) {
            updateStatusText(status)
            return
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(this)) {
            return
        }

        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val inflater = LayoutInflater.from(this)
        islandView = inflater.inflate(R.layout.view_dynamic_island, null)

        val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            layoutType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
            y = 28 // Posicionamento elegante abaixo do notch / câmera frontal
            x = 0
        }

        val pill = islandView?.findViewById<LinearLayout>(R.id.island_pill)
        val statusTv = islandView?.findViewById<TextView>(R.id.island_status)
        val expandedMenu = islandView?.findViewById<LinearLayout>(R.id.island_expanded_menu)
        val btnRestore = islandView?.findViewById<Button>(R.id.island_btn_restore)
        val btnDisconnect = islandView?.findViewById<Button>(R.id.island_btn_disconnect)
        val micBtn = islandView?.findViewById<ImageView>(R.id.island_mic_btn)
        val expandBtn = islandView?.findViewById<ImageView>(R.id.island_expand_btn)
        val mascot = islandView?.findViewById<MascotView>(R.id.island_mascot)

        statusTv?.text = status
        updateStatusText(status)

        // Toque para expandir/recolher com reação interativa do mascote
        pill?.setOnClickListener {
            isExpanded = !isExpanded
            expandedMenu?.visibility = if (isExpanded) View.VISIBLE else View.GONE
            mascot?.triggerUserInteraction()
        }

        expandBtn?.setOnClickListener {
            restoreMainActivity()
        }

        btnRestore?.setOnClickListener {
            restoreMainActivity()
        }

        btnDisconnect?.setOnClickListener {
            VoiceForegroundService.stopService(this)
            removeIsland()
            stopSelf()
        }

        micBtn?.setOnClickListener {
            // Vibra e envia comando de alternar microfone
            try {
                val intent = Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("action", "toggle_mic")
                }
                startActivity(intent)
            } catch (_: Exception) {}
        }

        // Suporte ao arrasto suave da ilha pelo usuário
        var initialX = 0
        var initialY = 0
        var initialTouchX = 0f
        var initialTouchY = 0f
        var isMoving = false

        pill?.setOnTouchListener { v, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    initialX = params.x
                    initialY = params.y
                    initialTouchX = event.rawX
                    initialTouchY = event.rawY
                    isMoving = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - initialTouchX).toInt()
                    val dy = (event.rawY - initialTouchY).toInt()
                    if (Math.abs(dx) > 10 || Math.abs(dy) > 10) {
                        isMoving = true
                        params.x = initialX + dx
                        params.y = initialY + dy
                        windowManager?.updateViewLayout(islandView, params)
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!isMoving) {
                        v.performClick()
                    }
                    true
                }
                else -> false
            }
        }

        try {
            windowManager?.addView(islandView, params)
            isRunning = true
        } catch (_: Exception) {
            islandView = null
        }
    }

    private fun updateStatusText(status: String) {
        islandView?.findViewById<TextView>(R.id.island_status)?.text = status
        val mascot = islandView?.findViewById<MascotView>(R.id.island_mascot)

        when {
            status.contains("Falando", ignoreCase = true) -> {
                mascot?.setExpression(MascotView.Expression.SPEAKING)
            }
            status.contains("Ouvindo", ignoreCase = true) -> {
                mascot?.setExpression(MascotView.Expression.LISTENING)
            }
            status.contains("Pensando", ignoreCase = true) -> {
                mascot?.setExpression(MascotView.Expression.THINKING)
            }
            status.contains("Dormindo", ignoreCase = true) || status.contains("Offline", ignoreCase = true) -> {
                mascot?.setExpression(MascotView.Expression.SLEEPING)
            }
            status.contains("Sucesso", ignoreCase = true) || status.contains("Concluído", ignoreCase = true) -> {
                mascot?.setExpression(MascotView.Expression.SUCCESS)
            }
            else -> {
                mascot?.setExpression(MascotView.Expression.IDLE)
            }
        }
    }

    private fun restoreMainActivity() {
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT
        }
        startActivity(intent)
        removeIsland()
        stopSelf()
    }

    private fun removeIsland() {
        try {
            if (islandView != null) {
                windowManager?.removeView(islandView)
                islandView = null
            }
        } catch (_: Exception) {}
        isRunning = false
    }

    override fun onDestroy() {
        removeIsland()
        super.onDestroy()
    }
}
