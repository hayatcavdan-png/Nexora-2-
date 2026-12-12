package com.nexora.app

import org.json.JSONObject

/**
 * V20 P0 + V22: Robot yaşam döngüsü zincirinin saf (UI'sız, test edilebilir) sözleşmesi.
 * - Durum makinesi: STOPPED, STARTING, RUNNING, PAUSING, PAUSED, STOPPING, ERROR, BLOCKED, NOT_VERIFIED.
 * - Eksik/boolean olmayan `running` NOT_VERIFIED'dır (bilinmeyen değer "durdu" değildir).
 * - Komut başarısı: sunucu reddetmedi + taze durum istenen geçişi gösteriyor + geçiş kanıtı (niyet revizyonu /
 *   önceki durumdan fark) + başlat/devam için motor sağlığı ve veri tazeliği. running=true TEK BAŞINA başarı değildir.
 * - Buton etkinliği tek merkezden (robotButonlari): güvenlik kilidi / engel sözleşmesiyle aynı kaynak.
 */
enum class RobotDurum { STOPPED, STARTING, RUNNING, PAUSING, PAUSED, STOPPING, ERROR, BLOCKED, NOT_VERIFIED }

const val ROBOT_SEMA = "nexora.robot.proxy.v1"
const val SANAL_KAPSAM = "VIRTUAL_PROXY_ONLY"

private val ENGEL_NEDENLERI = setOf("LOSS_LIMIT", "LOSS_BUDGET", "RISK_STOP", "PROFIT_LOCK", "POLICY_BLOCKED")

/**
 * V22-03: mode/scope sözleşmesi. Robot uç noktası `mode`, olay uç noktası `scope` yayımlar; V22 sunucusu ikisini birden.
 * En az biri bulunmalı, bulunanların HEPSİ VIRTUAL_PROXY_ONLY olmalı (çelişki → red) ve orders_enabled gerçek false olmalı.
 */
fun sanalKapsamGecerli(j: JSONObject?): Boolean {
    if (j == null || j.opt("orders_enabled") != false) return false
    val alanlar = listOf("scope", "mode").filter { j.has(it) && !j.isNull(it) }.map { j.opt(it) }
    return alanlar.isNotEmpty() && alanlar.all { it == SANAL_KAPSAM }
}

/** Sunucu yanıtı sözleşmeye uymuyorsa null (fail-closed). */
fun robotKaydi(j: JSONObject?, grup: String): JSONObject? {
    if (j == null || j.optString("schema") != ROBOT_SEMA || !sanalKapsamGecerli(j)) return null
    return j.optJSONObject("robots")?.optJSONObject(grup)
}

private fun JSONObject.bool(k: String): Boolean? = opt(k) as? Boolean
private fun JSONObject.metin(k: String): String? = if (has(k) && !isNull(k)) optString(k).ifEmpty { null } else null

/** Sunucu kaydından durum. bekleyen: istemcide yanıtı beklenen komut ("start"/"stop"/"pause"/"resume"/null). */
fun robotDurumu(r: JSONObject?, bekleyen: String? = null): RobotDurum {
    val running = r?.bool("running") ?: return RobotDurum.NOT_VERIFIED       // V22-05: eksik running doğrulanmamıştır
    val neden = r.optString("reason")
    val isci = r.metin("worker_state")
    val niyet = r.metin("intent")
    return when {
        (bekleyen == "start" || bekleyen == "resume") && !running -> RobotDurum.STARTING
        bekleyen == "stop" && running -> RobotDurum.STOPPING
        bekleyen == "pause" && running -> RobotDurum.PAUSING
        isci == "STARTING" -> RobotDurum.STARTING
        isci == "STOPPING" -> RobotDurum.STOPPING
        isci == "PAUSING" -> RobotDurum.PAUSING
        neden in ENGEL_NEDENLERI -> RobotDurum.BLOCKED
        !running && (isci == "PAUSED" || niyet == "PAUSED") -> RobotDurum.PAUSED
        running && neden == "PAUSED_DATA" -> RobotDurum.PAUSED
        running && r.bool("worker_fresh") == false -> RobotDurum.ERROR
        running && r.bool("worker_fresh") == null -> RobotDurum.NOT_VERIFIED   // V22-04: sağlık bilinmiyor → RUNNING denmez
        running -> RobotDurum.RUNNING
        isci == "ERROR" || niyet == "RUNNING" -> RobotDurum.ERROR             // niyet RUNNING ama işçi çalışmıyor (ACK ≠ RUNNING)
        else -> RobotDurum.STOPPED
    }
}

