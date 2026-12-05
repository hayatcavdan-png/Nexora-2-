package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * NEXORA AI 6.0 · Yönetici Operasyon Merkezi (onaylı görsele sadık, telefona uyarlanmış). Veri: GET /operasyon (Veri.operasyon).
 * Bölümler: başlık · özet kartları · modül menüsü · işlem grupları · bot kontrol merkezi · sermaye dağılımı · risk yönetimi ·
 * cüzdan keşfi · AI analiz merkezi · sistem ve sunucu durumu · üye yönetimi · geliştirme ve aşamalar · canlı sistem teşhisi.
 * Hiçbir değer sabit yazılmaz; sunucu bir bölümü veremezse o bölüm "veri alınamadı" der, diğerleri çalışır.
 */

/** Onay bekleyen kritik komut. kod: solana | hl | btc | hepsi. */
data class BekleyenKomut(val kod: String, val durdur: Boolean, val acil: Boolean = false)

fun LazyListScope.operasyonMerkezi(v: Veri, surum: String, git: (String) -> Unit, uyeModu: () -> Unit, komutIste: (BekleyenKomut) -> Unit) {
    val op = v.operasyon
    item(key = "op_bas") {
        val sorun = op?.optJSONObject("servisler")?.optJSONArray("systemd").nesneler().count { it.str("durum") == "failed" }
        YoneticiBaslik(v, if (!v.bagli) null else if (op == null) null else sorun == 0, surum, uyeModu, { git("raporlar") }, { git("ayarlar") }, { git("profil") })
    }
    if (op == null) {
        item(key = "op_yok") {
            CamKart(vurgu = Nx.Kehribar) {
                Text(if (v.operasyonYok) "Sunucu 6.0 öncesi sürümde" else "Operasyon verisi yükleniyor", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                Text(if (v.operasyonYok) "Yönetici paneli için sunucuda güncelleme gerekiyor: sudo bash /opt/nexora/deploy/guncelle.sh"
                     else "İlk yanıt bekleniyor.", color = Nx.Soluk, fontSize = 13.sp)
                if (!v.operasyonYok) Iskelet(satir = 4)
            }
        }
        item(key = "op_menu0") { ModulMenusu("panel", git) }
        return
    }
    val hatalar = op.optJSONObject("hatalar")
    if (hatalar != null && hatalar.length() > 0) item(key = "op_hata") {
        VeriDurumu(v.operasyonTs, "okunamayan bölüm: " + hatalar.keys().asSequence().joinToString())
    }
    item(key = "op_ozet") { OzetKartlari(op) }
    item(key = "op_menu") { ModulMenusu("panel", git) }
    item(key = "op_grup_bas") { BolumBasligi("İşlem Grupları", "(Bağımsız Yönetim)", Nx.Nane, "Tüm Gruplar") { git("gruplar") } }
    item(key = "op_gruplar") {
        val gruplar = op.optJSONArray("gruplar").nesneler()
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Grup.values().forEach { g ->
                val x = gruplar.firstOrNull { it.str("kod") == g.kod }
                GrupKarti(g, x, Modifier.width(300.dp)) { git("grup_" + g.kod) }
            }
        }
    }
    item(key = "op_bot") { BotKontrolKarti(op, komutIste) }
    item(key = "op_ikili1") { IkiliDuzen({ SermayeKarti(op) }, { RiskKarti(op) { git("bot") } }) }
    item(key = "op_ikili2") { IkiliDuzen({ KesifKarti(op) { git("kesfet") } }, { AiKarti { git("ai") } }) }
    item(key = "op_havuz") { HavuzKisayolu { git("ihavuz") } }          // 8.0 İndikatör Havuzu
    item(key = "op_ikili3") { IkiliDuzen({ SistemKarti(op) { git("sistem") } }, { UyeKarti(op) { git("uyeler") } }) }
    item(key = "op_ikili4") { IkiliDuzen({ GelistirmeKarti(op) { git("yol") } }, { TeshisKarti6(op) }) }
    item(key = "op_son") {
        Text("Son veri ${v6Saat(v.operasyonTs)} · her 15 sn yenilenir · tüm hesaplar PAPER (sanal)", color = Nx.Soluk, fontSize = 11.sp,
             modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
    }
}

/** Geniş ekranda iki sütun, telefonda alt alta. */
@Composable
fun IkiliDuzen(a: @Composable () -> Unit, b: @Composable () -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        if (maxWidth >= 600.dp) Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.weight(1f)) { a() }; Box(Modifier.weight(1f)) { b() }
        } else Column(verticalArrangement = Arrangement.spacedBy(14.dp)) { a(); b() }
    }
}

