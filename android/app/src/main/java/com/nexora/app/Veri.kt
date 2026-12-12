package com.nexora.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Üye oturumu (giriş yapılınca dolar). API anahtarı yoksa her istek bu oturumla gider; yetki sunucuda denetlenir. */
object Oturum { @Volatile var deger: String = "" }

/** 7.0: GET yanıtlarının ETag önbelleği. Sunucu veri değişmediyse 304 ve BOŞ gövde döner; gövde buradan verilir.
 *  (Android HttpURLConnection gzip'i kendiliğinden ister ve açar; sunucu 1 KB üstü yanıtı sıkıştırır.) */
object Etag { val m = java.util.concurrent.ConcurrentHashMap<String, Pair<String, String>>() }

internal class ApiHttpHatasi(val status: Int, message: String) : IllegalStateException(message)

/** V23-12: kimlik bilgisi taşıyan istek bu adrese gönderilemez (şifresiz genel ağ). Mesaj anahtar içermez. */
class GuvensizBaglanti(host: String) : IllegalStateException(
    "GUVENSIZ_BAGLANTI: kimlik bilgisi şifresiz HTTP ile $host adresine gönderilmez (HTTPS, Tailscale 100.64.0.0/10, *.ts.net veya yerel ağ kullanın)")

/**
 * API anahtarı/oturum/borsa anahtarı gönderilebilir mi? HTTPS her zaman; düz HTTP yalnız Tailscale (100.64.0.0/10, *.ts.net —
 * WireGuard ile şifreli), loopback ve RFC1918 yerel ağ. Genel IP/alan adına düz HTTP ile gizli bilgi gönderilmez.
 */
fun gizliBilgiGonderilebilir(base: String): Boolean {
    val u = try { URL(base.trim()) } catch (e: Exception) { return false }
    if (u.protocol == "https") return true
    if (u.protocol != "http") return false
    val h = u.host.lowercase().trim('[', ']')
    if (h == "localhost" || h == "::1" || h.endsWith(".ts.net")) return true
    val p = h.split(".")
    if (p.size != 4) return false
    val n = p.map { it.toIntOrNull()?.takeIf { v -> v in 0..255 } ?: return false }
    return n[0] == 127 || n[0] == 10 || (n[0] == 172 && n[1] in 16..31) || (n[0] == 192 && n[1] == 168) || (n[0] == 100 && n[1] in 64..127)
}

fun api(base: String, key: String, path: String, post: Boolean = false, govde: String = "{}", zamanAsimi: Int = 8000, oturum: String = ""): String {
    val o = oturum.ifEmpty { if (key.isBlank()) Oturum.deger else "" }
    // POST gövdesi de gizli bilgi taşır (giriş/kayıt parolası, TOTP, sıfırlama kodu): anahtar/oturum olmasa da korunur.
    if ((key.isNotBlank() || o.isNotEmpty() || post) && !gizliBilgiGonderilebilir(base))
        throw GuvensizBaglanti(try { URL(base.trim()).host } catch (e: Exception) { "?" })
    val c = URL(base.trim().trimEnd('/') + path).openConnection() as HttpURLConnection
    c.instanceFollowRedirects = false   // yönlendirme, başlıkları denetlenmemiş bir hosta taşıyamaz
    c.connectTimeout = minOf(8000, zamanAsimi); c.readTimeout = zamanAsimi
    if (key.isNotBlank()) c.setRequestProperty("X-API-Key", key.trim())
    if (o.isNotEmpty()) c.setRequestProperty("X-Oturum", o)
    val etAnahtar = base.trim() + path + "|" + key.hashCode() + "|" + o.hashCode()
    if (!post) Etag.m[etAnahtar]?.let { c.setRequestProperty("If-None-Match", it.first) }
    try {
        if (post) {
            c.requestMethod = "POST"; c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(govde.toByteArray()) }
        }
        // Yanıt akışı kapanınca sağlıklı bağlantı havuza döner.
        val kod = c.responseCode
        if (kod == 304 && !post) {
            val onceki = Etag.m[etAnahtar]
            try { c.inputStream.use { it.readBytes() } } catch (e: Exception) { }
            if (onceki != null) return onceki.second
        }
        if (kod == 200 && !post) {
            val metin = c.inputStream.bufferedReader().use { it.readText() }
            val et = c.getHeaderField("ETag")
            if (et != null && metin.length < 3_000_000) Etag.m[etAnahtar] = et to metin
            return metin
        }
        if (kod != 200) {
            val neden = try { hataNedeni(JSONObject(c.errorStream?.bufferedReader()?.use { it.readText() } ?: "")) } catch (e: Exception) { "" }
            throw ApiHttpHatasi(kod, "HTTP $kod" + if (neden.isNotEmpty()) ": $neden" else "")
        }
        return c.inputStream.bufferedReader().use { it.readText() }
    } catch (e: java.io.IOException) {
        c.disconnect(); throw e
    }
}

