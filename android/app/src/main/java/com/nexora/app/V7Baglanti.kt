package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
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
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL

/*
 * 7.0 · bağlantı arayüzü. Hap: "Bağlı · 38 ms" (son /canli isteğinin gerçek süresi), yavaşsa kehribar, kopuksa son verinin saati.
 * Bant: bağlantı yokken ekrandaki sayıların hangi ana ait olduğunu söyler; botların sunucuda çalışmaya devam ettiğini hatırlatır.
 * Test: sorunun nerede olduğunu adım adım bulur (ağ/Tailscale → sunucu yazılımı → kimlik → servisler).
 */

/** Ağ hatasının anlaşılır nedeni (ekrandaki uyarı ve bağlantı testi için). */
fun baglantiNedeni(e: Exception): String {
    val m = e.message.orEmpty()
    return when (e) {
        is java.net.SocketTimeoutException -> "zaman aşımı: sunucu yanıt vermedi"
        is java.net.ConnectException -> if ("refused" in m.lowercase() || "ECONNREFUSED" in m) "bağlantı reddedildi: sunucu yazılımı çalışmıyor" else "bağlantı kurulamadı: ağ ya da Tailscale"
        is java.net.UnknownHostException -> "adres çözülemedi"
        is java.net.NoRouteToHostException -> "ağ yolu yok: Tailscale bağlı değil"
        is javax.net.ssl.SSLException -> "güvenli bağlantı hatası"
        is java.io.IOException -> "ağ hatası (" + (e.javaClass.simpleName) + ")"
        else -> if (m.startsWith("HTTP")) "sunucu yanıtı $m" else (m.take(60).ifEmpty { e.javaClass.simpleName })
    }
}

private fun saatDk(ts: Double) = java.text.SimpleDateFormat("HH:mm", V6_TR).format(java.util.Date((ts * 1000).toLong()))

@Composable
fun BaglantiHapi(v: Veri, tikla: () -> Unit = {}) {
    var simdi by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { delay(1000); simdi = System.currentTimeMillis() } }
    val yas = if (v.guncelleme > 0) simdi / 1000.0 - v.guncelleme else -1.0
    val ms = v.gecikmeMs
    val (metin, renk) = when {
        v.guncelleme <= 0 -> "Bağlanıyor" to Nx.Kehribar
        v.onbellekten -> "Son veri ${saatDk(v.guncelleme)}" to Nx.Kehribar
        !v.bagli || yas > 60 -> "Son veri ${saatDk(v.guncelleme)}" to Nx.Kirmizi
        ms != null && ms > 1500 -> "Yavaş · " + String.format(V6_TR, "%.1f sn", ms / 1000.0) to Nx.Kehribar
        ms != null -> "Bağlı · $ms ms" to Nx.Nane
        else -> "Bağlı" to Nx.Nane
    }
    Row(Modifier.heightIn(min = 34.dp).clip(RoundedCornerShape(30.dp)).background(renk.copy(alpha = 0.10f)).border(1.dp, renk.copy(alpha = 0.32f), RoundedCornerShape(30.dp))
        .tiklaZipla(tikla = tikla).padding(horizontal = 11.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(renk))
        Text(metin, color = renk, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

/** Bağlantı yokken (ya da veri telefondaki son kayıttan geliyorsa) gösterilen bant. */
@Composable
fun BaglantiBandi(v: Veri, simdiDene: () -> Unit, test: () -> Unit) {
    val yas = if (v.guncelleme > 0) System.currentTimeMillis() / 1000.0 - v.guncelleme else 0.0
    val goster = v.guncelleme > 0 && (v.onbellekten || (!v.bagli && yas > 45) || yas > 90)
    if (!goster) return
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Nx.Kehribar.copy(alpha = 0.12f))
        .border(1.dp, Nx.Kehribar.copy(alpha = 0.35f), RoundedCornerShape(18.dp)).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(renkliMetin((if (v.onbellekten) "Sunucuya bağlanılıyor" else "Bağlantı yok") to Nx.Kehribar,
                         " · son veri ${saatDk(v.guncelleme)} · ekrandaki sayılar o anın. Botlar sunucuda çalışmaya devam ediyor." to null),
             color = Nx.Metin, fontSize = 12.5.sp, lineHeight = 17.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            V6Cip("Şimdi dene", Nx.Metin, dolu = true, tikla = simdiDene)
            V6Cip("Bağlantı testi", Nx.Kehribar, tikla = test)
        }
    }
}

