package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.text.NumberFormat
import java.util.Locale
import kotlin.math.abs

private val PanelZemin = Color(0xFF020711)
private val PanelMavi = Color(0xFF75BBFF)
private val PanelMor = Color(0xFFD54CFF)
private val PanelBeyaz = Color(0xFFF4F7FF)
private val PanelSoluk = Color(0xFFAEBBD3)
private val PanelAltin = Color(0xFFFFB735)

private data class PanelGrup(val kod: String, val ad: String, val renk: Color, val hedef: String)

private val PanelGruplari = listOf(
    PanelGrup("solana", "Solana", PanelMor, "portfoy"),
    PanelGrup("hl", "Hyperliquid", Nx.Gok, "hl"),
    PanelGrup("btc", "BTC", PanelAltin, "yon_btc"),
)

private fun JSONObject?.nesneler(k: String): List<JSONObject> {
    val dizi = this?.optJSONArray(k) ?: return emptyList()
    return (0 until dizi.length()).mapNotNull { dizi.optJSONObject(it) }
}

private fun JSONArray?.degerler(): List<Double> = if (this == null) emptyList() else
    (0 until length()).mapNotNull { optJSONArray(it)?.optDouble(1)?.takeIf(Double::isFinite) }

private fun sayi(n: Double, ondalik: Int) = NumberFormat.getNumberInstance(Locale.forLanguageTag("tr-TR")).apply {
    minimumFractionDigits = ondalik
    maximumFractionDigits = ondalik
}.format(n)

private fun tutar(n: Double?): String = n?.let { (if (it < 0) "-\$" else "\$") + sayi(abs(it), 2) } ?: "—"
private fun kar(n: Double?): String = n?.let { (if (it > 0) "+" else "") + tutar(it) } ?: "—"
private fun adet(n: Double?): String = n?.toInt()?.toString() ?: "—"
private fun oran(n: Double?): String = n?.let { "%" + sayi(it, if (it % 1 == 0.0) 0 else 1) } ?: "—"
private fun karRengi(n: Double?): Color = when {
    n == null || n == 0.0 -> PanelSoluk
    n < 0 -> Nx.Kirmizi
    else -> Nx.Nane
}

private fun Modifier.panelYuzeyi(renk: Color, kose: Dp, parlak: Boolean = false): Modifier {
    val sekil = RoundedCornerShape(kose)
    return drawBehind {
        for (kat in 3 downTo 1) {
            val kalinlik = (kat * 2).dp.toPx()
            drawRoundRect(
                renk.copy(alpha = if (parlak) 0.11f else 0.04f),
                cornerRadius = CornerRadius(kose.toPx()),
                style = Stroke(kalinlik),
            )
        }
    }.clip(sekil).background(
        Brush.linearGradient(listOf(renk.copy(alpha = if (parlak) 0.28f else 0.14f), Color(0xFF09152A), PanelZemin))
    ).border(
        1.dp,
        Brush.linearGradient(listOf(renk, renk.copy(alpha = 0.15f), renk.copy(alpha = 0.85f))),
        sekil,
    )
}

@Composable
private fun PanelKart(
    modifier: Modifier,
    renk: Color = PanelMavi,
    parlak: Boolean = false,
    tikla: (() -> Unit)? = null,
    icerik: @Composable ColumnScope.() -> Unit,
) {
    Column(
        modifier.panelYuzeyi(renk, 11.dp, parlak)
            .then(if (tikla == null) Modifier else Modifier.clickable(onClick = tikla))
            .padding(horizontal = 8.dp, vertical = 7.dp),
        verticalArrangement = Arrangement.spacedBy(5.dp),
        content = icerik,
    )
}

@Composable
private fun PanelYazi(
    deger: String,
    boyut: Int,
    renk: Color = PanelBeyaz,
    kalin: Boolean = false,
    modifier: Modifier = Modifier,
    satir: Int = 1,
    hizalama: TextAlign? = null,
) {
    Text(deger, modifier, color = renk, fontSize = boyut.sp, lineHeight = (boyut + 2).sp,
        fontWeight = if (kalin) FontWeight.Bold else FontWeight.Medium,
        maxLines = satir, overflow = TextOverflow.Ellipsis, textAlign = hizalama)
}

