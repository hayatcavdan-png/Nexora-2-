package com.nexora.app

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest

/*
 * NEXORA 8 · taşınabilir model paketi "nexora-model/1" değerlendiricisi (backend/nexora/v8/model_paketi.py ile aynı matematik).
 * Saf Kotlin + org.json: pickle yok, kod yürütme yok, ağ yok. Yalnız P(yukarı) hesaplar; durum/onay ÜRETMEZ, emir AÇMAZ —
 * işlem izni sunucudaki durum makinesindedir (PAPER_APPROVED dışında hiçbir model işlem açamaz).
 *
 * Bütünlük: paketin gövde sha256'sı Python kanonik JSON'u üzerindendir ve sunucuda doğrulanır. Cihaz, sunucunun bildirdiği
 * DOSYA SHA-256'sını (ham baytlar) `beklenenSha` ile doğrular; tutmazsa yükleme reddedilir.
 * Güvenlik sınırları: ≤ 8 MB, ≤ 2000 ağaç, ≤ 400 000 düğüm; çocuk indeksleri ön-sıra (çocuk > ebeveyn) → döngü imkânsız.
 */
class NexoraModel private constructor(
    val profil: String,
    val mumDk: Int,
    val isinmaBar: Int,
    val ozellikSirasi: List<String>,
    val esik: Double,
    private val tur: String,
    private val xgb: Boolean,
    private val taban: Double,
    private val agaclar: List<Agac>,
    private val ort: DoubleArray, private val olcek: DoubleArray, private val w: DoubleArray, private val b: Double,
    private val platt: DoubleArray?,
) {
    private class Agac(val f: IntArray, val e: DoubleArray, val l: IntArray, val r: IntArray, val m: BooleanArray, val y: DoubleArray,
                       val le: Boolean)

    class GecersizPaket(neden: String) : IllegalArgumentException(neden)

    companion object {
        const val SURUM = "nexora-model/1"
        const val EN_BUYUK_BAYT = 8 * 1024 * 1024
        const val EN_COK_AGAC = 2000
        const val EN_COK_DUGUM = 400_000

        fun sha256(bayt: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bayt).joinToString("") { "%02x".format(it) }

        private fun ciftler(a: JSONArray): DoubleArray = DoubleArray(a.length()) { a.getDouble(it) }
        private fun tamlar(a: JSONArray): IntArray = IntArray(a.length()) { a.getInt(it) }

        /** Paketi doğrulayarak yükler. beklenenSha: sunucunun bildirdiği dosya SHA-256'sı (verilirse zorunlu eşleşme). */
        fun yukle(bayt: ByteArray, beklenenSha: String? = null): NexoraModel {
            if (bayt.size > EN_BUYUK_BAYT) throw GecersizPaket("paket boyut sınırını aşıyor")
            if (beklenenSha != null && !sha256(bayt).equals(beklenenSha, ignoreCase = true)) throw GecersizPaket("dosya SHA-256 tutmuyor")
            val p = JSONObject(String(bayt, Charsets.UTF_8))
            if (p.optString("surum") != SURUM) throw GecersizPaket("paket sürümü desteklenmiyor: ${p.optString("surum")}")
            val sira = p.getJSONArray("ozellik_sirasi").let { a -> List(a.length()) { a.getString(it) } }
            val n = sira.size
            val m = p.getJSONObject("model")
            val tur = m.getString("tur")
            val pl = p.optJSONObject("kalibrasyon")?.optJSONArray("platt")?.let { ciftler(it) }
            if (pl != null && pl.size != 2) throw GecersizPaket("platt iki katsayı olmalı")
            val bos = DoubleArray(0)
            return when (tur) {
                "lojistik" -> {
                    val ort = ciftler(m.getJSONArray("ort")); val olcek = ciftler(m.getJSONArray("olcek")); val w = ciftler(m.getJSONArray("w"))
                    if (ort.size != n || olcek.size != n || w.size != n) throw GecersizPaket("lojistik boyutu özellik sayısıyla uyuşmuyor")
                    if (olcek.any { it == 0.0 }) throw GecersizPaket("ölçek sıfır")
                    NexoraModel(p.optString("profil"), p.optInt("mum_dk"), p.optInt("isinma_bar"), sira, p.optDouble("esik", 0.0),
                                tur, false, 0.0, emptyList(), ort, olcek, w, m.getDouble("b"), pl)
                }
                "agac_toplami" -> {
                    val xgb = m.optString("kaynak") == "xgboost"
                    val ag = m.getJSONArray("agaclar")
                    if (ag.length() > EN_COK_AGAC) throw GecersizPaket("ağaç sınırı")
                    var dugum = 0
                    val liste = ArrayList<Agac>(ag.length())
                    for (i in 0 until ag.length()) {
                        val t = ag.getJSONObject(i)
                        val f = tamlar(t.getJSONArray("f")); val k = f.size; dugum += k
                        if (dugum > EN_COK_DUGUM) throw GecersizPaket("düğüm sınırı")
                        val e = ciftler(t.getJSONArray("e")); val l = tamlar(t.getJSONArray("l")); val r = tamlar(t.getJSONArray("r"))
                        val mm = tamlar(t.getJSONArray("m")); val y = ciftler(t.getJSONArray("y"))
                        if (k == 0 || listOf(e.size, l.size, r.size, mm.size, y.size).any { it != k }) throw GecersizPaket("ağaç dizileri uyuşmuyor")
                        val le = when (t.optString("kip")) { "le" -> true; "lt" -> false; else -> throw GecersizPaket("bilinmeyen kip") }
                        for (j in 0 until k) if (f[j] >= 0) {
                            if (f[j] >= n) throw GecersizPaket("özellik indeksi sınır dışı")
                            if (l[j] <= j || r[j] <= j || l[j] >= k || r[j] >= k) throw GecersizPaket("çocuk indeksi geçersiz")
                        }
                        // XGBoost eşik karşılaştırması float32'dir (Python: float(np.float32(v)))
                        val ee = if (le) e else DoubleArray(k) { e[it].toFloat().toDouble() }
                        liste.add(Agac(f, ee, l, r, BooleanArray(k) { mm[it] != 0 }, y, le))
                    }
                    NexoraModel(p.optString("profil"), p.optInt("mum_dk"), p.optInt("isinma_bar"), sira, p.optDouble("esik", 0.0),
                                tur, xgb, m.getDouble("taban"), liste, bos, bos, bos, 0.0, pl)
                }
                else -> throw GecersizPaket("model türü: $tur")
            }
        }
    }

    /** Ham marj (logit). x: ozellikSirasi sırasıyla; eksik değer Double.NaN. */
    fun marj(x: DoubleArray): Double {
        require(x.size == ozellikSirasi.size) { "özellik sayısı ${x.size} ≠ ${ozellikSirasi.size}" }
        if (tur == "lojistik") {
            var z = b
            for (i in x.indices) z += (x[i] - ort[i]) / olcek[i] * w[i]
            return z
        }
        val v = if (xgb) DoubleArray(x.size) { x[it].toFloat().toDouble() } else x
        var out = taban
        for (a in agaclar) {
            var n = 0
            while (a.f[n] >= 0) {
                val d = v[a.f[n]]
                n = if (d.isNaN()) (if (a.m[n]) a.l[n] else a.r[n])
                    else if (if (a.le) d <= a.e[n] else d < a.e[n]) a.l[n] else a.r[n]
            }
            out += a.y[n]
        }
        return out
    }

    /** P(yukarı); kalibrasyon varsa Platt (Python model_paketi.tahmin ile aynı kırpmalar). */
    fun tahmin(x: DoubleArray): Double {
        val z = marj(x).coerceIn(-30.0, 30.0)
        var p = 1.0 / (1.0 + Math.exp(-z))
        if (platt != null) {
            val c = p.coerceIn(1e-6, 1 - 1e-6)
            val s = Math.log(c / (1 - c))
            p = 1.0 / (1.0 + Math.exp(-(platt[0] * s + platt[1])))
        }
        return p
    }

    /** Isınma tamamlanmadan tahmin kullanılmaz (sunucu kuralıyla aynı). */
    fun isinmaTamam(yeterliBar: Int): Boolean = yeterliBar >= isinmaBar
}