// ---------------------------------------------------------------- özet kartları
@Composable
private fun OzetKartlari(op: JSONObject) {
    val o = op.optJSONObject("ozet") ?: JSONObject()
    val gun = o.optJSONObject("gunluk"); val hafta = o.optJSONObject("haftalik")
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val genis = maxWidth >= 600.dp
        val toplamKart: @Composable (Modifier) -> Unit = { m ->
            Row(m.belir().cam(20.dp, Nx.Lila, parla = true, vurgu2 = Nx.Pembe).padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(52.dp).clip(RoundedCornerShape(16.dp)).background(Brush.linearGradient(listOf(Nx.Menekse, Nx.Pembe))), contentAlignment = Alignment.Center) {
                    NxIkon(Ik.PARA, Color.White, 30.dp)
                }
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text("Toplam Paper Değer", color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                    val d = o.dbl("toplam_deger")
                    if (d == null) Text("—", color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.Black)
                    else SayanSayi(d, { v6Para(it) }) { Text(it, color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1) }
                    val kz = gun?.dbl("kz"); val pct = gun?.dbl("pct")
                    Text((if ((kz ?: 0.0) >= 0) "▲ " else "▼ ") + v6Isaretli(kz) + " (" + v6Yuzde(pct) + ") bugün", color = v6Renk(kz), fontSize = 12.5.sp,
                         fontWeight = FontWeight.Bold, maxLines = 1)
                }
                MiniGrafik(seriOku(o.optJSONObject("seriler")?.optJSONArray("7G")), Nx.Nane, Nx.Gok, Modifier.width(96.dp).height(52.dp))
            }
        }
        val kucuk = listOf(
            Triple(Ik.ROBOT, "Aktif Bot", if (o.has("aktif_bot")) "${o.optInt("aktif_bot")} / ${o.optInt("bot_sayisi")}" else "—") to Nx.Metin,
            Triple(Ik.OKLAR, "Açık İşlem", if (o.has("acik_islem")) "${o.optInt("acik_islem")}" else "—") to Nx.Metin,
            Triple(Ik.CUBUK, "Günlük Getiri", v6Yuzde(gun?.dbl("pct"))) to v6Renk(gun?.dbl("pct")),
            Triple(Ik.TAKVIM, "Haftalık Getiri", v6Yuzde(hafta?.dbl("pct"))) to v6Renk(hafta?.dbl("pct")))
        val kutu: @Composable (Int, Modifier) -> Unit = { i, m ->
            val (t, renk) = kucuk[i]
            Column(m.belir().cam(18.dp).padding(horizontal = 12.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    NxIkon(t.first, Nx.Gok, 20.dp); Spacer(Modifier.width(6.dp))
                    Text(t.second, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Text(t.third, color = renk, fontSize = 22.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
            }
        }
        if (genis) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            toplamKart(Modifier.weight(2.2f)); for (i in 0..3) kutu(i, Modifier.weight(1f))
        } else Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            toplamKart(Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) { kutu(0, Modifier.weight(1f)); kutu(1, Modifier.weight(1f)) }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) { kutu(2, Modifier.weight(1f)); kutu(3, Modifier.weight(1f)) }
        }
    }
}