@Composable
private fun PanelBaslik(ad: String, alt: String? = null, ikon: @Composable () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        ikon()
        Column(Modifier.weight(1f)) {
            PanelYazi(ad, 13, kalin = true, satir = 2)
            if (alt != null) PanelYazi(alt, 9, PanelSoluk, satir = 2)
        }
    }
}

@Composable
private fun PanelRozet(metin: String, renk: Color, modifier: Modifier = Modifier) {
    Row(
        modifier.panelYuzeyi(renk, 20.dp, true).padding(horizontal = 6.dp, vertical = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(5.dp).background(renk, CircleShape))
        PanelYazi(metin, 9, renk, true)
    }
}

@Composable
private fun PanelUst(v: Veri, git: (String) -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth().heightIn(min = 104.dp)) {
        Image(
            painter = painterResource(R.drawable.nexo_operasyon),
            contentDescription = null,
            contentScale = ContentScale.Fit,
            modifier = Modifier.align(Alignment.BottomEnd).width(maxWidth * .56f).height(108.dp)
                .offset(x = (-11).dp, y = 8.dp),
        )
        Column(Modifier.align(Alignment.TopStart).width(maxWidth * .64f).padding(top = 5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Amblem(41.dp)
                Column {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text("NEXORA", color = PanelBeyaz, fontSize = 24.sp, fontWeight = FontWeight.Black,
                            fontStyle = FontStyle.Italic, maxLines = 1)
                        Box(Modifier.panelYuzeyi(PanelMor, 6.dp, true).padding(horizontal = 5.dp, vertical = 1.dp)) {
                            PanelYazi("AI", 12, PanelMor, true)
                        }
                    }
                    Text("NEXT GENERATION", color = PanelSoluk, fontSize = 8.sp, letterSpacing = 2.sp, maxLines = 1)
                }
            }
            Spacer(Modifier.height(6.dp))
            PanelYazi("Yönetici Operasyon Merkezi", 12, kalin = true, satir = 2)
            Spacer(Modifier.height(4.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                PanelRozet(if (v.bagli) "Sunucu çevrimiçi" else "Veri bekleniyor", if (v.bagli) Nx.Nane else PanelAltin)
                PanelYazi("v${BuildConfig.VERSION_NAME} · PAPER", 8, PanelSoluk)
            }
        }
        Column(Modifier.align(Alignment.TopEnd).padding(top = 2.dp), horizontalAlignment = Alignment.End,
            verticalArrangement = Arrangement.spacedBy(7.dp)) {
            PanelRozet("YÖNETİCİ MODU", PanelAltin)
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                PanelDaire("Günlük rapor", { git("rapor") }) { Icon(Icons.Filled.Notifications, null, tint = PanelBeyaz, modifier = Modifier.size(14.dp)) }
                PanelDaire("Yönetim ayarları", { git("yon_ayar") }) { Icon(Icons.Filled.Settings, null, tint = PanelBeyaz, modifier = Modifier.size(14.dp)) }
                PanelDaire("Üye görünümü", { git("profil") }) { Icon(Icons.Filled.AccountCircle, null, tint = PanelBeyaz, modifier = Modifier.size(14.dp)) }
            }
        }
    }
}

@Composable
private fun PanelDaire(ad: String, tikla: () -> Unit, ikon: @Composable () -> Unit) {
    Box(Modifier.size(30.dp).panelYuzeyi(PanelMavi, 50.dp).clickable(onClick = tikla)
        .semantics { contentDescription = ad }, contentAlignment = Alignment.Center) { ikon() }
}

