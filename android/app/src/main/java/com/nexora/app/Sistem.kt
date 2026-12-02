package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private fun sistemOnce(ts: Double): String {
    if (ts.isNaN() || ts <= 0) return "—"
    val sn = (System.currentTimeMillis() / 1000.0 - ts).toLong()
    return when { sn < 90 -> "${maxOf(0, sn)} sn önce"; sn < 5400 -> "${sn / 60} dk önce"; sn < 172800 -> "${sn / 3600} sa önce"; else -> "${sn / 86400} gün önce" }
}

private fun sistemTarih(ts: Double) = if (ts.isNaN() || ts <= 0) "—" else SimpleDateFormat("dd.MM HH:mm", Locale.getDefault()).format(Date((ts * 1000).toLong()))


/** Sistem sağlığı (5.22.0, yalnızca kurucu): servisler, sürüm, son çalışma zamanları, günlük zarar sınırı. Salt okunur. */
@Composable
fun SistemEkrani(url: String, key: String) {
    var d by remember { mutableStateOf<JSONObject?>(null) }
    var hata by remember { mutableStateOf("") }
    var yukleniyor by remember { mutableStateOf(false) }
    var tetik by remember { mutableIntStateOf(0) }
    LaunchedEffect(url, key, tetik) {
        while (true) {
            yukleniyor = true
            try {
                d = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/sistem", zamanAsimi = 10_000) })
                hata = ""
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                hata = "Sistem ölçümü alınamadı: ${e.message}"
            } finally {
                yukleniyor = false
            }
            delay(30_000)
        }
    }
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        NeonKart(Modifier.fillMaxWidth(), dolgu = Nx.DolguMor) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                val sorun = d?.dbl("sorun")?.toInt()
                val bilinmeyen = d?.dbl("servis_bilinmeyen")?.toInt()
                Nokta(if (sorun == null || hata.isNotEmpty()) Nx.Soluk else if (sorun > 0) Nx.Kirmizi else if (bilinmeyen == 0) Nx.Yesil else Nx.Kehribar)
                Spacer(Modifier.width(8.dp))
                Text(when {
                    hata.isNotEmpty() -> "Sistem verisi yenilenemedi"
                    sorun == null -> "Servis durumu bilinmiyor"
                    sorun > 0 -> "$sorun serviste sorun var"
                    bilinmeyen == 0 -> "Tüm servisler çalışıyor"
                    else -> "Bazı servisler doğrulanamadı"
                },
                     color = Nx.Metin, fontSize = 17.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                TextButton({ tetik++ }, enabled = !yukleniyor) { Text(if (yukleniyor) "…" else "Yenile", color = Nx.Nane) }
            }
            if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
            if (hata.isNotEmpty() && d != null) Text("Son başarılı ölçüm gösteriliyor; güncel olmayabilir.", color = Nx.Kehribar, fontSize = 12.sp)
            SatirKV("Sistem ölçümü", d?.dbl("ts")?.let { sistemTarih(it) } ?: "—")
            d?.optJSONObject("surum")?.let { s ->
                SatirKV("Kurulu sürüm", s.str("kurulan").ifEmpty { "—" } + " · " + sistemTarih(s.optDouble("ts")))
                if (!s.isNull("mesaj")) Text(s.optString("mesaj"), color = Nx.Soluk, fontSize = 12.sp)
            }
        }
        d?.optJSONObject("paper")?.let { p ->
            if (!p.has("hata")) NeonKart(Modifier.fillMaxWidth(), kenar = if (p.optBoolean("limit_doldu") || p.optBoolean("acil_durdurma")) Nx.KenarParlak else Nx.Kenar) {
                Text("Paper hesap", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                SatirKV("Özkaynak", String.format(Locale.US, "%.2f $", p.optDouble("ozkaynak")))
                SatirKV("Bugünkü kayıp / sınır", "${p.dbl("gunluk_kayip_pct")?.let { yuzde(it) } ?: "—"} / ${p.dbl("limit_pct")?.let { yuzde(it) } ?: "—"}")
                SatirKV("Açık pozisyon", p.dbl("acik_poz")?.toInt()?.toString() ?: "—")
                if (p.optBoolean("limit_doldu"))
                    Text("Günlük zarar sınırı doldu. Yeni alımlar duraklatıldı.", color = Nx.Kehribar, fontSize = 13.sp)
                if (p.optBoolean("acil_durdurma")) Text("Acil durdurma AÇIK: yeni alım yok.", color = Nx.Kirmizi, fontSize = 13.sp)
            }
        }
        d?.optJSONArray("servisler")?.let { a ->
            NeonKart(Modifier.fillMaxWidth()) {
                Text("Servisler", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                for (i in 0 until a.length()) {
                    val s = a.getJSONObject(i); val dr = s.optString("durum")
                    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                        Nokta(when (dr) { "active" -> Nx.Yesil; "activating", "reloading" -> Nx.Kehribar; "bilinmiyor" -> Nx.Soluk; else -> Nx.Kirmizi })
                        Spacer(Modifier.width(8.dp))
                        Text(s.optString("ad"), color = Nx.Metin, fontSize = 13.sp, modifier = Modifier.weight(1f))
                        Text(when (dr) { "active" -> "çalışıyor"; "inactive" -> "durmuş"; "failed" -> "HATA"; "activating" -> "başlıyor"; else -> dr },
                             color = Nx.Soluk, fontSize = 12.sp)
                    }
                }
                Text("Durmuş bir servis 90 sn'den uzun sürerse bildirim gelir.", color = Nx.Soluk, fontSize = 11.sp)
            }
        }
        d?.optJSONObject("zamanlar")?.let { z ->
            NeonKart(Modifier.fillMaxWidth()) {
                Text("Son çalışma", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                SatirKV("Son Solana sinyali", sistemOnce(z.optDouble("son_sinyal")))
                SatirKV("Son etiketlenen sinyal", sistemOnce(z.optDouble("son_etiket")))
                SatirKV("Hyperliquid son paper ölçümü", sistemOnce(z.optDouble("hl_son")))
                val kesif = z.dbl("kesif")
                val yas = if (kesif == null) null else d?.dbl("ts")?.minus(kesif)
                SatirKV("Gece keşfi", sistemOnce(z.optDouble("kesif")) + when {
                    z.str("kesif_durum") == "hata" -> " · HATA"
                    yas != null && yas > 26 * 3600 -> " · GECİKMİŞ"
                    z.str("kesif_durum") == "atlandı" -> " · ATLANDI"
                    else -> ""
                })
                SatirKV("Keşif adayları", z.dbl("kesif_aday")?.toInt()?.toString() ?: "—")
                SatirKV("Keşifte analiz edilen", z.dbl("kesif_analiz")?.toInt()?.toString() ?: "—")
                SatirKV("Son model dosyası", sistemOnce(z.optDouble("yz_model_dosya")))
                if (!z.isNull("yz_sonuc")) SatirKV("Yapay zekâ sınaması", z.optString("yz_sonuc").removePrefix("Karar: ").take(40))
            }
        }
        d?.optJSONObject("panel")?.let { p ->
            NeonKart(Modifier.fillMaxWidth()) {
                Text("Kaynaklar", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                val disk = p.optJSONObject("disk")
                val dolu = disk?.optDouble("dolu_pct")?.takeIf { it.isFinite() && it in 0.0..100.0 }
                SatirKV("Disk", dolu?.let { yuzde(it) } ?: "—")
                if (dolu != null) Box(Modifier.fillMaxWidth().height(8.dp).clip(CircleShape).background(Nx.Cizgi)) {
                    Box(Modifier.fillMaxWidth((dolu / 100).toFloat()).fillMaxHeight().background(if (dolu >= 90) Nx.Kirmizi else if (dolu >= 75) Nx.Kehribar else Nx.Gok))
                }
                SatirKV("Boş disk", disk?.optDouble("bos_gb")?.takeIf { it.isFinite() }?.let { "$it GB" } ?: "—")
                val cpu = p.optJSONObject("cpu")
                val yuk = cpu?.optDouble("yuk_1dk")?.takeIf { it.isFinite() && it >= 0 }
                SatirKV("CPU yükü (1 dk)", yuk?.toString() ?: "—")
                SatirKV("Mantıksal CPU", cpu?.optInt("mantiksal_cpu")?.takeIf { it > 0 }?.toString() ?: "—")
                val ram = p.optJSONObject("ram")?.optDouble("dolu_pct")?.takeIf { it.isFinite() && it in 0.0..100.0 }
                SatirKV("RAM kullanımı", ram?.let { yuzde(it) } ?: "—")
                if (ram != null) Box(Modifier.fillMaxWidth().height(8.dp).clip(CircleShape).background(Nx.Cizgi)) {
                    Box(Modifier.fillMaxWidth((ram / 100).toFloat()).fillMaxHeight().background(if (ram >= 90) Nx.Kirmizi else if (ram >= 75) Nx.Kehribar else Nx.Gok))
                }
                SatirKV("Paper veritabanı", p.dbl("paper_db_mb")?.let { "$it MB" } ?: "—")
                SatirKV("Son yedek", if (p.isNull("son_yedek_once_sn")) "—" else "${p.optLong("son_yedek_once_sn") / 3600} sa önce")
            }
        }
    }
}

/** Canlı defter, ölçümü tutuyor mu? 20.11 çıkış düzeltmesinden beri canlı paper ile aynı dönemin deney masası. */
@Composable
fun TutarlilikKarti(url: String, key: String) {
    var d by remember { mutableStateOf<JSONObject?>(null) }
    var hata by remember { mutableStateOf("") }
    var tetik by remember { mutableIntStateOf(0) }
    LaunchedEffect(tetik) {
        hata = ""
        try { d = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/tutarlilik", zamanAsimi = 30_000) }) }
        catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; hata = if (e.message?.contains("404") == true) "Sunucu güncel değil: guncelle" else "Alınamadı: ${e.message}" }
    }
    NeonKart(Modifier.fillMaxWidth(), kenar = Nx.KenarParlak) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Canlı, ölçümü tutuyor mu?", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton({ tetik++ }) { Text("Yenile", color = Nx.Nane) }
        }
        if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
        d?.let { r ->
            val c = r.optJSONObject("canli") ?: JSONObject(); val x = r.optJSONObject("deney") ?: JSONObject()
            Text("Çıkış düzeltmesinden (20.11 16:45) beri · ${r.optDouble("gun")} gün", color = Nx.Soluk, fontSize = 12.sp)
            Row(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                Column(Modifier.weight(1f)) {
                    Text("Canlı paper", color = Nx.Soluk, fontSize = 12.sp)
                    Text(if (c.isNull("toplam_pct")) "—" else String.format(Locale.US, "%+.2f%%", c.optDouble("toplam_pct")),
                         color = if (c.optDouble("toplam_pct", 0.0) >= 0) Nx.Yesil else Nx.Kirmizi, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    Text("${c.optInt("satis")} kapanan · ${c.optInt("kazanan")} kazanan", color = Nx.Soluk, fontSize = 11.sp)
                    Text(String.format(Locale.US, "gerçekleşen %+.2f$ · açık %+.2f$", c.optDouble("gerceklesen"), c.optDouble("acik_kz")), color = Nx.Soluk, fontSize = 11.sp)
                }
                Column(Modifier.weight(1f)) {
                    Text("Deney masası", color = Nx.Soluk, fontSize = 12.sp)
                    Text(String.format(Locale.US, "%+.2f%%", x.optDouble("toplam_pct", 0.0)),
                         color = if (x.optDouble("toplam_pct", 0.0) >= 0) Nx.Yesil else Nx.Kirmizi, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    Text("${x.optInt("islem")} işlem · %${x.optInt("kazanan")} kazanan", color = Nx.Soluk, fontSize = 11.sp)
                    Text("${x.optInt("sinyal")} sonuçlanan sinyal", color = Nx.Soluk, fontSize = 11.sp)
                }
            }
            r.optJSONObject("eslesme")?.let { e ->
                if (e.optInt("n") > 0) {
                    Text("Aynı sinyaller, iki sonuç (${e.optInt("n")} işlem)", color = Nx.Metin, fontSize = 13.sp,
                         fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
                    Text(String.format(Locale.US, "canlı ort %+.1f%% · ölçülen ort %+.1f%% · fark medyan %+.1f%%",
                         e.optDouble("canli_ort"), e.optDouble("olculen_ort"), e.optDouble("fark_medyan")), color = Nx.Soluk, fontSize = 12.sp)
                }
            }
            r.optJSONObject("eslesme")?.let { e ->
                if (!e.isNull("eksiksizlik"))
                    Text("Ölçüm kapsamı: ${e.optInt("etiketli_alim")}/${e.optInt("alim")} gerçek alım ölçülüyor (%${e.optInt("eksiksizlik")}; hedef %90+)",
                         color = if (e.optInt("eksiksizlik") >= 90) Nx.Soluk else Nx.Kehribar, fontSize = 11.sp)
            }
            Text("Deney masası yalnızca sonucu kesinleşmiş (etiketli) sinyalleri oynatır; ilk günlerde canlıdan az işlem görür.",
                 color = Nx.Soluk, fontSize = 11.sp)
            Text(r.optString("yorum"), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            if (c.optInt("baska_satici") > 0)
                Text("Başka cüzdanın satışı ${c.optInt("baska_satici")} kez pozisyonu kapatmadı (düzeltme çalışıyor).", color = Nx.Soluk, fontSize = 11.sp)
            if (c.optInt("limit_red") > 0)
                Text("Günlük zarar sınırı yüzünden ${c.optInt("limit_red")} alım reddedildi.", color = Nx.Kehribar, fontSize = 11.sp)
        }
    }
}