// ---------------------------------------------------------------- bot kontrol
@Composable
private fun BotKontrolKarti(op: JSONObject, komutIste: (BekleyenKomut) -> Unit) {
    val gruplar = op.optJSONArray("gruplar").nesneler()
    CamKart(vurgu = Nx.Menekse, vurgu2 = Nx.Gok) {
        KartBasligi(Ik.ROBOT, "Bot Kontrol Merkezi", "Tüm grupların botlarını yönet · PAPER", Nx.MorAcik) {
            Text("${gruplar.count { it.str("durum") == "calisiyor" }}/${gruplar.size} aktif", color = Nx.Nane, fontSize = 12.sp, fontWeight = FontWeight.Bold)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            gruplar.forEach { x ->
                val g = Grup.bul(x.str("kod")) ?: return@forEach
                Row(Modifier.weight(1f).clip(RoundedCornerShape(10.dp)).background(Color(0x55080F24)).padding(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    GrupLogosu(g, 20.dp); Spacer(Modifier.width(5.dp)); DurumHapi(x.str("durum"), kucuk = true)
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            NeonDugme("Tümünü Başlat", Nx.Nane, Modifier.weight(1f), Ik.OYNAT) { komutIste(BekleyenKomut("hepsi", false)) }
            NeonDugme("Tümünü Durdur", Nx.Kirmizi, Modifier.weight(1f), Ik.DURAKLAT) { komutIste(BekleyenKomut("hepsi", true)) }
        }
        NeonDugme("Acil Durdurma", Nx.Kirmizi, Modifier.fillMaxWidth(), Ik.SIMSEK, dolu = true) { komutIste(BekleyenKomut("hepsi", true, acil = true)) }
        Text("Durdurma yeni pozisyon açılışını keser; açık pozisyonlar kapatılmaz. Her grubun kendi düğmesi grup ekranındadır.",
             color = Nx.Soluk, fontSize = 11.5.sp)
    }
}

/** Kritik komut onayı: etkisi açıkça yazılır; sunucu yanıtı gelmeden başarı gösterilmez (çağıran sonucu bildirir). */
@Composable
fun KomutOnayDiyalogu(k: BekleyenKomut?, kapat: () -> Unit, onayla: (BekleyenKomut) -> Unit) {
    if (k == null) return
    val ad = when (k.kod) { "hepsi" -> "üç işlem grubunda (Solana, Hyperliquid, BTC)"; "solana" -> "Solana grubunda"; "hl" -> "Hyperliquid grubunda"; else -> "BTC grubunda" }
    val baslik = when { k.acil -> "Acil durdurma"; k.durdur -> "Durdurulsun mu?"; else -> "Başlatılsın mı?" }
    val metin = if (k.durdur)
        "Bu komut $ad YENİ pozisyon açılışını hemen durdurur.\n\nAçık pozisyonlar KAPATILMAZ: zarar durdur, trader satışı ve BTC'de risk azaltan satışlar " +
        "çalışmaya devam eder. Yeniden başlatmak için \"Başlat\" gerekir.\n\nTüm hesaplar PAPER'dır; gerçek para etkilenmez."
    else "Bu komut $ad yeni pozisyon açılışını yeniden başlatır (PAPER). Gerçek işlem modu açılmaz; risk ayarları değişmez."
    AlertDialog(onDismissRequest = kapat,
        icon = { NxIkon(if (k.durdur) Ik.KALKAN else Ik.OYNAT, if (k.durdur) Nx.Kirmizi else Nx.Nane, 32.dp) },
        title = { Text(baslik, color = Nx.Metin) },
        text = { Text(metin, color = Nx.Soluk, fontSize = 14.sp) },
        confirmButton = { TextButton({ kapat(); onayla(k) }) { Text(if (k.durdur) "Evet, durdur" else "Evet, başlat", color = if (k.durdur) Nx.Kirmizi else Nx.Nane, fontWeight = FontWeight.Bold) } },
        dismissButton = { TextButton(kapat) { Text("Vazgeç", color = Nx.Metin) } },
        containerColor = Nx.Yuzey, shape = RoundedCornerShape(24.dp))
}

// ---------------------------------------------------------------- sermaye ve risk
private val GRUP_RENK = Grup.values().associateBy { it.kod }

@Composable
private fun SermayeKarti(op: JSONObject) {
    val s = op.optJSONObject("sermaye")
    val g = s?.optJSONArray("gruplar").nesneler()
    CamKart {
        KartBasligi(Ik.CUBUK, "Sermaye Dağılımı", "Pay: grupların şu anki değeri", Nx.Gok)
        if (g.isEmpty()) { Text("Veri alınamadı", color = Nx.Soluk, fontSize = 13.sp); return@CamKart }
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
            HalkaGrafik(g.map { x -> val gr = GRUP_RENK[x.str("kod")] ?: Grup.SOL; Triple(x.optDouble("deger", 0.0).toFloat(), gr.r1, gr.r2) }, 150.dp, 18.dp) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(v6Para(s?.dbl("toplam")), color = Nx.Metin, fontSize = 17.sp, fontWeight = FontWeight.Black, maxLines = 1)
                    Text("Toplam", color = Nx.Soluk, fontSize = 11.sp)
                }
            }
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                g.forEach { x ->
                    val gr = GRUP_RENK[x.str("kod")] ?: Grup.SOL
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(10.dp).clip(CircleShape).background(gr.firca)); Spacer(Modifier.width(6.dp))
                            Text(gr.ad, color = Nx.Metin, fontSize = 13.sp, modifier = Modifier.weight(1f), maxLines = 1)
                            Text(v6Yuzde(x.dbl("pay_pct"), 0, false), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            Spacer(Modifier.width(8.dp))
                            Text(v6Para(x.dbl("deger")), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                        }
                        Text("kullanılan ${v6Para(x.dbl("kullanilan"))} · boşta ${v6Para(x.dbl("kullanilabilir"))}", color = Nx.Soluk, fontSize = 10.5.sp,
                             modifier = Modifier.padding(start = 16.dp), maxLines = 1)
                    }
                }
            }
        }
    }
}

