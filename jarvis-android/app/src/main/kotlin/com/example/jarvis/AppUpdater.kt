package com.example.jarvis

import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

object AppUpdater {

    private val mainHandler = Handler(Looper.getMainLooper())

    private fun getPinnedSslContext(pinnedSha256: String): SSLContext {
        val trustPinned = arrayOf<TrustManager>(object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                throw CertificateException("Autenticação de cliente não suportada")
            }

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                if (chain.isNullOrEmpty()) {
                    throw CertificateException("Cadeia de certificados vazia")
                }
                val leafFp = MessageDigest.getInstance("SHA-256")
                    .digest(chain[0].encoded)
                    .joinToString("") { "%02x".format(it) }
                if (!leafFp.equals(pinnedSha256, ignoreCase = true)) {
                    throw CertificateException("Fingerprint do certificado não confere com o fixado")
                }
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
        })
        val sslContext = SSLContext.getInstance("TLS")
        sslContext.init(null, trustPinned, SecureRandom())
        return sslContext
    }

    private fun configureTls(conn: java.net.URLConnection, context: Context, expectedHost: String) {
        if (conn !is HttpsURLConnection) return
        val prefs = context.getSharedPreferences("jarvis_mobile_prefs", Context.MODE_PRIVATE)
        val pinned = prefs.getString("trusted_cert_sha256", null)?.trim()
        if (!pinned.isNullOrEmpty()) {
            conn.sslSocketFactory = getPinnedSslContext(pinned).socketFactory
            conn.setHostnameVerifier { hostname, _ -> hostname == expectedHost }
        }
    }

    private fun resolveToken(context: Context, serverBaseUrl: String): String {
        val fromUrl = try {
            Uri.parse(serverBaseUrl).getQueryParameter("token")?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }
        if (fromUrl.isNotEmpty()) return fromUrl
        val prefs = context.getSharedPreferences("jarvis_mobile_prefs", Context.MODE_PRIVATE)
        return prefs.getString("api_token", "").orEmpty()
    }

    private fun fileSha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(8192)
            while (true) {
                val read = input.read(buf)
                if (read <= 0) break
                digest.update(buf, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    private fun verifyApkSignatureMatchesInstalled(context: Context, apkFile: File): Boolean {
        return try {
            val pm = context.packageManager
            val installedCerts: Set<String>
            val archiveCerts: Set<String>
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val installedInfo = pm.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                val archiveInfo = pm.getPackageArchiveInfo(apkFile.absolutePath, PackageManager.GET_SIGNING_CERTIFICATES)
                    ?: return false
                if (archiveInfo.packageName != context.packageName) return false
                installedCerts = (installedInfo.signingInfo?.apkContentsSigners ?: emptyArray())
                    .map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString("") { b -> "%02x".format(b) } }
                    .toSet()
                archiveCerts = (archiveInfo.signingInfo?.apkContentsSigners ?: emptyArray())
                    .map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString("") { b -> "%02x".format(b) } }
                    .toSet()
            } else {
                @Suppress("DEPRECATION")
                val installedInfo = pm.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES)
                @Suppress("DEPRECATION")
                val archiveInfo = pm.getPackageArchiveInfo(apkFile.absolutePath, PackageManager.GET_SIGNATURES)
                    ?: return false
                if (archiveInfo.packageName != context.packageName) return false
                @Suppress("DEPRECATION")
                installedCerts = (installedInfo.signatures ?: emptyArray())
                    .map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString("") { b -> "%02x".format(b) } }
                    .toSet()
                @Suppress("DEPRECATION")
                archiveCerts = (archiveInfo.signatures ?: emptyArray())
                    .map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString("") { b -> "%02x".format(b) } }
                    .toSet()
            }
            installedCerts.isNotEmpty() && installedCerts == archiveCerts
        } catch (_: Exception) {
            false
        }
    }

    fun checkForUpdate(
        activity: ComponentActivity,
        serverBaseUrl: String,
        silentIfUpToDate: Boolean = true
    ) {
        Thread {
            try {
                val cleanBase = serverBaseUrl.substringBefore("?")
                val versionUrl = if (cleanBase.endsWith("/")) "${cleanBase}api/mobile/version" else "$cleanBase/api/mobile/version"
                val token = resolveToken(activity, serverBaseUrl)

                val url = URL(versionUrl)
                val conn = url.openConnection()
                configureTls(conn, activity, url.host)
                if (token.isNotEmpty()) {
                    conn.setRequestProperty("X-Jarvis-Token", token)
                }
                conn.connectTimeout = 5000
                conn.readTimeout = 5000

                val jsonStr = conn.getInputStream().bufferedReader().use { it.readText() }
                val json = JSONObject(jsonStr)

                val remoteVersionCode = json.optInt("version_code", 1)
                val remoteVersionName = json.optString("version_name", "1.0")
                val apkUrl = json.optString("apk_url", "")
                val expectedSha256 = json.optString("apk_sha256", "")
                val changelog = json.optString("changelog", "Melhorias de estabilidade e desempenho.")

                val localVersionCode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    activity.packageManager.getPackageInfo(activity.packageName, 0).longVersionCode.toInt()
                } else {
                    @Suppress("DEPRECATION")
                    activity.packageManager.getPackageInfo(activity.packageName, 0).versionCode
                }

                if (remoteVersionCode > localVersionCode && apkUrl.isNotEmpty() && expectedSha256.length == 64) {
                    mainHandler.post {
                        showUpdateDialog(activity, remoteVersionName, changelog, apkUrl, expectedSha256, token)
                    }
                } else if (!silentIfUpToDate) {
                    mainHandler.post {
                        Toast.makeText(activity, "Seu J.A.R.V.I.S já está na versão mais recente!", Toast.LENGTH_SHORT).show()
                    }
                }
            } catch (e: Exception) {
                if (!silentIfUpToDate) {
                    mainHandler.post {
                        Toast.makeText(activity, "Não foi possível verificar atualizações: ${e.localizedMessage}", Toast.LENGTH_SHORT).show()
                    }
                }
            }
        }.start()
    }

    private fun showUpdateDialog(
        activity: ComponentActivity,
        versionName: String,
        changelog: String,
        apkDownloadUrl: String,
        expectedSha256: String,
        token: String
    ) {
        AlertDialog.Builder(activity)
            .setTitle("🚀 Atualização Disponível (v$versionName)")
            .setMessage("$changelog\n\nDeseja baixar e atualizar o J.A.R.V.I.S agora?")
            .setPositiveButton("Atualizar Agora") { _, _ ->
                downloadAndInstallApk(activity, apkDownloadUrl, expectedSha256, token)
            }
            .setNegativeButton("Mais Tarde", null)
            .show()
    }

    private fun downloadAndInstallApk(
        activity: ComponentActivity,
        apkUrl: String,
        expectedSha256: String,
        token: String
    ) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            if (!activity.packageManager.canRequestPackageInstalls()) {
                val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES).apply {
                    data = Uri.parse("package:${activity.packageName}")
                }
                activity.startActivity(intent)
                Toast.makeText(activity, "Autorize a instalação desta fonte para atualizar e tente novamente.", Toast.LENGTH_LONG).show()
                return
            }
        }

        Toast.makeText(activity, "Baixando atualização do J.A.R.V.I.S...", Toast.LENGTH_SHORT).show()

        Thread {
            try {
                val url = URL(apkUrl)
                val conn = url.openConnection()
                configureTls(conn, activity, url.host)
                if (token.isNotEmpty()) {
                    conn.setRequestProperty("X-Jarvis-Token", token)
                }
                conn.connectTimeout = 15000
                conn.readTimeout = 30000

                val outputFile = File(activity.cacheDir, "jarvis_update.apk")
                conn.getInputStream().use { input ->
                    FileOutputStream(outputFile).use { output ->
                        input.copyTo(output)
                    }
                }

                val actualSha256 = fileSha256(outputFile)
                if (!actualSha256.equals(expectedSha256, ignoreCase = true)) {
                    outputFile.delete()
                    throw SecurityException("Hash SHA-256 do APK não confere.")
                }

                if (!verifyApkSignatureMatchesInstalled(activity, outputFile)) {
                    outputFile.delete()
                    throw SecurityException("Assinatura do APK incompatível com o aplicativo instalado.")
                }

                mainHandler.post {
                    installApk(activity, outputFile)
                }
            } catch (e: Exception) {
                mainHandler.post {
                    Toast.makeText(activity, "Erro no download da atualização: ${e.localizedMessage}", Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    private fun installApk(activity: Context, apkFile: File) {
        try {
            val apkUri = FileProvider.getUriForFile(
                activity,
                "${activity.packageName}.provider",
                apkFile
            )

            val installIntent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(apkUri, "application/vnd.android.package-archive")
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION
            }
            activity.startActivity(installIntent)
        } catch (e: Exception) {
            Toast.makeText(activity, "Falha ao abrir instalador do Android: ${e.localizedMessage}", Toast.LENGTH_LONG).show()
        }
    }
}