/** V22-07: butonların tek kaynağı. engel: başlat/düzenle neden kapalı (null → açık). */
data class RobotButonlari(val baslat: Boolean, val durdur: Boolean, val duzenle: Boolean, val engel: String?)

fun robotButonlari(r: JSONObject?, veriHatasi: String?, mesgul: Boolean, gecerli: Boolean): RobotButonlari {
    val engel = baslatmaEngeli(r, veriHatasi, mesgul, gecerli)
    val calisiyor = r?.bool("running") == true
    // STOP önceliği: durdurulmamış her robot (çalışan, duraklatılmış, hata/asılı geçişte, niyeti RUNNING/PAUSED)
    // veri/kilit/model durumundan bağımsız durdurulabilir; yalnız komut sürerken değil.
    val isci = r?.metin("worker_state")
    val niyet = r?.metin("intent")
    val durdurulmamis = calisiyor || (isci != null && isci != "STOPPED") || niyet == "RUNNING" || niyet == "PAUSED"
    val durdur = !mesgul && durdurulmamis
    val kilitliAyar = durdurulmamis || r?.optJSONObject("pending") != null
    val duzenle = !mesgul && r != null && veriHatasi == null && r.bool("running") != null && !kilitliAyar &&
        r.optString("reason") !in ENGEL_NEDENLERI
    val baslat = duzenle && gecerli && engel == null
    return RobotButonlari(baslat, durdur, duzenle, if (durdurulmamis) null else engel)
}

/**
 * Başlat butonu engeli. null → başlatılabilir. Sunucu config'i yoksa yerel varsayılanlar gönderilir
 * (sunucu doğrular); bu nedenle eksik config tek başına engel DEĞİLDİR (8.0.10 hatası).
 */
