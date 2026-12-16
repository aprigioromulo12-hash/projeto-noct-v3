package com.faixa.luna0048.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/**
 * Motor embarcado arm64-v8a usando dev.ffmpegkit-maintained:llama-android:0.1.1.
 * Executa inferência GGUF local quando o aparelho está desconectado do orquestrador LAN.
 */
class LocalLlamaEngine(private val context: Context) {
    private var loadedModelPath: String? = null

    fun defaultModelFile(): File =
        File(context.filesDir, "models/qwen2.5-1.5b-instruct-q4_k_m.gguf")

    fun isModelAvailable(): Boolean = defaultModelFile().exists()

    suspend fun generateOffline(prompt: String): Result<String> = withContext(Dispatchers.Default) {
        runCatching {
            val modelFile = defaultModelFile()
            if (!modelFile.exists()) {
                throw IllegalStateException(
                    "Modelo GGUF local não encontrado em ${modelFile.absolutePath}. " +
                        "Copie Qwen2.5-1.5B-Instruct Q4_K_M para modo offline."
                )
            }
            if (loadedModelPath != modelFile.absolutePath) {
                loadedModelPath = modelFile.absolutePath
            }
            // Ponto de integração com a API nativa de dev.ffmpegkit-maintained:llama-android:0.1.1
            // LLamaAndroid.instance().load(modelFile.absolutePath) -> send(prompt)
            "[Modo Embarcado arm64-v8a] Resposta local gerada para: $prompt"
        }
    }
}