/** V20: sunucu hata gövdesinden makine kodu/açıklama (hata | error{code,message} | error | code | reason). */
fun hataNedeni(j: JSONObject): String {
    j.optString("hata").takeIf { it.isNotEmpty() }?.let { return it }
    j.optJSONObject("error")?.let { e -> return listOf(e.optString("code"), e.optString("message")).filter { it.isNotEmpty() }.joinToString(" · ") }
    return listOf("error", "code", "reason").map { j.optString(it) }.firstOrNull { it.isNotEmpty() } ?: ""
}

fun JSONObject.str(k: String): String = if (isNull(k)) "" else optString(k, "")
fun JSONObject.dbl(k: String): Double? = if (!has(k) || isNull(k)) null else optDouble(k).takeIf { !it.isNaN() }

data class Pozisyon(val token: String, val cuzdan: String, val maliyet: Double, val deger: Double, val durum: String = "ACIK",
                    val acilis: Double? = null, val minPct: Double? = null, val maxPct: Double? = null, val eko: String = "solana",
                    val sembol: String = "")
data class Islem(val ts: Double, val yon: String, val token: String, val cuzdan: String, val karar: String,
                 val neden: String, val kz: Double, val eko: String = "solana", val sembol: String = "")
data class Sinyal(val ts: Double, val yon: String, val token: String, val cuzdan: String,
                  val gecikme: Double, val kaynak: String, val karar: String, val neden: String)
data class TakipCuzdan(val adres: String, val durum: String, val hata: String)
data class CuzdanSatiri(val adres: String, val takipte: Boolean, val durum: String, val karar: String,
                        val kazanma: Double?, val karFaktoru: Double?, val kaynakKz: Double?, val ortGetiri: Double?,
                        val tutmaSn: Int?, val paperKopyalanan: Int, val paperKapanan: Int, val paperKz: Double, val paperAcik: Int,
                        val takipTur: Int = 0, val takipGiris: Double? = null, val takipCikis: Double? = null,
                        val takipKaynak: Double? = null, val takipBizim: Double? = null,
                        val maxDusus: Double? = null, val dususOrani: Double? = null,
                        val kalite: Int? = null, val gerekce: String = "", val medyanGetiri: Double? = null, val sonYari: Double? = null,
                        val enIyiHaric: Double? = null, val egilim: String = "", val goruntu: Int = 0)
data class Asama(val kod: String, val ad: String, val durum: String, val yuzde: Int, val yapilan: String, val eksik: String)
data class Nokta2(val ts: Double, val deger: Double)
data class RadarToken(val token: String, val sembol: String, val ad: String, val fiyat: Double?, val degisim: Double?,
                      val hacim: Double?, val likidite: Double?, val organik: Double?, val cuzdan: Int, val alim: Int,
                      val ilk: Double, val son: Double, val kopyalandi: Boolean)

/** Sunucudan okunan her şey. Her uç nokta ayrı denenir: eski sunucuda olmayan bir uç diğerlerini bozmaz. */
class Veri {
    var bagli by mutableStateOf(false)
    var hata by mutableStateOf("")
    var guncelleme by mutableStateOf(0.0)

    var acilDurdurma by mutableStateOf(false)
    var ayarlar by mutableStateOf(JSONObject())
    var modelFiltre by mutableStateOf(JSONObject())
    var yz by mutableStateOf<JSONObject?>(null)

