package com.benyamin.opendub

import android.content.Context
import android.net.Uri
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.io.BufferedReader
import java.io.File
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                OpenDubHome()
            }
        }
    }
}

@Composable
private fun OpenDubHome() {
    val context = LocalContext.current
    val mainHandler = remember { Handler(Looper.getMainLooper()) }
    var serverUrl by remember { mutableStateOf("https://YOUR-SERVER-HOST") }
    var selectedUri by remember { mutableStateOf<Uri?>(null) }
    var selectedVideoName by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf("هنوز ویدئویی انتخاب نشده است.") }
    var isProcessing by remember { mutableStateOf(false) }
    var subtitleContent by remember { mutableStateOf<String?>(null) }

    val videoPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            selectedUri = uri
            selectedVideoName = queryDisplayName(context, uri) ?: uri.lastPathSegment ?: "ویدئوی انتخاب‌شده"
            status = "ویدئو انتخاب شد. برای شروع پردازش، نشانی سرور را تنظیم کنید."
            subtitleContent = null
            try {
                context.contentResolver.takePersistableUriPermission(
                    uri,
                    android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
                )
            } catch (_: SecurityException) {
                // The temporary read grant remains valid for this session.
            }
        }
    }

    val saveSubtitle = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.CreateDocument("application/x-subrip")
    ) { uri ->
        if (uri != null && subtitleContent != null) {
            try {
                context.contentResolver.openOutputStream(uri)?.bufferedWriter(Charsets.UTF_8)?.use {
                    it.write(subtitleContent!!)
                }
                status = "زیرنویس با موفقیت ذخیره شد."
            } catch (error: Exception) {
                status = "ذخیره فایل ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
            }
        }
    }

    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        Surface(
            modifier = Modifier.fillMaxSize(),
            color = MaterialTheme.colorScheme.background
        ) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center
            ) {
                Text("OpenDub", style = MaterialTheme.typography.headlineLarge)
                Text(
                    text = "تبدیل گفتار انگلیسی به زیرنویس فارسی",
                    modifier = Modifier.padding(top = 12.dp),
                    style = MaterialTheme.typography.bodyLarge
                )
                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = { serverUrl = it },
                    label = { Text("نشانی سرور HTTPS") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 20.dp),
                    enabled = !isProcessing
                )
                Button(
                    onClick = { videoPicker.launch(arrayOf("video/*")) },
                    modifier = Modifier.padding(top = 18.dp),
                    enabled = !isProcessing
                ) {
                    Text("انتخاب ویدئو")
                }
                selectedVideoName?.let {
                    Text(
                        text = "فایل انتخاب‌شده: $it",
                        modifier = Modifier.padding(top = 12.dp),
                        style = MaterialTheme.typography.bodyMedium
                    )
                }
                Button(
                    onClick = {
                        val uri = selectedUri ?: return@Button
                        val baseUrl = serverUrl.trim().trimEnd('/')
                        if (!baseUrl.startsWith("https://")) {
                            status = "نشانی سرور باید با https:// شروع شود."
                            return@Button
                        }
                        isProcessing = true
                        subtitleContent = null
                        status = "در حال استخراج صدای ویدئو..."
                        Thread {
                            try {
                                val audioFile = extractAudio(context, uri)
                                mainHandler.post { status = "صدا استخراج شد؛ در حال ارسال به سرور..." }
                                val jobId = try { uploadAudio(baseUrl, audioFile) } finally { audioFile.delete() }
                                mainHandler.post { status = "فایل ارسال شد؛ در انتظار پردازش و ترجمه..." }
                                waitForCompletion(baseUrl, jobId) { message ->
                                    mainHandler.post { status = message }
                                }
                                val srt = downloadSubtitle(baseUrl, jobId)
                                mainHandler.post {
                                    subtitleContent = srt
                                    isProcessing = false
                                    status = "زیرنویس فارسی آماده است. برای ذخیره روی دکمه زیر بزنید."
                                }
                            } catch (error: Exception) {
                                mainHandler.post {
                                    isProcessing = false
                                    status = "پردازش ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                }
                            }
                        }.start()
                    },
                    modifier = Modifier.padding(top = 16.dp),
                    enabled = selectedUri != null && !isProcessing
                ) {
                    Text(if (isProcessing) "در حال پردازش..." else "شروع پردازش")
                }
                if (subtitleContent != null) {
                    Button(
                        onClick = {
                            saveSubtitle.launch(
                                (selectedVideoName?.substringBeforeLast('.', selectedVideoName ?: "subtitle")
                                    ?: "subtitle") + ".fa.srt"
                            )
                        },
                        modifier = Modifier.padding(top = 12.dp)
                    ) {
                        Text("ذخیره زیرنویس SRT")
                    }
                }
                Text(
                    text = status,
                    modifier = Modifier.padding(top = 20.dp),
                    style = MaterialTheme.typography.bodyMedium
                )
            }
        }
    }
}

