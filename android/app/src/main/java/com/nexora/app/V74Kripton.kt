package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
 * 7.4 · Kripton Gezegeni İndikatör Zekâsı (sahip isteği "NEXORA 7.2 — KRIPTON INDICATOR INTELLIGENCE", 04.12.2026).
 * Veri: GET /grup?kod=scalp → scalp.kripton (sunucu: nexora/scalp_ekran.kripton). Kaynak: kanalın herkese açık video sayfaları ve
 * TradingView'ın herkese açık gösterge sayfaları; ücretli/VIP içerik ve kapalı kod kullanılmadı. Uygulama sayı uydurmaz: alan yoksa "—".
 * Bölümler: katalog · gösterge kaynakları · video stratejileri (1/3/5 dk karne + ters sinyale kadar tut) · tek gösterge eleme ·
 * robotun geliştirdiği kombinasyonlar · kanal iddiası sınaması · yeniden çizim (repaint) denetimi.
 */

/** Büyük yüzde (binlik ayraçlı, işaretli): −%10.399 */
private fun yzBuyuk(x: Double?): String = if (x == null) "—" else (if (x >= 0) "+" else "−") + "%" + String.format(V6_TR, "%,.0f", kotlin.math.abs(x))
private fun oranRenk(oran: Double?, be: Double?): Color = when {
    oran == null || be == null -> Nx.Metin; oran > be -> Nx.Nane; oran < 50 -> Nx.Kirmizi; else -> Nx.Metin }

private val DURUM_RENK = mapOf("eklendi" to Nx.Nane, "mevcut" to Nx.Gok, "eşdeğer" to Nx.Gok, "eklenmedi" to Nx.Kehribar,
                               "elendi" to Nx.Kirmizi, "erişilmedi" to Nx.Soluk, "bulunamadı" to Nx.Soluk)

/** NATIVE V2: Kripton karar sekmelerinden çıkar; yalnız kurucuya "Ayarlar"dan önce "Kripton Arşivi" olarak eklenir. */
fun kriptonArsivSekmesi(l: List<Pair<String, String>>, kurucu: Boolean): List<Pair<String, String>> {
    val ana = l.filter { it.first != "kripton" }
    if (!kurucu) return ana
    val i = ana.indexOfFirst { it.first == "ayar" }.let { if (it < 0) ana.size else it }
    return ana.take(i) + ("kripton" to "Kripton Arşivi") + ana.drop(i)
}

/** NATIVE V2: Kripton isteğe bağlı araştırma arşivi (kurucu). d: /kripton-arsiv yanıtı; yoksa ana ekran özeti (x.scalp.kripton) gösterilir. */
fun LazyListScope.masterKriptonArsiv(d: UcDurum?, x: JSONObject) {
    val s = x.optJSONObject("scalp") ?: JSONObject()
    val adlar = s.optJSONObject("gostergeler")?.optJSONArray("kutuphane").nesneler().associate { it.str("kod") to it.str("ad") }
    if (d != null) item(key = "kra_durum") { VeriDurumu(d.ts, d.hata) { d.yenile() } }
    val a = d?.veri
    masterKripton(if (a?.optJSONObject("kripton") != null) a else s, adlar)
}