@Composable
private fun PanelMiniGrafik(degerler: List<Double>, renk: Color, modifier: Modifier) {
    if (degerler.size < 2) {
        Box(modifier)
        return
    }
    Canvas(modifier.semantics { contentDescription = "Paper portföy değer eğrisi" }) {
        val min = degerler.min()
        val fark = degerler.max() - min
        val kenar = 3.dp.toPx()
        val cizgi = Path()
        degerler.forEachIndexed { i, deger ->
            val x = kenar + (size.width - 2 * kenar) * i / degerler.lastIndex
            val y = if (fark == 0.0) size.height * .55f
                else size.height - kenar - ((size.height - 2 * kenar) * (deger - min) / fark).toFloat()
            if (i == 0) cizgi.moveTo(x, y) else cizgi.lineTo(x, y)
        }
        val alan = Path().apply {
            addPath(cizgi)
            lineTo(size.width - kenar, size.height)
            lineTo(kenar, size.height)
            close()
        }
        drawPath(alan, Brush.verticalGradient(listOf(renk.copy(alpha = .44f), Color.Transparent)))
        drawPath(cizgi, renk.copy(alpha = .14f), style = Stroke(6.dp.toPx(), cap = StrokeCap.Round))
        drawPath(cizgi, renk, style = Stroke(1.5.dp.toPx(), cap = StrokeCap.Round))
    }
}

@Composable
private fun PanelOzet(v: Veri, git: (String) -> Unit) {
    val k = v.komuta
    val toplam = k?.optJSONObject("toplam")
    val gun = k?.optJSONObject("bugun")?.dbl("kz")
    val hafta = k?.optJSONObject("hafta")?.dbl("toplam")
    val motorlar = k.nesneler("motorlar")
    val aciklar = PanelGruplari.map { g -> motorlar.firstOrNull { it.str("kod") == g.kod }?.dbl("acik") }
    val acik = if (aciklar.all { it != null }) aciklar.filterNotNull().sum() else null
    val aktif = k?.dbl("calisan")?.let { "${it.toInt()} / ${PanelGruplari.size}" } ?: "—"
    val degerler = toplam?.optJSONObject("seriler")?.optJSONArray("1G").degerler()
    val metrikler = listOf(
        Triple("Aktif Bot", aktif, Nx.Gok), Triple("Açık İşlem", adet(acik), PanelMavi),
        Triple("Günlük K/Z", kar(gun), karRengi(gun)), Triple("Haftalık K/Z", kar(hafta), karRengi(hafta)),
    )
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val dar = maxWidth < 355.dp || LocalDensity.current.fontScale > 1.2f
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                PanelKart(Modifier.weight(if (dar) 1f else 2.45f).heightIn(min = 65.dp), PanelMor, true, { git("yon_gruplar") }) {
                    PanelYazi(if ((toplam?.optJSONArray("eksik")?.length() ?: 0) > 0) "Ölçülen Paper Değer" else "Toplam Paper Değer", 10,
                        kalin = true, satir = 2)
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                        PanelYazi(tutar(toplam?.dbl("deger")), 18, kalin = true)
                        PanelMiniGrafik(degerler, karRengi(gun), Modifier.weight(1f).height(22.dp))
                    }
                    PanelYazi(kar(gun), 10, karRengi(gun), true)
                }
                if (!dar) metrikler.forEachIndexed { i, (ad, deger, renk) ->
                    PanelOzetSayisi(ad, deger, renk, i, Modifier.weight(1f), git)
                }
            }
            if (dar) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                metrikler.forEachIndexed { i, (ad, deger, renk) ->
                    PanelOzetSayisi(ad, deger, renk, i, Modifier.weight(1f), git)
                }
            }
        }
    }
}

@Composable
private fun PanelOzetSayisi(ad: String, deger: String, renk: Color, indeks: Int, modifier: Modifier, git: (String) -> Unit) {
    PanelKart(modifier.heightIn(min = 65.dp), if (indeks == 2) PanelMor else PanelMavi,
        tikla = { git(if (indeks == 0) "bot" else if (indeks == 1) "yon_gruplar" else "karne") }) {
        when (indeks) {
            0 -> IkonRobot(Nx.Gok, 14.dp)
            1 -> IkonAkis(Nx.Gok, 14.dp)
            else -> IkonCubuk(if (indeks == 2) PanelMor else Nx.Gok, 14.dp)
        }
        PanelYazi(ad, 8, PanelSoluk, satir = 2)
        PanelYazi(deger, 12, renk, true)
    }
}

