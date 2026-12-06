package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * 8.0 · İndikatör Havuzu (sahip isteği 05.12.2026: "tüm indikatörleri tek sisteme dahil et, her işlemde en az 10 indikatörün
 * verisini kullan; Scalping, BTC ve Hyperliquid'de kullan"). Veri: GET /havuz (yalnız kurucu; sunucu: nexora/havuz_ekran.ekran).
 * Bölümler: özet · laboratuvar hücreleri (durum, kümeler, eğitim/doğrulama/test) · canlı gölge ölçümü · kurallar · gösterge kartları.
 * Uygulama sayı uydurmaz: alan yoksa "—", yanıt yoksa "Veri alınamadı". BTC ve Hyperliquid'de havuz YALNIZ gölgede ölçülür.
 * 8.0.1 ("Havuzda en iyi 100 indikatör olsun"): 121 aday yalnız eğitim verisiyle sıralanır, ilk 100 havuzdadır (karne["secim"]);
 * kartlar bu sıraya göre dizilir, "Havuzda / Havuz dışı" süzgeci vardır.
 */

object HavuzFiltre {
    /** Gösterge kartı aile süzgeci ("" = tümü). */
    var aile by mutableStateOf("")
    var hepsi by mutableStateOf(false)
    /** "" = tümü, "ic" = havuzdakiler, "dis" = havuz dışında kalanlar. */
    var secim by mutableStateOf("")
}

/** Uygulama grubu → karnedeki grup kodu (Solana'da havuz yok). */
fun havuzGrupKodu(g: Grup): String? = when (g) { Grup.SCALP -> "scalping"; Grup.HL -> "hl"; Grup.BTC -> "btc"; else -> null }

private val AILE_KISA = mapOf("trend" to "Trend", "trend_guc" to "Trend gücü", "momentum" to "Momentum", "volatilite" to "Volatilite",
                              "hacim" to "Hacim", "deger" to "Değer bölgesi", "akis" to "Emir akışı",
                              "fiyat" to "Fiyat hareketi")

private fun durumRengi(d: String): Color = when (d) { "onay" -> Nx.Nane; "golge" -> Nx.Kehribar; "elendi" -> Nx.Kirmizi; "karantina" -> Nx.Kirmizi; else -> Nx.Soluk }
private fun durumKisa(d: String): String = when (d) { "onay" -> "Onaylı"; "golge" -> "Gölgede"; "elendi" -> "Elendi"; "karantina" -> "Karantina"; else -> d.ifEmpty { "—" } }

/** 8.0.2 profil durumu (kanıta bağlı; sunucu nexora/v8/profiller). APPROVED dışındaki hiçbir durum onay anlamına gelmez. */
private fun profilRengi(d: String): Color = when (d) {
    "APPROVED" -> Nx.Nane; "VALIDATED", "SHADOW" -> Nx.Kehribar; "RESEARCH" -> Nx.Gok
    "DATA_BLOCKED", "QUARANTINED", "REJECTED" -> Nx.Kirmizi; else -> Nx.Soluk }
private fun profilKisa(d: String): String = when (d) {
    "APPROVED" -> "Onaylı"; "VALIDATED" -> "Doğrulandı"; "SHADOW" -> "Gölge"; "RESEARCH" -> "Araştırma"; "DATA_BLOCKED" -> "Veri engeli"
    "QUARANTINED" -> "Karantina"; "REJECTED" -> "Reddedildi"; "MISSING" -> "Yok"; else -> d.ifEmpty { "—" } }

/** Bu APK'nın imzası (build.gradle.kts → BuildConfig.IMZA). Debug imzası üretim imzası gibi gösterilmez. */
private fun imzaMetni(): Pair<String, Color> = if (BuildConfig.IMZA == "uretim") "Üretim imzası" to Nx.Nane
    else "Debug imzası (test) — üretim imzası değil" to Nx.Kehribar

/** Getiri: işaretli yüzde, ondalık sayısı değişken (−0,0033%). */
private fun yzIsaret(x: Double?, o: Int = 4): String =
    if (x == null) "—" else (if (x >= 0) "+" else "−") + String.format(V6_TR, "%.${o}f", kotlin.math.abs(x)) + "%"
private fun agirlikBicim(w: Double?): String = if (w == null) "—" else (if (w >= 0) "+" else "−") + String.format(V6_TR, "%.3f", kotlin.math.abs(w))
private fun pBicim(p: Double?): String = when { p == null -> "—"; p >= 0.999 -> "1"; p < 0.001 -> "< 0,001"; else -> String.format(V6_TR, "%.3f", p) }
private fun yonAdi(y: Int?): Pair<String, Color> = when { y == null -> "Karar yok" to Nx.Soluk; y > 0 -> "YUKARI" to Nx.Nane
                                                          y < 0 -> "AŞAĞI" to Nx.Kirmizi; else -> "NAKİT" to Nx.Soluk }

@Composable
private fun HavuzEtiket(metin: String, renk: Color, dolu: Boolean = false) = SmEtiket(metin, renk, dolu)

/**
 * İndikatör Havuzu bölümleri. d: /havuz yanıtı. grup: "scalping" / "hl" / "btc" ise yalnız o grubun hücreleri, canlı ölçümü ve
 * gösterge sonuçları gösterilir (grup sekmesi); null ise tam ekran. tumHavuz: grup sekmesinden tam ekrana geçiş.
 */
fun LazyListScope.indikatorHavuzu(d: UcDurum, grup: String? = null, tumHavuz: (() -> Unit)? = null) {
    val x = d.veri
    item(key = "ih_durum") { VeriDurumu(d.ts, d.hata) { d.yenile() } }
    if (x == null) {
        item(key = "ih_yuk") {
            CamKart {
                if (d.hata == null) Iskelet(satir = 5)
                else {
                    Text("Veri alınamadı.", color = Nx.Soluk, fontSize = 13.sp)
                    Text("Sunucu 8.0'a güncellenmediyse /havuz uç noktası yoktur.", color = Nx.Soluk, fontSize = 12.sp)
                }
            }
        }
        return
    }
    item(key = "ih_ozet") { HavuzOzeti(x, grup) }   // grup sekmesinde sayaçlar yalnız o grubun hücreleri
    x.optJSONObject("v8")?.takeIf { it.optBoolean("var") }?.let { v8 -> item(key = "ih_v8") { ProfilKarti(v8, grup) } }
    x.optJSONObject("v8")?.optJSONObject("motor27")?.takeIf { it.optBoolean("var") }?.let { m -> item(key = "ih_m27") { Motor27Karti(m, grup) } }
    if (!x.optBoolean("karne_var")) item(key = "ih_karne_yok") {
        CamKart(vurgu = Nx.Kehribar) {
            KartBasligi(Ik.UYARI, "Laboratuvar karnesi yok", "Havuz kararı karne olmadan verilmez", Nx.Kehribar)
            Text("Sunucuda nexora/veri/havuz_karne.json bulunamadı. Karne havuz_lab.py ile üretilir; o zamana kadar hiçbir grupta havuz kararı yoktur.",
                 color = Nx.Soluk, fontSize = 12.sp)
        }
    }
    val gruplar = x.optJSONArray("gruplar").nesneler().filter { grup == null || it.str("kod") == grup }
    for (G in gruplar) {
        val kod = G.str("kod")
        item(key = "ih_g_$kod") { BolumBasligi(G.str("ad").ifEmpty { "—" }, G.str("aciklama").ifEmpty { null }, Grup.bul(grupUygulamaKodu(kod))?.r1 ?: Nx.Lila) }
        val hs = G.optJSONArray("hucreler").nesneler()
        if (hs.isEmpty()) item(key = "ih_g0_$kod") { Text("Bu grupta laboratuvar hücresi yok.", color = Nx.Soluk, fontSize = 13.sp) }
        hs.forEach { h -> item(key = "ih_h_${kod}_${h.optInt("tf")}") { HucreKarti(h, G.str("olcut")) } }
    }
    item(key = "ih_canli") { CanliGolgeKarti(x.optJSONObject("canli"), grup, gruplar) }
    if (grup == null) item(key = "ih_kural") { KurallarKarti(x) }
    gostergeKartlari(x, grup)
    if (tumHavuz != null) item(key = "ih_tum") { NeonDugme("Tüm İndikatör Havuzu ›", Nx.Lila, Modifier.fillMaxWidth(), Ik.KATMAN, tikla = tumHavuz) }
}

private fun grupUygulamaKodu(kod: String): String = when (kod) { "scalping" -> "scalp"; else -> kod }

/** 8.0.2: 27 uzman profil (HL / BTC / Scalping × 1–240 dk). Durum sunucudan gelir; uygulama durum üretmez ve yükseltmez. */
@Composable
private fun ProfilKarti(v8: JSONObject, grup: String?) {
    val ps = v8.optJSONArray("profiller").nesneler().filter { grup == null || it.str("grup") == grup }
    val sayac = v8.optJSONObject("sayac")
    val (imza, imzaRenk) = imzaMetni()
    CamKart(vurgu = Nx.Gok) {
        KartBasligi(Ik.KATMAN, "Uzman profiller (8.0.2)", "Kanıta bağlı durum · otomatik PAPER yok · terfi manuel onay ister", Nx.MorAcik) {
            HavuzEtiket("${v8.tam("onayli") ?: 0} onaylı", if ((v8.tam("onayli") ?: 0) > 0) Nx.Nane else Nx.Soluk)
        }
        if (grup == null && sayac != null) Text(
            sayac.keys().asSequence().filter { (sayac.tam(it) ?: 0) > 0 }.joinToString(" · ") { "${profilKisa(it)} ${sayac.tam(it)}" },
            color = Nx.Metin, fontSize = 12.sp)
        Column(Modifier.horizontalScroll(rememberScrollState())) {
            for (p in ps) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
                              modifier = Modifier.padding(vertical = 2.dp)) {
                Text(p.str("id"), color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(64.dp))
                HavuzEtiket(profilKisa(p.str("durum")), profilRengi(p.str("durum")), dolu = p.str("durum") == "APPROVED")
                Text(p.str("neden").ifEmpty { "—" }, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                     modifier = Modifier.width(360.dp))
            }
        }
        Text("Karne formülü ${v8.str("karne_formul").ifEmpty { "—" }} · uygulama: $imza", color = imzaRenk, fontSize = 11.sp)
        EgitimBolumu(v8, ps.map { it.str("id") }.toSet())
    }
}