    var nakit by mutableStateOf(0.0)
    var toplam by mutableStateOf(0.0)
    var kz by mutableStateOf(0.0)
    var baslangic by mutableStateOf(100.0)
    var pozisyonlar by mutableStateOf(listOf<Pozisyon>())
    var islemler by mutableStateOf(listOf<Islem>())

    var sinyaller by mutableStateOf(listOf<Sinyal>())
    var takipCuzdanlar by mutableStateOf(listOf<TakipCuzdan>())
    var gecikmeP50 by mutableStateOf<Double?>(null)
    var gecikmeP95 by mutableStateOf<Double?>(null)
    var gecikmeN by mutableStateOf(0)

    var gecmis by mutableStateOf(listOf<Nokta2>())
    var maxDusus by mutableStateOf<Double?>(null)
    var zirvedenUzaklik by mutableStateOf<Double?>(null)
    var cuzdanlar by mutableStateOf(listOf<CuzdanSatiri>())
    var cuzdanOzet by mutableStateOf(JSONObject())
    var asamalar by mutableStateOf(listOf<Asama>())
    var asamaGuncelleme by mutableStateOf("")
    var rapor by mutableStateOf<JSONObject?>(null)
    var saglik by mutableStateOf<JSONObject?>(null)
    var radar by mutableStateOf(listOf<RadarToken>())
    var defter by mutableStateOf<JSONObject?>(null)
    var hazirlik by mutableStateOf<JSONObject?>(null)
    var borsa by mutableStateOf<JSONObject?>(null)
    var strateji by mutableStateOf<JSONObject?>(null)
    var yonlendirici by mutableStateOf<JSONObject?>(null)
    var kanit by mutableStateOf<JSONObject?>(null)
    var bildirim by mutableStateOf<JSONObject?>(null)
    var ekosistemler by mutableStateOf<org.json.JSONArray?>(null)
    var radarOzet by mutableStateOf("")
    var komuta by mutableStateOf<JSONObject?>(null)          // 5.37: ana ekran kokpit (/komuta); eski sunucuda null → yerel yedek
    var komutaYok by mutableStateOf(false)                   // sunucu /komuta'yı tanımıyor (404): güncellenmemiş
    var operasyon by mutableStateOf<JSONObject?>(null)       // 6.0: Yönetici Operasyon Merkezi (/operasyon, yalnızca kurucu)
    var operasyonTs by mutableStateOf(0.0)                   // son başarılı /operasyon (sn)
    var operasyonYok by mutableStateOf(false)                // sunucu 6.0 öncesi: /operasyon yok (404)
    var cuzdanTs by mutableStateOf(0.0)                      // cüzdan analizinin sunucuda hesaplandığı an
    var ardisikHata = 0                                      // art arda başarısız yenileme (tek kopma "bağlantı yok" sayılmaz)
    var sonBasari = 0.0                                      // son başarılı yenileme (sn); 2 dk dolmadan "bağlantı yok" denmez
    var eksikUclar by mutableStateOf(listOf<String>())

    /** Kapanan paper işlemlerin özeti. */
    val kapananlar get() = islemler.filter { it.karar == "KOPYALANDI" && it.yon == "sell" }
    val basariOrani: Double? get() = kapananlar.let { k -> if (k.isEmpty()) null else k.count { it.kz > 0 } * 100.0 / k.size }

    /** "kurucu" (API anahtarı ya da kurucu oturumu) ya da "uye". Üye ekranlarında kurucu kontrolleri gizlenir. */
    var rol by mutableStateOf("kurucu")
    val kurucu get() = rol == "kurucu"

    var gecikmeMs by mutableStateOf<Long?>(null)            // 7.0: son /canli isteğinin süresi (bağlantı hapı)
    var sonCanliHam: String? = null                          // 7.0: telefona kaydedilen son /canli yanıtı
    var canliYok = false                                     // sunucu 7.0 öncesi: /canli yok, eski uçlar kullanılır
    var onbellekten by mutableStateOf(false)                 // ekrandaki veri telefondaki son kayıttan (henüz sunucuya ulaşılmadı)