fun baslatmaEngeli(r: JSONObject?, veriHatasi: String?, mesgul: Boolean, gecerli: Boolean): String? = when {
    mesgul -> "Komut gönderiliyor…"
    r == null && veriHatasi != null -> "Robot durumu alınamadı: $veriHatasi"
    r == null -> "Robot durumu henüz doğrulanmadı"
    r.bool("running") == null -> "Robot durumu doğrulanmadı (running alanı yok)"
    r.bool("running") == true -> null                                 // durdurma her zaman serbest
    veriHatasi != null -> "Robot durumu güncel değil: $veriHatasi"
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

/** Geçiş henüz görünmüyor olabilir: zaman sınırı içinde yeniden okunur (gecisiBekle). */
val GECICI_KODLAR = setOf("NOT_STARTED", "NOT_STOPPED", "PAUSE_PENDING", "STATE_UNVERIFIED", "TRANSITION_UNVERIFIED")

private fun gecisKaniti(eylem: String, cevap: JSONObject, r: JSONObject, once: JSONObject?): Boolean {
    val ack = cevap.optJSONObject("ack")
    if (ack?.bool("duplicate") == true) return true                       // aynı command_id: geçiş zaten kayıtlı
    val ackRev = ack?.optLong("intent_revision", -1L) ?: -1L
    if (ackRev >= 0 && r.has("intent_revision") && r.optLong("intent_revision") >= ackRev) return true
    val onceRun = once?.bool("running") ?: return false
    val onceIsci = once.metin("worker_state")
    return when (eylem) {
        "start", "resume" -> !onceRun && r.bool("running") == true
        "stop" -> onceRun && r.bool("running") == false
        "pause" -> onceIsci != "PAUSED" && (r.metin("worker_state") == "PAUSED" || r.metin("intent") == "PAUSED")
        else -> false
    }
}

/**
 * cevap: POST /control yanıtı (null = istek başarısız), hata: istisna, sonra: komut sonrası taze GET kaydı,
 * once: komuttan önceki kayıt (geçiş kanıtı için; yoksa yalnız niyet revizyonu kanıt sayılır).
 */
fun komutSonucu(eylem: String, cevap: JSONObject?, hata: Throwable?, sonra: JSONObject?, once: JSONObject? = null): KomutSonuc {
    if (cevap == null) return KomutSonuc(false, hataKodu(hata), "Komut sunucuya ulaşmadı: " + (hata?.message ?: "bilinmeyen hata").take(120))
    if (cevap.optString("schema") != ROBOT_SEMA)
        return KomutSonuc(false, "SCHEMA_MISMATCH", "Sunucu yanıtı robot sözleşmesine uymuyor")
    val red = (cevap.has("ok") && !cevap.optBoolean("ok", true)) || cevap.has("error") || cevap.has("hata")
    if (red) {
        val kod = cevap.optJSONObject("error")?.optString("code")?.takeIf { it.isNotEmpty() }
            ?: cevap.optString("code").ifEmpty { cevap.optString("error").ifEmpty { "REJECTED" } }
        val acik = cevap.optJSONObject("error")?.optString("message")?.takeIf { it.isNotEmpty() }
            ?: cevap.optString("hata").ifEmpty { cevap.optString("message") }
        return KomutSonuc(false, kod, "Sunucu reddetti: $kod" + if (acik.isNotEmpty()) " · $acik" else "")
    }
    if (!sanalKapsamGecerli(cevap)) return KomutSonuc(false, "SCOPE_MISMATCH", "Yanıt sanal kapsam (VIRTUAL_PROXY_ONLY, emir kapalı) doğrulamadı")
    val r = sonra ?: return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu yanıt verdi; yeni durum doğrulanamadı, yenileyin")
    val running = r.bool("running") ?: return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu durumunda running alanı yok")
    // V21: durum, ACK'teki niyet revizyonundan eskiyse (önbellek/yarış) geçiş kanıtı sayılmaz
    val ackRev = cevap.optJSONObject("ack")?.optLong("intent_revision", -1L) ?: -1L
    if (ackRev >= 0 && r.has("intent_revision") && r.optLong("intent_revision") < ackRev)
        return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu durumu komuttan eski; yenileyin")
    val isci = r.metin("worker_state")
    val neden = r.optString("reason").let { if (it.isNotEmpty()) ": $it" else "" }
    val kanit = gecisKaniti(eylem, cevap, r, once)
    return when (eylem) {
        "start", "resume" -> when {
            !running || (isci != null && isci != "RUNNING") ->
                KomutSonuc(false, "NOT_STARTED", "Sunucu yanıt verdi ama robot çalışmıyor$neden")
            !kanit -> KomutSonuc(false, "TRANSITION_UNVERIFIED", "Çalışma durumu bu komutun geçişi olarak doğrulanamadı")
            r.bool("worker_fresh") == null -> KomutSonuc(false, "HEALTH_UNVERIFIED", "Robot çalışıyor görünüyor; motor/veri sağlığı doğrulanmadı")
            r.bool("worker_fresh") == false || r.optString("reason") == "PAUSED_DATA" ->
                KomutSonuc(false, "RUNNING_NOT_READY", "Robot başladı ama işlem yapmaya hazır değil; veri: " +
                    r.optString("pause_cause").ifEmpty { r.optString("data_reason").ifEmpty { "bilinmiyor" } })
            r.optString("reason") == "WARMUP" || r.optString("model_state") == "WARMUP" ->
                KomutSonuc(true, "RUNNING_WARMUP", "Sunucu onayladı: robot çalışıyor, model ısınıyor")
            else -> KomutSonuc(true, "RUNNING", if (eylem == "resume") "Sunucu onayladı: robot devam ediyor" else "Sunucu onayladı: robot çalışıyor")
        }
        "stop" -> when {
            running || isci == "STOPPING" -> KomutSonuc(false, "NOT_STOPPED", "Durdurma isteği alındı; robot henüz durmadı")
            !kanit -> KomutSonuc(false, "TRANSITION_UNVERIFIED", "Durma bu komutun geçişi olarak doğrulanamadı")
            else -> KomutSonuc(true, "STOPPED", "Sunucu onayladı: robot durdu")
        }
        "pause" -> when {
            running || isci == "PAUSING" -> KomutSonuc(false, "PAUSE_PENDING", "Duraklatma isteği alındı; robot henüz duraklamadı")
            !(isci == "PAUSED" || (isci == null && r.metin("intent") == "PAUSED")) ->
                KomutSonuc(false, "NOT_PAUSED", "Robot duraklatılmış görünmüyor$neden")
            !kanit -> KomutSonuc(false, "TRANSITION_UNVERIFIED", "Duraklama bu komutun geçişi olarak doğrulanamadı")
            else -> KomutSonuc(true, "PAUSED", "Sunucu onayladı: robot duraklatıldı (açık pozisyon korunur)")
        }
        else -> KomutSonuc(false, "UNKNOWN_ACTION", "Bilinmeyen komut")
    }
}

/**
 * V22-06: STARTING/STOPPING/PAUSING geçişinin zaman sınırlı doğrulaması. Geçici kodlarda durum yeniden okunur
 * (adimlar kadar bekleyerek); sınır aşılırsa TRANSITION_TIMEOUT — asılı "başlatılıyor" kalmaz, sahte başarı da yok.
 * oku: taze GET kaydı (istisna → doğrulanamadı), bekle/simdi: test edilebilir saat.
 */
fun gecisiBekle(eylem: String, cevap: JSONObject?, hata: Throwable?, once: JSONObject?,
                oku: () -> JSONObject?, bekle: (Long) -> Unit, simdi: () -> Long,
                sinirMs: Long = 15_000, adimlar: List<Long> = listOf(1_000, 2_000, 4_000, 8_000)): KomutSonuc {
    val bas = simdi()
    var i = 0
    while (true) {
        val sonra = if (cevap == null) null else try { oku() } catch (e: Exception) { null }
        val s = komutSonucu(eylem, cevap, hata, sonra, once)
        if (s.kod !in GECICI_KODLAR) return s
        val adim = adimlar.getOrElse(i++) { adimlar.lastOrNull() ?: 1_000L }
        if (simdi() - bas + adim > sinirMs)
            return KomutSonuc(false, "TRANSITION_TIMEOUT", "Geçiş ${sinirMs / 1000} sn içinde doğrulanamadı (son: ${s.kod}); durumu yenileyin")
        bekle(adim)
    }
}

/**
 * V22-11/12: APK'nin robot komut zincirinin tamamı (UI'sız; IO iş parçacığında çağrılır, bloklar):
 * önceki durum → POST /nexora-robot/control (idempotent command_id) → zaman sınırlı geçiş doğrulaması.
 * Girdi değiştirilmez; command_id yoksa kopyaya eklenir. Uçtan uca JVM testi bu fonksiyonu gerçek sunucuya karşı çalıştırır.
 */
fun robotKomutCalistir(url: String, key: String, d: JSONObject,
                       bekle: (Long) -> Unit = { Thread.sleep(it) }, simdi: () -> Long = { System.currentTimeMillis() },
                       sinirMs: Long = 15_000): KomutSonuc {
    val grup = d.optString("group")
    val komut = JSONObject(d.toString())
    if (!komut.has("command_id")) komut.put("command_id", "apk-" + java.util.UUID.randomUUID())
    val oku = { robotKaydi(JSONObject(api(url, key, "/nexora-robot", zamanAsimi = 20_000)), grup) }
    val once = try { oku() } catch (e: Exception) { null }
    val (cevap, hata) = try {
        JSONObject(api(url, key, "/nexora-robot/control", true, komut.toString(), zamanAsimi = 20_000)) to null
    } catch (e: Exception) { null to e }
    return gecisiBekle(d.optString("action").lowercase(), cevap, hata, once, oku, bekle, simdi, sinirMs)
}