private data class TestAdim(val ad: String, val durum: Int, val ayrinti: String)   // durum: 0 bekliyor, 1 sürüyor, 2 tamam, 3 hata

/** Adım adım bağlantı testi: sorunun ağda mı, sunucu yazılımında mı, kimlikte mi olduğunu söyler. */
@Composable
fun BaglantiTestiEkrani(url: String, key: String, kurucu: Boolean) {
    var adimlar by remember { mutableStateOf(listOf<TestAdim>()) }
    var calisiyor by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    fun baslat() = scope.launch {
        calisiyor = true
        val a = mutableListOf(TestAdim("Ağ / Tailscale: sunucuya ulaşım", 1, ""), TestAdim("Sunucu yazılımı yanıtı (/ping)", 0, ""),
                              TestAdim("Kimlik (anahtar ya da oturum)", 0, ""), TestAdim("Canlı veri (/canli)", 0, ""))
        if (kurucu) a += TestAdim("Sunucu servisleri", 0, "")
        adimlar = a.toList()
        fun yaz(i: Int, d: Int, m: String) { a[i] = a[i].copy(durum = d, ayrinti = m); if (i + 1 < a.size && d == 2) a[i + 1] = a[i + 1].copy(durum = 1); adimlar = a.toList() }
        fun dur(i: Int) { for (j in i + 1 until a.size) a[j] = a[j].copy(durum = 0, ayrinti = "önceki adım geçilmeden denenmedi"); adimlar = a.toList() }
        val u = try { URL(url.trim()) } catch (e: Exception) { null }
        if (u == null) { yaz(0, 3, "Sunucu adresi geçersiz: $url"); dur(0); calisiyor = false; return@launch }
        var agHata = ""
        val ms0 = withContext(Dispatchers.IO) {
            try { val t = System.nanoTime(); Socket().use { it.connect(InetSocketAddress(u.host, if (u.port >= 0) u.port else u.defaultPort), 8000) }; (System.nanoTime() - t) / 1_000_000 }
            catch (e: Exception) { agHata = baglantiNedeni(e); -1L }
        }
        if (ms0 < 0) {
            yaz(0, 3, "${u.host}:${u.port} adresine ulaşılamadı ($agHata). " + when {
                "reddedildi" in agHata -> "Sunucu bilgisayarı açık ama NEXORA dinlemiyor: sudo systemctl status nexora-sunucu"
                else -> "Telefonda Tailscale açık ve bağlı mı? Sunucu bilgisayarı açık mı? (Tailscale uygulamasında sunucu 'bağlı' görünmeli)" })
            dur(0); calisiyor = false; return@launch
        }
        yaz(0, 2, "$ms0 ms · ${u.host}")
        // /ping 7.0 sunucusunda var; eski sunucu 404 (ya da kimliksiz 401) döner: bu da sunucunun ÇALIŞTIĞINI gösterir
        var eskiSunucu = false
        val ping = withContext(Dispatchers.IO) {
            val t = System.nanoTime()
            try { api(url, "", "/ping", zamanAsimi = 10_000); (System.nanoTime() - t) / 1_000_000 }
            catch (e: IllegalStateException) { if (e.message?.let { it == "HTTP 401" || it.startsWith("HTTP 401:") || it == "HTTP 404" || it.startsWith("HTTP 404:") } == true) { eskiSunucu = true; (System.nanoTime() - t) / 1_000_000 } else -1L }
            catch (e: Exception) { agHata = baglantiNedeni(e); -2L }
        }
        if (ping < 0) {
            yaz(1, 3, "Ağ açık ama /ping yanıtı alınamadı ($agHata).")
            dur(1); calisiyor = false; return@launch
        }
        yaz(1, 2, "$ping ms" + if (eskiSunucu) " · sunucu 7.0 öncesi sürümde (güncelleme önerilir)" else "")
        val canli = withContext(Dispatchers.IO) {
            runCatching {
                val t = System.nanoTime()
                val ham = api(url, key, "/canli", zamanAsimi = 15_000)
                ((System.nanoTime() - t) / 1_000_000) to ham.toByteArray(Charsets.UTF_8).size
            }
        }
        val hata = canli.exceptionOrNull()
        if (hata is kotlinx.coroutines.CancellationException) throw hata
        if (hata != null) {
            val http = Regex("^HTTP (\\d{3})(?:$|:)").find(hata.message.orEmpty())?.groupValues?.get(1)
            if (http == "404") {
                val eskiKimlik = withContext(Dispatchers.IO) {
                    try { api(url, key, "/durum", zamanAsimi = 10_000); null }
                    catch (e: kotlinx.coroutines.CancellationException) { throw e }
                    catch (e: Exception) { baglantiNedeni(e) }
                }
                if (eskiKimlik != null) {
                    yaz(2, 3, eskiKimlik); dur(2); calisiyor = false; return@launch
                }
                yaz(2, 2, "geçerli (/durum)")
                yaz(3, 3, "/canli kullanılamıyor (HTTP 404)")
            } else {
                val ayrinti = baglantiNedeni(hata as Exception)
                val adim = if (http == "401" || http == "403") 2 else 3
                if (adim == 3) yaz(2, 0, "/canli ile doğrulanamadı")
                yaz(adim, 3, ayrinti); dur(adim); calisiyor = false; return@launch
            }
        } else {
            val (ms, bayt) = canli.getOrThrow()
            yaz(2, 2, "geçerli (/canli)")
            yaz(3, 2, "$ms ms · ${bayt / 1024} KB (açılmış)")
        }
        if (kurucu) {
            yaz(4, 1, "")
            val servisler = withContext(Dispatchers.IO) {
                try {
                    val liste = JSONObject(api(url, key, "/sistem?servisler=1", zamanAsimi = 15_000))
                        .getJSONArray("servisler")
                    if (liste.length() == 0) throw org.json.JSONException("Boş servis listesi")
                    val sorunlar = (0 until liste.length()).mapNotNull { i ->
                        val servis = liste.getJSONObject(i)
                        val ad = servis.get("ad") as? String
                        val durum = servis.get("durum") as? String
                        if (ad.isNullOrBlank() || durum.isNullOrBlank()) throw org.json.JSONException("Eksik servis alanı")
                        if (durum == "active") null else "$ad: $durum"
                    }
                    if (sorunlar.isEmpty()) "tüm servisler çalışıyor" to 2 else sorunlar.joinToString() to 3
                } catch (e: kotlinx.coroutines.CancellationException) { throw e }
                catch (e: org.json.JSONException) { "Geçersiz servis yanıtı (JSON)" to 3 }
                catch (e: Exception) { baglantiNedeni(e) to 3 }
            }
            yaz(4, servisler.second, servisler.first)
        }
        calisiyor = false
    }
    LaunchedEffect(Unit) { baslat() }
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        CamKart {
            KartBasligi(Ik.NABIZ, "Bağlantı testi", "Sorunun nerede olduğunu adım adım bulur", Nx.Gok)
            adimlar.forEach { a ->
                val (ik, renk) = when (a.durum) { 2 -> Ik.ONAY to Nx.Nane; 3 -> Ik.UYARI to Nx.Kirmizi; 1 -> Ik.YENILE to Nx.Gok; else -> Ik.NABIZ to Nx.Soluk }
                Row(verticalAlignment = Alignment.Top) {
                    NxIkon(ik, renk, 20.dp); Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(a.ad, color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                        if (a.ayrinti.isNotEmpty()) Text(a.ayrinti, color = if (a.durum == 3) Nx.Kirmizi else Nx.Soluk, fontSize = 12.sp)
                        else if (a.durum == 1) Text("deneniyor…", color = Nx.Soluk, fontSize = 12.sp)
                    }
                }
            }
            NeonDugme(if (calisiyor) "Test sürüyor…" else "Yeniden test et", Nx.Gok, Modifier.fillMaxWidth(), Ik.YENILE, etkin = !calisiyor) { baslat() }
        }
        Text("Sunucu adresi: $url", color = Nx.Soluk, fontSize = 11.sp)
    }
}