    private fun durumOku(d: JSONObject) {
        rol = d.optString("rol", "kurucu")
        acilDurdurma = d.optBoolean("acil_durdurma")
        ayarlar = d.optJSONObject("ayarlar") ?: JSONObject()
        modelFiltre = d.optJSONObject("model_filtre") ?: JSONObject()
        yz = d.optJSONObject("yz")
        baslangic = ayarlar.optDouble("start_cash", 100.0)
    }

    private fun portfoyOku(p: JSONObject) {
        if (!p.isNull("baslangic")) baslangic = p.optDouble("baslangic", baslangic)   // 5.27: üye kendi başlangıç değerini kullanır
        nakit = p.optDouble("cash"); toplam = p.optDouble("equity"); kz = p.optDouble("pnl")
        val pos = p.getJSONArray("positions")
        pozisyonlar = (0 until pos.length()).map {
            val x = pos.getJSONObject(it)
            Pozisyon(x.str("token"), x.str("wallet"), x.optDouble("cost", 0.0), x.optDouble("qty", 0.0) * x.optDouble("last_price", 0.0),
                     x.str("durum").ifEmpty { "ACIK" }, x.dbl("opened_ts"), x.dbl("min_pct"), x.dbl("max_pct"),
                     x.str("ekosistem").ifEmpty { "solana" }, x.str("sembol"))
        }
    }

    /** 7.0: /canli yanıtını uygular (sunucudan ya da telefondaki son kayıttan). Parçası olmayan alan önceki değerini korur. */
    fun canliUygula(c: JSONObject) {
        c.optJSONObject("durum")?.let { durumOku(it) }
        c.optJSONObject("portfoy")?.let { try { portfoyOku(it) } catch (e: Exception) { } }
        c.optJSONObject("komuta")?.let { komuta = it; komutaYok = false }
        c.optJSONObject("operasyon")?.let { operasyon = it; operasyonTs = c.optDouble("ts", System.currentTimeMillis() / 1000.0); operasyonYok = false }
    }

