package com.nexora.app

import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import java.security.MessageDigest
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
    fun yenile() { tetik++ }
}

fun kisaHata(e: Exception): String {
    val m = e.message ?: e.javaClass.simpleName
    return when {
        e is GuvensizBaglanti -> "güvensiz bağlantı: HTTPS veya Tailscale adresi kullanın"
        "404" in m -> "sunucu güncel değil (guncelle.sh)"
        "403" in m -> "yetki yok"
        "401" in m -> "oturum yok"
        "timed out" in m || "timeout" in m.lowercase() -> "zaman aşımı"
        "ECONNREFUSED" in m || "Failed to connect" in m || "Unable to resolve" in m -> "sunucuya ulaşılamadı"
        else -> m.take(80)
    }
}

@Composable
fun rememberUc(url: String, key: String, yol: String, periyotMs: Long = 20_000, etkin: Boolean = true): UcDurum {
    val d = remember(url, key, yol) { UcDurum() }
    LaunchedEffect(url, key, yol, etkin, d.tetik) {
        if (!etkin) return@LaunchedEffect
        var bekle = periyotMs
        while (true) {
            try {
                val j = withContext(Dispatchers.IO) { JSONObject(api(url, key, yol, zamanAsimi = 20_000)) }
                if (j.optBoolean("hazirlaniyor")) { d.hazirlaniyor = true; bekle = 5_000 }
                else { d.veri = j; d.ts = System.currentTimeMillis() / 1000.0; d.hata = null; d.hazirlaniyor = false; bekle = periyotMs }
            } catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { d.hata = kisaHata(e); bekle = (bekle * 2).coerceAtMost(120_000) }
            delay(bekle)
        }
    }
    return d
}

internal fun robotYanitiDogrula(j: JSONObject): Boolean =
    j.optString("schema") == ROBOT_SEMA && sanalKapsamGecerli(j) &&
        j.optJSONObject("robots")?.let { it.optJSONObject("scalp") != null && it.optJSONObject("hl") != null } == true

@Composable
fun rememberRobotUc(url: String, key: String, oturum: String, etkin: Boolean): UcDurum {
    val ctx = LocalContext.current
    val sp = remember(ctx) { ctx.getSharedPreferences("nx_robot_snapshot", android.content.Context.MODE_PRIVATE) }
    val scope = remember(url, key, oturum) {
        MessageDigest.getInstance("SHA-256")
            .digest((url.trim().trimEnd('/') + "\u0000" + key.trim() + "\u0000" + oturum).toByteArray())
            .joinToString("") { "%02x".format(it) }
    }
    val d = remember(scope) { UcDurum() }
    LaunchedEffect(scope, etkin, d.tetik) {
        if (!etkin) return@LaunchedEffect
        if (d.veri == null) {
            val cache = withContext(Dispatchers.IO) {
                runCatching { JSONObject(Kasa.coz(sp.getString(scope, "").orEmpty()).orEmpty()) }.getOrNull()
            }
            val ts = cache?.optDouble("ts") ?: 0.0
            val value = cache?.optJSONObject("data")
            if (value != null && robotYanitiDogrula(value) && ts.isFinite() &&
                ts > 0 && ts <= System.currentTimeMillis() / 1000.0) {
                d.veri = value
                d.ts = ts
                d.hata = "son doğrulanmış kayıt · bağlantı deneniyor"
            }
        }
        var backoff = 2_000L
        while (true) {
            val next = try {
                val j = withContext(Dispatchers.IO) {
                    JSONObject(api(url, key, "/nexora-robot", zamanAsimi = 7_000, oturum = oturum))
                }
                check(robotYanitiDogrula(j)) { "robot veri sözleşmesi doğrulanamadı" }
                val ts = System.currentTimeMillis() / 1000.0
                d.veri = j
                d.ts = ts
                d.hata = null
                d.hazirlaniyor = false
                backoff = 2_000
                withContext(Dispatchers.IO) {
                    Kasa.sifrele(JSONObject().put("ts", ts).put("data", j).toString())?.let {
                        sp.edit().clear().putString(scope, it).apply()
                    }
                }
                15_000L
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                when ((e as? ApiHttpHatasi)?.status) {
                    401, 403 -> {
                        d.veri = null
                        d.ts = null
                        d.hata = kisaHata(e)
                        d.hazirlaniyor = false
                        sp.edit().remove(scope).apply()
                        30_000L
                    }
                    503 -> {
                        d.hata = "sunucu veriyi hazırlıyor"
                        d.hazirlaniyor = true
                        val wait = backoff
                        backoff = (backoff * 2).coerceAtMost(15_000L)
                        wait
                    }
                    else -> {
                        d.hata = kisaHata(e)
                        d.hazirlaniyor = false
                        val wait = backoff
                        backoff = (backoff * 2).coerceAtMost(15_000L)
                        wait
                    }
                }
            }
            delay(next)
        }
    }
    return d
}

/** Kritik komut gönderimi: sunucudan başarı yanıtı gelmeden sonuç "başarılı" gösterilmez. */
suspend fun komutGonder(url: String, key: String, yol: String, govde: JSONObject): Result<JSONObject> = try {
    Result.success(JSONObject(withContext(Dispatchers.IO) { api(url, key, yol, true, govde.toString(), zamanAsimi = 20_000) }))
} catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { Result.failure(e) }
