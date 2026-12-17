package com.benyamin.opendub

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp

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
                    text = "زیرنویس فارسی، مستقیماً روی دستگاه شما",
                    modifier = Modifier.padding(top = 12.dp),
                    style = MaterialTheme.typography.bodyLarge
                )
                Button(
                    onClick = { /* Media selection will be added next. */ },
                    modifier = Modifier.padding(top = 28.dp)
                ) {
                    Text("انتخاب ویدئو")
                }
                Text(
                    text = "نسخه آزمایشی — موتور پردازش هنوز متصل نشده است",
                    modifier = Modifier.padding(top = 20.dp),
                    style = MaterialTheme.typography.bodySmall
                )
            }
        }
    }
}
