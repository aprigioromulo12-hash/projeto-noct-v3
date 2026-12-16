package com.faixa.luna0048.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.faixa.luna0048.data.LocalLlamaEngine
import com.faixa.luna0048.data.NoctApiClient
import com.faixa.luna0048.data.ToolTraceEntry
import com.faixa.luna0048.data.VerifiedSource
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class InferenceMode {
    LAN_ORCHESTRATOR,
    LOCAL_EMBEDDED
}

data class ChatMessage(
    val id: Long,
    val isUser: Boolean,
    val text: String,
    val sources: List<VerifiedSource> = emptyList(),
    val localDocs: List<String> = emptyList(),
    val trace: List<ToolTraceEntry> = emptyList()
)

data class NoctUiState(
    val serverUrl: String = "http://192.168.1.100:8000",
    val mode: InferenceMode = InferenceMode.LAN_ORCHESTRATOR,
    val allowWeb: Boolean = true,
    val allowLocalRag: Boolean = true,
    val isLoading: Boolean = false,
    val errorMessage: String? = null,
    val messages: List<ChatMessage> = emptyList()
)

class NoctViewModel(application: Application) : AndroidViewModel(application) {
    private val apiClient = NoctApiClient()
    private val localEngine = LocalLlamaEngine(application.applicationContext)

    private val _uiState = MutableStateFlow(NoctUiState())
    val uiState: StateFlow<NoctUiState> = _uiState.asStateFlow()

    fun updateServerUrl(url: String) {
        _uiState.update { it.copy(serverUrl = url) }
    }

    fun setMode(mode: InferenceMode) {
        _uiState.update { it.copy(mode = mode, errorMessage = null) }
    }

    fun toggleAllowWeb(enabled: Boolean) {
        _uiState.update { it.copy(allowWeb = enabled) }
    }

    fun toggleAllowLocalRag(enabled: Boolean) {
        _uiState.update { it.copy(allowLocalRag = enabled) }
    }

    fun sendQuery(prompt: String) {
        val clean = prompt.trim()
        if (clean.isEmpty() || _uiState.value.isLoading) return

        val userMsg = ChatMessage(
            id = System.currentTimeMillis(),
            isUser = true,
            text = clean
        )
        _uiState.update {
            it.copy(
                isLoading = true,
                errorMessage = null,
                messages = it.messages + userMsg
            )
        }

        viewModelScope.launch {
            val state = _uiState.value
            if (state.mode == InferenceMode.LOCAL_EMBEDDED) {
                localEngine.generateOffline(clean)
                    .onSuccess { answer ->
                        appendAssistantMessage(ChatMessage(System.currentTimeMillis() + 1, false, answer))
                    }
                    .onFailure { err ->
                        _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                    }
            } else {
                apiClient.askOrchestrator(
                    baseUrl = state.serverUrl,
                    query = clean,
                    allowWeb = state.allowWeb,
                    allowLocalRag = state.allowLocalRag
                )
                    .onSuccess { res ->
                        appendAssistantMessage(
                            ChatMessage(
                                id = System.currentTimeMillis() + 1,
                                isUser = false,
                                text = res.answer,
                                sources = res.verifiedUrls,
                                localDocs = res.localDocuments,
                                trace = res.toolTrace
                            )
                        )
                    }
                    .onFailure { err ->
                        _uiState.update {
                            it.copy(
                                isLoading = false,
                                errorMessage = err.message ?: "Falha ao conectar ao orquestrador LAN"
                            )
                        }
                    }
            }
        }
    }

    private fun appendAssistantMessage(msg: ChatMessage) {
        _uiState.update {
            it.copy(
                isLoading = false,
                messages = it.messages + msg
            )
        }
    }
}