@Composable
private fun RiskKarti(op: JSONObject, ayarlar: () -> Unit) {
    val r = op.optJSONObject("risk")
    CamKart {
        KartBasligi(Ik.KALKAN, "Risk Yönetimi", null, Nx.Gok) {
            Text("Ayarlar ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = ayarlar).padding(horizontal = 4.dp, vertical = 12.dp))
        }
        if (r == null) { Text("Veri alınamadı", color = Nx.Soluk, fontSize = 13.sp); return@CamKart }
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            RiskGostergesi(r.dbl("skor")?.toInt(), r.str("seviye").ifEmpty { null }, Modifier.width(230.dp))
        }
        run {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                LimitSatiri("Maks. pozisyon", v6Yuzde(r.dbl("maks_pozisyon_pct"), 1, false))
                LimitSatiri("Günlük zarar limiti", v6Yuzde(r.dbl("gunluk_zarar_pct"), 1, false))
                LimitSatiri("Toplam risk limiti", v6Yuzde(r.dbl("toplam_risk_pct"), 0, false))
                LimitSatiri("Sermaye kullanımı", v6Yuzde(r.dbl("sermaye_kullanim_pct"), 1, false))
                val dd = op.optJSONObject("ozet")?.dbl("maks_dusus_pct")
                LimitSatiri("Maks. düşüş (30 g)", v6Yuzde(dd, 1, false))
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            r.optJSONArray("gruplar").nesneler().forEach { x ->
                val gr = GRUP_RENK[x.str("kod")] ?: return@forEach
                Row(Modifier.weight(1f).clip(RoundedCornerShape(10.dp)).background(Color(0x55080F24)).padding(horizontal = 6.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    GrupLogosu(gr, 18.dp); Spacer(Modifier.width(4.dp)); SeviyeYazisi(x.str("seviye").ifEmpty { null }, 11.5.sp)
                }
            }
        }
        r.optJSONArray("uyarilar")?.let { u -> for (i in 0 until u.length()) Row(verticalAlignment = Alignment.CenterVertically) {
            NxIkon(Ik.UYARI, Nx.Kehribar, 15.dp); Spacer(Modifier.width(6.dp)); Text(u.optString(i), color = Nx.Kehribar, fontSize = 12.sp)
        } }
    }
}

@Composable
private fun LimitSatiri(ad: String, deger: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(16.dp).clip(CircleShape).background(Nx.Nane.copy(alpha = 0.18f)), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(10.dp)) {
                val p = Path().apply { moveTo(size.width * 0.15f, size.height * 0.55f); lineTo(size.width * 0.42f, size.height * 0.8f); lineTo(size.width * 0.88f, size.height * 0.2f) }
                drawPath(p, Nx.Nane, style = Stroke(size.width * 0.18f))
            }
        }
        Spacer(Modifier.width(6.dp))
        Text(ad, color = Nx.Metin, fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(deger, color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
    }
}