/** Kapanış: eğitim / parametre / model durumu / gerçek ajan işleri / risk. Sunucu yalnız çevrimdışı Master AI çıktısını okur;
 *  çıktı yoksa "bekliyor" gösterilir. Sentetik veya kullanılmış dış blok sonucu performans kanıtı olarak sunulmaz. */
@Composable
private fun EgitimBolumu(v8: JSONObject, idler: Set<String>) {
    val e = v8.optJSONObject("egitim")
    if (e == null || !e.optBoolean("var")) {
        Text("Eğitim: bekliyor — ${e?.str("neden") ?: "Master AI çıktısı yok"}", color = Nx.Soluk, fontSize = 11.sp)
    } else {
        val pr = e.optJSONObject("profiller")
        Column(Modifier.horizontalScroll(rememberScrollState())) {
            for ((id, x) in idler.sorted().mapNotNull { i -> pr?.optJSONObject(i)?.let { i to it } }) {
                val prm = x.optJSONArray("parametre").nesneler().joinToString(" · ") { p ->
                    p.str("kod") + " " + (p.optJSONObject("p")?.let { o -> o.keys().asSequence().joinToString(",") { k -> "$k=${o.opt(k)}" } } ?: "") }
                val dis = x.optJSONObject("dis")
                Text("$id · ${x.str("durum")} · model ${x.str("model_hash").ifEmpty { "—" }} · aile ${x.tam("aile") ?: 0} · " +
                     "deneme ${x.tam("deneme") ?: 0} · dış n ${dis?.tam("n") ?: 0} (kabul ${if (dis?.optBoolean("kabul_bagimli") == true) "var" else "yok"})",
                     color = Nx.Metin, fontSize = 11.sp, maxLines = 1)
                if (prm.isNotEmpty()) Text("   $prm", color = Nx.Soluk, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                           modifier = Modifier.width(520.dp))
            }
        }
        val isler = e.optJSONArray("isler").nesneler()
        Text("Ajan işleri (son ${isler.size}): " + isler.take(4).joinToString(" · ") { "${it.str("profil")} ${it.str("durum")}" },
             color = Nx.Soluk, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
    v8.optJSONObject("risk")?.let { r ->
        val s = r.optJSONObject("sinir")
        Text("Risk: işlem %${pct(s?.optDouble("islem_pct"))} · grup %${pct(s?.optDouble("grup_pct"))} · toplam %${pct(s?.optDouble("toplam_pct"))}" +
             " · PAPER izni ${if (r.optBoolean("paper_izni")) "var" else "yok"} · ortak atomik portföy kapısı",
             color = Nx.Kehribar, fontSize = 11.sp)
    }
}

private fun pct(x: Double?): String = if (x == null || x.isNaN()) "—" else String.format(java.util.Locale.ROOT, "%.1f", 100 * x)

@Composable
private fun HavuzOzeti(x: JSONObject, grup: String?) {
    val s = if (grup == null) x.optJSONObject("hucre_sayac") else JSONObject().also { o ->
        val hs = x.optJSONArray("gruplar").nesneler().filter { it.str("kod") == grup }.flatMap { it.optJSONArray("hucreler").nesneler() }
        for (d in listOf("onay", "golge", "elendi")) o.put(d, hs.count { it.str("durum") == d })
    }
    CamKart(vurgu = Nx.Lila, vurgu2 = Nx.Gok) {
        KartBasligi(Ik.KATMAN, "İndikatör Havuzu", "Sürüm ${x.str("surum").ifEmpty { "—" }} · ${x.str("mod").ifEmpty { "PAPER" }} · gerçek emir yok", Nx.MorAcik) {
            HavuzEtiket(if (grup == null) "Tüm gruplar" else when (grup) { "scalping" -> "Scalping"; "hl" -> "Hyperliquid"; "btc" -> "BTC"; else -> grup }, Nx.Gok)
        }
        val secilen = x.tam("secilen_sayisi"); val aday = x.tam("aday_sayisi") ?: x.tam("yon_oyu")
        KutuIzgara(listOf(
            Triple("Havuzda", secilen?.toString() ?: "—", if (secilen != null) Nx.Nane else Nx.Metin),
            Triple("Aday gösterge", aday?.toString() ?: "—", Nx.Metin),
            Triple("Kararda en az", x.tam("en_az_gosterge")?.let { "$it gösterge" } ?: "—", Nx.Gok),
            Triple("Onaylı hücre", s?.tam("onay")?.toString() ?: "—", if ((s?.tam("onay") ?: 0) > 0) Nx.Nane else Nx.Metin),
            Triple("Gölgede", s?.tam("golge")?.toString() ?: "—", Nx.Kehribar),
            Triple("Elenen hücre", s?.tam("elendi")?.toString() ?: "—", Nx.Kirmizi)))
        Text("Karne: ${x.str("karne_uretim").ifEmpty { "—" }} · " +
             (if (secilen != null) "$aday aday yalnız eğitim verisiyle sıralandı; en iyi $secilen tanesi havuzda (doğrulama ve test seçime girmedi). "
              else "Karnede havuz seçimi yok; sıra gösterilmez. ") +
             "Aynı bilgiyi veren göstergeler tek küme oyu kullanır; tek başına bilgi taşımayanlar elenir.",
             color = Nx.Soluk, fontSize = 11.5.sp)
    }
}

@Composable
private fun HucreKarti(h: JSONObject, olcut: String) {
    val durum = h.str("durum")
    val ikili = olcut == "ikili"
    val e = h.optJSONObject("egitim"); val dg = h.optJSONObject("dogrulama"); val t = h.optJSONObject("test")
    fun deger(o: JSONObject?): String = if (o == null) "—" else if (ikili) yz1(o.dbl("oran"), 2) else yzIsaret(o.dbl("ort"))
    fun altSatir(o: JSONObject?): String = if (o == null) "" else if (ikili) "n ${binlikTr(o.tam("n"))}" else
        "poz. ${binlikTr(o.tam("n"))}/${binlikTr(o.tam("donem"))}\nisabet ${yz1(o.dbl("isabet"), 1)}"
    CamKart(vurgu = durumRengi(durum)) {
        KartBasligi(null, h.str("ad").ifEmpty { "—" }, h.str("neden").ifEmpty { null }, durumRengi(durum)) {
            HavuzEtiket(durumKisa(durum), durumRengi(durum), dolu = durum == "onay")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for ((ad, o) in listOf("Eğitim" to e, "Doğrulama" to dg, "Test" to t)) {
                Column(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(Color(0x66080F24)).padding(8.dp)) {
                    Text(ad, color = Nx.Soluk, fontSize = 10.5.sp, maxLines = 1)
                    val v = if (ikili) o?.dbl("oran") else o?.dbl("ort")
                    val renk = when { v == null -> Nx.Soluk; ikili -> if (v > 54.05) Nx.Nane else Nx.Kirmizi; else -> v6Renk(v) }
                    Text(deger(o), color = renk, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                    Text(altSatir(o), color = Nx.Soluk, fontSize = 10.sp, maxLines = 2, lineHeight = 12.sp)
                }
            }
        }
        KutuIzgara(listOf(
            Triple("Test alt sınır", if (ikili) yz1(t?.dbl("ci_alt"), 2) else yzIsaret(t?.dbl("alt")),
                   if ((if (ikili) (t?.dbl("ci_alt") ?: 0.0) > 54.05 else (t?.dbl("alt") ?: -1.0) > 0)) Nx.Nane else Nx.Kirmizi),
            Triple("Holm p", pBicim(dg?.dbl("p_holm")), if ((dg?.dbl("p_holm") ?: 1.0) < 0.05) Nx.Nane else Nx.Metin),
            Triple("Olumlu test ayı", h.str("aylik_olumlu").ifEmpty { "—" }, Nx.Metin),
            Triple("Okunan ort/min", "${sayiTr(h.dbl("okunan_ort"), 1)} / ${h.tam("okunan_min") ?: "—"}", Nx.Gok),
            Triple("Olasılık eşiği", sayiTr(h.dbl("esik"), 3), Nx.Metin),
            Triple("Elenen gösterge", h.tam("elenen")?.toString() ?: "—", Nx.Metin)), sutun = 3)
        if (ikili) Text("Başa baş %54,05 (ödeme 0,85). Onay için testte Wilson alt sınırı bunun üstünde olmalı.", color = Nx.Soluk, fontSize = 11.sp)
        else Text("Dönem başı net getiri: pozisyon (uzun / kısa / nakit) bir vade tutulur, maliyet pozisyon değişince kesilir.", color = Nx.Soluk, fontSize = 11.sp)
        val kumeler = h.optJSONArray("kumeler").nesneler()
        if (kumeler.isNotEmpty()) {
            Text("Kümeler · ${kumeler.size} oy (ağırlık büyükten küçüğe; eksi = ters yön)", color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
            kumeler.take(6).forEach { k ->
                val w = k.dbl("agirlik")
                val uyeler = k.optJSONArray("uyeler")?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(uyeler.firstOrNull() ?: k.str("ad"), color = Nx.Metin, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        if (uyeler.size > 1) Text("+${uyeler.size - 1}: " + uyeler.drop(1).joinToString(", "), color = Nx.Soluk, fontSize = 10.5.sp,
                                                  maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    Spacer(Modifier.width(8.dp))
                    Text(agirlikBicim(w), color = if ((w ?: 0.0) >= 0) Nx.Nane else Nx.Kehribar, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                }
            }
            if (kumeler.size > 6) Text("+${kumeler.size - 6} küme daha (ağırlığı küçük)", color = Nx.Soluk, fontSize = 11.sp)
        }
        val dn = h.optJSONObject("donem")
        if (dn != null) {
            fun ar(k: String) = dn.optJSONArray(k)?.let { "${it.optString(0)} → ${it.optString(1)}" } ?: "—"
            Text("Eğitim ${ar("egitim")} · Doğrulama ${ar("dogrulama")} · Test ${ar("test")}", color = Nx.Soluk, fontSize = 10.5.sp)
        }
    }
}

@Composable
private fun CanliGolgeKarti(c: JSONObject?, grup: String?, gruplar: List<JSONObject>) {
    fun hucreDurum(g: String, tf: Int): String = gruplar.firstOrNull { it.str("kod") == g }?.optJSONArray("hucreler").nesneler()
        .firstOrNull { it.optInt("tf") == tf }?.str("durum") ?: ""
    CamKart(vurgu = Nx.Gok) {
        KartBasligi(Ik.NABIZ, "Canlı gölge ölçümü", "Sanal ölçüm · işlem açılmaz · BTC ve Hyperliquid kararları değişmez", Nx.Gok)
        if (c == null) { Text("Veri alınamadı.", color = Nx.Soluk, fontSize = 12.5.sp); return@CamKart }
        if (grup == null || grup == "scalping") {
            Text("Scalping · havuz stratejisi", color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
            val sc = c.optJSONArray("scalping").nesneler()
            if (c.isNull("scalping") || !c.has("scalping")) Text("Ölçüm yok: Master Robot henüz havuz stratejisini kaydetmedi (sunucu 8.0 güncellemesi gerekir).",
                                                                  color = Nx.Soluk, fontSize = 12.sp)
            else if (sc.isEmpty()) Text("Henüz sonuçlanan havuz işlemi yok.", color = Nx.Soluk, fontSize = 12.sp)
            sc.forEach { r ->
                val n = r.tam("n") ?: 0
                DegerSatiri("${r.str("ad")} · ${binlikTr(n)} gölge işlem", if (n == 0) "—" else yz1(r.dbl("oran"), 1) + " kazanma",
                            if ((r.dbl("oran") ?: 0.0) > 54.05) Nx.Nane else Nx.Metin, Ik.HEDEF)
                Cubuk((n.coerceAtMost(100)).toDouble(), renk = Nx.Gok)
                Text(if (n >= 100) "100 işlemlik teyit eşiğine ulaştı; aktif PAPER için laboratuvar onayı da gerekir." else "Teyit için ${100 - n} işlem daha",
                     color = Nx.Soluk, fontSize = 10.5.sp)
            }
        }
        if (grup == null || grup == "btc" || grup == "hl") {
            if (!c.optBoolean("servis_var")) Text("Havuz gölge servisi (nexora-havuz) henüz çalışmadı: BTC ve Hyperliquid ölçümü sunucuya dağıtımdan sonra başlar.",
                                                   color = Nx.Kehribar, fontSize = 12.sp)
            else Text("Servis nabzı: ${v6Once(c.dbl("nabiz"))}" + (c.optJSONObject("son_hata")?.let { " · son hata (${it.str("grup")}): ${it.str("hata")}" } ?: ""),
                      color = if ((c.dbl("veri_yasi_sn") ?: 0.0) > 1200) Nx.Kehribar else Nx.Soluk, fontSize = 11.5.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
        }
        if (grup == null || grup == "btc") {
            Text("BTC · havuz kararı (kapanmış mumla)", color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
            val bl = c.optJSONArray("btc").nesneler()
            if (bl.isEmpty()) Text("Henüz ölçüm yok.", color = Nx.Soluk, fontSize = 12.sp)
            bl.forEach { b ->
                val son = b.optJSONObject("son"); val (yon, yr) = yonAdi(son?.let { if (it.isNull("yon")) null else it.optInt("yon") })
                val tf = b.optInt("tf")
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(if (tf >= 86400) "Günlük" else "4 saat", color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
                    if (hucreDurum("btc", tf) == "elendi") HavuzEtiket("laboratuvarda elendi · yalnız ölçüm", Nx.Kirmizi)
                }
                KutuIzgara(listOf(
                    Triple("Son karar", yon, yr),
                    Triple("Okunan", son?.tam("okunan")?.toString() ?: "—", Nx.Gok),
                    Triple("Oy ↑ / ↓ / =", if (son == null) "—" else "${son.optInt("yukari")} / ${son.optInt("asagi")} / ${son.optInt("notr")}", Nx.Metin),
                    Triple("Kapanan karar", binlikTr(b.tam("karar")), Nx.Metin),
                    Triple("İsabet", yz1(b.dbl("isabet"), 1), Nx.Metin),
                    Triple("Net toplam", yzIsaret(b.dbl("net_toplam"), 2), v6Renk(b.dbl("net_toplam")))))
            }
        }
        if (grup == null || grup == "hl") {
            Text("Hyperliquid · kopya süzgeci ölçümü", color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
            val hl = c.optJSONObject("hl")
            if (hl == null) Text("Henüz ölçüm yok.", color = Nx.Soluk, fontSize = 12.sp)
            else {
                val dl = hl.optJSONObject("dilim")
                fun dilim(k: String): String = dl?.optJSONObject(k)?.let { "${binlikTr(it.tam("n"))} · ${yzIsaret(it.dbl("ort"), 3)}" } ?: "—"
                KutuIzgara(listOf(
                    Triple("Kopya sinyali", binlikTr(hl.tam("sinyal")), Nx.Metin),
                    Triple("Kapanan", binlikTr(hl.tam("kapanan")), Nx.Metin),
                    Triple("Geriye dönük", binlikTr(hl.tam("geriye_donuk")), Nx.Soluk),
                    Triple("Havuzla aynı", dilim("ayni"), Nx.Nane),
                    Triple("Havuza ters", dilim("ters"), Nx.Kirmizi),
                    Triple("Havuz nötr", dilim("notr"), Nx.Soluk)))
                val il = hl.optJSONObject("ileri"); val ild = il?.optJSONObject("dilim")
                if (il != null) {
                    fun idilim(k: String): String = ild?.optJSONObject(k)?.let { "${binlikTr(it.tam("n"))} · ${yzIsaret(it.dbl("ort"), 3)}" } ?: "—"
                    Text("Canlı (ileri) kayıtlar · hüküm yalnız bunlarla", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    KutuIzgara(listOf(
                        Triple("İleri kapanan", binlikTr(il.tam("kapanan")), Nx.Metin),
                        Triple("Aynı (ileri)", idilim("ayni"), Nx.Nane),
                        Triple("Ters (ileri)", idilim("ters"), Nx.Kirmizi)))
                }
                val nn = hl.optJSONObject("notr_neden")
                if (nn != null && nn.length() > 0) {
                    val ad = mapOf("isinma" to "ısınma", "model_yok" to "model yok", "eksik_veri" to "eksik veri", "aile_yetersiz" to "aile yetersiz",
                        "celiskili" to "çelişkili", "dusuk_guven" to "düşük güven", "kayitsiz_eski_satir" to "eski satır (neden kaydı yok)")
                    val metin = nn.keys().asSequence().map { k -> "${ad[k] ?: k} ${binlikTr(nn.tam(k))}" }.joinToString(" · ")
                    Text("Nötr nedenleri: $metin", color = Nx.Soluk, fontSize = 11.sp)
                }
                Text("Getiri: ${hl.str("getiri_turu").ifEmpty { "kapanan sinyal başına ortalama %" }}", color = Nx.Soluk, fontSize = 10.5.sp)
                Text("Hüküm: ${hl.str("hukum").ifEmpty { "—" }} · Welch p ${pBicim(hl.dbl("p"))}", color = Nx.Metin, fontSize = 12.sp)
                Text("Geriye dönük satırlar, servis ilk açıldığında son 45 günün kopya işlemleri için yalnız işlemden önce kapanmış mumlarla hesaplanır.",
                     color = Nx.Soluk, fontSize = 10.5.sp)
            }
        }
    }
}

@Composable
private fun KurallarKarti(x: JSONObject) {
    val k = x.optJSONArray("kurallar")?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()
    CamKart {
        KartBasligi(Ik.KALKAN, "Havuz kuralları", "Kâr garantisi yoktur; geçmiş sonuç geleceği göstermez", Nx.Nane)
        if (k.isEmpty()) Text("—", color = Nx.Soluk)
        k.forEach { Text("• $it", color = Nx.Soluk, fontSize = 12.sp, lineHeight = 16.sp) }
    }
}

private fun LazyListScope.gostergeKartlari(x: JSONObject, grup: String?) {
    // eğitim sırası olanlar önce (1 = en iyi); yön oyu vermeyenler (ADX, ATR, emir defteri) sonda
    val kartlar = x.optJSONArray("kartlar").nesneler().sortedBy { it.tam("sira") ?: Int.MAX_VALUE }
    val secimVar = kartlar.any { it.has("havuzda") && !it.isNull("havuzda") }
    val icte = kartlar.count { it.optBoolean("havuzda") }
    item(key = "ih_kart_bas") {
        BolumBasligi("Gösterge kartları", if (secimVar) "${kartlar.size} gösterge · $icte havuzda · eğitim sırasına göre"
                     else "${kartlar.size} gösterge · laboratuvar sonucu, küme ve ağırlık", Nx.Gok)
    }
    if (kartlar.isEmpty()) { item(key = "ih_kart0") { Text("—", color = Nx.Soluk) }; return }
    item(key = "ih_aile") {
        val aileler = kartlar.map { it.str("aile") }.distinct()
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            if (secimVar) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                V6Cip("Hepsi", Nx.Nane, dolu = HavuzFiltre.secim == "") { HavuzFiltre.secim = "" }
                V6Cip("Havuzda ($icte)", Nx.Nane, dolu = HavuzFiltre.secim == "ic") { HavuzFiltre.secim = "ic" }
                V6Cip("Havuz dışı (${kartlar.count { it.has("havuzda") && !it.isNull("havuzda") && !it.optBoolean("havuzda") }})", Nx.Nane,
                      dolu = HavuzFiltre.secim == "dis") { HavuzFiltre.secim = "dis" }
            }
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                V6Cip("Tümü", Nx.Gok, dolu = HavuzFiltre.aile == "") { HavuzFiltre.aile = "" }
                aileler.forEach { a -> V6Cip(AILE_KISA[a] ?: a, Nx.Gok, dolu = HavuzFiltre.aile == a) { HavuzFiltre.aile = a } }
            }
        }
    }
    val suz = kartlar.filter { (HavuzFiltre.aile == "" || it.str("aile") == HavuzFiltre.aile) &&
        when (HavuzFiltre.secim) { "ic" -> it.optBoolean("havuzda"); "dis" -> it.has("havuzda") && !it.isNull("havuzda") && !it.optBoolean("havuzda"); else -> true } }
    val goster = if (HavuzFiltre.hepsi || HavuzFiltre.aile != "") suz else suz.take(10)
    goster.forEach { k -> item(key = "ih_k_${k.str("kod")}") { GostergeKarti(k, grup) } }
    if (goster.size < suz.size) item(key = "ih_k_hepsi") {
        NeonDugme("Tüm göstergeleri göster (${suz.size})", Nx.Gok, Modifier.fillMaxWidth()) { HavuzFiltre.hepsi = true }
    }
}

@Composable
private fun GostergeKarti(k: JSONObject, grup: String?) {
    val rol = k.str("rol")
    val lab = k.optJSONArray("lab").nesneler().filter { grup == null || it.str("grup_kod") == grup }
    CamKart(ic = 12.dp, aralik = 6.dp) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(k.str("ad").ifEmpty { k.str("kod") }, color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 2,
                 overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            Spacer(Modifier.width(6.dp))
            val sira = k.tam("sira")
            when {
                rol == "yon" && k.has("havuzda") && !k.isNull("havuzda") ->
                    if (k.optBoolean("havuzda")) HavuzEtiket("Havuzda · #${sira ?: "—"}", Nx.Nane, dolu = true)
                    else if (k.str("kopya").isNotEmpty()) HavuzEtiket("Kopya · #${sira ?: "—"}", Nx.Kehribar)
                    else HavuzEtiket("Havuz dışı · #${sira ?: "—"}", Nx.Soluk)
                else -> HavuzEtiket(when (rol) { "yon" -> "Yön oyu"; "kalite" -> "Kalite"; "canli" -> "Yalnız canlı"; else -> rol }, if (rol == "yon") Nx.Gok else Nx.Soluk)
            }
        }
        Text("${AILE_KISA[k.str("aile")] ?: k.str("aile_ad")} · ${k.str("veri")} · ${k.str("kaynak")}", color = Nx.Soluk, fontSize = 11.sp, maxLines = 1,
             overflow = TextOverflow.Ellipsis)
        Text("Oy kuralı: ${k.str("oy_kurali").ifEmpty { "—" }}", color = Nx.Metin, fontSize = 12.sp, lineHeight = 15.sp)
        Text("Yeniden çizim: ${k.str("yeniden_cizim").ifEmpty { "—" }}", color = Nx.Soluk, fontSize = 11.sp)
        k.dbl("puan")?.let { Text("Eğitim sırası #${k.tam("sira") ?: "—"} · bilgi puanı ${String.format(V6_TR, "%.1f", it)} / 100", color = Nx.Soluk, fontSize = 11.sp) }
        if (lab.isEmpty()) Text(when {
            rol != "yon" -> "Yön oyu vermez; laboratuvarda oylanmaz."
            k.str("kopya").isNotEmpty() -> "Havuza girmedi: eğitimde ${k.str("kopya_ad").ifEmpty { k.str("kopya") }} ile oyu " +
                (k.dbl("kopya_pct")?.let { "%" + String.format(V6_TR, "%.1f", it) + " " } ?: "") + "aynı (kopya); havuzda o var."
            k.has("havuzda") && !k.isNull("havuzda") && !k.optBoolean("havuzda") -> "Havuza girmedi (eğitim sırası ilk 100'ün dışında); modelde kullanılmaz."
            else -> "Laboratuvar sonucu yok."
        }, color = Nx.Soluk, fontSize = 11.5.sp)
        lab.forEach { r ->
            val el = r.optBoolean("elendi")
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Color(0x66080F24)).padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    val hd = r.str("hucre_durum")
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("${r.str("grup")} · ${r.str("vade")}", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                        if (hd.isNotEmpty()) Text("hücre: " + durumKisa(hd).lowercase(V6_TR), color = durumRengi(hd), fontSize = 10.sp, maxLines = 1)
                    }
                    Text(if (el) (r.str("neden").ifEmpty { "elendi" })
                         else "küme: ${r.str("kume").ifEmpty { "—" }}", color = Nx.Soluk, fontSize = 10.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Spacer(Modifier.width(6.dp))
                Column(horizontalAlignment = Alignment.End) {
                    Text("isabet " + yz1(r.dbl("isabet"), 1), color = Nx.Metin, fontSize = 11.5.sp, maxLines = 1)
                    if (el) Text("Elendi", color = Nx.Kirmizi, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    else {
                        val w = r.dbl("agirlik")
                        Text(agirlikBicim(w) + if ((w ?: 0.0) < 0) " · ters" else "", color = if ((w ?: 0.0) >= 0) Nx.Nane else Nx.Kehribar, fontSize = 11.sp,
                             fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}

/** Operasyon merkezinden İndikatör Havuzu'na geçiş kartı. Sayı göstermez (veri bu ekranda yüklenmez). */
@Composable
fun HavuzKisayolu(ac: () -> Unit) {
    CamKart(vurgu = Nx.Gok, vurgu2 = Nx.Lila) {
        KartBasligi(Ik.KATMAN, "İndikatör Havuzu", "En iyi 100 gösterge tek havuzda · her kararda en az 10 gösterge", Nx.Gok)
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            V6Cip("Scalping", Grup.SCALP.r1, tikla = ac); V6Cip("BTC · gölge", Grup.BTC.r1, tikla = ac); V6Cip("Hyperliquid · gölge", Grup.HL.r1, tikla = ac)
        }
        NeonDugme("Havuzu aç ›", Nx.Gok, Modifier.fillMaxWidth(), Ik.KATMAN, tikla = ac)
    }
}