@Composable
private fun PanelKisayollar(git: (String) -> Unit) {
    val secenekler = listOf(
        "yonetici" to "Genel Bakış", "bot" to "Bot Yönetimi", "yon_gruplar" to "İşlem Grupları",
        "yon_ai" to "Keşif & Analiz", "sistem" to "Sistem", "yon_uyeler" to "Üyeler", "yol" to "Geliştirme",
    )
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        secenekler.forEach { (rota, ad) ->
            val secili = rota == "yonetici"
            Column(
                Modifier.weight(1f).heightIn(min = 49.dp)
                    .panelYuzeyi(if (secili) PanelMor else PanelMavi, 8.dp, secili)
                    .clickable { git(rota) }.padding(horizontal = 1.dp, vertical = 5.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                PanelRotaIkonu(rota, 16.dp)
                PanelYazi(ad, 8, kalin = secili, satir = 2, hizalama = TextAlign.Center)
            }
        }
    }
}

@Composable
private fun PanelRotaIkonu(rota: String, boyut: Dp) {
    when (rota) {
        "yonetici" -> Icon(Icons.Filled.Home, null, tint = PanelBeyaz, modifier = Modifier.size(boyut))
        "bot" -> IkonRobot(PanelBeyaz, boyut)
        "yon_gruplar" -> IkonCuzdan(PanelBeyaz, boyut)
        "yon_ai" -> IkonRadar(PanelBeyaz, boyut)
        "sistem" -> IkonKalkan(PanelBeyaz, boyut)
        "yon_uyeler" -> Icon(Icons.Filled.AccountCircle, null, tint = PanelBeyaz, modifier = Modifier.size(boyut))
        "yon_ayar" -> Icon(Icons.Filled.Settings, null, tint = PanelBeyaz, modifier = Modifier.size(boyut))
        else -> IkonCubuk(PanelBeyaz, boyut)
    }
}

@Composable
private fun PanelMotorlari(v: Veri, git: (String) -> Unit) {
    val motorlar = v.komuta.nesneler("motorlar")
    val seriler = v.komuta?.optJSONObject("toplam")?.optJSONObject("gruplar")
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(4.dp, 12.dp).background(Nx.Nane, RoundedCornerShape(2.dp)))
        PanelYazi("İşlem Grupları", 14, kalin = true, modifier = Modifier.padding(start = 5.dp).weight(1f))
        PanelYazi("Tüm Gruplar  ›", 10, Nx.Gok, true, Modifier.clickable { git("yon_gruplar") }.padding(4.dp))
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        PanelGruplari.forEach { g ->
            val d = motorlar.firstOrNull { it.str("kod") == g.kod }
            val kz = d?.dbl("bugun")
            val durum = d?.str("durum").orEmpty()
            PanelKart(Modifier.weight(1f).heightIn(min = 105.dp), g.renk, true, { git(g.hedef) }) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    Box(Modifier.size(16.dp).background(g.renk.copy(alpha = .25f), CircleShape), contentAlignment = Alignment.Center) {
                        PanelYazi(when (g.kod) { "btc" -> "₿"; "hl" -> "∿"; else -> "≋" }, 11, g.renk, true)
                    }
                    PanelYazi(g.ad, 11, kalin = true)
                }
                PanelRozet(durum.replaceFirstChar { it.uppercase() }.ifEmpty { "Ölçüm yok" },
                    if (durum.equals("çalışıyor", true)) Nx.Nane else if (durum == "durduruldu") Nx.Kirmizi else PanelAltin)
                PanelYazi(tutar(d?.dbl("varlik")), 18, kalin = true)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    PanelYazi(kar(kz), 10, karRengi(kz), true)
                    PanelMiniGrafik(seriler?.optJSONArray(g.kod).degerler(), karRengi(kz),
                        Modifier.weight(1f).height(19.dp))
                }
                PanelYazi("Açık ${adet(d?.dbl("acik"))}  ·  Sınır ${adet(d?.dbl("kapasite"))}", 8, PanelSoluk)
            }
        }
    }
}

