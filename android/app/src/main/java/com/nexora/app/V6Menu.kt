package com.nexora.app

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/*
 * NEXORA AI 6.0 · başlıklar ve gezinme (02.12.2026). İki bağımsız arayüz:
 *   Üye:      Ana Sayfa · İşlem Grupları · (NEXORA AI) · İşlemler · Profil
 *   Yönetici: Kontrol Paneli · İşlem Grupları · (NEXORA AI) · Raporlar · Ayarlar
 * Ortadaki daire NEXORA AI analiz merkezini açar. Solana, Hyperliquid ve BTC için alt menüde ayrı düğme YOKTUR.
 */

data class MenuOge(val rota: String, val ad: String, val ikon: Ik)

val UYE_MENU = listOf(MenuOge("ana", "Ana Sayfa", Ik.EV), MenuOge("gruplar", "İşlem Grupları", Ik.KATMAN), MenuOge("ai", "NEXORA AI", Ik.BEYIN),
                      MenuOge("islemler", "İşlemler", Ik.OKLAR), MenuOge("profil", "Profil", Ik.KISI))
val YONETICI_MENU = listOf(MenuOge("panel", "Kontrol Paneli", Ik.EV), MenuOge("gruplar", "İşlem Grupları", Ik.CUBUK), MenuOge("ai", "NEXORA AI", Ik.BEYIN),
                           MenuOge("raporlar", "Raporlar", Ik.RAPOR), MenuOge("ayarlar", "Ayarlar", Ik.DISLI))

