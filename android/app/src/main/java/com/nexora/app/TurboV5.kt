package com.nexora.app

import androidx.compose.runtime.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException
import org.json.JSONObject

/** Owner-only, explicit V4 projection. Full response remains supported on older servers. */
@Composable
fun rememberTurboScalp(url: String, key: String, etkin: Boolean): UcDurum {
    val oturum = Oturum.deger
    val d = remember(url, key, oturum) { UcDurum() }
    LaunchedEffect(url, key, oturum, etkin, d.tetik, OnPlan.aktif) {
        if (!etkin || !OnPlan.aktif) return@LaunchedEffect      // G12.1: arka plan / ekran kapalı → iptal
        var bekle = 20_000L
        var sonGrafikMs = 0L
        while (true) {
            try {
                val ozet = withContext(Dispatchers.IO) {
                    JSONObject(api(url, key, "/grup?kod=scalp&bolum=ozet", zamanAsimi = 20_000))
                }
                if (ozet.optBoolean("hazirlaniyor")) {
                    d.hazirlaniyor = true
                    delay(5_000L)
                    continue
                }
                require(ozet.optString("kod") == "scalp") { "Scalping yanıtı geçersiz" }
                // General PERP fields are untouched. Do not invent position/history records.
                val eskiGrafik = d.veri?.optJSONObject("seriler")
                if (!ozet.optBoolean("veri_yok") && ozet.optString("bolum") == "ozet" && eskiGrafik != null) {
                    ozet.put("seriler", eskiGrafik)
                }
                d.veri = ozet
                d.ts = System.currentTimeMillis() / 1000.0
                d.hata = null
                d.hazirlaniyor = false
                if (ozet.optString("bolum") == "ozet" && !ozet.optBoolean("veri_yok") &&
                    (!ozet.has("seriler") || android.os.SystemClock.elapsedRealtime() - sonGrafikMs >= 60_000L)) {
                    val grafik = withContext(Dispatchers.IO) {
                        val j = JSONObject(api(url, key, "/grup?kod=scalp&bolum=seriler", zamanAsimi = 20_000))
                        require(j.optString("kod") == "scalp" && j.optString("bolum") == "seriler") { "Grafik yanıtı geçersiz" }
                        val veri = j.optJSONObject("veri") ?: error("Grafik verisi hazır değil")
                        JSONObject(ozet.toString()).put("seriler", veri)
                    }
                    d.veri = grafik
                    sonGrafikMs = android.os.SystemClock.elapsedRealtime()
                }
                bekle = 20_000L
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                d.hata = kisaHata(e)
                bekle = (bekle * 2).coerceAtMost(120_000L)
            }
            delay(bekle)
        }
    }
    return d
}