private fun extractAudio(context: Context, videoUri: Uri): File {
    val output = File(context.cacheDir, "opendub-${UUID.randomUUID()}.m4a")
    val extractor = MediaExtractor()
    var muxer: MediaMuxer? = null
    try {
        extractor.setDataSource(context, videoUri, null)
        var audioTrack = -1
        var outputTrack = -1
        for (index in 0 until extractor.trackCount) {
            val format = extractor.getTrackFormat(index)
            val mime = format.getString(MediaFormat.KEY_MIME) ?: continue
            if (mime.startsWith("audio/")) {
                audioTrack = index
                muxer = MediaMuxer(output.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
                outputTrack = muxer.addTrack(format)
                break
            }
        }
        check(audioTrack >= 0 && muxer != null) { "در فایل انتخاب‌شده صدای قابل استخراج پیدا نشد." }
        extractor.selectTrack(audioTrack)
        muxer.start()
        val buffer = java.nio.ByteBuffer.allocate(1024 * 1024)
        val info = android.media.MediaCodec.BufferInfo()
        while (true) {
            buffer.clear()
            val sampleSize = extractor.readSampleData(buffer, 0)
            if (sampleSize < 0) break
            info.offset = 0
            info.size = sampleSize
            info.presentationTimeUs = extractor.sampleTime
            info.flags = extractor.sampleFlags
            muxer.writeSampleData(outputTrack, buffer, info)
            extractor.advance()
        }
        muxer.stop()
        check(output.length() > 0) { "استخراج صدا ناموفق بود." }
        return output
    } catch (error: Exception) {
        output.delete()
        throw error
    } finally {
        extractor.release()
        try { muxer?.release() } catch (_: Exception) { }
    }
}

private fun uploadAudio(baseUrl: String, audioFile: File): String {
    val boundary = "OpenDub-${UUID.randomUUID()}"
    val connection = (URL("$baseUrl/v1/jobs").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        doOutput = true
        connectTimeout = 30_000
        readTimeout = 120_000
        setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
    }
    try {
        connection.outputStream.buffered().use { output ->
            output.write("--$boundary\r\n".toByteArray())
            output.write("Content-Disposition: form-data; name=\"audio\"; filename=\"audio.m4a\"\r\n".toByteArray())
            output.write("Content-Type: audio/mp4\r\n\r\n".toByteArray())
            audioFile.inputStream().buffered().use { it.copyTo(output) }
            output.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) error("سرور خطای $code برگرداند: $body")
        return JSONObject(body).getString("id")
    } finally {
        connection.disconnect()
    }
}

private fun waitForCompletion(baseUrl: String, jobId: String, onProgress: (String) -> Unit) {
    val deadline = System.currentTimeMillis() + 2 * 60 * 60 * 1000L
    while (System.currentTimeMillis() < deadline) {
        val connection = (URL("$baseUrl/v1/jobs/$jobId").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 30_000
        }
        val result = try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
            if (code !in 200..299) error("خطای بررسی وضعیت: HTTP $code")
            JSONObject(body)
        } finally {
            connection.disconnect()
        }
        when (result.getString("status")) {
            "completed" -> return
            "failed" -> error(result.optString("error", "پردازش در سرور ناموفق بود."))
            "queued" -> onProgress("در صف انتظار سرور...")
            "processing" -> onProgress("سرور در حال تبدیل گفتار و ترجمه به فارسی است...")
            else -> onProgress("در حال بررسی وضعیت پردازش...")
        }
        Thread.sleep(2500)
    }
    error("زمان انتظار برای پردازش به پایان رسید.")
}

private fun downloadSubtitle(baseUrl: String, jobId: String): String {
    val connection = (URL("$baseUrl/v1/jobs/$jobId/subtitles?format=srt").openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15_000
        readTimeout = 60_000
    }
    try {
        val code = connection.responseCode
        if (code !in 200..299) error("دریافت زیرنویس ناموفق بود: HTTP $code")
        return connection.inputStream.bufferedReader(Charsets.UTF_8).use(BufferedReader::readText)
    } finally {
        connection.disconnect()
    }
}

private fun queryDisplayName(context: Context, uri: Uri): String? {
    return context.contentResolver.query(
        uri,
        arrayOf(OpenableColumns.DISPLAY_NAME),
        null,
        null,
        null
    )?.use { cursor ->
        if (cursor.moveToFirst()) {
            val nameIndex = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (nameIndex >= 0) cursor.getString(nameIndex) else null
        } else null
    }
}
