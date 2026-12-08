package com.nexora.app

import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * G12.1 · Uygulama ön planda mı? Ekran kapanınca ya da uygulama arka plana geçince (ON_STOP) false olur; rememberUc ve
 * rememberTurboScalp bu değeri LaunchedEffect anahtarı olarak kullanır → çalışan ağ coroutine'i İPTAL edilir, yeni istek açılmaz.
 * ON_START'ta true olur ve yükleyiciler hemen yeniden ister.
 */
object OnPlan {
    var aktif by mutableStateOf(true)
}

/** HTTP 503 (bayat GENESIS), 403 (yetki), 401 (oturum) ayrı ve açık metin. Sıfır/boş veri gösterilmez. */
fun g121HataMetni(h: String?): String? = when {
    h == null -> null
    "503" in h || "bayat" in h -> "Veri bayat (HTTP 503): sunucu verisi güncel değil, eski değerler gösterilmiyor"
    "yetki" in h || "403" in h -> "Yetki yok (HTTP 403): bu panel yalnız kurucu hesabına açıktır"
    "oturum" in h || "401" in h -> "Oturum yok (HTTP 401): yeniden giriş yapın"
    else -> h
}

private val KARAR_ETIKET = linkedMapOf(
    "SINYAL_YOK" to "Sinyal yok", "VETO_KARNE" to "Karne vetosu", "VETO_KARANTINA" to "Karantina", "VETO_RISK" to "Risk koruyucu",
    "VETO_MANUEL_DURDURMA" to "Manuel durdurma", "VETO_CANLI_TEYIT" to "Canlı teyit", "VETO_BASABAS" to "Başa baş altı",
    "VETO_EV" to "Beklenen değer", "IZINLI_SECILMEDI" to "İzinli, seçilmedi", "AKTIF_ACILDI" to "PAPER açıldı")

/** SHADOW / PAPER / GERÇEK ayrı kutular + karar teşhisi sayaçları (yalnız sunucuda olan anahtarlar; değer uydurulmaz). */
internal fun scalpSaglikKutulari(g: JSONObject?): List<Triple<String, String, Color>> {
    val k = g?.optJSONObject("saglik")?.optJSONObject("karar_teshis")?.optJSONObject("karar")
    val liste = mutableListOf(
        Triple("SHADOW açık", binlikTr(g?.tam("golge_acik")), Nx.Metin),
        Triple("PAPER izinli", g?.tam("aktif_izinli")?.toString() ?: "—", Nx.Metin),
        Triple("GERÇEK işlem", "Kapalı", Nx.Kehribar))
    if (k != null) {
        val veri = k.keys().asSequence().filter { it.startsWith("VERI_") }.sumOf { k.optInt(it) }
        liste += Triple("Veri sağlığı vetosu", binlikTr(veri), if (veri > 0) Nx.Kehribar else Nx.Metin)
        for ((kod, ad) in KARAR_ETIKET) if (k.has(kod)) liste += Triple(ad, binlikTr(k.optInt(kod)), Nx.Metin)
    }
    return liste
}

@Composable
fun ScalpSaglikKarti(g: JSONObject?) {
    CamKart(vurgu = Grup.SCALP.r1) {
        KartBasligi(Ik.NABIZ, "Scalping sağlık", "SHADOW · PAPER · gerçek ayrı · salt okunur", Grup.SCALP.r1)
        val s = g?.optJSONObject("saglik")
        if (s == null) {
            Text("Sağlık verisi bu yanıtta yok (sunucu G12.1 güncellemesi bekleniyor). Değer uydurulmaz.", color = Nx.Soluk, fontSize = 12.5.sp)
        } else {
            KutuIzgara(scalpSaglikKutulari(g))
            val t = s.optJSONObject("karar_teshis")
            val sg = t?.optJSONObject("sinyal_gecikme_ms"); val gg = t?.optJSONObject("giris_gecikme_ms")
            if (sg != null || gg != null)
                Text("Sinyal gecikmesi p95: ${sg?.tam("p95") ?: "—"} ms · Giriş gecikmesi p95: ${gg?.tam("p95") ?: "—"} ms (ayrı ölçülür)",
                    color = Nx.Soluk, fontSize = 12.sp)
            val m = s.optJSONObject("mum_kaynak")
            if (m != null)
                Text("Mum kaynağı · canlı ${m.optInt("canli")} · önbellek ${m.optInt("onbellek")} · REST ${m.optInt("rest")} · REST düzeltme ${m.optInt("rest_duz")}",
                    color = Nx.Soluk, fontSize = 12.sp)
            Text("Ölçümler gölge/PAPER araştırmasıdır; kâr garantisi ve gerçek işlem yoktur.", color = Nx.Soluk, fontSize = 11.5.sp)
        }
    }
}