/** NEXORA "N" işareti: mor→mavi→turkuaz gradyan iki eğik şerit. */
@Composable
fun NIsareti(boyut: Dp, modifier: Modifier = Modifier) {
    Canvas(modifier.size(boyut)) {
        val w = size.width; val h = size.height; val k = w * 0.16f
        val firca = Brush.linearGradient(listOf(Color(0xFFE040FB), Color(0xFF7C3AED), Color(0xFF2563EB), Color(0xFF00E5FF)), Offset(0f, h), Offset(w, 0f))
        val p = Path().apply { moveTo(w * 0.14f, h * 0.86f); lineTo(w * 0.14f, h * 0.16f); lineTo(w * 0.86f, h * 0.84f); lineTo(w * 0.86f, h * 0.14f) }
        drawPath(p, Color(0xFF7C3AED).copy(alpha = 0.35f), style = Stroke(k * 1.8f, cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawPath(p, firca, style = Stroke(k, cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}

/** "NEXORA [AI]" yazısı ve "NEXT GENERATION". */
@Composable
fun NexoraYazisi(boy: TextUnit = 26.sp, altYazi: Boolean = true) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("NEXORA", fontFamily = Orbitron, fontWeight = FontWeight.Black, fontSize = boy, maxLines = 1,
                 style = androidx.compose.ui.text.TextStyle(brush = Brush.linearGradient(listOf(Color.White, Color(0xFFD8CCFF), Color(0xFF9FE8FF)))))
            Text("AI", fontFamily = Orbitron, fontWeight = FontWeight.Black, fontSize = boy * 0.62f, color = Color.White, maxLines = 1,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(Brush.linearGradient(listOf(Color(0xFF7C3AED), Color(0xFFE040FB))))
                     .border(1.dp, Color(0xFFE9D5FF), RoundedCornerShape(8.dp)).padding(horizontal = 6.dp, vertical = 1.dp))
        }
        if (altYazi) Text("N E X T   G E N E R A T I O N", color = Color(0xFFB7C3E6), fontSize = (boy.value * 0.34f).sp, fontWeight = FontWeight.Medium, maxLines = 1)
    }
}

/** Yuvarlak ikon düğmesi (en az 48 dp dokunma alanı). */
@Composable
fun YuvarlakDugme(ik: Ik, aciklama: String, nokta: Boolean = false, tikla: () -> Unit) {
    Box(Modifier.size(48.dp).tiklaZipla(tikla = tikla), contentAlignment = Alignment.Center) {
        Box(Modifier.size(42.dp).clip(CircleShape).background(Color(0xCC10182F)).border(1.dp, Color(0xFF2E3D72), CircleShape), contentAlignment = Alignment.Center) {
            NxIkon(ik, Nx.Metin, 21.dp)
        }
        if (nokta) Box(Modifier.align(Alignment.TopEnd).padding(top = 6.dp, end = 6.dp).size(9.dp).clip(CircleShape).background(Nx.Kirmizi))
    }
}

/** Yönetici Operasyon Merkezi başlığı. */
@Composable
fun YoneticiBaslik(v: Veri, cevrimici: Boolean?, surum: String, uyeModu: () -> Unit, bildirim: () -> Unit, ayarlar: () -> Unit, profil: () -> Unit) {
    Column(Modifier.fillMaxWidth().belir(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            NIsareti(46.dp)
            Spacer(Modifier.width(8.dp))
            Column(Modifier.weight(1f)) {
                NexoraYazisi(24.sp)
                Text("Yönetici Operasyon Merkezi", color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1)
            }
            Nexo2(96.dp, nexoHali(v))
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val (m, r) = when (cevrimici) { true -> "Sistem Çevrimiçi" to Nx.Nane; false -> "Sorun var" to Nx.Kehribar; null -> "Bağlantı yok" to Nx.Kirmizi }
            Row(Modifier.clip(RoundedCornerShape(30.dp)).background(r.copy(alpha = 0.12f)).border(1.dp, r.copy(alpha = 0.6f), RoundedCornerShape(30.dp))
                .padding(horizontal = 9.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                NabizNokta(r, 4.dp); Text(m, color = r, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
            Text("v$surum · Tam Kontrol", color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1, modifier = Modifier.weight(1f), overflow = TextOverflow.Ellipsis)
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Row(Modifier.heightIn(min = 40.dp).clip(RoundedCornerShape(30.dp)).background(Color(0x33FFB800))
                .border(1.5.dp, Brush.horizontalGradient(listOf(Nx.Kehribar, Nx.Turuncu)), RoundedCornerShape(30.dp)).tiklaZipla(tikla = uyeModu)  // 7.0: Profil
                .padding(horizontal = 10.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                NxIkon(Ik.TAC, Nx.Kehribar, 15.dp)
                Text("YÖNETİM", color = Nx.Kehribar, fontSize = 11.5.sp, fontWeight = FontWeight.Black, maxLines = 1)
            }
            Spacer(Modifier.weight(1f))
            YuvarlakDugme(Ik.ZIL, "Bildirimler", nokta = v.hata.isNotEmpty(), tikla = bildirim)
            YuvarlakDugme(Ik.DISLI, "Ayarlar", tikla = ayarlar)
            YuvarlakDugme(Ik.KISI, "Profil", tikla = profil)
        }
    }
}

/** Üye ana ekran başlığı (kurucu üye modundaysa yöneticiye dönüş düğmesi de görünür). */
@Composable
fun UyeBaslik(v: Veri, yoneticiyeDon: (() -> Unit)?, bildirim: () -> Unit, profil: () -> Unit) {
    Column(Modifier.fillMaxWidth().belir(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            NIsareti(40.dp); Spacer(Modifier.width(8.dp))
            Column(Modifier.weight(1f)) { NexoraYazisi(21.sp) }
            Nexo2(60.dp, nexoHali(v), halka = false, golge = false)
            YuvarlakDugme(Ik.ZIL, "Bildirimler", nokta = v.hata.isNotEmpty(), tikla = bildirim)
            YuvarlakDugme(Ik.KISI, "Profil", tikla = profil)
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            CanliHap(v) { }
            Text("PAPER", color = Nx.Gok, fontSize = 11.sp, fontWeight = FontWeight.Black,
                 modifier = Modifier.clip(RoundedCornerShape(30.dp)).background(Nx.Gok.copy(alpha = 0.12f)).border(1.dp, Nx.Gok.copy(alpha = 0.5f), RoundedCornerShape(30.dp))
                     .padding(horizontal = 9.dp, vertical = 5.dp))
            Text("Gerçek işlem kapalı", color = Nx.Soluk, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            if (yoneticiyeDon != null) Row(Modifier.heightIn(min = 36.dp).clip(RoundedCornerShape(30.dp)).border(1.dp, Nx.Kehribar, RoundedCornerShape(30.dp))
                .tiklaZipla(tikla = yoneticiyeDon).padding(horizontal = 9.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                NxIkon(Ik.TAC, Nx.Kehribar, 13.dp); Spacer(Modifier.width(4.dp))
                Text("Yönetici", color = Nx.Kehribar, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}

/** Alt gezinme: 5 öğe, ortada büyük dairesel NEXORA AI düğmesi. Seçili öğe mor–turkuaz gradyanla vurgulanır. */
@Composable
fun V6AltMenu(ogeler: List<MenuOge>, secili: String, sec: (String) -> Unit) {
    Box(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 8.dp, vertical = 6.dp), contentAlignment = Alignment.BottomCenter) {
        Row(Modifier.fillMaxWidth().height(68.dp).cam(22.dp, Nx.Menekse, vurgu2 = Nx.Gok).padding(horizontal = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            ogeler.forEachIndexed { i, o ->
                if (i == 2) { Spacer(Modifier.weight(1f)); return@forEachIndexed }
                val s = o.rota == secili
                val renk by animateColorAsState(if (s) Color.White else Nx.Soluk, tween(220), label = "m")
                Column(Modifier.weight(1f).fillMaxHeight().padding(3.dp).clip(RoundedCornerShape(16.dp))
                    .background(if (s) Brush.verticalGradient(listOf(Nx.Menekse.copy(alpha = 0.85f), Nx.Mavi.copy(alpha = 0.55f))) else Brush.verticalGradient(listOf(Color.Transparent, Color.Transparent)))
                    .tiklaZipla { sec(o.rota) }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                    NxIkon(o.ikon, if (s) Color.White else Nx.Soluk, 22.dp)
                    Text(o.ad, color = renk, fontSize = 9.5.sp, fontWeight = if (s) FontWeight.Bold else FontWeight.Medium, maxLines = 2, lineHeight = 10.5.sp,
                         textAlign = androidx.compose.ui.text.style.TextAlign.Center, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        val ai = ogeler[2]; val s = ai.rota == secili
        Box(Modifier.offset(y = (-18).dp).size(70.dp).parilti(if (s) Nx.Gok else Nx.Lila, 35.dp, 1.4f).clip(CircleShape)
            .background(Brush.radialGradient(listOf(Color(0xFF1B1650), Color(0xFF070B1E))))
            .border(3.dp, Brush.sweepGradient(listOf(Nx.Lila, Nx.Gok, Nx.Mavi, Nx.Pembe, Nx.Lila)), CircleShape)
            .tiklaZipla { sec(ai.rota) }, contentAlignment = Alignment.Center) {
            NIsareti(36.dp)
        }
    }
}

/** Yönetici modül menüsü (yatay kaydırılır). */
@Composable
fun ModulMenusu(secili: String, sec: (String) -> Unit) {
    val ogeler = listOf(Triple("panel", "Genel Bakış", Ik.EV), Triple("bot", "Bot Yönetimi", Ik.ROBOT), Triple("gruplar", "İşlem Grupları", Ik.KATMAN),
                        Triple("kesfet", "Keşif & Analiz", Ik.HEDEF), Triple("sistem", "Sistem", Ik.SUNUCU), Triple("uyeler", "Üyeler", Ik.KULLANICILAR),
                        Triple("yol", "Geliştirme", Ik.KOD))
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        ogeler.forEach { (rota, ad, ik) ->
            val s = rota == secili
            Column(Modifier.widthIn(min = 92.dp).heightIn(min = 64.dp).let { if (s) it.parilti(Nx.Lila, 16.dp) else it }.clip(RoundedCornerShape(16.dp))
                .background(if (s) Brush.verticalGradient(listOf(Color(0xFF6D28D9), Color(0xFF3B1C8C))) else Brush.verticalGradient(listOf(Color(0xE6121B36), Color(0xE60B1228))))
                .border(1.dp, if (s) Brush.linearGradient(listOf(Nx.Pembe, Nx.Lila)) else Brush.linearGradient(listOf(Color(0xFF2E3D72), Color(0xFF1A2448))), RoundedCornerShape(16.dp))
                .tiklaZipla { sec(rota) }.padding(horizontal = 12.dp, vertical = 9.dp),
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                NxIkon(ik, if (s) Color.White else Nx.Metin, 22.dp)
                Text(ad, color = if (s) Color.White else Nx.Metin, fontSize = 12.sp, fontWeight = if (s) FontWeight.Bold else FontWeight.Medium, maxLines = 1)
            }
        }
    }
}

/** Alt ekran başlığı (geri düğmeli). */
@Composable
fun V6AltBaslik(baslik: String, aciklama: String?, geri: () -> Unit) {
    Row(Modifier.fillMaxWidth().belir(), verticalAlignment = Alignment.CenterVertically) {
        YuvarlakDugme(Ik.GERI, "Geri", tikla = geri)
        Spacer(Modifier.width(6.dp))
        Column(Modifier.weight(1f)) {
            Text(baslik, color = Nx.Metin, fontSize = 20.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (aciklama != null) Text(aciklama, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/** Renkli parça metin yardımcıları. */
fun renkliMetin(vararg parca: Pair<String, Color?>) = buildAnnotatedString {
    parca.forEach { (m, r) -> if (r == null) append(m) else withStyle(SpanStyle(color = r, fontWeight = FontWeight.Bold)) { append(m) } }
}