// ---------------------------------------------------------------- keşif ve AI
@Composable
private fun KesifKarti(op: JSONObject, kesfet: () -> Unit) {
    val k = op.optJSONObject("kesif")
    fun s(a: String) = k?.dbl(a)?.toInt()?.toString() ?: "—"
    CamKart {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { KartBasligi(Ik.CUZDAN, "Cüzdan Keşfi", "Yeni cüzdanları bul, takip et", Nx.Gok) }
            Box(Modifier.size(64.dp).parilti(Nx.Mavi, 32.dp), contentAlignment = Alignment.Center) { NxIkon(Ik.DURBUN, Nx.Gok, 52.dp) }
        }
        if (k?.optBoolean("hazir") == false) Text("Cüzdan analizi sunucuda hazırlanıyor (arka planda); sayılar birazdan gelir.", color = Nx.Kehribar, fontSize = 12.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SayiKutusu(s("taranan"), "Taranan", Modifier.weight(1f)); SayiKutusu(s("kopyalanabilir"), "Kopyalanabilir", Modifier.weight(1f), Nx.Nane)
            SayiKutusu(s("yuksek_skor"), "Yüksek skor", Modifier.weight(1f), Nx.Gok)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SayiKutusu(s("takip"), "Takipte", Modifier.weight(1f)); SayiKutusu(s("deneniyor"), "Deneniyor", Modifier.weight(1f), Nx.Kehribar)
            SayiKutusu(s("reddedilen"), "Reddedilen", Modifier.weight(1f), Nx.Soluk)
        }
        val hl = k?.optJSONObject("hl")
        if (hl != null) Text(renkliMetin("Hyperliquid: " to null, "${hl.optInt("analiz")}" to Nx.Zumrut, " trader DNA · " to null,
                                         "${hl.optInt("kopyalanabilir")}" to Nx.Nane, " kopyalanabilir · " to null, "${hl.optInt("kopya")}" to Nx.Gok, " kopyada" to null),
                             color = Nx.Soluk, fontSize = 12.sp)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Son tarama: ${v6Once(k?.dbl("son_tarama_ts"))}", color = Nx.Soluk, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
            NeonDugme("Keşfet ›", Nx.Lila, ikon = Ik.HEDEF, tikla = kesfet)
        }
    }
}

@Composable
private fun AiKarti(ac: () -> Unit) {
    CamKart(vurgu = Nx.Lila, vurgu2 = Nx.Gok) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { KartBasligi(Ik.CIP, "AI Analiz Merkezi", "Trader DNA, trend ve fırsat analizi", Nx.MorAcik) }
            Box(Modifier.size(64.dp).parilti(Nx.Pembe, 32.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.size(56.dp)) {
                    drawCircle(Brush.radialGradient(listOf(Nx.Lila.copy(alpha = 0.55f), Color.Transparent)), size.minDimension / 2)
                }
                NxIkon(Ik.BEYIN, Nx.MorAcik, 46.dp)
            }
        }
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            V6Cip("Trend Analizi", Nx.Nane, tikla = ac); V6Cip("Token Skoru", Nx.Gok, tikla = ac); V6Cip("Trader DNA", Nx.Kehribar, tikla = ac)
            V6Cip("Risk Analizi", Nx.Pembe, tikla = ac)
        }
        NeonDugme("Analizi Başlat ›", Nx.Lila, Modifier.fillMaxWidth(), Ik.BEYIN, tikla = ac)
    }
}

// ---------------------------------------------------------------- sistem, üyeler, aşamalar, teşhis
private fun servisRengi(d: String): Pair<String, Color> = when (d) {
    "active", "ok" -> "Çevrimiçi" to Nx.Nane
    "failed", "hata" -> "Çevrimdışı" to Nx.Kirmizi
    "inactive" -> "Kapalı" to Nx.Soluk
    "activating", "reloading" -> "Başlıyor" to Nx.Kehribar
    "yok" -> "Kurulu değil" to Nx.Soluk
    else -> "Bilinmiyor" to Nx.Soluk
}