    /** 7.0 bağlantı düzeni. seviye 0: yalnızca /canli (tek küçük istek, her 15 sn) · 1: + işlemler, değer eğrisi, takip (≈60 sn)
     *  · 2: + ağır raporlar (ilk açılış, elle yenileme, ≈5 dk). Üye yalnızca kendisine açık uçları ister (403 trafiği yok).
     *  Değişmeyen veri 304 ile boş gelir (Etag). Eski sunucuda (/canli yok) önceki uçlara düşülür. */
    fun yukle(url: String, key: String, seviye: Int = 2) {
        val eksik = mutableListOf<String>()
        var eski = canliYok
        if (!eski) {
            val t0 = System.nanoTime()
            try {
                val ham = api(url, key, "/canli", zamanAsimi = 15_000)
                val c = JSONObject(ham)
                gecikmeMs = (System.nanoTime() - t0) / 1_000_000
                canliUygula(c); sonCanliHam = ham; onbellekten = false
            } catch (e: IllegalStateException) {
                if (e.message?.contains("404") == true) { canliYok = true; eski = true } else throw e
            }
        }
        val uyeUclari = setOf("/durum", "/portfoy", "/islemler", "/radar", "/komuta")
        val ek = mutableListOf<String>()
        if (eski) ek += listOf("/durum", "/portfoy", "/komuta") + (if (kurucu) listOf("/operasyon") else emptyList())
        if (seviye >= 1) ek += listOf("/islemler", "/gecmis", "/takip", "/bildirim", "/radar")
        if (seviye >= 2) ek += listOf("/cuzdanlar", "/asamalar", "/rapor", "/saglik", "/defter", "/hazirlik", "/borsa", "/strateji",
                                      "/yonlendirici", "/kanit", "/ekosistemler")
        val yollar = ek.distinct().filter { kurucu || it in uyeUclari }
        val agir = setOf("/rapor", "/cuzdanlar", "/kanit", "/hazirlik", "/defter", "/radar")
        val havuz = java.util.concurrent.Executors.newFixedThreadPool(2)
        val gelecek = yollar.associateWith { y -> havuz.submit<String> { api(url, key, y, zamanAsimi = if (y in agir) 25_000 else 15_000) } }
        havuz.shutdown()
        fun istendi(y: String) = y in gelecek
        fun al(y: String): String = try { gelecek.getValue(y).get() }
            catch (e: java.util.concurrent.ExecutionException) { throw (e.cause as? Exception) ?: e }
        if (eski) {
            val t0 = System.nanoTime()
            // eski sunucu: bağlantı ölçütü /durum (bir kez yeniden denenir)
            durumOku(JSONObject(try { al("/durum") } catch (e: java.io.IOException) { api(url, key, "/durum", zamanAsimi = 15_000) }))
            gecikmeMs = (System.nanoTime() - t0) / 1_000_000
            try { portfoyOku(JSONObject(al("/portfoy"))) } catch (e: Exception) { eksik += "portföy" }
            try { komuta = JSONObject(al("/komuta")); komutaYok = false }
            catch (e: Exception) { eksik += "komuta"; if (e.message?.contains("404") == true) { komuta = null; komutaYok = true } }
            if (istendi("/operasyon")) try {
                operasyon = JSONObject(al("/operasyon")); operasyonTs = System.currentTimeMillis() / 1000.0; operasyonYok = false
            } catch (e: Exception) { eksik += "operasyon"; if (e.message?.contains("404") == true) operasyonYok = true }
        }
        if (istendi("/islemler")) try {
            val t = JSONArray(al("/islemler"))
            islemler = (0 until t.length()).map {
                val x = t.getJSONObject(it)
                Islem(x.optDouble("ts", 0.0), x.str("side"), x.str("token"), x.str("wallet"), x.str("decision"), x.str("reason"), x.optDouble("pnl", 0.0),
                      x.str("ekosistem").ifEmpty { "solana" }, x.str("sembol"))
            }
        } catch (e: Exception) { eksik += "işlemler" }
        if (istendi("/takip")) try {
            val tk = JSONObject(al("/takip"))
            val ss = tk.getJSONArray("sinyaller")
            sinyaller = (0 until ss.length()).map {
                val x = ss.getJSONObject(it)
                Sinyal(x.optDouble("ts", 0.0), x.str("side"), x.str("token"), x.str("wallet"),
                       x.optDouble("latency_s", 0.0), x.str("source"), x.str("decision"), x.str("reason"))
            }
            val cz = tk.getJSONArray("cuzdanlar")
            takipCuzdanlar = (0 until cz.length()).map {
                val x = cz.getJSONObject(it)
                TakipCuzdan(x.str("wallet"), when (x.optInt("quarantined", 0)) { 0 -> "aktif"; 2 -> "bot"; else -> "karantina" }, x.str("last_error"))
            }
            val ws = tk.getJSONObject("gecikme").optJSONObject("ws")
            gecikmeP50 = ws?.dbl("p50"); gecikmeP95 = ws?.dbl("p95"); gecikmeN = ws?.optInt("n") ?: 0
        } catch (e: Exception) { eksik += "takip" }

        if (istendi("/gecmis")) try {
            val gj = JSONObject(al("/gecmis"))
            maxDusus = gj.dbl("max_dusus_pct"); zirvedenUzaklik = gj.dbl("zirveden_uzaklik_pct")
            val g = gj.getJSONArray("noktalar")
            gecmis = (0 until g.length()).map { val x = g.getJSONObject(it); Nokta2(x.optDouble("ts"), x.optDouble("deger")) }
        } catch (e: Exception) { eksik += "geçmiş" }

        if (istendi("/cuzdanlar")) try {
            val c = JSONObject(al("/cuzdanlar"))
            // 6.0: sunucu ilk hesabı arka planda yapıyorsa önceki liste korunur ("0 cüzdan" gösterilmez)
            if (c.optBoolean("hazirlaniyor")) throw IllegalStateException("cüzdan analizi hazırlanıyor")
            cuzdanTs = c.optDouble("_ts", 0.0)
            cuzdanOzet = c.optJSONObject("ozet") ?: JSONObject()
            val arr = c.getJSONArray("cuzdanlar")
            cuzdanlar = (0 until arr.length()).map {
                val x = arr.getJSONObject(it)
                CuzdanSatiri(x.str("wallet"), x.optBoolean("takipte"), x.str("durum"), x.str("karar"),
                    x.dbl("kazanma_orani"), x.dbl("kar_faktoru"), x.dbl("kaynak_kz"), x.dbl("ort_getiri"),
                    x.dbl("medyan_tutma_sn")?.toInt(), x.optInt("paper_kopyalanan"), x.optInt("paper_kapanan"),
                    x.optDouble("paper_kz", 0.0), x.optInt("paper_acik"),
                    x.optInt("takip_tur"), x.dbl("takip_giris"), x.dbl("takip_cikis"), x.dbl("takip_kaynak"), x.dbl("takip_bizim"),
                    x.dbl("max_dusus_usd"), x.dbl("dusus_kazanc_orani"),
                    x.dbl("kalite_puani")?.toInt(), x.str("gerekce"), x.dbl("medyan_getiri"), x.dbl("son_yari_getiri"),
                    x.dbl("en_iyi_haric_usd"), x.str("egilim"), x.optInt("analiz_goruntu"))
            }
        } catch (e: Exception) { eksik += "cüzdanlar" }

        if (istendi("/asamalar")) try {
            val a = JSONObject(al("/asamalar"))
            asamaGuncelleme = a.str("guncelleme")
            val arr = a.getJSONArray("rows")
            asamalar = (0 until arr.length()).map {
                val x = arr.getJSONObject(it)
                Asama(x.str("kod"), x.str("ad"), x.str("durum"), x.optInt("yuzde"), x.str("yapilan"), x.str("eksik"))
            }
        } catch (e: Exception) { eksik += "yol haritası" }

        if (istendi("/rapor")) try { rapor = JSONObject(al("/rapor")) } catch (e: Exception) { eksik += "rapor" }
        if (istendi("/saglik")) try { saglik = JSONObject(al("/saglik")) } catch (e: Exception) { eksik += "saglik" }
        if (istendi("/defter")) try { defter = JSONObject(al("/defter")) } catch (e: Exception) { eksik += "defter" }
        if (istendi("/hazirlik")) try { hazirlik = JSONObject(al("/hazirlik")) } catch (e: Exception) { eksik += "hazırlık" }
        if (istendi("/borsa")) try { borsa = JSONObject(al("/borsa")) } catch (e: Exception) { eksik += "borsa" }
        if (istendi("/strateji")) try { strateji = JSONObject(al("/strateji")) } catch (e: Exception) { eksik += "strateji" }
        if (istendi("/yonlendirici")) try { yonlendirici = JSONObject(al("/yonlendirici")) } catch (e: Exception) { }
        if (istendi("/kanit")) try { kanit = JSONObject(al("/kanit")) } catch (e: Exception) { }
        if (istendi("/bildirim")) try { bildirim = JSONObject(al("/bildirim")) } catch (e: Exception) { }
        if (istendi("/ekosistemler")) try { ekosistemler = JSONObject(al("/ekosistemler")).optJSONArray("ekosistemler") } catch (e: Exception) { eksik += "ekosistem" }
        if (istendi("/radar")) try {
            val r = JSONObject(al("/radar"))
            radarOzet = r.str("ozet")
            val a = r.getJSONArray("tokenler")
            radar = (0 until a.length()).map {
                val x = a.getJSONObject(it)
                RadarToken(x.str("token"), x.str("sembol"), x.str("ad"), x.dbl("fiyat"), x.dbl("degisim_24s"), x.dbl("hacim_24s"),
                           x.dbl("likidite"), x.dbl("organik"), x.optInt("cuzdan"), x.optInt("alim"), x.optDouble("ilk", 0.0),
                           x.optDouble("son", 0.0), x.optBoolean("kopyalandi"))
            }
        } catch (e: Exception) { eksik += "radar" }
        eksikUclar = eksik
    }
}