@Composable
private fun PanelDugme(ad: String, renk: Color, modifier: Modifier = Modifier, etkin: Boolean = true, tikla: () -> Unit) {
    Box(
        modifier.heightIn(min = 32.dp).panelYuzeyi(if (etkin) renk else PanelMavi.copy(alpha = .46f), 18.dp, etkin)
            .clickable(enabled = etkin, onClick = tikla).padding(horizontal = 5.dp, vertical = 4.dp),
        contentAlignment = Alignment.Center,
    ) {
        PanelYazi(ad, 9, if (etkin) PanelBeyaz else PanelSoluk, true, satir = 2, hizalama = TextAlign.Center)
    }
}

@Composable
private fun PanelBot(v: Veri, baslat: () -> Unit, durdur: () -> Unit, git: (String) -> Unit) {
    PanelKart(Modifier.fillMaxWidth(), PanelMor, true) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Column(Modifier.weight(1.55f)) {
                PanelBaslik("Bot Kontrol Merkezi", "Solana · PAPER") { IkonRobot(PanelMor, 21.dp) }
            }
            PanelDugme("Başlat", Nx.Nane, Modifier.weight(.7f), v.bagli && v.acilDurdurma, baslat)
            PanelDugme("Gruplar", Nx.Gok, Modifier.weight(.7f)) { git("yon_gruplar") }
            PanelDugme("Acil Durdur", Nx.Kirmizi, Modifier.weight(.95f), v.bagli && !v.acilDurdurma, durdur)
        }
    }
}

@Composable
private fun PanelIkili(sol: @Composable (Modifier) -> Unit, sag: @Composable (Modifier) -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        if (maxWidth < 320.dp || LocalDensity.current.fontScale > 1.25f) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                sol(Modifier.fillMaxWidth())
                sag(Modifier.fillMaxWidth())
            }
        } else {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                sol(Modifier.weight(1f))
                sag(Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun PanelSermaye(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    val motorlar = v.komuta.nesneler("motorlar")
    val degerler = PanelGruplari.map { g -> motorlar.firstOrNull { it.str("kod") == g.kod }?.dbl("varlik")?.takeIf { it >= 0 } }
    val toplam = if (degerler.all { it != null }) degerler.filterNotNull().sum() else null
    PanelKart(modifier.heightIn(min = 91.dp), PanelMor, tikla = { git("yon_gruplar") }) {
        PanelBaslik("Sermaye Dağılımı") { IkonCubuk(PanelMor, 16.dp) }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            Box(Modifier.size(53.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize().padding(3.dp)) {
                    val strok = Stroke(5.dp.toPx())
                    drawCircle(PanelMavi.copy(alpha = .25f), style = strok)
                    if (toplam != null && toplam > 0) {
                        var aci = -90f
                        degerler.forEachIndexed { i, deger ->
                            val pay = ((deger ?: 0.0) / toplam * 360).toFloat()
                            drawArc(PanelGruplari[i].renk, aci, pay, useCenter = false, style = strok)
                            aci += pay
                        }
                    }
                }
                PanelYazi(toplam?.let { "\$" + sayi(it, 0) } ?: "—", 9, kalin = true)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                PanelGruplari.forEachIndexed { i, grup ->
                    PanelSatir(grup.ad, tutar(degerler[i]), grup.renk)
                }
            }
        }
    }
}

@Composable
private fun PanelRisk(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    val risk = v.komuta?.optJSONObject("zarar_siniri")
    val kullanilan = risk?.dbl("uzaklik_pct")?.let { (100 - it).coerceIn(0.0, 100.0) }
    val renk = when {
        kullanilan == null -> PanelSoluk
        kullanilan >= 90 -> Nx.Kirmizi
        kullanilan >= 65 -> PanelAltin
        else -> Nx.Nane
    }
    PanelKart(modifier.heightIn(min = 91.dp), Nx.Gok, tikla = { git("bot") }) {
        PanelBaslik("Risk Yönetimi") { IkonKalkan(Nx.Gok, 16.dp) }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(55.dp)) {
                Box(Modifier.height(30.dp).fillMaxWidth(), contentAlignment = Alignment.BottomCenter) {
                    Canvas(Modifier.fillMaxSize().padding(3.dp)) {
                        val yay = Size(size.width, size.height * 2)
                        val cizgi = Stroke(4.dp.toPx(), cap = StrokeCap.Round)
                        drawArc(PanelMavi.copy(alpha = .25f), 180f, 180f, false, size = yay, style = cizgi)
                        if (kullanilan != null) drawArc(renk, 180f, (kullanilan * 1.8).toFloat(), false, size = yay, style = cizgi)
                    }
                    PanelYazi(oran(kullanilan), 13, renk, true)
                }
                PanelYazi("Limit kullanımı", 7, PanelSoluk, satir = 2, hizalama = TextAlign.Center)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                PanelSatir("Günlük zarar", oran(risk?.dbl("limit_pct") ?: v.ayarlar.dbl("daily_loss_pct")?.times(100)))
                PanelSatir("Pozisyon payı", oran(v.ayarlar.dbl("max_pos_pct")?.times(100)))
                PanelSatir("Açık sınırı", adet(v.ayarlar.dbl("max_positions")))
            }
        }
    }
}