@Composable
private fun SistemKarti(op: JSONObject, detay: () -> Unit) {
    val s = op.optJSONObject("servisler")
    CamKart {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { KartBasligi(Ik.SUNUCU, "Sistem & Sunucu Durumu", "Servislerin anlık durumu (gerçek ölçüm)", Nx.Gok) }
            SunucuCizimi(Modifier.size(width = 54.dp, height = 70.dp))
        }
        if (s == null) { Text("Veri alınamadı", color = Nx.Soluk, fontSize = 13.sp); return@CamKart }
        s.optJSONArray("olcumler").nesneler().forEach { x ->
            val (m, r) = servisRengi(x.str("durum"))
            ServisSatiri(x.str("ad"), m, r, x.dbl("gecikme_ms")?.let { "${it.toInt()} ms" } ?: v6Once(x.dbl("son_basari_ts")), x.str("hata").ifEmpty { null })
        }
        s.optJSONArray("systemd").nesneler().filter { it.str("durum") != "inactive" || !it.str("birim").endsWith("timer") }.forEach { x ->
            val (m, r) = servisRengi(x.str("durum"))
            ServisSatiri(x.str("ad"), m, r, x.dbl("yeniden_baslama")?.let { "${it.toInt()} yeniden" } ?: "", null)
        }
        Text("Tüm servisler ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
             modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = detay).padding(vertical = 10.dp, horizontal = 2.dp))
    }
}

@Composable
private fun ServisSatiri(ad: String, durum: String, renk: Color, sag: String, hata: String?) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(9.dp).clip(CircleShape).background(renk)); Spacer(Modifier.width(8.dp))
            Text(ad, color = Nx.Metin, fontSize = 12.5.sp, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(durum, color = renk, fontSize = 12.sp, fontWeight = FontWeight.SemiBold); Spacer(Modifier.width(8.dp))
            Text(sag, color = Nx.Soluk, fontSize = 11.5.sp, modifier = Modifier.widthIn(min = 52.dp), textAlign = TextAlign.End, maxLines = 1)
        }
        if (hata != null) Text(hata, color = Nx.Kehribar, fontSize = 10.5.sp, modifier = Modifier.padding(start = 17.dp))
    }
}

/** Neon sunucu kulesi (izometrik, düşük maliyetli çizim). */
@Composable
fun SunucuCizimi(modifier: Modifier) {
    Canvas(modifier) {
        val w = size.width; val h = size.height
        val on = Path().apply { moveTo(w * 0.1f, h * 0.2f); lineTo(w * 0.6f, h * 0.32f); lineTo(w * 0.6f, h * 0.98f); lineTo(w * 0.1f, h * 0.86f); close() }
        val yan = Path().apply { moveTo(w * 0.6f, h * 0.32f); lineTo(w * 0.92f, h * 0.18f); lineTo(w * 0.92f, h * 0.84f); lineTo(w * 0.6f, h * 0.98f); close() }
        val ust = Path().apply { moveTo(w * 0.1f, h * 0.2f); lineTo(w * 0.42f, h * 0.06f); lineTo(w * 0.92f, h * 0.18f); lineTo(w * 0.6f, h * 0.32f); close() }
        drawPath(on, Brush.verticalGradient(listOf(Color(0xFF1E2E66), Color(0xFF0B1330))))
        drawPath(yan, Brush.verticalGradient(listOf(Color(0xFF2A1F6E), Color(0xFF120B36))))
        drawPath(ust, Color(0xFF3B4C9A))
        for (i in 0 until 5) {
            val y = 0.32f + i * 0.12f
            drawLine(if (i % 2 == 0) Nx.Gok else Nx.Lila, Offset(w * 0.16f, h * (y + 0.0f)), Offset(w * 0.54f, h * (y + 0.09f)), w * 0.035f)
            drawCircle(Nx.Nane, w * 0.025f, Offset(w * 0.5f, h * (y + 0.06f)))
        }
        drawPath(on, Nx.Gok.copy(alpha = 0.6f), style = Stroke(w * 0.015f)); drawPath(yan, Nx.Lila.copy(alpha = 0.6f), style = Stroke(w * 0.015f))
    }
}

@Composable
private fun UyeKarti(op: JSONObject, yonet: () -> Unit) {
    val u = op.optJSONObject("uyeler")
    fun s(a: String) = u?.dbl(a)?.toInt()?.toString() ?: "—"
    CamKart {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { KartBasligi(Ik.KULLANICILAR, "Üye Yönetimi", "Kullanıcılar, hesaplar ve yetkiler", Nx.Gok) }
            NxIkon(Ik.KULLANICILAR, Nx.Mavi, 44.dp, Modifier.parilti(Nx.Mavi, 22.dp))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SayiKutusu(s("toplam"), "Toplam Üye", Modifier.weight(1f)); SayiKutusu(s("aktif"), "Aktif (bot açık)", Modifier.weight(1f), Nx.Nane)
            SayiKutusu(s("pasif"), "Pasif", Modifier.weight(1f), Nx.Soluk)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Açık oturum ${s("oturum_acik")} · son 7 günde yeni ${s("yeni_7g")} · paket sistemi yok", color = Nx.Soluk, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
            NeonDugme("Yönet ›", Nx.Mavi, tikla = yonet)
        }
    }
}