fun LazyListScope.masterKripton(s: JSONObject, adlar: Map<String, String>) {
    val k = s.optJSONObject("kripton")
    if (k == null) {
        item(key = "kr_yok") {
            CamKart(vurgu = Nx.Kehribar) {
                KartBasligi(Ik.SUNUCU, "Sunucu 7.4'e güncellenmedi", "Kripton indikatör verisi bekleniyor", Nx.Kehribar)
                Text("Bu sekme sunucu 7.4'e güncellendikten sonra dolar.", color = Nx.Soluk, fontSize = 12.5.sp)
            }
        }
        return
    }
    if (k.optString("durum") == "PASIF_ARSIV") {   // NATIVE V1: Kripton karardan çıkarıldı; arşiv yalnız bilgi için
        item(key = "kr_pasif") {
            CamKart(vurgu = Nx.Kehribar) {
                KartBasligi(Ik.UYARI, "Kripton pasif arşivde", "Karara, yön oylamasına ve havuza katılmaz", Nx.Kehribar)
                Text(k.str("durum_aciklama"), color = Nx.Metin, fontSize = 12.sp)
                Text("Finansal etki: " + k.str("finansal_etki"), color = Nx.Soluk, fontSize = 11.5.sp)
            }
        }
        if (!k.has("katalog")) return   // NATIVE V2: karar ekranı yalnız özet taşır; tam arşiv /kripton-arsiv'den gelir
    }
    val kat = k.optJSONObject("katalog")
    item(key = "kr_bas") {
        CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
            KartBasligi(Ik.OYNAT, "Kripton Gezegeni İndikatör Zekâsı", "${k.str("kanal")} · tek YouTube araştırma kaynağı", Grup.SCALP.r1)
            KutuIzgara(listOf(
                Triple("Kanaldaki video", binlikTr(kat?.tam("kanal_video")), Nx.Metin),
                Triple("Kataloglanan", binlikTr(kat?.tam("kataloglanan")), Nx.Metin),
                Triple("İlgili (strateji/indikatör)", binlikTr(kat?.tam("ilgili")), Nx.Metin),
                Triple("Açıklaması okunan", binlikTr(kat?.tam("aciklamasi_okunan")), Nx.Metin),
                Triple("Gösterge adı geçen", binlikTr(kat?.tam("gosterge_gecen")), Nx.Metin),
                Triple("Başarı iddiası", binlikTr(kat?.tam("iddia_iceren")), Nx.Kehribar),
                Triple("Stratejiye dönüşen video", binlikTr(kat?.tam("stratejiye_donusen")), Nx.Metin),
                Triple("Test edilen strateji", binlikTr(kat?.tam("strateji")), Nx.Metin),
                Triple("Eklenen gösterge", binlikTr(kat?.tam("eklenen_gosterge")), Nx.Nane)), sutun = 2)
            if (kat != null) {
                Text("Kaynak: " + kat.str("kaynak"), color = Nx.Soluk, fontSize = 11.sp)
                Text("Altyazı: " + kat.str("altyazi"), color = Nx.Soluk, fontSize = 11.sp)
                Text(kat.str("cikar_catismasi"), color = Nx.Kehribar, fontSize = 11.sp)
            } else Text("Katalog dosyası sunucuda bulunamadı.", color = Nx.Soluk, fontSize = 11.5.sp)
            Text(k.str("uyari"), color = Nx.Metin, fontSize = 11.5.sp)
            TfFiltre()
        }
    }

    // ---- gösterge kaynakları
    val kaynak = k.optJSONArray("gosterge_kaynak").nesneler()
    item(key = "kr_gos") {
        CamKart {
            KartBasligi(Ik.KATMAN, "Videolardaki göstergeler · ${kaynak.size}", "Ücretsiz ve açık kaynak olanlar NEXORA kütüphanesine eklendi", Nx.Lila)
            if (kaynak.isEmpty()) Text("—", color = Nx.Soluk, fontSize = 12.sp)
            kaynak.forEach { g ->
                val tv = g.optJSONObject("tv"); val d = g.str("durum")
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Color(0x33080F24)).padding(8.dp),
                       verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(g.str("ad"), color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f),
                             maxLines = 2, overflow = TextOverflow.Ellipsis)
                        SmEtiket(d.ifEmpty { "—" }, DURUM_RENK[d] ?: Nx.Soluk, dolu = d == "eklendi")
                    }
                    val kod = g.str("kod")
                    if (kod.isNotEmpty()) Text("NEXORA: " + (adlar[kod] ?: kod), color = Nx.Gok, fontSize = 11.sp)
                    if (tv != null) Text("TradingView: " + (if (tv.str("erisim") == "OPEN-SOURCE") "açık kaynak" else tv.str("erisim").lowercase()) +
                                         (if (tv.str("yazar").isNotEmpty()) " · ${tv.str("yazar")}" else "") +
                                         (if (tv.str("tarih").isNotEmpty()) " · ${tv.str("tarih")}" else ""), color = Nx.Soluk, fontSize = 10.5.sp)
                    Text(g.str("neden"), color = Nx.Soluk, fontSize = 10.5.sp)
                }
            }
        }
    }

    // ---- video stratejileri
    val strat = k.optJSONArray("stratejiler").nesneler()
    item(key = "kr_s_bas") {
        CamKart(vurgu = Nx.Kehribar) {
            KartBasligi(Ik.HEDEF, "Videolardaki stratejiler · ${strat.size}", "1 / 3 / 5 dk sabit vade · 19 coin · 365 gün", Nx.Kehribar)
            Text("Her strateji önceden kayda alındı (video başlığı, açıklaması ve bölüm başlıklarından), parametresi sonradan ayarlanmadı. " +
                 "Sabit vade: giriş sinyal mumunun kapanışından sonraki ilk fiyat, sonuç vadedeki yön. Ayrıca videolardaki gibi " +
                 "\"ters sinyale kadar tut\" biçimi (komisyonsuz ve %0,1 komisyonlu) ölçüldü.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    strat.forEachIndexed { i, st -> item(key = "kr_s$i") { KriptonStratejiKarti(st) } }

    // ---- tek gösterge eleme
    val tekler = k.optJSONArray("tekler").nesneler()
    val tfE = if (ScalpFiltre.tf == 0) 60 else ScalpFiltre.tf
    item(key = "kr_tek") {
        val l = tekler.filter { it.optInt("tf") == tfE }
        CamKart {
            KartBasligi(Ik.CUBUK, "Tek başına göstergeler · ${tfAd(tfE)}", "Eğitim dönemi · %50'yi geçmeyen olay elenir", Nx.Gok)
            if (ScalpFiltre.tf == 0) Text("Vade seçilmedi: 1 dk gösteriliyor.", color = Nx.Soluk, fontSize = 10.5.sp)
            if (l.isEmpty()) Text("Laboratuvar sonucu yok.", color = Nx.Soluk, fontSize = 12.sp)
            l.sortedByDescending { it.optJSONObject("egitim")?.dbl("oran_pct") ?: 0.0 }.forEach { t ->
                val e = t.optJSONObject("egitim"); val ts = t.optJSONObject("test")
                val el = t.optBoolean("elendi"); val ters = t.optBoolean("ters_aday")
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Column(Modifier.weight(1f)) {
                        Text(t.str("ad"), color = if (el && !ters) Nx.Soluk else Nx.Metin, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(renkliMetin("eğitim " to null, yz1(e?.dbl("oran_pct"), 1) to oranRenk(e?.dbl("oran_pct"), 54.05),
                                         " (${binlikTr(e?.tam("n"))}) · test ${yz1(ts?.dbl("oran_pct"), 1)} (${binlikTr(ts?.tam("n"))})" to null),
                             color = Nx.Soluk, fontSize = 10.5.sp, maxLines = 1)
                    }
                    SmEtiket(when { ters -> "tersi aday"; el -> "elendi"; else -> "aday" }, when { ters -> Nx.Lila; el -> Nx.Kirmizi; else -> Nx.Nane })
                }
            }
            Text("Kısa vadede trend dönüş sinyallerinin çoğu %50'nin altında kalıyor (fiyat kısa vadede geri dönme eğiliminde). Bu yüzden " +
                 "eğitimde %50'nin altında kalan olayın TERSİ de aday olarak sınanır; kabul ölçütleri aynıdır.", color = Nx.Soluk, fontSize = 10.5.sp)
        }
    }

    // ---- kombinasyonlar
    val kombo = k.optJSONArray("kombolar").nesneler().filter { uygunTf(it.optInt("tf")) }
    val den = k.optJSONObject("denenen")
    item(key = "kr_k_bas") {
        CamKart(vurgu = Nx.Lila) {
            val onay = kombo.count { it.optBoolean("onay") }; val golge = kombo.count { it.str("durum") == "golgede" }
            KartBasligi(Ik.BEYIN, "Robotun kombinasyonları", "Onaylı $onay · gölgede $golge · elenen ${kombo.size - onay - golge}", Nx.Lila)
            listOf(60, 180, 300).filter { uygunTf(it) }.forEach { tf ->
                val d = den?.optJSONObject("$tf")
                IkiSatir("Denenen · ${tfAd(tf)}", if (d == null) "—" else "${d.optInt("tek")} tek · ${d.optInt("hayatta")} aday + ${d.optInt("ters")} ters · " +
                                                 "${binlikTr(d.tam("ikili"))} ikili · ${binlikTr(d.tam("uclu"))} üçlü", Nx.Metin)
            }
            Text("Arama yalnızca eğitim verisiyle yapılır (olay + 1–2 süzgeç, aynı göstergeden iki parça birleşmez). Her vadede en iyi 10 aday " +
                 "doğrulamada Holm düzeltmeli binom testine, sonra dokunulmamış teste (Wilson alt sınırı > başa baş, ≥ 200 işlem) ve aylık " +
                 "kararlılığa girer. Doğrulamada %50'nin altına düşen elenir; diğerleri canlıda gölgede ölçülür. Aktif işlem için karnede onay " +
                 "ve canlı gölgede ≥ 100 işlemlik teyit gerekir.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    kombo.forEachIndexed { i, h -> item(key = "kr_k$i") { KomboKarti(h) } }

    // ---- iddia sınaması (kâr al / zarar kes)
    k.optJSONArray("iddialar").nesneler().forEachIndexed { i, idd -> item(key = "kr_i$i") { IddiaKarti(idd) } }

    // ---- repaint
    val rp = k.optJSONObject("repaint")
    if (rp != null) item(key = "kr_rp") { RepaintKarti(rp) }
}

@Composable
private fun KriptonStratejiKarti(st: JSONObject) {
    val vadeler = st.optJSONArray("vadeler").nesneler()
    val onayli = vadeler.any { it.optBoolean("onay") }
    CamKart(vurgu = if (onayli) Nx.Nane else null, aralik = 6.dp) {
        Text(st.str("ad"), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val vids = st.optJSONArray("videolar")
            SmEtiket("${vids?.length() ?: 0} video", Nx.Kehribar)
            if (st.str("video_tf").isNotEmpty()) SmEtiket("videoda: " + st.str("video_tf"), Nx.Gok)
            SmEtiket(if (onayli) "ONAYLI" else "onaysız", if (onayli) Nx.Nane else Nx.Soluk, dolu = onayli)
        }
        val g = st.optJSONArray("gostergeler").nesneler().map { it.str("ad") }
        CipSatiri(g, Nx.Gok)
        Text("Kural: " + st.str("olay") + st.optJSONArray("suzgec").let { a -> if (a == null || a.length() == 0) "" else
            " · süzgeç: " + (0 until a.length()).joinToString(", ") { a.optString(it) } }, color = Nx.Soluk, fontSize = 11.sp)
        if (st.str("iddia").isNotEmpty()) Text("Kanalın iddiası: " + st.str("iddia"), color = Nx.Kehribar, fontSize = 11.sp)
        if (st.str("not_").isNotEmpty()) Text("Not: " + st.str("not_"), color = Nx.Soluk, fontSize = 10.5.sp)
        vadeler.filter { uygunTf(it.optInt("tf")) }.forEach { v ->
            val t = v.optJSONObject("test"); val be = v.dbl("basabas_pct"); val gl = v.optJSONObject("golge")
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(tfAd(v.optInt("tf")), color = Nx.Metin, fontSize = 11.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(36.dp))
                Box(Modifier.weight(1f)) { Cubuk(t?.dbl("oran_pct"), be, alt = t?.dbl("ci_alt"), ust = t?.dbl("ci_ust")) }
                Text(yz1(t?.dbl("oran_pct"), 1), color = oranRenk(t?.dbl("ci_alt"), be), fontSize = 11.5.sp, modifier = Modifier.width(48.dp))
                Text(binlikTr(t?.tam("n")), color = Nx.Soluk, fontSize = 10.5.sp, modifier = Modifier.width(56.dp), maxLines = 1)
            }
            Text("test %95: ${yz1(t?.dbl("ci_alt"), 1)}–${yz1(t?.dbl("ci_ust"), 1)} · başa baş ${yz1(be, 2)} · canlı gölge " +
                 (if ((gl?.tam("n") ?: 0) == 0) "—" else "${yz1(gl?.dbl("oran_pct"), 1)} (${binlikTr(gl?.tam("n"))})"),
                 color = Nx.Soluk, fontSize = 10.5.sp)
        }
        val sar = st.optJSONObject("ters_sinyale_kadar")
        if (sar != null) {
            Text("Ters sinyale kadar tut (19 coin, 365 gün)", color = Nx.Metin, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
            listOf("60" to "1 dk", "180" to "3 dk", "300" to "5 dk", "3600" to "1 saat").forEach { (kk, ad) ->
                val r = sar.optJSONObject(kk) ?: return@forEach
                Text(renkliMetin("$ad · ${binlikTr(r.tam("islem"))} işlem · isabet ${yz1(r.dbl("oran_pct"), 1)} · net " to null,
                                 yzBuyuk(r.dbl("toplam_getiri_pct")) to v6Renk(r.dbl("toplam_getiri_pct")),
                                 " · %0,1 komisyonla " to null, yzBuyuk(r.dbl("komisyonlu_getiri_pct")) to v6Renk(r.dbl("komisyonlu_getiri_pct"))),
                     color = Nx.Soluk, fontSize = 11.sp)
            }
            Text("Getiri: işlem başı yüzde getirilerin toplamı (kaldıraçsız, birleşik değil). Kayma dahil değil.", color = Nx.Soluk, fontSize = 10.sp)
        }
        val ned = vadeler.filter { uygunTf(it.optInt("tf")) }.firstOrNull { it.str("neden").isNotEmpty() }?.str("neden")
        if (!ned.isNullOrEmpty()) Text(ned, color = if (onayli) Nx.Nane else Nx.Soluk, fontSize = 10.5.sp, maxLines = 3)
    }
}

@Composable
private fun KomboKarti(h: JSONObject) {
    val d = h.str("durum"); val e = h.optJSONObject("egitim"); val dg = h.optJSONObject("dogrulama"); val t = h.optJSONObject("test")
    val renk = when (d) { "onayli" -> Nx.Nane; "golgede" -> Nx.Lila; else -> Nx.Kirmizi }
    CamKart(vurgu = if (d == "onayli") Nx.Nane else null, aralik = 6.dp) {
        Text(h.str("ad"), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SmEtiket(tfAd(h.optInt("tf")), Nx.Gok)
            SmEtiket(when (d) { "onayli" -> "ONAYLI"; "golgede" -> "gölgede ölçülüyor"; else -> "elendi" }, renk, dolu = d == "onayli")
        }
        CipSatiri(h.optJSONArray("gostergeler").nesneler().map { it.str("ad") }, Nx.Gok)
        KutuIzgara(listOf(
            Triple("Eğitim", "${yz1(e?.dbl("oran_pct"), 1)} · ${binlikTr(e?.tam("n"))}", Nx.Metin),
            Triple("Doğrulama", "${yz1(dg?.dbl("oran_pct"), 1)} · ${binlikTr(dg?.tam("n"))}", Nx.Metin),
            Triple("Test", "${yz1(t?.dbl("oran_pct"), 1)} · ${binlikTr(t?.tam("n"))}", oranRenk(t?.dbl("ci_alt"), 54.05)),
            Triple("Test %95 alt", yz1(t?.dbl("ci_alt"), 1), Nx.Metin),
            Triple("Doğrulama Holm p", dg?.dbl("p_holm")?.let { if (it < 0.001) "<0,001" else sayiTr(it, 3) } ?: "—",
                   if ((dg?.dbl("p_holm") ?: 1.0) < 0.05) Nx.Nane else Nx.Metin),
            Triple("Test EV ($/$)", sayiTr(t?.dbl("ev"), 3), v6Renk(t?.dbl("ev")))), sutun = 2)
        val ay = h.optJSONArray("aylik_oos").nesneler()
        if (ay.isNotEmpty()) Text("Örneklem dışı aylar: " + ay.joinToString(" · ") { "${it.str("ay").takeLast(2)}: ${yz1(it.dbl("oran_pct"), 1)}" },
                                  color = Nx.Soluk, fontSize = 10.5.sp)
        val gl = h.optJSONObject("golge")
        if ((gl?.tam("n") ?: 0) > 0) Text("Canlı gölge: ${yz1(gl?.dbl("oran_pct"), 1)} · ${binlikTr(gl?.tam("n"))} işlem", color = Nx.Metin, fontSize = 11.sp)
        if (h.str("neden").isNotEmpty()) Text(h.str("neden"), color = if (d == "onayli") Nx.Nane else Nx.Soluk, fontSize = 10.5.sp, maxLines = 3)
    }
}

@Composable
private fun IddiaKarti(idd: JSONObject) {
    val izg = idd.optJSONArray("izgara").nesneler()
    CamKart(vurgu = Nx.Kehribar, aralik = 6.dp) {
        KartBasligi(Ik.UYARI, "İddia sınaması · ${idd.str("video")}", "${idd.str("coin")} ${idd.str("tf")} · ${binlikTr(idd.tam("sinyal"))} sinyal · kâr al / zarar kes",
                    Nx.Kehribar)
        Text("Videoda: 100 işlemde 83 başarılı. Burada aynı kural 365 günün bütün sinyallerine uygulandı; zarar kes ATR katı ve kâr/zarar " +
             "oranı ızgarası. Aynı dakikada ikisi de değerse kayıp sayıldı. Komisyon dahil değil.", color = Nx.Soluk, fontSize = 11.sp)
        Row(Modifier.fillMaxWidth()) {
            listOf("Zarar kes · K/Z" to 1.3f, "İsabet" to 1f, "Başa baş" to 1f, "Beklenti" to 1f, "En iyi 100" to 1f).forEach { (a, w) ->
                Text(a, color = Nx.Soluk, fontSize = 10.sp, modifier = Modifier.weight(w), maxLines = 1)
            }
        }
        izg.forEach { r ->
            val p = r.optJSONObject("pencere_100")
            Row(Modifier.fillMaxWidth()) {
                Text("${sayiTr(r.dbl("zarar_kes_atr"), 1)} ATR · ${sayiTr(r.dbl("kar_zarar_orani"), 1)}", color = Nx.Metin, fontSize = 10.5.sp,
                     modifier = Modifier.weight(1.3f), maxLines = 1)
                Text(yz1(r.dbl("oran_pct"), 1), color = Nx.Metin, fontSize = 10.5.sp, modifier = Modifier.weight(1f))
                Text(yz1(r.dbl("basabas_pct"), 1), color = Nx.Soluk, fontSize = 10.5.sp, modifier = Modifier.weight(1f))
                Text(r.dbl("beklenti_R")?.let { (if (it >= 0) "+" else "−") + sayiTr(abs(it), 3) + "R" } ?: "—", color = v6Renk(r.dbl("beklenti_R")),
                     fontSize = 10.5.sp, modifier = Modifier.weight(1f))
                Text(p?.tam("en_iyi")?.let { "$it/100" } ?: "—", color = if ((p?.tam("en_iyi") ?: 0) >= 83) Nx.Nane else Nx.Metin, fontSize = 10.5.sp,
                     modifier = Modifier.weight(1f))
            }
        }
        Text("Yüksek isabet küçük kâr hedefinden gelir; kârlılığı belirleyen beklentidir (R: risk birimi). " + idd.str("not_"),
             color = Nx.Soluk, fontSize = 10.5.sp)
    }
}

private fun abs(x: Double) = kotlin.math.abs(x)

@Composable
private fun RepaintKarti(rp: JSONObject) {
    CamKart(vurgu = Nx.Kirmizi, aralik = 6.dp) {
        KartBasligi(Ik.KALKAN, "Repaint denetimi", "Yeniden çizim · geleceği görme · sahte sinyal · 19 coin · 5 dk · 365 gün", Nx.Kirmizi)
        val pv = rp.optJSONObject("pivot")
        if (pv != null) {
            Text("Dip-tepe (pivot) sinyali", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            KutuIzgara(listOf(
                Triple("Grafikte çizilen", yz1(pv.optJSONObject("cizim")?.dbl("oran_pct"), 1), Nx.Kirmizi),
                Triple("Canlıda (teyitli)", yz1(pv.optJSONObject("teyitli")?.dbl("oran_pct"), 1), Nx.Metin),
                Triple("Sinyal", binlikTr(pv.optJSONObject("teyitli")?.tam("n")), Nx.Metin)))
            Text(pv.str("aciklama"), color = Nx.Soluk, fontSize = 10.5.sp)
        }
        val ha = rp.optJSONObject("heikin_ashi")
        if (ha != null) {
            Text("Heikin Ashi fiyatıyla dolum", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            KutuIzgara(listOf(
                Triple("HA fiyatıyla", yz1(ha.optJSONObject("ha_fiyati")?.dbl("oran_pct"), 1), Nx.Kirmizi),
                Triple("Gerçek fiyatla", yz1(ha.optJSONObject("gercek_fiyat")?.dbl("oran_pct"), 1), Nx.Metin),
                Triple("Sinyal", binlikTr(ha.optJSONObject("gercek_fiyat")?.tam("n")), Nx.Metin)))
            Text(ha.str("aciklama"), color = Nx.Soluk, fontSize = 10.5.sp)
        }
        val mi = rp.optJSONObject("mum_ici")
        if (mi != null) {
            Text("Mum kapanmadan görünüp kaybolan sinyaller", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            listOf("ha", "sma_h", "ema50").forEach { kk ->
                val o = mi.optJSONObject(kk) ?: return@forEach
                IkiSatir(o.str("ad"), "${yz1(o.dbl("kaybolan_pct"), 1)} kayboldu · ${binlikTr(o.tam("kaybolan"))} / ${binlikTr(o.tam("gorunen"))} sinyal",
                         Nx.Kirmizi)
            }
            Text(mi.str("aciklama"), color = Nx.Soluk, fontSize = 10.5.sp)
        }
        val sw = rp.optJSONObject("swma_ornek")
        if (sw != null) Text(sw.str("aciklama"), color = Nx.Soluk, fontSize = 10.5.sp)
        if (rp.str("guvenlik_notu").isNotEmpty()) Text(rp.str("guvenlik_notu"), color = Nx.Soluk, fontSize = 10.5.sp)
        Text("NEXORA'nın kuralları: yalnızca kapanmış mum; pivot, ZigZag, ortalanmış pencere ve üst zaman dilimi verisi yok; Heikin Ashi " +
             "yalnızca sinyal, işlem gerçek fiyatla. Her gösterge için \"sonraki mumlar değişse de geçmiş değer değişmez\" testi çalışır.",
             color = Nx.Nane, fontSize = 11.sp)
    }
}

/** Uzun değerli satır: ad üstte, değer altta (dar ekranda kesilmez). */
@Composable
private fun IkiSatir(ad: String, deger: String, renk: Color) {
    Column(Modifier.fillMaxWidth()) {
        Text(ad, color = Nx.Soluk, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Text(deger, color = renk, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
    }
}
