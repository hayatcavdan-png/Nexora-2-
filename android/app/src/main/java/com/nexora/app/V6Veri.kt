package com.nexora.app

import androidx.compose.runtime.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONObject

/*
 * 6.0 · ekran başına veri yükleyici. Kurallar (cüzdan ekranındaki "zaman aşımı / 0 cüzdan" sorununun dersi):
 *  - Başarısız istek SIFIR olarak gösterilmez: son başarılı veri ve zamanı ekranda kalır, üstte "bağlantı sorunu" satırı çıkar.
 *  - Sunucu "hazirlaniyor" derse (ilk ağır hesap) 5 sn sonra yeniden sorulur; hata olursa bekleme 2 katına çıkar (en çok 2 dk).
 *  - Sonsuz yükleme yok: ilk yanıt gelene kadar iskelet, hata gelirse hata satırı + Yenile düğmesi.
 *  - Bir ekranın hatası diğer ekranları ya da uygulamayı kilitlemez (her ekranın kendi yükleyicisi vardır).
 */
class UcDurum(baslangic: JSONObject? = null, ts: Double? = null) {
    var veri by mutableStateOf(baslangic)
    var ts by mutableStateOf(ts)
    var hata by mutableStateOf<String?>(null)
    var hazirlaniyor by mutableStateOf(false)
    var tetik by mutableIntStateOf(0)
    /** G12: panel kapalıyken (acik=false) yükleyici ağ isteği yapmaz; açılınca hemen yeniden ister. Varsayılan açık (eski davranış). */
    var acik by mutableStateOf(true)
    fun yenile() { tetik++ }
}

fun kisaHata(e: Exception): String {
    val m = e.message ?: e.javaClass.simpleName
    return when {
        "404" in m -> "sunucu güncel değil (guncelle.sh)"
        "503" in m -> "veri bayat (503)"
        "403" in m -> "yetki yok"
        "401" in m -> "oturum yok"
        "timed out" in m || "timeout" in m.lowercase() -> "zaman aşımı"
        "ECONNREFUSED" in m || "Failed to connect" in m || "Unable to resolve" in m -> "sunucuya ulaşılamadı"
        else -> m.take(80)
    }
}

@Composable
fun rememberUc(url: String, key: String, yol: String, periyotMs: Long = 20_000, etkin: Boolean = true,
               maksKarakter: Int = 0): UcDurum {
    val d = remember(url, key, yol) { UcDurum() }
    LaunchedEffect(url, key, yol, etkin, d.tetik, d.acik, OnPlan.aktif) {
        if (!etkin || !d.acik || !OnPlan.aktif) return@LaunchedEffect   // G12.1: arka plan / ekran kapalı → iptal          // G12: kapalı panel / ekran değişimi → coroutine iptal, istek yok
        var bekle = periyotMs
        while (true) {
            try {
                val j = withContext(Dispatchers.IO) {
                    val ham = api(url, key, yol, zamanAsimi = 20_000)
                    if (maksKarakter > 0 && ham.length > maksKarakter) throw IllegalStateException("yanıt çok büyük (${ham.length} > $maksKarakter)")
                    JSONObject(ham)
                }
                if (j.optBoolean("hazirlaniyor")) { d.hazirlaniyor = true; bekle = 5_000 }
                else { d.veri = j; d.ts = System.currentTimeMillis() / 1000.0; d.hata = null; d.hazirlaniyor = false; bekle = periyotMs }
            } catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { d.hata = kisaHata(e); bekle = (bekle * 2).coerceAtMost(120_000) }
            delay(bekle)
        }
    }
    return d
}

/** Kritik komut gönderimi: sunucudan başarı yanıtı gelmeden sonuç "başarılı" gösterilmez. */
suspend fun komutGonder(url: String, key: String, yol: String, govde: JSONObject): Result<JSONObject> = try {
    Result.success(JSONObject(withContext(Dispatchers.IO) { api(url, key, yol, true, govde.toString(), zamanAsimi = 20_000) }))
} catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { Result.failure(e) }
