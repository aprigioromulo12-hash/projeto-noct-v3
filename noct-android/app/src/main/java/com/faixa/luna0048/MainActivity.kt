package com.faixa.luna0048

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.viewmodel.compose.viewModel
import com.faixa.luna0048.ui.NoctChatScreen
import com.faixa.luna0048.ui.NoctTheme
import com.faixa.luna0048.ui.NoctViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            NoctTheme {
                val noctViewModel: NoctViewModel = viewModel()
                NoctChatScreen(viewModel = noctViewModel)
            }
        }
    }
}