@Composable
private fun GelistirmeKarti(op: JSONObject, ac: () -> Unit) {
    val a = op.optJSONObject("asamalar")
    CamKart {
        KartBasligi(Ik.KOD, "Geliştirme & Aşamalar", "Sistem gelişimi ve yol haritası", Nx.Gok)
        if (a == null) { Text("Veri alınamadı", color = Nx.Soluk, fontSize = 13.sp); return@CamKart }
        Row { Text("Genel İlerleme", color = Nx.Metin, fontSize = 13.sp, modifier = Modifier.weight(1f)); Text("%${a.optInt("genel")}", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold) }
        NeonIlerleme(a.optInt("genel") / 100f)
        val gr = a.optJSONArray("gruplar").nesneler()
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            gr.forEach { x ->
                Column(Modifier.width(74.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    if (x.optBoolean("tamam")) NxIkon(Ik.ONAY, Nx.Nane, 24.dp)
                    else KucukHalka(x.optInt("yuzde") / 100f, Nx.Lila, Nx.Gok, 26.dp)
                    Text(x.str("ad"), color = Nx.Metin, fontSize = 11.sp, textAlign = TextAlign.Center, maxLines = 2, lineHeight = 13.sp)
                    Text("%${x.optInt("yuzde")}", color = Nx.Soluk, fontSize = 10.5.sp)
                }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${a.optInt("tamamlanan")}/${a.optInt("toplam")} aşama tamam · yüzdeler proje kaydından", color = Nx.Soluk, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
            Text("Yol haritası ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = ac).padding(vertical = 10.dp, horizontal = 2.dp))
        }
    }
}

@Composable
private fun TeshisKarti6(op: JSONObject) {
    val s = op.optJSONObject("sistem")
    val sv = op.optJSONObject("servisler")
    CamKart {
        KartBasligi(Ik.NABIZ, "Sistem Teşhis (Canlı)", "Sunucunun kendi ölçümü", Nx.Pembe)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
            DaireGosterge("CPU", s?.dbl("cpu_pct"), Nx.Nane, Nx.Gok)
            DaireGosterge("RAM", s?.dbl("ram_pct"), Nx.Lila, Nx.Pembe)
            DaireGosterge("Disk", s?.dbl("disk_pct"), Nx.Gok, Nx.Mavi)
        }
        val olc = listOfNotNull(s?.dbl("cpu_pct"), s?.dbl("ram_pct"), s?.dbl("disk_pct"))
        val dusen = sv?.optJSONArray("systemd").nesneler().count { it.str("durum") == "failed" } + sv?.optJSONArray("olcumler").nesneler().count { it.str("durum") == "hata" }
        val (m, r) = when {
            s == null -> "Ölçüm alınamadı" to Nx.Soluk
            dusen > 0 -> "$dusen servis / bağlantı sorunlu" to Nx.Kehribar
            olc.any { it >= 90 } -> "Kaynak kullanımı yüksek" to Nx.Kehribar
            else -> "Tüm Sistemler Normal" to Nx.Nane
        }
        Row(Modifier.fillMaxWidth().heightIn(min = 44.dp).clip(RoundedCornerShape(30.dp)).background(r.copy(alpha = 0.12f)).border(1.dp, r.copy(alpha = 0.6f), RoundedCornerShape(30.dp)),
            horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            NxIkon(if (r == Nx.Nane) Ik.ONAY else Ik.UYARI, r, 18.dp); Spacer(Modifier.width(8.dp))
            Text(m, color = r, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
        }
        val up = s?.dbl("calisma_sn")
        if (up != null) Text("Sunucu çalışma süresi: ${(up / 86400).toInt()} gün ${((up % 86400) / 3600).toInt()} saat · yük ${s.dbl("yuk") ?: "—"} · ${s.optInt("cekirdek")} çekirdek",
                             color = Nx.Soluk, fontSize = 11.sp)
    }
}