@Composable
private fun PanelSatir(ad: String, deger: String, renk: Color = PanelBeyaz) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        PanelYazi(ad, 9, PanelSoluk, modifier = Modifier.weight(1f), satir = 2)
        Spacer(Modifier.width(3.dp))
        PanelYazi(deger, 9, renk, true)
    }
}

@Composable
private fun PanelSayac(ad: String, deger: Double?, modifier: Modifier = Modifier) {
    Column(modifier.panelYuzeyi(PanelMavi, 6.dp).padding(horizontal = 2.dp, vertical = 5.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(1.dp)) {
        PanelYazi(adet(deger), 13, kalin = true)
        PanelYazi(ad, 8, PanelSoluk, satir = 2, hizalama = TextAlign.Center)
    }
}

@Composable
private fun PanelKesif(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    PanelKart(modifier.heightIn(min = 94.dp), PanelMor, tikla = { git("takip") }) {
        PanelBaslik("Cüzdan Keşfi", "Kaynak taraması ve adaylar") { IkonRadar(PanelMor, 19.dp) }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            PanelSayac("Taranan", v.cuzdanOzet.dbl("taranan"), Modifier.weight(1f))
            PanelSayac("Yeni aday", v.yonetimSistem?.optJSONObject("zamanlar")?.dbl("kesif_aday"), Modifier.weight(1f))
            PanelSayac("Kopyalanabilir", v.cuzdanOzet.dbl("kopyalanabilir"), Modifier.weight(1f))
        }
    }
}

@Composable
private fun PanelAi(v: Veri, modifier: Modifier, git: (String) -> Unit, kesif: (Int) -> Unit) {
    PanelKart(modifier.heightIn(min = 94.dp), Nx.Gok) {
        PanelBaslik("AI Analiz Merkezi", "Trend, token skoru ve Trader DNA") { IkonDna(PanelMor, 19.dp) }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            PanelDugme("Trend", Nx.Gok, Modifier.weight(1f)) { git("yon_btc") }
            PanelDugme("Token", Nx.Nane, Modifier.weight(1f)) { kesif(2) }
            PanelDugme("DNA", PanelMor, Modifier.weight(1f)) { kesif(3) }
        }
        v.yz?.dbl("etiketli")?.let { PanelYazi("${adet(it)} etiketli sinyal", 8, PanelSoluk) }
    }
}

@Composable
private fun PanelServis(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    val s = v.yonetimSistem
    val servisler = s.nesneler("servisler").associateBy { it.str("birim") }
    val btc = v.komuta.nesneler("motorlar").firstOrNull { it.str("kod") == "btc" }
    val btcBirim = if (btc?.str("ana") == "sma100") "nexora-btc-trend.timer" else "nexora-btc-v2.timer"
    PanelKart(modifier.heightIn(min = 104.dp), Nx.Gok, tikla = { git("sistem") }) {
        PanelBaslik("Sistem & Sunucu", "Servislerin son durumu") { IkonKalkan(Nx.Gok, 19.dp) }
        for ((birim, ad) in listOf("nexora-sunucu" to "API sunucusu", "nexora-takip" to "Solana takip",
            "nexora-hl" to "Hyperliquid", btcBirim to "BTC zamanlayıcı")) {
            val durum = servisler[birim]?.str("durum")
            val etiket = when (durum) {
                "active" -> "Çevrimiçi"
                "inactive", "failed" -> "Durdu"
                "activating" -> "Başlıyor"
                "kurulu değil" -> "Kurulu değil"
                else -> "—"
            }
            PanelSatir(ad, etiket, when (etiket) { "Çevrimiçi" -> Nx.Nane; "Durdu" -> Nx.Kirmizi; else -> PanelSoluk })
        }
    }
}

