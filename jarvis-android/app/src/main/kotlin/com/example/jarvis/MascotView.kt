package com.example.jarvis

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import android.os.Handler
import android.os.Looper
import android.util.AttributeSet
import android.view.View
import android.view.animation.OvershootInterpolator
import kotlin.math.cos
import kotlin.math.sin

/**
 * Visualização nativa do Mascote J.A.R.V.I.S para a Ilha Dinâmica do Android.
 * Renderiza em Canvas 2D a 60fps com expressões reativas de voz e interações de toque.
 */
class MascotView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    enum class Expression {
        IDLE,       // Repouso
        LISTENING,  // Ouvindo
        THINKING,   // Pensando
        SPEAKING,   // Falando
        HAPPY,      // Feliz / Ao tocar na ilha
        SUCCESS,    // Missão concluída / Estrelas
        SLEEPING    // Dormindo / Offline
    }

    private var currentExpression: Expression = Expression.IDLE
    private var accentColor: Int = Color.parseColor("#00E5FF")
    private var ledColor: Int = Color.parseColor("#00E5FF")

    // Pinturas
    private val helmetPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        style = Paint.Style.FILL
    }
    private val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = accentColor
        style = Paint.Style.STROKE
        strokeWidth = 3f
    }
    private val visorPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#000000")
        style = Paint.Style.FILL
    }
    private val glarePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
    }
    private val featurePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = accentColor
        style = Paint.Style.FILL
    }
    private val strokeFeaturePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = accentColor
        style = Paint.Style.STROKE
        strokeWidth = 4f
        strokeCap = Paint.Cap.ROUND
    }
    private val blushPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#FF4D79")
        alpha = 180
        style = Paint.Style.FILL
    }
    private val ledPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = ledColor
        style = Paint.Style.FILL
    }
    private val wavePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#FF2A55")
        style = Paint.Style.STROKE
        strokeWidth = 2.5f
    }
    private val antennaPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        style = Paint.Style.STROKE
        strokeWidth = 4.5f
        strokeCap = Paint.Cap.ROUND
    }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = accentColor
        textSize = 14f
        isFakeBoldText = true
    }

    // Retângulos e paths reutilizáveis
    private val helmetRect = RectF()
    private val visorRect = RectF()
    private val earLeftRect = RectF()
    private val earRightRect = RectF()
    private val glarePath = Path()
    private val tempPath = Path()

    // Animadores
    private var mouthScaleY: Float = 0.5f
    private var talkAnimator: ValueAnimator? = null
    private var waveRadiusAnim: Float = 0f
    private var waveAnimator: ValueAnimator? = null
    private var blinkScaleY: Float = 1.0f
    private val handler = Handler(Looper.getMainLooper())
    private val blinkRunnable = object : Runnable {
        override fun run() {
            if (currentExpression == Expression.IDLE || currentExpression == Expression.HAPPY) {
                performBlink()
            }
            handler.postDelayed(this, (3500..6000).random().toLong())
        }
    }

    init {
        startIdleBlinkLoop()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val density = resources.displayMetrics.density
        val defaultSize = (32 * density).toInt()
        val w = resolveSize(defaultSize, widthMeasureSpec)
        val h = resolveSize(defaultSize, heightMeasureSpec)
        setMeasuredDimension(w, h)
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        startIdleBlinkLoop()
    }

    private fun startIdleBlinkLoop() {
        handler.removeCallbacks(blinkRunnable)
        handler.postDelayed(blinkRunnable, 3000)
    }

    private fun performBlink() {
        val anim = ValueAnimator.ofFloat(1.0f, 0.1f, 1.0f).apply {
            duration = 180
            addUpdateListener {
                blinkScaleY = it.animatedValue as Float
                invalidate()
            }
        }
        anim.start()
    }

    fun setExpression(expression: Expression) {
        if (currentExpression == expression) return
        currentExpression = expression

        // Para animações anteriores
        talkAnimator?.cancel()
        waveAnimator?.cancel()

        when (expression) {
            Expression.LISTENING -> {
                ledColor = Color.parseColor("#FF2A55")
                waveAnimator = ValueAnimator.ofFloat(0f, 1f).apply {
                    duration = 900
                    repeatCount = ValueAnimator.INFINITE
                    addUpdateListener {
                        waveRadiusAnim = it.animatedValue as Float
                        invalidate()
                    }
                }
                waveAnimator?.start()
            }
            Expression.THINKING -> {
                ledColor = Color.parseColor("#FFB84D")
            }
            Expression.SPEAKING -> {
                ledColor = Color.parseColor("#00FF88")
                talkAnimator = ValueAnimator.ofFloat(0.3f, 1.3f).apply {
                    duration = 200
                    repeatMode = ValueAnimator.REVERSE
                    repeatCount = ValueAnimator.INFINITE
                    addUpdateListener {
                        mouthScaleY = it.animatedValue as Float
                        invalidate()
                    }
                }
                talkAnimator?.start()
            }
            Expression.HAPPY -> {
                ledColor = accentColor
            }
            Expression.SUCCESS -> {
                ledColor = Color.parseColor("#FFD700")
            }
            Expression.SLEEPING -> {
                ledColor = Color.parseColor("#4A5568")
            }
            Expression.IDLE -> {
                ledColor = accentColor
            }
        }

        ledPaint.color = ledColor
        invalidate()
    }

    /**
     * Reação animada ao toque ou interação do usuário na ilha.
     */
    fun triggerUserInteraction() {
        val prev = currentExpression
        setExpression(Expression.HAPPY)
        animate()
            .scaleX(1.18f)
            .scaleY(1.18f)
            .setDuration(140)
            .setInterpolator(OvershootInterpolator(2.5f))
            .withEndAction {
                animate()
                    .scaleX(1.0f)
                    .scaleY(1.0f)
                    .setDuration(120)
                    .start()
            }
            .start()

        handler.postDelayed({
            if (currentExpression == Expression.HAPPY) {
                setExpression(prev)
            }
        }, 1800)
    }

    fun setAccentColor(colorHex: String) {
        try {
            accentColor = Color.parseColor(colorHex)
            borderPaint.color = accentColor
            featurePaint.color = accentColor
            strokeFeaturePaint.color = accentColor
            textPaint.color = accentColor
            if (currentExpression == Expression.IDLE || currentExpression == Expression.HAPPY) {
                ledColor = accentColor
                ledPaint.color = ledColor
            }
            invalidate()
        } catch (_: Exception) {}
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0 || h <= 0) return

        // Sistema de coordenadas normalizado (base 200 x 180)
        canvas.save()
        val scale = minOf(w / 200f, h / 180f)
        val offsetX = (w - 200f * scale) / 2f
        val offsetY = (h - 180f * scale) / 2f
        canvas.translate(offsetX, offsetY)
        canvas.scale(scale, scale)

        // 1. Ondas sonoras da Antena (quando Ouvindo)
        if (currentExpression == Expression.LISTENING) {
            val antX = 155f
            val antY = 15f
            val r1 = 12f + waveRadiusAnim * 14f
            val r2 = 18f + waveRadiusAnim * 16f
            wavePaint.alpha = ((1f - waveRadiusAnim) * 220).toInt()
            canvas.drawCircle(antX, antY, r1, wavePaint)
            wavePaint.alpha = ((1f - waveRadiusAnim) * 140).toInt()
            canvas.drawCircle(antX, antY, r2, wavePaint)
        }

        // 2. Haste da Antena
        canvas.drawLine(128f, 42f, 155f, 15f, antennaPaint)

        // 3. LED da Antena
        canvas.drawCircle(155f, 15f, 8f, ledPaint)

        // 4. Zzz (quando Dormindo)
        if (currentExpression == Expression.SLEEPING) {
            canvas.drawText("z", 168f, 14f, textPaint)
            canvas.drawText("Z", 178f, 4f, textPaint)
        }

        // 5. Orelhas/Aletas Laterais
        earLeftRect.set(14f, 80f, 24f, 110f)
        earRightRect.set(176f, 80f, 186f, 110f)
        canvas.drawRoundRect(earLeftRect, 5f, 5f, helmetPaint)
        canvas.drawRoundRect(earRightRect, 5f, 5f, helmetPaint)

        // 6. Capacete Branco com contorno neon
        helmetRect.set(22f, 32f, 178f, 158f)
        canvas.drawRoundRect(helmetRect, 46f, 46f, helmetPaint)
        canvas.drawRoundRect(helmetRect, 46f, 46f, borderPaint)

        // 7. Visor Preto Profundo (Display Facial)
        visorRect.set(34f, 44f, 166f, 146f)
        canvas.drawRoundRect(visorRect, 36f, 36f, visorPaint)

        // 8. Reflexo de Vidro Suave
        if (glarePaint.shader == null) {
            glarePaint.shader = LinearGradient(
                36f, 46f, 164f, 102f,
                intArrayOf(Color.argb(55, 255, 255, 255), Color.argb(10, 255, 255, 255), Color.TRANSPARENT),
                floatArrayOf(0f, 0.4f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        glarePath.reset()
        glarePath.moveTo(36f, 68f)
        glarePath.cubicTo(36f, 50f, 50f, 46f, 70f, 46f)
        glarePath.lineTo(150f, 46f)
        glarePath.cubicTo(160f, 46f, 164f, 50f, 164f, 56f)
        glarePath.cubicTo(140f, 60f, 60f, 74f, 36f, 102f)
        glarePath.close()
        canvas.drawPath(glarePath, glarePaint)

        // 9. Bochechas Rosadas (Feliz)
        if (currentExpression == Expression.HAPPY) {
            canvas.drawOval(46f, 108f, 62f, 116f, blushPaint)
            canvas.drawOval(138f, 108f, 154f, 116f, blushPaint)
        }

        // 10. Elementos Faciais Dinâmicos
        drawFace(canvas)

        canvas.restore()
    }

    private fun drawFace(canvas: Canvas) {
        val eyeLY = 94f
        val eyeRY = 94f

        when (currentExpression) {
            Expression.IDLE -> {
                // Olhos ovais brilhantes com piscar natural
                canvas.save()
                canvas.scale(1f, blinkScaleY, 74f, eyeLY)
                canvas.drawOval(61f, 79f, 87f, 109f, featurePaint)
                canvas.restore()

                canvas.save()
                canvas.scale(1f, blinkScaleY, 126f, eyeRY)
                canvas.drawOval(113f, 79f, 139f, 109f, featurePaint)
                canvas.restore()
            }

            Expression.LISTENING -> {
                // Olhos arregalados circulares com foco branco
                canvas.drawCircle(74f, eyeLY, 16f, featurePaint)
                canvas.drawCircle(126f, eyeRY, 16f, featurePaint)
                val whitePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
                canvas.drawCircle(77f, 91f, 5f, whitePaint)
                canvas.drawCircle(129f, 91f, 5f, whitePaint)
            }

            Expression.THINKING -> {
                // Olhos olhando para cima/direita com foco reflexivo
                val thinkPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ledColor }
                canvas.drawCircle(80f, 85f, 14f, thinkPaint)
                canvas.drawCircle(132f, 85f, 14f, thinkPaint)
                val whitePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
                canvas.drawCircle(83f, 81f, 4.5f, whitePaint)
                canvas.drawCircle(135f, 81f, 4.5f, whitePaint)
            }

            Expression.SPEAKING -> {
                // Olhos normais + boca modulando em sincronia com a voz
                canvas.drawOval(61f, 75f, 87f, 105f, featurePaint)
                canvas.drawOval(113f, 75f, 139f, 105f, featurePaint)

                canvas.save()
                canvas.scale(1f, mouthScaleY, 100f, 118f)
                val mouthRect = RectF(92f, 112f, 108f, 124f)
                canvas.drawRoundRect(mouthRect, 6f, 6f, featurePaint)
                canvas.restore()
            }

            Expression.HAPPY -> {
                // Arcos curvados nos olhos ^ ^
                tempPath.reset()
                tempPath.moveTo(60f, 96f)
                tempPath.quadTo(74f, 76f, 88f, 96f)
                canvas.drawPath(tempPath, strokeFeaturePaint)

                tempPath.reset()
                tempPath.moveTo(112f, 96f)
                tempPath.quadTo(126f, 76f, 140f, 96f)
                canvas.drawPath(tempPath, strokeFeaturePaint)
            }

            Expression.SUCCESS -> {
                // Estrelas douradas nos olhos ★ ★
                val starPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#FFD700") }
                drawStar(canvas, 74f, 92f, 14f, 7f, starPaint)
                drawStar(canvas, 126f, 92f, 14f, 7f, starPaint)
            }

            Expression.SLEEPING -> {
                // Olhinhos fechados descansando - -
                strokeFeaturePaint.alpha = 150
                canvas.drawLine(60f, 96f, 88f, 96f, strokeFeaturePaint)
                canvas.drawLine(112f, 96f, 140f, 96f, strokeFeaturePaint)
                strokeFeaturePaint.alpha = 255
            }
        }
    }

    private fun drawStar(canvas: Canvas, cx: Float, cy: Float, outerR: Float, innerR: Float, paint: Paint) {
        tempPath.reset()
        val step = Math.PI / 5.0
        var rot = -Math.PI / 2.0
        tempPath.moveTo((cx + cos(rot) * outerR).toFloat(), (cy + sin(rot) * outerR).toFloat())
        for (i in 0 until 5) {
            rot += step
            tempPath.lineTo((cx + cos(rot) * innerR).toFloat(), (cy + sin(rot) * innerR).toFloat())
            rot += step
            tempPath.lineTo((cx + cos(rot) * outerR).toFloat(), (cy + sin(rot) * outerR).toFloat())
        }
        tempPath.close()
        canvas.drawPath(tempPath, paint)
    }

    override fun onDetachedFromWindow() {
        super.onDetachedFromWindow()
        handler.removeCallbacksAndMessages(null)
        talkAnimator?.cancel()
        waveAnimator?.cancel()
    }
}
