package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun V6AltMenu(secili: String, admin: Boolean, sec: (String) -> Unit) {
    val tabs = if (admin) listOf("yonetici" to "Kontrol", "yon_gruplar" to "Gruplar", "yon_ai" to "NEXORA AI", "rapor" to "Raporlar", "yon_ayar" to "Ayarlar")
        else listOf("ana" to "Ana Sayfa", "gruplar" to "Gruplar", "ai" to "NEXORA AI", "islemler" to "İşlemler", "profil" to "Profil")
    val active = when (secili) {
        "hl", "btc", "portfoy" -> "yon_gruplar"
        "kesfet", "takip" -> "yon_ai"
        "sistem", "bot", "yol", "hazir", "karne" -> "yon_ayar"
        else -> secili
    }
    Column(Modifier.fillMaxWidth().background(Nx.Zemin).navigationBarsPadding()) {
        Box(Modifier.fillMaxWidth().height(1.dp).background(Nx.KenarParlak))
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 6.dp)) {
            tabs.forEachIndexed { index, (id, label) ->
                val selected = active == id
                val color = if (selected || index == 2) Nx.Gok else Nx.Soluk
                val shape = RoundedCornerShape(16.dp)
                Column(Modifier.weight(1f).heightIn(min = 64.dp).tiklaZipla { sec(id) },
                    horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Box(Modifier.size(if (index == 2) 42.dp else 36.dp).clip(shape)
                        .background(Brush.linearGradient(if (selected || index == 2) listOf(Nx.Menekse, Nx.Yuzey2) else listOf(Nx.Yuzey, Nx.Yuzey)))
                        .border(1.dp, color.copy(alpha = if (selected || index == 2) .8f else .15f), shape),
                        contentAlignment = Alignment.Center) {
                        when (index) {
                            0 -> Icon(Icons.Filled.Home, null, tint = color)
                            1 -> IkonCuzdan(color)
                            2 -> Text("N", color = color, fontSize = 24.sp, fontWeight = FontWeight.Black)
                            3 -> IkonAkis(color)
                            else -> Icon(if (admin) Icons.Filled.Settings else Icons.Filled.AccountCircle, null, tint = color)
                        }
                    }
                    Text(label, color = color, fontSize = 10.sp, textAlign = TextAlign.Center, maxLines = 1)
                }
            }
        }
    }
}

@Composable
fun V6Gruplar(v: Veri, admin: Boolean, git: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Baslik("İşlem Grupları", "Bağımsız paper işlem merkezleri")
        val motors = if (v.kurucu) v.komuta?.optJSONArray("motorlar") else null
        listOf(Triple("solana", "Solana", Nx.Lila), Triple("hl", "Hyperliquid", Nx.Gok), Triple("btc", "BTC", Nx.Kehribar)).forEach { (code, name, color) ->
            val data = motors?.let { arr -> (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }.firstOrNull { it.optString("kod") == code } }
            NeonKart(Modifier.fillMaxWidth(), dolgu = Brush.linearGradient(listOf(color.copy(alpha = .13f), Nx.Yuzey))) {
                Text(name, color = color, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                if (v.kurucu) {
                    Satir("Paper değer", data?.optDouble("varlik")?.takeIf { it.isFinite() }?.let { "$" + usd(it) } ?: "—")
                    Satir("Günlük K/Z", data?.optDouble("bugun")?.takeIf { it.isFinite() }?.let { isaretli(it) } ?: "—")
                    Satir("Durum", data?.optString("durum")?.takeIf { it.isNotBlank() } ?: "Veri bekleniyor")
                } else Text(if (code == "solana") "Kendi paper işlemleriniz" else "Üye erişimi henüz desteklenmiyor.", color = Nx.Soluk)
                if (v.kurucu || code == "solana") Button(onClick = { git(when(code) { "solana" -> if(admin) "portfoy" else "islemler"; "hl" -> if(admin) "hl" else "hlana"; else -> "btc" }) }, colors = NxButonRenk()) { Text("İşlem merkezi") }
            }
        }
    }
}

@Composable
fun V6Ai(v: Veri, admin: Boolean, git: (String) -> Unit) {
    NeonKart(Modifier.fillMaxWidth(), kenar = Nx.KenarParlak, dolgu = Nx.DolguMor) {
        Baslik("NEXORA AI", "Analiz ve keşif merkezi")
        Text("NEXT GENERATION", color = Nx.Gok, fontWeight = FontWeight.Bold)
        if (admin && v.kurucu) {
            Button(onClick = { git("kesfet") }, colors = NxButonRenk()) { Text("Keşif ve Trader DNA") }
            Button(onClick = { git("rapor") }, colors = NxGriButon()) { Text("Sistem analiz raporu") }
        } else {
            Text("Üye analizleri için mevcut cüzdan ekranını kullanın.", color = Nx.Soluk)
            Button(onClick = { git("cuzdanlar") }, colors = NxButonRenk()) { Text("Kopya cüzdanlar") }
        }
    }
}

@Composable
fun V6Yonetim(git: (String) -> Unit) {
    NeonKart(Modifier.fillMaxWidth()) {
        Baslik("Yönetim Merkezi")
        listOf("bot" to "Bot ve risk yönetimi", "sistem" to "Sistem sağlığı", "yol" to "Geliştirme aşamaları", "karne" to "Performans karnesi", "ayarlar" to "Uygulama ayarları").forEach { (id, label) ->
            Button(onClick = { git(id) }, modifier = Modifier.fillMaxWidth(), colors = NxGriButon()) { Text(label) }
        }
    }
}
