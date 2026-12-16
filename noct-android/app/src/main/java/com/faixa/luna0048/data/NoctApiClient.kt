package com.faixa.luna0048.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class VerifiedSource(
    val url: String,
    val title: String,
    val httpStatus: Int,
    val sourceLayer: String,
    val fromCache: Boolean
)

data class ToolTraceEntry(
    val step: Int,
    val toolName: String,
    val status: String,
    val latencyMs: Double,
    val summary: String
)

data class AgentResult(
    val answer: String,
    val verifiedUrls: List<VerifiedSource>,
    val localDocuments: List<String>,
    val toolTrace: List<ToolTraceEntry>,
    val cacheHits: Int
)

class NoctApiClient {
    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    suspend fun askOrchestrator(
        baseUrl: String,
        query: String,
        sessionId: String = "android-luna0048",
        allowWeb: Boolean = true,
        allowLocalRag: Boolean = true
    ): Result<AgentResult> = withContext(Dispatchers.IO) {
        runCatching {
            val cleanBase = baseUrl.trimEnd('/')
            val payload = JSONObject().apply {
                put("query", query)
                put("session_id", sessionId)
                put("allow_web", allowWeb)
                put("allow_local_rag", allowLocalRag)
                put("client_mode", "lan")
            }

            val request = Request.Builder()
                .url("$cleanBase/api/agent")
                .post(payload.toString().toRequestBody(jsonMediaType))
                .build()

            client.newCall(request).execute().use { response ->
                val bodyStr = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    throw IllegalStateException("Erro HTTP ${response.code}: $bodyStr")
                }

                val root = JSONObject(bodyStr)
                val sources = parseSources(root.optJSONArray("verified_urls"))
                val docs = parseStringArray(root.optJSONArray("local_documents"))
                val trace = parseTrace(root.optJSONArray("tool_trace"))

                AgentResult(
                    answer = root.optString("answer", ""),
                    verifiedUrls = sources,
                    localDocuments = docs,
                    toolTrace = trace,
                    cacheHits = root.optInt("cache_hits", 0)
                )
            }
        }
    }

    private fun parseSources(arr: JSONArray?): List<VerifiedSource> {
        if (arr == null) return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                add(
                    VerifiedSource(
                        url = obj.getString("url"),
                        title = obj.optString("title", "Fonte"),
                        httpStatus = obj.optInt("http_status", 200),
                        sourceLayer = obj.optString("source_layer", "web_search"),
                        fromCache = obj.optBoolean("from_cache", false)
                    )
                )
            }
        }
    }

    private fun parseTrace(arr: JSONArray?): List<ToolTraceEntry> {
        if (arr == null) return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                add(
                    ToolTraceEntry(
                        step = obj.optInt("step", i + 1),
                        toolName = obj.optString("tool_name", "unknown"),
                        status = obj.optString("status", "ok"),
                        latencyMs = obj.optDouble("latency_ms", 0.0),
                        summary = obj.optString("summary", "")
                    )
                )
            }
        }
    }

    private fun parseStringArray(arr: JSONArray?): List<String> {
        if (arr == null) return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                add(arr.getString(i))
            }
        }
    }
}