@Composable
private fun PanelUyeSayilari(s: JSONObject?) {
    val u = s?.optJSONObject("uyeler")
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        PanelSayac("Toplam Üye", u?.dbl("toplam"), Modifier.weight(1f))
        PanelSayac("Açık oturum", u?.dbl("oturumlu"), Modifier.weight(1f))
        PanelSayac("Oturumsuz", u?.dbl("oturumsuz"), Modifier.weight(1f))
    }
}

@Composable
fun PanelUyeler(v: Veri, modifier: Modifier = Modifier.fillMaxWidth(), git: (() -> Unit)? = null) {
    PanelKart(modifier.heightIn(min = 104.dp), PanelMor, tikla = git) {
        PanelBaslik("Üye Yönetimi", "Kayıtlı hesaplar ve oturumlar") {
            Icon(Icons.Filled.AccountCircle, null, tint = PanelMor, modifier = Modifier.size(19.dp))
        }
        PanelUyeSayilari(v.yonetimSistem)
        if (git != null) PanelYazi("Üyeleri aç  ›", 9, Nx.Gok, true, Modifier.align(Alignment.End))
    }
}

@Composable
private fun PanelAsamalar(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    val ilerleme = v.asamalar.map { it.yuzde }.takeIf { it.isNotEmpty() }?.average()
    PanelKart(modifier.heightIn(min = 104.dp), PanelMor, tikla = { git("yol") }) {
        PanelBaslik("Geliştirme & Aşamalar", "Yol haritası") { IkonCubuk(PanelMor, 19.dp) }
        PanelSatir("Genel ilerleme", oran(ilerleme?.let { kotlin.math.round(it) }))
        Box(Modifier.fillMaxWidth().height(4.dp).clip(CircleShape).background(PanelMavi.copy(alpha = .2f))) {
            if (ilerleme != null) Box(Modifier.fillMaxHeight().fillMaxWidth((ilerleme / 100).toFloat().coerceIn(0f, 1f))
                .background(Brush.horizontalGradient(listOf(Nx.Nane, Nx.Gok, PanelMor))))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            v.asamalar.sortedBy { it.yuzde }.take(5).forEach { a ->
                PanelYazi(a.kod, 8, if (a.yuzde >= 100) Nx.Nane else PanelMor, true)
            }
        }
    }
}

@Composable
private fun PanelKaynak(ad: String, d: Double?, renk: Color, modifier: Modifier = Modifier) {
    Box(modifier.aspectRatio(1f), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize().padding(2.dp)) {
            val stil = Stroke(3.dp.toPx(), cap = StrokeCap.Round)
            drawCircle(PanelMavi.copy(alpha = .25f), style = stil)
            if (d != null) drawArc(renk, -90f, (d * 3.6).toFloat().coerceIn(0f, 360f), false, style = stil)
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            PanelYazi(ad, 8, PanelSoluk)
            PanelYazi(oran(d?.let { kotlin.math.round(it) }), 10, kalin = true)
        }
    }
}

@Composable
private fun PanelTeshis(v: Veri, modifier: Modifier, git: (String) -> Unit) {
    val s = v.yonetimSistem
    val p = s?.optJSONObject("panel")
    val sorun = s?.dbl("sorun")
    val bilinmeyen = s?.dbl("servis_bilinmeyen")
    val (durum, renk) = when {
        sorun == null -> "Servis ölçümü bekleniyor" to PanelSoluk
        sorun > 0 -> "${adet(sorun)} servis uyarısı" to Nx.Kirmizi
        bilinmeyen == 0.0 -> "Servisler normal" to Nx.Nane
        else -> "Servis durumu kısmi" to PanelAltin
    }
    PanelKart(modifier.heightIn(min = 104.dp), Nx.Gok, tikla = { git("sistem") }) {
        PanelBaslik("Sistem Teşhis") { IkonAkis(PanelMor, 18.dp) }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            PanelKaynak("CPU", p?.optJSONObject("cpu")?.dbl("kullanim_pct"), Nx.Nane, Modifier.weight(1f))
            PanelKaynak("RAM", p?.optJSONObject("ram")?.dbl("dolu_pct"), PanelMor, Modifier.weight(1f))
            PanelKaynak("Disk", p?.optJSONObject("disk")?.dbl("dolu_pct"), Nx.Gok, Modifier.weight(1f))
        }
        PanelRozet(durum, renk)
    }
}

