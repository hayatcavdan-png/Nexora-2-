package com.nexora.app

import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material3.Text
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private fun obsValue(j: JSONObject?, k: String): String =
    if (j == null || !j.has(k) || j.isNull(k)) "—" else j.optString(k, "—")
private fun obsPct(j: JSONObject?, k: String): String {
    val v = j?.optDouble(k, Double.NaN) ?: Double.NaN
    return if (v.isFinite()) String.format(Locale("tr", "TR"), "%%%.3f", v) else "—"
}
private fun obsTime(j: JSONObject?, k: String): String {
    val ms = j?.optLong(k, 0L) ?: 0L
    return if (ms > 0) SimpleDateFormat("dd.MM HH:mm:ss", Locale("tr", "TR")).format(Date(ms)) else "—"
}
private fun obsHorizon(key: String): Int = key.substringAfterLast('_').removeSuffix("m").toIntOrNull() ?: 0
private fun obsMode(h: Int, mode: String): Boolean =
    h in setOf(1, 3, 5, 15, 30, 60, 120, 180, 240) && (mode == "all" || (mode == "scalp" && h <= 5) || (mode == "hl" && h > 5))

/** Authenticated observation snapshot; never sends orders or activation commands. */
fun LazyListScope.nexoraGozlemPanel(d: UcDurum, mode: String) {
    item(key = "nxobs_header") {
        CamKart {
            Text("NEXORA · Canlı araştırma", color = Nx.Metin, fontSize = 19.sp, fontWeight = FontWeight.Bold)
            Text("Gözlem sonuçları; gerçek emir veya PAPER sonucu değildir.", color = Nx.Kehribar, fontSize = 12.sp)
            VeriDurumu(d.ts, d.hata) { d.yenile() }
        }
    }
    val j = d.veri
    if (j == null || j.optString("schema") != "nexora.observation.v1" ||
        j.optString("scope") != "DEVELOPMENT_PROXY_ONLY" ||
        listOf("financial_approval", "paper_enabled", "orders_enabled").any { !j.has(it) || j.isNull(it) || j.optBoolean(it, true) }) {
        item(key = "nxobs_missing") { CamKart { Text("Gözlem API verisi henüz alınamadı. Eski ekranlar kullanılabilir.", color = Nx.Soluk, fontSize = 13.sp) } }
        return
    }
    item(key = "nxobs_scope") {
        CamKart {
            Text("Finansal onay yok · İşlem izni kapalı", color = Nx.Kehribar, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            Text("Özet zamanı: " + obsTime(j, "generated_at_utc_ms"), color = Nx.Soluk, fontSize = 12.sp)
            if (d.hata != null) Text("Son alınan veri; güncelliği doğrulanamadı.", color = Nx.Kehribar, fontSize = 12.sp)
            if (j.optBoolean("development_frozen")) Text("Geliştirme sonuçları 11 Aralık 00:00 UTC öncesine sabitlendi.", color = Nx.Kehribar, fontSize = 12.sp)
            Text("11–17 Aralık UTC ayrılmış test sonuçları yayımlanmaz.", color = Nx.Soluk, fontSize = 12.sp)
        }
    }
    val health = j.optJSONObject("health")
    val minutes = j.optJSONObject("minutes")
    val outputs = j.optJSONObject("model_output_rows")
    for (asset in listOf("BTC", "ETH", "SOL")) {
        val h = health?.optJSONObject(asset)
        item(key = "nxobs_health_$asset") {
            CamKart {
                Text("$asset · Veri akışı", color = Nx.Metin, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Text("Geliştirme dakika: " + obsValue(minutes, asset) + " · Model çıktılı dakika: " + obsValue(outputs, asset), color = Nx.Soluk, fontSize = 12.sp)
                Text("Son gözlem: " + obsTime(h, "minute_start_utc_ms") + " · Model profili: " + obsValue(h, "model_output_count"), color = Nx.Soluk, fontSize = 12.sp)
                if (h == null) Text("Güncel gözlem yok.", color = Nx.Kehribar, fontSize = 12.sp)
                else {
                    Text(if (h.optBoolean("sampled_health_ok")) "Akış sağlık örneği olumlu" else "Akış doğrulanmadı", color = Nx.Soluk, fontSize = 12.sp)
                    if (!h.optBoolean("coverage_ok") || !h.optBoolean("taker_complete") || !h.optBoolean("canonical_ohlcv"))
                        Text("Kapsam / taker bütünlüğü / resmi mum kanıtı eksik.", color = Nx.Kehribar, fontSize = 12.sp)
                }
            }
        }
    }
    val r = j.optJSONObject("results") ?: JSONObject()
    val keys = r.keys().asSequence().filter { obsMode(obsHorizon(it), mode) }.sorted().toList()
    item(key = "nxobs_result_title") { Text("Geliştirme sonuçları", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold) }
    if (keys.isEmpty()) item(key = "nxobs_empty") { CamKart { Text("Bu kapsamda henüz sinyal kaydı yok.", color = Nx.Soluk, fontSize = 13.sp) } }
    keys.forEach { key ->
        val p = r.optJSONObject(key)
        item(key = "nxobs_result_$key") {
            CamKart {
                Text(key.replace('_', ' '), color = Nx.Metin, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Text("Sinyal " + obsValue(p, "signals") + " · Sonuçlanan " + obsValue(p, "resolved"), color = Nx.Soluk, fontSize = 13.sp)
                Text("Kazanç " + obsValue(p, "win") + " · Kayıp " + obsValue(p, "loss") + " · Beraberlik " + obsValue(p, "tie"), color = Nx.Soluk, fontSize = 12.sp)
                Text("Bekleyen " + obsValue(p, "pending") + " · Geçersiz " + obsValue(p, "invalid"), color = Nx.Soluk, fontSize = 12.sp)
                Text("İsabet " + obsPct(p, "win_pct") + " · Teorik getiri " + obsPct(p, "proxy_return_pct"), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                Text(if (obsHorizon(key) <= 5) "%85 sabit ödeme varsayımı" else "Spread + 10 bps varsayım; funding hariç", color = Nx.Soluk, fontSize = 11.sp)
            }
        }
    }
    val signals = j.optJSONArray("latest_signals")
    item(key = "nxobs_latest") {
        CamKart {
            Text("Son geliştirme sinyalleri", color = Nx.Metin, fontWeight = FontWeight.Bold, fontSize = 15.sp)
            var shown = 0
            for (i in 0 until (signals?.length() ?: 0)) {
                val s = signals?.optJSONObject(i) ?: continue
                if (!obsMode(s.optInt("horizon_min"), mode)) continue
                Text(obsTime(s, "minute_start_utc_ms") + " · " + obsValue(s, "asset") + " · " + obsValue(s, "horizon_min") + " dk · " + obsValue(s, "family") + " · " + obsValue(s, "direction"), color = Nx.Soluk, fontSize = 12.sp)
                shown++
                if (shown >= 10) break
            }
            if (shown == 0) Text("Sinyal yok.", color = Nx.Soluk, fontSize = 12.sp)
        }
    }
}
