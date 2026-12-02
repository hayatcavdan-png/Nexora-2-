package com.nexora.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Üye oturumu (giriş yapılınca dolar). API anahtarı yoksa her istek bu oturumla gider; yetki sunucuda denetlenir. */
object Oturum { var deger by mutableStateOf("") }

class ApiHatasi(val kod: Int, neden: String) :
    java.io.IOException("HTTP $kod" + if (neden.isNotEmpty()) ": $neden" else "")

fun api(base: String, key: String, path: String, post: Boolean = false, govde: String = "{}", zamanAsimi: Int = 8000,
        oturum: String = if (key.isBlank()) Oturum.deger else ""): String {
    val adres = URL(base.trim().trimEnd('/') + path)
    require(adres.protocol == "http" || adres.protocol == "https") { "Geçersiz sunucu protokolü" }
    val c = adres.openConnection() as HttpURLConnection
    c.instanceFollowRedirects = false
    c.connectTimeout = 8000; c.readTimeout = zamanAsimi
    if (key.isNotBlank()) c.setRequestProperty("X-API-Key", key.trim())
    if (oturum.isNotEmpty()) c.setRequestProperty("X-Oturum", oturum)
    // 5.37.3: yanıt akışları sonuna kadar okunup KAPATILIR; böylece bağlantı havuza döner ve sonraki istekte yeniden kullanılır
    // (sunucu artık HTTP/1.1). Ağ hatasında bağlantı atılır.
    try {
        if (post) {
            c.requestMethod = "POST"; c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(govde.toByteArray()) }
        }
        val kod = c.responseCode
        if (kod != 200) {
            val neden = try { JSONObject(c.errorStream?.bufferedReader()?.use { it.readText() } ?: "").optString("hata") } catch (e: Exception) { "" }
            throw ApiHatasi(kod, neden)
        }
        return c.inputStream.bufferedReader().use { it.readText() }
    } catch (e: java.io.IOException) {
        c.disconnect(); throw e
    }
}