fun LazyListScope.yoneticiPaneli(v: Veri, baslat: () -> Unit, durdur: () -> Unit, git: (String) -> Unit, kesif: (Int) -> Unit) {
    item("panel_baslik") { PanelUst(v, git) }
    item("panel_ozet") { PanelOzet(v, git) }
    item("panel_kisayollar") { PanelKisayollar(git) }
    item("panel_gruplar") {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) { PanelMotorlari(v, git) }
    }
    item("panel_bot") { PanelBot(v, baslat, durdur, git) }
    item("panel_risk") { PanelIkili({ PanelSermaye(v, it, git) }, { PanelRisk(v, it, git) }) }
    item("panel_kesif") { PanelIkili({ PanelKesif(v, it, git) }, { PanelAi(v, it, git, kesif) }) }
    item("panel_servisler") { PanelIkili({ PanelServis(v, it, git) }, { PanelUyeler(v, it) { git("yon_uyeler") } }) }
    item("panel_teshis") { PanelIkili({ PanelAsamalar(v, it, git) }, { PanelTeshis(v, it, git) }) }
}

@Composable
fun YonetimSeridi(panel: () -> Unit, donus: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(PanelZemin).padding(horizontal = 12.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        PanelDaire("Kontrol paneline dön", panel) { Icon(Icons.Filled.ArrowBack, null, tint = PanelBeyaz, modifier = Modifier.size(16.dp)) }
        PanelYazi("YÖNETİCİ MODU", 11, PanelAltin, true, Modifier.padding(start = 8.dp).weight(1f))
        PanelYazi("Üye görünümü", 11, Nx.Gok, true, Modifier.clickable(onClick = donus).padding(6.dp))
    }
}

@Composable
fun YonetimAltMenu(ekran: String, git: (String) -> Unit) {
    val aktif = when (ekran) {
        "hl", "yon_btc", "portfoy" -> "yon_gruplar"
        "kesfet", "takip" -> "yon_ai"
        "karne", "hazir" -> "rapor"
        "bot", "sistem", "yol", "yon_ayarlar", "yon_uyeler" -> "yon_ayar"
        else -> ekran
    }
    val sekmeler = listOf("yonetici" to "Kontrol Paneli", "yon_gruplar" to "İşlem Grupları", "yon_ai" to "NEXORA AI",
        "rapor" to "Raporlar", "yon_ayar" to "Ayarlar")
    Box(Modifier.fillMaxWidth().background(PanelZemin).navigationBarsPadding().padding(horizontal = 7.dp, vertical = 5.dp)) {
        Row(
            Modifier.fillMaxWidth().panelYuzeyi(PanelMavi, 13.dp).padding(4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            sekmeler.forEach { (rota, ad) ->
                val secili = aktif == rota
                val zemin = if (secili) Modifier.panelYuzeyi(PanelMor, 10.dp, true) else Modifier
                Column(
                    Modifier.weight(1f).heightIn(min = 46.dp).then(zemin)
                        .clickable { git(rota) }.semantics { contentDescription = ad }.padding(vertical = 4.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    if (rota == "yon_ai") {
                        Box(Modifier.size(37.dp).panelYuzeyi(Nx.Gok, 24.dp, true), contentAlignment = Alignment.Center) { Amblem(29.dp) }
                    } else {
                        PanelRotaIkonu(rota, 17.dp)
                        Spacer(Modifier.height(3.dp))
                        PanelYazi(ad, 9, if (secili) PanelBeyaz else PanelSoluk, secili, satir = 2, hizalama = TextAlign.Center)
                    }
                }
            }
        }
    }
}
