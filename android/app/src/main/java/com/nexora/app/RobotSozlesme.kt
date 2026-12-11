package com.nexora.app

import org.json.JSONObject

/**
 * V20 P0: Robot başlat/durdur zincirinin saf (UI'sız, test edilebilir) sözleşmesi.
 * - Durum makinesi: STOPPED, STARTING, RUNNING, PAUSING, PAUSED, STOPPING, ERROR, BLOCKED (+ NOT_VERIFIED).
 * - Buton yalnız sunucu durumu doğrulanmışsa etkin; etkin değilse NEDENİ döner (sessiz engel yok).
 * - Komut sonucu yalnız sunucunun yeni durumu istenen geçişi doğruluyorsa "başarılı" sayılır (sahte başarı yok).
 */
enum class RobotDurum { STOPPED, STARTING, RUNNING, PAUSING, PAUSED, STOPPING, ERROR, BLOCKED, NOT_VERIFIED }

private val ENGEL_NEDENLERI = setOf("LOSS_LIMIT", "LOSS_BUDGET", "RISK_STOP", "PROFIT_LOCK", "POLICY_BLOCKED")

/** Sunucu yanıtı sözleşmeye uymuyorsa null (fail-closed). */
fun robotKaydi(j: JSONObject?, grup: String): JSONObject? {
    if (j == null) return null
    if (j.optString("schema") != "nexora.robot.proxy.v1" || j.optString("mode") != "VIRTUAL_PROXY_ONLY" ||
        !j.has("orders_enabled") || j.optBoolean("orders_enabled", true)) return null
    return j.optJSONObject("robots")?.optJSONObject(grup)
}

/** Sunucu kaydından durum. bekleyen: istemcide yanıtı beklenen komut ("start"/"stop"/null). */
fun robotDurumu(r: JSONObject?, bekleyen: String? = null): RobotDurum {
    if (r == null) return RobotDurum.NOT_VERIFIED
    val running = r.optBoolean("running")
    val neden = r.optString("reason")
    return when {
        bekleyen == "start" && !running -> RobotDurum.STARTING
        bekleyen == "stop" && running -> RobotDurum.STOPPING
        neden in ENGEL_NEDENLERI -> RobotDurum.BLOCKED
        running && neden == "PAUSED_DATA" -> RobotDurum.PAUSED
        running && r.has("worker_fresh") && !r.optBoolean("worker_fresh") -> RobotDurum.ERROR
        running -> RobotDurum.RUNNING
        r.optString("intent") == "RUNNING" -> RobotDurum.ERROR             // niyet RUNNING ama işçi çalışmıyor (ACK ≠ RUNNING)
        else -> RobotDurum.STOPPED
    }
}

/**
 * Başlat butonu engeli. null → başlatılabilir. Sunucu config'i yoksa yerel varsayılanlar gönderilir
 * (sunucu doğrular); bu nedenle eksik config tek başına engel DEĞİLDİR (8.0.10 hatası).
 */
fun baslatmaEngeli(r: JSONObject?, veriHatasi: String?, mesgul: Boolean, gecerli: Boolean): String? = when {
    mesgul -> "Komut gönderiliyor…"
    r == null && veriHatasi != null -> "Robot durumu alınamadı: $veriHatasi"
    r == null -> "Robot durumu henüz doğrulanmadı"
    r.optBoolean("running") -> null                                   // durdurma her zaman serbest
    r.optJSONObject("pending") != null -> "Açık sanal pozisyon sonuçlanmadan ayar değişmez"
    r.optString("reason") in ENGEL_NEDENLERI -> "Güvenlik kilidi: " + r.optString("reason")
    !gecerli -> "Ayarlar geçersiz (tutar 1–1000, zarar sınırı 0,1–100, kaldıraç 1–3, en az bir vade)"
    else -> null
}

data class KomutSonuc(val basarili: Boolean, val kod: String, val mesaj: String)

/** HTTP hata metninden makine kodu: "HTTP 409: LATCHED" → "HTTP_409". */
fun hataKodu(e: Throwable?): String {
    val m = e?.message.orEmpty()
    return Regex("HTTP (\\d{3})").find(m)?.let { "HTTP_" + it.groupValues[1] } ?: when {
        "timeout" in m.lowercase() || "timed out" in m -> "TIMEOUT"
        "Failed to connect" in m || "ECONNREFUSED" in m || "Unable to resolve" in m -> "UNREACHABLE"
        else -> "CLIENT_ERROR"
    }
}

/**
 * cevap: POST /control yanıtı (null = istek başarısız), hata: istisna, sonra: komut sonrası taze GET durumu.
 * Başarı = sunucu reddetmedi VE taze durum istenen geçişi gösteriyor.
 */
fun komutSonucu(eylem: String, cevap: JSONObject?, hata: Throwable?, sonra: JSONObject?): KomutSonuc {
    if (cevap == null) return KomutSonuc(false, hataKodu(hata), "Komut sunucuya ulaşmadı: " + (hata?.message ?: "bilinmeyen hata").take(120))
    if (cevap.optString("schema") != "nexora.robot.proxy.v1")
        return KomutSonuc(false, "SCHEMA_MISMATCH", "Sunucu yanıtı robot sözleşmesine uymuyor")
    val red = (cevap.has("ok") && !cevap.optBoolean("ok", true)) || cevap.has("error") || cevap.has("hata")
    if (red) {
        val kod = cevap.optJSONObject("error")?.optString("code")?.takeIf { it.isNotEmpty() }
            ?: cevap.optString("code").ifEmpty { cevap.optString("error").ifEmpty { "REJECTED" } }
        val acik = cevap.optJSONObject("error")?.optString("message")?.takeIf { it.isNotEmpty() }
            ?: cevap.optString("hata").ifEmpty { cevap.optString("message") }
        return KomutSonuc(false, kod, "Sunucu reddetti: $kod" + if (acik.isNotEmpty()) " · $acik" else "")
    }
    val r = sonra ?: return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu yanıt verdi; yeni durum doğrulanamadı, yenileyin")
    // V21: durum, ACK'teki niyet revizyonundan eskiyse (önbellek/yarış) geçiş kanıtı sayılmaz
    val ackRev = cevap.optJSONObject("ack")?.optLong("intent_revision", -1L) ?: -1L
    if (ackRev >= 0 && r.has("intent_revision") && r.optLong("intent_revision") < ackRev)
        return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu durumu komuttan eski; yenileyin")
    val running = r.optBoolean("running")
    return when (eylem) {
        "start" -> if (running && r.optString("reason") == "PAUSED_DATA")
                       KomutSonuc(true, "RUNNING_PAUSED_DATA", "Robot başladı; veri bekleniyor: " + r.optString("pause_cause").ifEmpty { "bilinmiyor" })
                   else if (running) KomutSonuc(true, "RUNNING", "Sunucu onayladı: robot çalışıyor")
                   else KomutSonuc(false, "NOT_STARTED", "Sunucu yanıt verdi ama robot başlamadı" +
                        r.optString("reason").let { if (it.isNotEmpty()) ": $it" else "" })
        "stop" -> if (!running) KomutSonuc(true, "STOPPED", "Sunucu onayladı: robot durdu")
                  else KomutSonuc(false, "NOT_STOPPED", "Durdurma isteği alındı; robot henüz durmadı")
        else -> KomutSonuc(false, "UNKNOWN_ACTION", "Bilinmeyen komut")
    }
}