fun JSONObject.str(k: String): String = if (isNull(k)) "" else optString(k, "")
fun JSONObject.dbl(k: String): Double? = if (isNull(k)) null else optDouble(k).takeIf { it.isFinite() }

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
                        val tutmaSn: Int?, val paperKopyalanan: Int?, val paperKapanan: Int?, val paperKz: Double?, val paperAcik: Int?,
                        val takipTur: Int? = null, val takipGiris: Double? = null, val takipCikis: Double? = null,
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
    var ayarSinirlari by mutableStateOf<JSONObject?>(null)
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
    var yonetimSistem by mutableStateOf<JSONObject?>(null)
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
    var komutaAlindi by mutableStateOf(0.0)
    var portfoyHazir by mutableStateOf(false)
    var takipHazir by mutableStateOf(false)
    var ardisikHata = 0                                      // art arda başarısız yenileme (tek kopma "bağlantı yok" sayılmaz)
    var sonBasari = 0.0                                      // son başarılı yenileme (sn); 2 dk dolmadan "bağlantı yok" denmez
    var eksikUclar by mutableStateOf(listOf<String>())

    /** Kapanan paper işlemlerin özeti. */
    val kapananlar get() = islemler.filter { it.karar == "KOPYALANDI" && it.yon == "sell" }
    val basariOrani: Double? get() = kapananlar.let { k -> if (k.isEmpty()) null else k.count { it.kz > 0 } * 100.0 / k.size }

    /** "kurucu" (API anahtarı ya da kurucu oturumu) ya da "uye". Üye ekranlarında kurucu kontrolleri gizlenir. */
    var rol by mutableStateOf("")
    val kurucu get() = rol == "kurucu"

    fun yukle(url: String, key: String, oturum: String, ekran: String, kesfetSekme: Int, tam: Boolean) {
        val eksik = mutableListOf<String>()
        fun iste(y: String, ms: Int) = api(url, key, y, zamanAsimi = ms, oturum = oturum)
        val d = JSONObject(iste("/durum", 8_000))
        rol = d.str("rol").ifEmpty { if (d.optJSONObject("ayarlar") != null) "kurucu" else "" }
        acilDurdurma = d.optBoolean("acil_durdurma")
        ayarlar = d.optJSONObject("ayarlar") ?: JSONObject()
        modelFiltre = d.optJSONObject("model_filtre") ?: JSONObject()
        yz = d.optJSONObject("yz")
        val yollar = mutableListOf("/komuta")
        if (ekran in setOf("ana", "islemler", "portfoy", "karne")) yollar += listOf("/portfoy", "/islemler")
        if (ekran == "bot" && kurucu) yollar += "/portfoy"
        if (kurucu) {
            if (ekran in setOf("ana", "portfoy")) yollar += "/gecmis"
            if (ekran in setOf("bot", "kesfet")) yollar += "/takip"
            if (ekran in setOf("yonetici", "yon_uyeler")) yollar += "/sistem"
            if (tam) yollar += when (ekran) {
                "yonetici" -> listOf("/cuzdanlar", "/asamalar")
                "karne" -> listOf("/ekosistemler", "/hazirlik", "/kanit", "/bildirim", "/yonlendirici", "/strateji", "/borsa")
                "rapor" -> listOf("/rapor")
                "yol" -> listOf("/asamalar")
                "bot" -> listOf("/rapor", "/saglik", "/ayarlar")
                "ayarlar", "yon_ayarlar" -> listOf("/ayarlar")
                "portfoy" -> listOf("/defter", "/hazirlik")
                "hazir" -> listOf("/hazirlik")
                else -> emptyList()
            }
            if (ekran == "takip" || (ekran == "kesfet" && kesfetSekme == 0)) yollar += "/cuzdanlar"
            if (ekran == "kesfet" && kesfetSekme == 2) yollar += "/radar"
        }
        val havuz = java.util.concurrent.Executors.newFixedThreadPool(4)
        val gelecek = yollar.associateWith { y -> havuz.submit<String> { iste(y, 10_000) } }
        havuz.shutdown()
        fun istendi(y: String) = y in gelecek
        fun al(y: String): String = try { gelecek.getValue(y).get() }
            catch (e: java.util.concurrent.ExecutionException) { throw (e.cause as? Exception) ?: e }

        if (istendi("/portfoy")) try {
            val p = JSONObject(al("/portfoy"))
            p.dbl("baslangic")?.let { baslangic = it }
            val cash = p.dbl("cash"); val equity = p.dbl("equity"); val pnl = p.dbl("pnl")
            portfoyHazir = p.optBoolean("var", true) && cash != null && equity != null && pnl != null
            if (cash != null && equity != null && pnl != null) {
                nakit = cash; toplam = equity; kz = pnl
                if (p.isNull("baslangic")) baslangic = equity - pnl
            }
            val pos = p.getJSONArray("positions")
            pozisyonlar = (0 until pos.length()).map {
                val x = pos.getJSONObject(it)
                Pozisyon(x.str("token"), x.str("wallet"), x.optDouble("cost", 0.0), x.optDouble("qty", 0.0) * x.optDouble("last_price", 0.0),
                         x.str("durum").ifEmpty { "ACIK" }, x.dbl("opened_ts"), x.dbl("min_pct"), x.dbl("max_pct"),
                         x.str("ekosistem").ifEmpty { "solana" }, x.str("sembol"))
            }
        } catch (e: Exception) { eksik += "portföy"; portfoyHazir = false }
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
            takipHazir = tk.optBoolean("hazir", true)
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
        } catch (e: Exception) { eksik += "takip"; takipHazir = false }

        if (istendi("/gecmis")) try {
            val gj = JSONObject(al("/gecmis"))
            maxDusus = gj.dbl("max_dusus_pct"); zirvedenUzaklik = gj.dbl("zirveden_uzaklik_pct")
            val g = gj.getJSONArray("noktalar")
            gecmis = (0 until g.length()).map { val x = g.getJSONObject(it); Nokta2(x.optDouble("ts"), x.optDouble("deger")) }
        } catch (e: Exception) { eksik += "geçmiş" }

        if (istendi("/cuzdanlar")) try {
            val c = JSONObject(al("/cuzdanlar"))
            cuzdanOzet = c.optJSONObject("ozet") ?: JSONObject()
            val arr = c.getJSONArray("cuzdanlar")
            cuzdanlar = (0 until arr.length()).map {
                val x = arr.getJSONObject(it)
                CuzdanSatiri(x.str("wallet"), x.optBoolean("takipte"), x.str("durum"), x.str("karar"),
                    x.dbl("kazanma_orani"), x.dbl("kar_faktoru"), x.dbl("kaynak_kz"), x.dbl("ort_getiri"),
                    x.dbl("medyan_tutma_sn")?.toInt(), x.dbl("paper_kopyalanan")?.toInt(), x.dbl("paper_kapanan")?.toInt(),
                    x.dbl("paper_kz"), x.dbl("paper_acik")?.toInt(),
                    x.dbl("takip_tur")?.toInt(), x.dbl("takip_giris"), x.dbl("takip_cikis"), x.dbl("takip_kaynak"), x.dbl("takip_bizim"),
                    x.dbl("max_dusus_usd"), x.dbl("dusus_kazanc_orani"),
                    x.dbl("kalite_puani")?.toInt(), x.str("gerekce"), x.dbl("medyan_getiri"), x.dbl("son_yari_getiri"),
                    x.dbl("en_iyi_haric_usd"), x.str("egilim"), x.optInt("analiz_goruntu"))
            }
        } catch (e: Exception) { eksik += "cüzdanlar"; cuzdanOzet = JSONObject() }

        if (istendi("/asamalar")) try {
            val a = JSONObject(al("/asamalar"))
            asamaGuncelleme = a.str("guncelleme")
            val arr = a.getJSONArray("rows")
            asamalar = (0 until arr.length()).map {
                val x = arr.getJSONObject(it)
                Asama(x.str("kod"), x.str("ad"), x.str("durum"), x.optInt("yuzde"), x.str("yapilan"), x.str("eksik"))
            }
        } catch (e: Exception) { eksik += "yol haritası" }

        try {
            val k = JSONObject(al("/komuta"))
            check(k.optBoolean("uye", !kurucu) != kurucu)
            komuta = k
            komutaAlindi = System.currentTimeMillis() / 1000.0
        } catch (e: Exception) {
            eksik += "komuta"
            if ((e as? ApiHatasi)?.kod == 404) { komuta = null; komutaAlindi = 0.0 }
        }
        if (istendi("/rapor")) try { rapor = JSONObject(al("/rapor")) } catch (e: Exception) { eksik += "rapor" }
        if (istendi("/ayarlar")) try {
            ayarSinirlari = JSONObject(al("/ayarlar")).getJSONObject("sinirlar")
        } catch (e: Exception) { eksik += "risk sınırları"; ayarSinirlari = null }
        if (istendi("/saglik")) try { saglik = JSONObject(al("/saglik")) } catch (e: Exception) { eksik += "saglik" }
        if (istendi("/sistem")) try {
            yonetimSistem = JSONObject(al("/sistem"))
        } catch (e: Exception) { eksik += "sistem"; yonetimSistem = null }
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
