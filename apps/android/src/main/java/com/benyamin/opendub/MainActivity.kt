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
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.TextButton
import androidx.compose.material3.Checkbox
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
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.io.BufferedReader
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.charset.StandardCharsets
import java.util.UUID

private typealias JobHistoryItem = JobHistoryRecord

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
    val tokenStore = remember(context) { SecureTokenStore(context) }
    var serverUrl by remember { mutableStateOf("https://YOUR-SERVER-HOST") }
    var selectedUri by remember { mutableStateOf<Uri?>(null) }
    var selectedVideoName by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf("هنوز ویدئویی انتخاب نشده است.") }
    var isProcessing by remember { mutableStateOf(false) }
    var isAuthenticating by remember { mutableStateOf(false) }
    var subtitleContent by remember { mutableStateOf<String?>(null) }
    var outputFormat by remember { mutableStateOf("srt") }
    var jobHistory by remember { mutableStateOf<List<JobHistoryItem>>(emptyList()) }
    var historyNextCursor by remember { mutableStateOf<Pair<Double, String>?>(null) }
    var uploadConsentAccepted by remember { mutableStateOf(false) }
    var pendingDeleteJob by remember { mutableStateOf<JobHistoryItem?>(null) }
    var showDeleteAccountDialog by remember { mutableStateOf(false) }
    var deleteAccountPassword by remember { mutableStateOf("") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var registerMode by remember { mutableStateOf(false) }
    var accessToken by remember { mutableStateOf(tokenStore.readToken()) }
    var accountUsername by remember { mutableStateOf(tokenStore.readUsername().orEmpty()) }

    val videoPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            selectedUri = uri
            selectedVideoName = queryDisplayName(context, uri) ?: uri.lastPathSegment ?: "ویدئوی انتخاب‌شده"
            status = "ویدئو انتخاب شد."
            subtitleContent = null
            uploadConsentAccepted = false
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
        contract = ActivityResultContracts.CreateDocument("text/plain")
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
                    .verticalScroll(rememberScrollState())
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
                    enabled = !isProcessing && !isAuthenticating
                )

                if (accessToken == null) {
                    Text(
                        text = if (registerMode) "ساخت حساب OpenDub" else "ورود به حساب OpenDub",
                        modifier = Modifier.padding(top = 20.dp),
                        style = MaterialTheme.typography.titleMedium
                    )
                    OutlinedTextField(
                        value = username,
                        onValueChange = { username = it },
                        label = { Text("نام کاربری") },
                        singleLine = true,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 8.dp),
                        enabled = !isAuthenticating
                    )
                    OutlinedTextField(
                        value = password,
                        onValueChange = { password = it },
                        label = { Text("گذرواژه") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 8.dp),
                        enabled = !isAuthenticating
                    )
                    Button(
                        onClick = {
                            val baseUrl = serverUrl.trim().trimEnd('/')
                            if (!baseUrl.startsWith("https://")) {
                                status = "نشانی سرور باید با https:// شروع شود."
                                return@Button
                            }
                            if (username.isBlank() || password.isBlank()) {
                                status = "نام کاربری و گذرواژه را وارد کنید."
                                return@Button
                            }
                            val enteredUsername = username.trim()
                            val enteredPassword = password
                            val shouldRegister = registerMode
                            isAuthenticating = true
                            password = ""
                            status = if (shouldRegister) "در حال ساخت حساب..." else "در حال ورود..."
                            Thread {
                                try {
                                    val result = authenticateUser(
                                        baseUrl = baseUrl,
                                        username = enteredUsername,
                                        password = enteredPassword,
                                        register = shouldRegister
                                    )
                                    tokenStore.save(result.first, result.second)
                                    mainHandler.post {
                                        accessToken = result.first
                                        accountUsername = result.second
                                        password = ""
                                        isAuthenticating = false
                                        status = "ورود موفق بود. اکنون می‌توانید ویدئو را پردازش کنید."
                                    }
                                } catch (error: Exception) {
                                    mainHandler.post {
                                        isAuthenticating = false
                                        status = "ورود یا ثبت‌نام ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                    }
                                }
                            }.start()
                        },
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 12.dp),
                        enabled = !isAuthenticating
                    ) {
                        Text(if (isAuthenticating) "لطفاً صبر کنید..." else if (registerMode) "ایجاد حساب" else "ورود")
                    }
                    Button(
                        onClick = { registerMode = !registerMode },
                        modifier = Modifier.padding(top = 4.dp),
                        enabled = !isAuthenticating
                    ) {
                        Text(if (registerMode) "قبلاً حساب دارم؛ ورود" else "ساخت حساب جدید")
                    }
                    Text(
                        text = "گذرواژه باید حداقل ۱۰ نویسه داشته باشد. توکن ورود روی دستگاه رمزگذاری می‌شود.",
                        modifier = Modifier.padding(top = 6.dp),
                        style = MaterialTheme.typography.bodySmall
                    )
                } else {
                    Text(
                        text = "حساب فعال: $accountUsername",
                        modifier = Modifier.padding(top = 18.dp),
                        style = MaterialTheme.typography.titleMedium
                    )
                    Button(
                        onClick = {
                            val oldToken = accessToken
                            tokenStore.clear()
                            accessToken = null
                            accountUsername = ""
                            password = ""
                            jobHistory = emptyList()
                            historyNextCursor = null
                            subtitleContent = null
                            uploadConsentAccepted = false
                            pendingDeleteJob = null
                            status = "از حساب خارج شدید."
                            if (oldToken != null) {
                                Thread {
                                    try {
                                        revokeSession(serverUrl.trim().trimEnd('/'), oldToken)
                                    } catch (_: Exception) {
                                        // Local credentials are already deleted; server expiry remains the fallback.
                                    }
                                }.start()
                            }
                        },
                        modifier = Modifier.padding(top = 8.dp),
                        enabled = !isProcessing
                    ) {
                        Text("خروج از حساب")
                    }
                    Button(
                        onClick = {
                            deleteAccountPassword = ""
                            showDeleteAccountDialog = true
                        },
                        modifier = Modifier.padding(top = 8.dp),
                        enabled = !isProcessing && !isAuthenticating
                    ) {
                        Text("حذف کامل حساب")
                    }
                    Button(
                        onClick = {
                            val token = accessToken ?: return@Button
                            val baseUrl = serverUrl.trim().trimEnd('/')
                            if (!baseUrl.startsWith("https://")) {
                                status = "نشانی سرور باید با https:// شروع شود."
                                return@Button
                            }
                            isAuthenticating = true
                            status = "در حال دریافت سابقه پردازش‌ها..."
                            Thread {
                                try {
                                    val page = fetchJobHistoryPage(baseUrl, token)
                                    mainHandler.post {
                                        jobHistory = page.items
                                        historyNextCursor = page.nextCursor
                                        isAuthenticating = false
                                        status = "سابقه پردازش‌ها به‌روزرسانی شد."
                                    }
                                } catch (error: Exception) {
                                    mainHandler.post {
                                        isAuthenticating = false
                                        status = "دریافت سابقه ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                    }
                                }
                            }.start()
                        },
                        modifier = Modifier.padding(top = 8.dp),
                        enabled = !isProcessing && !isAuthenticating
                    ) {
                        Text("به‌روزرسانی سابقه پردازش")
                    }
                    jobHistory.forEach { item ->
                        Button(
                            onClick = {
                                val token = accessToken ?: return@Button
                                val baseUrl = serverUrl.trim().trimEnd('/')
                                val chosenFormat = outputFormat
                                isProcessing = true
                                status = "در حال دریافت زیرنویس قبلی..."
                                Thread {
                                    try {
                                        val content = downloadSubtitle(baseUrl, item.id, token, chosenFormat)
                                        mainHandler.post {
                                            selectedVideoName = item.filename
                                            subtitleContent = content
                                            isProcessing = false
                                            status = "زیرنویس پردازش قبلی آماده ذخیره است."
                                        }
                                    } catch (error: Exception) {
                                        mainHandler.post {
                                            isProcessing = false
                                            status = "دریافت زیرنویس ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                        }
                                    }
                                }.start()
                            },
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(top = 4.dp),
                            enabled = !isProcessing && !isAuthenticating && item.status == "completed"
                        ) {
                            Text("${item.filename} — ${item.status}")
                        }
                        if (item.status == "completed" || item.status == "failed") {
                            Button(
                                onClick = { pendingDeleteJob = item },
                                modifier = Modifier.padding(top = 2.dp),
                                enabled = !isProcessing && !isAuthenticating
                            ) {
                                Text("حذف از سابقه")
                            }
                        }
                    }
                    if (historyNextCursor != null) {
                        Button(
                            onClick = {
                                val token = accessToken ?: return@Button
                                val cursor = historyNextCursor ?: return@Button
                                val baseUrl = serverUrl.trim().trimEnd('/')
                                if (!baseUrl.startsWith("https://")) {
                                    status = "نشانی سرور باید با https:// شروع شود."
                                    return@Button
                                }
                                isAuthenticating = true
                                status = "در حال بارگذاری پردازش‌های قدیمی‌تر..."
                                Thread {
                                    try {
                                        val page = fetchJobHistoryPage(baseUrl, token, cursor)
                                        mainHandler.post {
                                            val knownIds = jobHistory.map { it.id }.toSet()
                                            jobHistory = jobHistory + page.items.filterNot { it.id in knownIds }
                                            historyNextCursor = page.nextCursor
                                            isAuthenticating = false
                                            status = if (page.items.isEmpty()) {
                                                "پردازش قدیمی‌تری باقی نمانده است."
                                            } else {
                                                "سابقهٔ قدیمی‌تر بارگذاری شد."
                                            }
                                        }
                                    } catch (error: Exception) {
                                        mainHandler.post {
                                            isAuthenticating = false
                                            status = "بارگذاری سابقه ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                        }
                                    }
                                }.start()
                            },
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(top = 8.dp),
                            enabled = !isProcessing && !isAuthenticating
                        ) {
                            Text(if (isAuthenticating) "در حال بارگذاری..." else "بارگذاری سوابق قدیمی‌تر")
                        }
                    }
                }

                Button(
                    onClick = { videoPicker.launch(arrayOf("video/*")) },
                    modifier = Modifier.padding(top = 18.dp),
                    enabled = !isProcessing && !isAuthenticating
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
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(
                        checked = uploadConsentAccepted,
                        onCheckedChange = { uploadConsentAccepted = it },
                        enabled = !isProcessing && !isAuthenticating
                    )
                    Text(
                        text = "با ارسال صدا به سرور HTTPS موافقم. ویدئوی اصلی روی گوشی می‌ماند؛ صدای استخراج‌شده در مسیر عادی پس از تشخیص گفتار حذف می‌شود و متن ترجمه‌شده تا ۲۴ ساعت نگهداری می‌شود.",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                Text(
                    text = "فرمت زیرنویس خروجی",
                    modifier = Modifier.padding(top = 18.dp),
                    style = MaterialTheme.typography.titleMedium
                )
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    listOf("srt", "vtt", "txt").forEach { format ->
                        Button(
                            onClick = {
                                outputFormat = format
                                subtitleContent = null
                            },
                            modifier = Modifier.weight(1f),
                            enabled = !isProcessing
                        ) {
                            Text(
                                if (outputFormat == format) "✓ ${format.uppercase()}"
                                else format.uppercase()
                            )
                        }
                    }
                }
                Button(
                    onClick = {
                        val uri = selectedUri ?: return@Button
                        val token = accessToken ?: return@Button
                        val baseUrl = serverUrl.trim().trimEnd('/')
                        if (!baseUrl.startsWith("https://")) {
                            status = "نشانی سرور باید با https:// شروع شود."
                            return@Button
                        }
                        if (!uploadConsentAccepted) {
                            status = "برای ارسال فایل، ابتدا توضیح پردازش و نگهداری داده را تأیید کنید."
                            return@Button
                        }
                        isProcessing = true
                        uploadConsentAccepted = false
                        subtitleContent = null
                        status = "در حال استخراج صدای ویدئو..."
                        val chosenFormat = outputFormat
                        val chosenFilename = selectedVideoName ?: "video"
                        Thread {
                            try {
                                val audioFile = extractAudio(context, uri)
                                val jobId = try {
                                    check(audioFile.length() <= MAX_UPLOAD_BYTES) {
                                        "حجم صدای استخراج‌شده بیشتر از ۲۵۰ مگابایت است."
                                    }
                                    mainHandler.post { status = "صدا استخراج شد؛ در حال ارسال امن به سرور..." }
                                    uploadAudio(baseUrl, audioFile, token)
                                } finally {
                                    audioFile.delete()
                                }
                                mainHandler.post { status = "فایل ارسال شد؛ در انتظار پردازش و ترجمه..." }
                                waitForCompletion(baseUrl, jobId, token) { message ->
                                    mainHandler.post { status = message }
                                }
                                val subtitles = downloadSubtitle(baseUrl, jobId, token, chosenFormat)
                                mainHandler.post {
                                    subtitleContent = subtitles
                                    jobHistory = listOf(
                                        JobHistoryItem(
                                            jobId,
                                            chosenFilename,
                                            "completed",
                                            System.currentTimeMillis() / 1000.0
                                        )
                                    ) + jobHistory.filterNot { it.id == jobId }
                                    isProcessing = false
                                    status = "زیرنویس فارسی آماده است. برای ذخیره روی دکمه زیر بزنید."
                                }
                            } catch (error: Exception) {
                                mainHandler.post {
                                    if (error.message?.contains("HTTP 401") == true) {
                                        tokenStore.clear()
                                        accessToken = null
                                        accountUsername = ""
                                        jobHistory = emptyList()
                                        historyNextCursor = null
                                        subtitleContent = null
                                        uploadConsentAccepted = false
                                        pendingDeleteJob = null
                                        status = "نشست شما منقضی یا باطل شده است؛ دوباره وارد شوید."
                                    } else {
                                        status = "پردازش ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                    }
                                    isProcessing = false
                                }
                            }
                        }.start()
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 16.dp),
                    enabled = selectedUri != null && accessToken != null &&
                        uploadConsentAccepted && !isProcessing && !isAuthenticating
                ) {
                    Text(if (isProcessing) "در حال پردازش..." else "شروع پردازش")
                }
                if (subtitleContent != null) {
                    Button(
                        onClick = {
                            val baseName = selectedVideoName?.substringBeforeLast('.', "subtitle") ?: "subtitle"
                            saveSubtitle.launch("$baseName.fa.$outputFormat")
                        },
                        modifier = Modifier.padding(top = 12.dp)
                    ) {
                        Text("ذخیره زیرنویس ${outputFormat.uppercase()}")
                    }
                }
                Text(
                    text = status,
                    modifier = Modifier.padding(top = 20.dp),
                    style = MaterialTheme.typography.bodyMedium
                )
            }
            if (showDeleteAccountDialog) {
                AlertDialog(
                    onDismissRequest = {
                        if (!isAuthenticating) {
                            showDeleteAccountDialog = false
                            deleteAccountPassword = ""
                        }
                    },
                    title = { Text("حذف کامل حساب") },
                    text = {
                        Column {
                            Text(
                                "این کار حساب، نشست‌های ورود، سابقهٔ پردازش‌ها و زیرنویس‌های ذخیره‌شده را برای همیشه حذف می‌کند. برای تأیید، گذرواژهٔ فعلی را وارد کنید."
                            )
                            OutlinedTextField(
                                value = deleteAccountPassword,
                                onValueChange = { deleteAccountPassword = it },
                                label = { Text("گذرواژهٔ فعلی") },
                                singleLine = true,
                                visualTransformation = PasswordVisualTransformation(),
                                enabled = !isAuthenticating,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(top = 12.dp)
                            )
                        }
                    },
                    confirmButton = {
                        TextButton(
                            enabled = deleteAccountPassword.isNotEmpty() && !isAuthenticating,
                            onClick = {
                                val token = accessToken
                                val baseUrl = serverUrl.trim().trimEnd('/')
                                val currentPassword = deleteAccountPassword
                                if (token == null || !baseUrl.startsWith("https://")) {
                                    status = "نشانی HTTPS یا نشست ورود معتبر نیست."
                                    return@TextButton
                                }
                                showDeleteAccountDialog = false
                                deleteAccountPassword = ""
                                isAuthenticating = true
                                status = "در حال حذف حساب و اطلاعات ذخیره‌شده..."
                                Thread {
                                    try {
                                        deleteRemoteAccount(baseUrl, token, currentPassword)
                                        tokenStore.clear()
                                        mainHandler.post {
                                            accessToken = null
                                            accountUsername = ""
                                            password = ""
                                            jobHistory = emptyList()
                                            historyNextCursor = null
                                            subtitleContent = null
                                            uploadConsentAccepted = false
                                            pendingDeleteJob = null
                                            isAuthenticating = false
                                            status = "حساب کاربری و اطلاعات مرتبط با آن حذف شد."
                                        }
                                    } catch (error: Exception) {
                                        mainHandler.post {
                                            isAuthenticating = false
                                            status = "حذف حساب انجام نشد: ${error.message ?: "خطای ناشناخته"}"
                                        }
                                    }
                                }.start()
                            }
                        ) {
                            Text("حذف دائمی حساب")
                        }
                    },
                    dismissButton = {
                        TextButton(
                            enabled = !isAuthenticating,
                            onClick = {
                                showDeleteAccountDialog = false
                                deleteAccountPassword = ""
                            }
                        ) {
                            Text("انصراف")
                        }
                    }
                )
            }
            pendingDeleteJob?.let { item ->
                AlertDialog(
                    onDismissRequest = { pendingDeleteJob = null },
                    title = { Text("حذف نتیجهٔ پردازش؟") },
                    text = {
                        Text("زیرنویس و فرادادهٔ این پردازش برای همیشه از سابقهٔ حساب حذف می‌شود.")
                    },
                    confirmButton = {
                        TextButton(
                            onClick = {
                                val token = accessToken
                                val baseUrl = serverUrl.trim().trimEnd('/')
                                pendingDeleteJob = null
                                if (token != null && baseUrl.startsWith("https://")) {
                                    isAuthenticating = true
                                    status = "در حال حذف نتیجه..."
                                    Thread {
                                        try {
                                            deleteRemoteJob(baseUrl, item.id, token)
                                            val updated = fetchJobHistoryPage(baseUrl, token)
                                            mainHandler.post {
                                                jobHistory = updated.items
                                                historyNextCursor = updated.nextCursor
                                                isAuthenticating = false
                                                status = "نتیجه از سابقه حذف شد."
                                            }
                                        } catch (error: Exception) {
                                            mainHandler.post {
                                                isAuthenticating = false
                                                status = "حذف نتیجه ناموفق بود: ${error.message ?: "خطای ناشناخته"}"
                                            }
                                        }
                                    }.start()
                                }
                            }
                        ) {
                            Text("حذف")
                        }
                    },
                    dismissButton = {
                        TextButton(onClick = { pendingDeleteJob = null }) {
                            Text("انصراف")
                        }
                    }
                )
            }
        }
    }
}

private fun authenticateUser(
    baseUrl: String,
    username: String,
    password: String,
    register: Boolean
): Pair<String, String> {
    val endpoint = if (register) "register" else "login"
    val connection = (URL("$baseUrl/v1/auth/$endpoint").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        doOutput = true
        connectTimeout = 20_000
        readTimeout = 30_000
        setRequestProperty("Content-Type", "application/json; charset=utf-8")
    }
    try {
        val payload = JSONObject()
            .put("username", username)
            .put("password", password)
            .toString()
        connection.outputStream.use {
            it.write(payload.toByteArray(StandardCharsets.UTF_8))
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) error("HTTP $code: $body")
        val response = JSONObject(body)
        return response.getString("access_token") to response.getString("username")
    } finally {
        connection.disconnect()
    }
}

private fun deleteRemoteAccount(
    baseUrl: String,
    accessToken: String,
    currentPassword: String
) {
    val connection = (URL("$baseUrl/v1/auth/account").openConnection() as HttpURLConnection).apply {
        requestMethod = "DELETE"
        doOutput = true
        connectTimeout = 20_000
        readTimeout = 30_000
        setRequestProperty("Authorization", "Bearer $accessToken")
        setRequestProperty("Content-Type", "application/json; charset=utf-8")
    }
    try {
        val payload = JSONObject().put("password", currentPassword).toString()
        connection.outputStream.use {
            it.write(payload.toByteArray(StandardCharsets.UTF_8))
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) {
            val detail = try {
                JSONObject(body).optString("detail", body)
            } catch (_: Exception) {
                body
            }
            error("HTTP $code: $detail")
        }
    } finally {
        connection.disconnect()
    }
}

private fun revokeSession(baseUrl: String, accessToken: String) {
    if (!baseUrl.startsWith("https://")) return
    val connection = (URL("$baseUrl/v1/auth/logout").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        connectTimeout = 10_000
        readTimeout = 10_000
        setRequestProperty("Authorization", "Bearer $accessToken")
    }
    try {
        connection.responseCode
    } finally {
        connection.disconnect()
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
        try {
            muxer?.release()
        } catch (_: Exception) {
        }
    }
}

private const val MAX_UPLOAD_BYTES = 250L * 1024L * 1024L

private fun uploadAudio(baseUrl: String, audioFile: File, accessToken: String): String {
    val boundary = "OpenDub-${UUID.randomUUID()}"
    val header = (
        "--$boundary\r\n" +
            "Content-Disposition: form-data; name=\"audio\"; filename=\"audio.m4a\"\r\n" +
            "Content-Type: audio/mp4\r\n\r\n"
        ).toByteArray(StandardCharsets.UTF_8)
    val footer = "\r\n--$boundary--\r\n".toByteArray(StandardCharsets.UTF_8)
    val contentLength = header.size.toLong() + audioFile.length() + footer.size.toLong()
    val connection = (URL("$baseUrl/v1/jobs").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        doOutput = true
        connectTimeout = 30_000
        readTimeout = 600_000
        setFixedLengthStreamingMode(contentLength)
        setRequestProperty("Authorization", "Bearer $accessToken")
        setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
    }
    try {
        connection.outputStream.buffered().use { output ->
            output.write(header)
            audioFile.inputStream().buffered().use { it.copyTo(output, 64 * 1024) }
            output.write(footer)
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) error("HTTP $code: $body")
        return JSONObject(body).getString("id")
    } finally {
        connection.disconnect()
    }
}

private fun waitForCompletion(
    baseUrl: String,
    jobId: String,
    accessToken: String,
    onProgress: (String) -> Unit
) {
    val deadline = System.currentTimeMillis() + 2 * 60 * 60 * 1000L
    while (System.currentTimeMillis() < deadline) {
        val connection = (URL("$baseUrl/v1/jobs/$jobId").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 30_000
            setRequestProperty("Authorization", "Bearer $accessToken")
        }
        val result = try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
            if (code !in 200..299) error("HTTP $code: $body")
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

private fun downloadSubtitle(
    baseUrl: String,
    jobId: String,
    accessToken: String,
    format: String
): String {
    require(format in setOf("srt", "vtt", "txt")) { "فرمت زیرنویس پشتیبانی نمی‌شود." }
    val connection = (URL("$baseUrl/v1/jobs/$jobId/subtitles?format=$format").openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15_000
        readTimeout = 60_000
        setRequestProperty("Authorization", "Bearer $accessToken")
    }
    try {
        val code = connection.responseCode
        if (code !in 200..299) {
            val body = connection.errorStream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
            error("HTTP $code: $body")
        }
        return connection.inputStream.bufferedReader(Charsets.UTF_8).use(BufferedReader::readText)
    } finally {
        connection.disconnect()
    }
}

private fun deleteRemoteJob(baseUrl: String, jobId: String, accessToken: String) {
    val connection = (URL("$baseUrl/v1/jobs/$jobId").openConnection() as HttpURLConnection).apply {
        requestMethod = "DELETE"
        connectTimeout = 15_000
        readTimeout = 30_000
        setRequestProperty("Authorization", "Bearer $accessToken")
    }
    try {
        val code = connection.responseCode
        if (code !in 200..299) {
            val body = connection.errorStream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
            error("HTTP $code: $body")
        }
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
