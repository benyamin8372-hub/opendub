package com.benyamin.opendub

import org.json.JSONObject
import java.io.BufferedReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

internal data class JobHistoryPageResult(
    val items: List<JobHistoryRecord>,
    val nextCursor: Pair<Double, String>?
)

internal data class JobHistoryRecord(
    val id: String,
    val filename: String,
    val status: String,
    val createdAt: Double
)

internal fun fetchJobHistoryPage(
    baseUrl: String,
    accessToken: String,
    before: Pair<Double, String>? = null
): JobHistoryPageResult {
    val cursorQuery = before?.let {
        "&before_created_at=${it.first}&before_id=${URLEncoder.encode(it.second, "UTF-8")}"
    }.orEmpty()
    val connection = (URL("$baseUrl/v1/jobs?limit=20$cursorQuery").openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15_000
        readTimeout = 30_000
        setRequestProperty("Authorization", "Bearer $accessToken")
    }
    try {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) error("HTTP $code: $body")
        val response = JSONObject(body)
        val items = response.getJSONArray("items")
        val records = (0 until items.length()).map { index ->
            val item = items.getJSONObject(index)
            JobHistoryRecord(
                id = item.getString("id"),
                filename = item.getString("filename"),
                status = item.getString("status"),
                createdAt = item.optDouble("created_at", 0.0)
            )
        }
        val cursor = response.optJSONObject("next_cursor")?.let {
            it.getDouble("before_created_at") to it.getString("before_id")
        }
        return JobHistoryPageResult(records, cursor)
    } finally {
        connection.disconnect()
    }
}
