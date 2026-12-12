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

private val ENGEL_NEDENLERI = setOf("LOSS_LIMIT", "LOSS_BUDGET", "RISK_STOP", "PROFIT_LOCK", "POLICY_BLOCKED",
    // V26: gerçek motorun kendi kilitleri ve açık engel nedenleri (kilit otomatik kalkmaz; başlat kapalı)
    "LOSS_STREAK", "CAPITAL_LIMIT", "LATE_INVALIDATION", "UNKNOWN_HALT", "ENGINE_DB_MISSING", "ENGINE_LATCH_UNKNOWN",
    "ENGINE_STOPPED_EXTERNALLY")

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

const val SENTETIK_KAYNAK = "DEVELOPMENT_SYNTHETIC"

/** Sunucunun maske() ile aynı: sha256(command_id) ilk 12 hex. Ham kimlik loglanmaz/gösterilmez. */
fun komutMaskesi(cid: String): String =
    java.security.MessageDigest.getInstance("SHA-256").digest(cid.toByteArray()).joinToString("") { "%02x".format(it) }.take(12)

/**
 * V23-08: worker_state / running / worker_fresh / veri sürekliliği / revizyon arasında çelişki. null → tutarlı.
 * Çelişkili kayıt hiçbir zaman RUNNING/hazır/başarılı sayılmaz (fail-closed); durdurma yine serbesttir.
 */
fun durumCeliskisi(r: JSONObject): String? {
    val running = r.bool("running")
    val isci = r.metin("worker_state")
    val niyet = r.metin("intent")
    val taze = r.bool("worker_fresh")
    val gelecek = r.optJSONArray("future_timestamp_fields")
    val wrev = if (r.has("worker_revision") && !r.isNull("worker_revision")) r.optLong("worker_revision") else null
    val motor = r.bool("engine_running")                  // V26: gerçek motorun kalıcı durumu (yoksa null)
    return when {
        motor == true && running == false -> "motor çalışıyor ama zincir durmuş gösteriyor (uzlaştırma gerekli)"
        motor == false && running == true -> "running=true ama motor durmuş"
        running == true && isci != null && isci != "RUNNING" -> "running=true ama worker_state=$isci"
        running == true && niyet != null && niyet != "RUNNING" -> "running=true ama intent=$niyet"
        running == false && isci == "RUNNING" && niyet == "RUNNING" -> "işçi ve niyet RUNNING ama running=false"
        r.bool("trading_ready") == true && (running != true || taze != true) -> "trading_ready=true ama çalışmıyor/taze değil"
        taze == true && r.has("first_missing_seq") && !r.isNull("first_missing_seq") -> "worker_fresh=true ama veri sürekliliği kopuk"
        taze == true && r.has("heartbeat_age_s") && r.isNull("heartbeat_age_s") -> "worker_fresh=true ama kalp atışı bilinmiyor"
        taze == true && gelecek != null && gelecek.length() > 0 -> "worker_fresh=true ama gelecek tarihli telemetri var"
        taze == true && r.optString("reason") == "PAUSED_DATA" -> "worker_fresh=true ama reason=PAUSED_DATA"
        wrev != null && r.has("intent_revision") && wrev > r.optLong("intent_revision") -> "işçi revizyonu niyetten ileride"
        else -> null
    }
}

private fun JSONObject.sentetik() = metin("telemetry_source") == SENTETIK_KAYNAK

/**
 * Sunucu kaydından durum. bekleyen: istemcide yanıtı beklenen komut ("start"/"stop"/"pause"/"resume"/null).
 * sentetikKabul: yalnız izole testler true verir; uygulama sentetik motor telemetrisini asla doğrulanmış saymaz (V23-04).
 */
fun robotDurumu(r: JSONObject?, bekleyen: String? = null, sentetikKabul: Boolean = false): RobotDurum {
    val running = r?.bool("running") ?: return RobotDurum.NOT_VERIFIED       // V22-05: eksik running doğrulanmamıştır
    if (durumCeliskisi(r) != null) return RobotDurum.NOT_VERIFIED              // V23-08
    if (!sentetikKabul && r.sentetik()) return RobotDurum.NOT_VERIFIED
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

fun robotButonlari(r: JSONObject?, veriHatasi: String?, mesgul: Boolean, gecerli: Boolean, sentetikKabul: Boolean = false): RobotButonlari {
    val engel = baslatmaEngeli(r, veriHatasi, mesgul, gecerli, sentetikKabul)
    val calisiyor = r?.bool("running") == true
    // STOP önceliği: durdurulmamış her robot (çalışan, duraklatılmış, hata/asılı geçişte, niyeti RUNNING/PAUSED)
    // veri/kilit/model/çelişki durumundan bağımsız durdurulabilir; yalnız komut sürerken değil.
    val isci = r?.metin("worker_state")
    val niyet = r?.metin("intent")
    val durdurulmamis = calisiyor || (isci != null && isci != "STOPPED") || niyet == "RUNNING" || niyet == "PAUSED" ||
        r?.bool("engine_running") == true                  // V26: motor çalışıyorsa STOP uzlaştırma için açık
    val durdur = !mesgul && durdurulmamis
    val kilitliAyar = durdurulmamis || r?.optJSONObject("pending") != null
    val duzenle = !mesgul && r != null && veriHatasi == null && r.bool("running") != null && !kilitliAyar &&
        r.optString("reason") !in ENGEL_NEDENLERI && durumCeliskisi(r) == null && (sentetikKabul || !r.sentetik())
    val baslat = duzenle && gecerli && engel == null
    return RobotButonlari(baslat, durdur, duzenle, if (durdurulmamis) null else engel)
}

/**
 * Başlat butonu engeli. null → başlatılabilir. Sunucu config'i yoksa yerel varsayılanlar gönderilir
 * (sunucu doğrular); bu nedenle eksik config tek başına engel DEĞİLDİR (8.0.10 hatası).
 */
fun baslatmaEngeli(r: JSONObject?, veriHatasi: String?, mesgul: Boolean, gecerli: Boolean, sentetikKabul: Boolean = false): String? = when {
    mesgul -> "Komut gönderiliyor…"
    r == null && veriHatasi != null -> "Robot durumu alınamadı: $veriHatasi"
    r == null -> "Robot durumu henüz doğrulanmadı"
    r.bool("running") == null -> "Robot durumu doğrulanmadı (running alanı yok)"
    r.bool("running") == true -> null                                 // durdurma her zaman serbest
    durumCeliskisi(r) != null -> "Robot durumu çelişkili: " + durumCeliskisi(r)
    !sentetikKabul && r.sentetik() -> "Sentetik geliştirme motoru: üretimde başlatılamaz"
    veriHatasi != null -> "Robot durumu güncel değil: $veriHatasi"
    r.optJSONObject("pending") != null -> "Açık sanal pozisyon sonuçlanmadan ayar değişmez"
    r.optString("reason") in ENGEL_NEDENLERI -> "Güvenlik kilidi: " + r.optString("reason")
    !gecerli -> "Ayarlar geçersiz (tutar 1–1000, zarar sınırı 0,1–100, kaldıraç 1–3, en az bir vade)"
    else -> null
}

data class KomutSonuc(val basarili: Boolean, val kod: String, val mesaj: String)

/** HTTP hata metninden makine kodu: "HTTP 409: LATCHED" → "HTTP_409". */
fun hataKodu(e: Throwable?): String {
    if (e is GuvensizBaglanti) return "GUVENSIZ_BAGLANTI"
    val m = e?.message.orEmpty()
    return Regex("HTTP (\\d{3})").find(m)?.let { "HTTP_" + it.groupValues[1] } ?: when {
        "timeout" in m.lowercase() || "timed out" in m -> "TIMEOUT"
        "Failed to connect" in m || "ECONNREFUSED" in m || "Unable to resolve" in m -> "UNREACHABLE"
        else -> "CLIENT_ERROR"
    }
}

/** Geçiş henüz görünmüyor olabilir: zaman sınırı içinde yeniden okunur (gecisiBekle). */
val GECICI_KODLAR = setOf("NOT_STARTED", "NOT_STOPPED", "PAUSE_PENDING", "STATE_UNVERIFIED", "TRANSITION_UNVERIFIED", "ENGINE_PENDING")

/** Bir isteğin anlamlı olabilmesi için kalan en az süre (ms); altında yeni istek açılmaz. */
const val MIN_ISTEK_MS = 500L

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
 * V23-07: yanıt, niyet revizyonu ve motor durumu AYNI komuta mı ait? null → bağ doğrulandı; aksi: hata sonucu.
 * komutKimligi verilmişse yanıtın command_id/korelasyonu ve işçinin uyguladığı komut onunla eşleşmeli;
 * işçinin uyguladığı revizyon ACK revizyonuna eşit olmalı (gerideyse beklenir, ileride/başka komut → red).
 */
private fun komutBagi(cevap: JSONObject, r: JSONObject, komutKimligi: String?): KomutSonuc? {
    val ack = cevap.optJSONObject("ack")
    val ackRev = ack?.optLong("intent_revision", -1L) ?: -1L
    if (ackRev < 0) return KomutSonuc(false, "ACK_MISSING", "Sunucu komut onayı (niyet revizyonu) vermedi; komut–durum bağı doğrulanamadı")
    if (komutKimligi != null) {
        val maske = komutMaskesi(komutKimligi)
        val cid = cevap.metin("command_id")
        val kor = cevap.metin("correlation")
        if ((cid != null && cid != komutKimligi) || (kor != null && kor != maske))
            return KomutSonuc(false, "COMMAND_MISMATCH", "Yanıt bu komuta ait değil")
    }
    val durumRev = r.optLong("intent_revision", -1L)
    if (durumRev > ackRev) return KomutSonuc(false, "COMMAND_SUPERSEDED", "Bu komuttan sonra yeni komut uygulanmış; durumu yenileyin")
    if (!r.has("worker_revision"))
        return KomutSonuc(false, "ENGINE_REVISION_UNVERIFIED", "Sunucu motorun uyguladığı komutu bildirmiyor (worker_revision yok)")
    val wrev = if (r.isNull("worker_revision")) null else r.optLong("worker_revision")
    if (wrev == null || wrev < ackRev) return KomutSonuc(false, "ENGINE_PENDING", "Motor bu komutu henüz uygulamadı")
    if (wrev > ackRev) return KomutSonuc(false, "COMMAND_SUPERSEDED", "Motor daha yeni bir komutu uyguluyor")
    if (komutKimligi != null) {
        val wk = r.metin("worker_correlation")
        if (wk != null && wk != komutMaskesi(komutKimligi))
            return KomutSonuc(false, "COMMAND_MISMATCH", "Motorun uyguladığı komut bu komut değil")
    }
    return null
}

/**
 * cevap: POST /control yanıtı (null = istek başarısız), hata: istisna, sonra: komut sonrası taze GET kaydı,
 * once: komuttan önceki kayıt, komutKimligi: gönderilen command_id (V23-07 bağ doğrulaması),
 * sentetikKabul: yalnız izole testler (V23-04).
 */
/** V27-3: veri/tazelik nedeni okunur metin + ham kod. Öncelik pause_cause (motor), sonra data_reason (zincir).
 *  Eşikler sunucudadır (nabız 60 sn, besleme 90 sn); burada yalnız gösterilir. Bilinmeyen kod gizlenmez. */
private val VERI_NEDENLERI = mapOf(
    "WORKER_STALE" to "işçi nabzı bayat",
    "FEED_STALE" to "piyasa verisi bayat",
    "FUTURE_TIMESTAMP" to "zaman damgası gelecekte (saat kayması)",
    "CONTINUITY_LOST" to "veri sürekliliği koptu",
    "QUOTE_GAP" to "fiyat akışında boşluk",
    "SOURCE_UNAVAILABLE" to "veri kaynağına ulaşılamıyor",
    "MODEL_MISSING" to "model doğrulanamadı",
    "WARMUP" to "model ısınıyor",
)

fun veriNedeniMetni(r: JSONObject): String {
    val kod = r.metin("pause_cause") ?: r.metin("data_reason") ?: return "neden bilinmiyor"
    return "${VERI_NEDENLERI[kod] ?: "bilinmeyen neden"} [$kod]"
}

fun komutSonucu(eylem: String, cevap: JSONObject?, hata: Throwable?, sonra: JSONObject?, once: JSONObject? = null,
                komutKimligi: String? = null, sentetikKabul: Boolean = false): KomutSonuc {
    if (cevap == null) return KomutSonuc(false, hataKodu(hata), "Komut sunucuya ulaşmadı ya da yanıt süresi doldu (sonuç bilinmiyor; durumu yenileyin): " +
        (hata?.message ?: "bilinmeyen hata").take(120))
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
    if (!sentetikKabul && r.sentetik()) return KomutSonuc(false, "SYNTHETIC_ENGINE", "Sentetik geliştirme motoru yanıt verdi; gerçek motor doğrulanmadı")
    durumCeliskisi(r)?.let { return KomutSonuc(false, "STATE_CONTRADICTION", "Sunucu durumu çelişkili: $it") }
    // V21: durum, ACK'teki niyet revizyonundan eskiyse (önbellek/yarış) geçiş kanıtı sayılmaz
    val ackRev = cevap.optJSONObject("ack")?.optLong("intent_revision", -1L) ?: -1L
    if (ackRev >= 0 && r.has("intent_revision") && r.optLong("intent_revision") < ackRev)
        return KomutSonuc(false, "STATE_UNVERIFIED", "Sunucu durumu komuttan eski; yenileyin")
    komutBagi(cevap, r, komutKimligi)?.let { return it }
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
                KomutSonuc(false, "RUNNING_NOT_READY", "Robot başladı ama işlem yapmaya hazır değil; veri: " + veriNedeniMetni(r))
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

private fun zamanAsimi(sinirMs: Long, son: String) =
    KomutSonuc(false, "TRANSITION_TIMEOUT", "Geçiş ${sinirMs / 1000} sn içinde doğrulanamadı (son: $son); durumu yenileyin")

/**
 * V22-06 / V23-06: geçişin zaman sınırlı doğrulaması. Sınır, baslangicMs'ten (verilmezse ilk çağrıdan) itibaren TÜM
 * okumaları ve beklemeleri kapsar; son bekleme kalan süreye kırpılır ve sınırdan önce son bir okuma yapılır.
 * simdi MONOTONİK olmalıdır (System.nanoTime tabanlı; duvar saati değişimi sınırı bozmaz).
 */
fun gecisiBekle(eylem: String, cevap: JSONObject?, hata: Throwable?, once: JSONObject?,
                oku: () -> JSONObject?, bekle: (Long) -> Unit, simdi: () -> Long,
                sinirMs: Long = 15_000, adimlar: List<Long> = listOf(1_000, 2_000, 4_000, 8_000),
                baslangicMs: Long? = null, komutKimligi: String? = null, sentetikKabul: Boolean = false): KomutSonuc {
    val bas = baslangicMs ?: simdi()
    var i = 0
    while (true) {
        val sonra = if (cevap == null) null else try { oku() } catch (e: Exception) { null }
        val s = komutSonucu(eylem, cevap, hata, sonra, once, komutKimligi, sentetikKabul)
        if (s.kod !in GECICI_KODLAR) return s
        val kalan = sinirMs - (simdi() - bas)
        if (kalan <= MIN_ISTEK_MS) return zamanAsimi(sinirMs, s.kod)
        val adim = minOf(adimlar.getOrElse(i++) { adimlar.lastOrNull() ?: 1_000L }, kalan - MIN_ISTEK_MS)
        bekle(adim)
    }
}

private val istekHavuzu = java.util.concurrent.Executors.newCachedThreadPool { r -> Thread(r, "nexora-robot-istek").apply { isDaemon = true } }

/**
 * Kesin süre sınırlı istek: bağlantı + okuma TOPLAMI kalanMs'yi aşamaz (HttpURLConnection okuma zaman aşımı okuma başınadır;
 * bu yüzden çağrı ayrıca toplam süreyle kesilir). Süre dolarsa SocketTimeoutException — komutun sonucu BİLİNMİYOR sayılır.
 */
fun <T> sureliCalistir(kalanMs: Long, is_: () -> T): T {
    if (kalanMs < MIN_ISTEK_MS) throw java.net.SocketTimeoutException("deadline exhausted")
    val f = istekHavuzu.submit<T> { is_() }
    return try {
        f.get(kalanMs, java.util.concurrent.TimeUnit.MILLISECONDS)
    } catch (e: java.util.concurrent.TimeoutException) {
        f.cancel(true); throw java.net.SocketTimeoutException("deadline exceeded after ${kalanMs} ms")
    } catch (e: java.util.concurrent.ExecutionException) {
        throw (e.cause as? Exception) ?: e
    }
}

/** Monotonik milisaniye (duvar saati değişiminden etkilenmez). */
fun monotonikMs(): Long = System.nanoTime() / 1_000_000

/**
 * V22-11/12 + V23-06/07: APK'nin robot komut zincirinin tamamı (UI'sız; IO iş parçacığında çağrılır, bloklar):
 * önceki durum → POST /nexora-robot/control (idempotent command_id) → zaman sınırlı geçiş + komut bağı doğrulaması.
 * sinirMs, ön okuma, POST ve tüm doğrulama okumalarını BİRLİKTE kapsar (monotonik saat). Girdi değiştirilmez.
 * istek: (yol, post, gövde, zamanAsimiMs) → yanıt metni; varsayılan APK'nin api() katmanı.
 */
fun robotKomutCalistir(url: String, key: String, d: JSONObject,
                       bekle: (Long) -> Unit = { Thread.sleep(it) }, simdi: () -> Long = ::monotonikMs,
                       sinirMs: Long = 15_000, sentetikKabul: Boolean = false,
                       istek: (String, Boolean, String, Int) -> String = { yol, post, govde, za -> api(url, key, yol, post, govde, zamanAsimi = za) }
): KomutSonuc {
    val bas = simdi()
    fun kalan() = sinirMs - (simdi() - bas)
    val grup = d.optString("group")
    val eylem = d.optString("action").lowercase()
    val komut = JSONObject(d.toString())
    if (!komut.has("command_id")) komut.put("command_id", "apk-" + java.util.UUID.randomUUID())
    val cid = komut.getString("command_id")
    val oku = { val k = kalan(); robotKaydi(JSONObject(sureliCalistir(k) { istek("/nexora-robot", false, "", k.toInt()) }), grup) }
    // Ön okuma bütçenin en fazla üçte birini kullanır: POST'a her zaman süre kalır.
    val once = try {
        val k = minOf(kalan(), sinirMs / 3)
        robotKaydi(JSONObject(sureliCalistir(k) { istek("/nexora-robot", false, "", k.toInt()) }), grup)
    } catch (e: Exception) { null }
    if (kalan() <= MIN_ISTEK_MS) return zamanAsimi(sinirMs, "PRECHECK")
    val (cevap, hata) = try {
        val k = kalan()
        JSONObject(sureliCalistir(k) { istek("/nexora-robot/control", true, komut.toString(), k.toInt()) }) to null
    } catch (e: Exception) { null to e }
    return gecisiBekle(eylem, cevap, hata, once, oku, bekle, simdi, sinirMs, baslangicMs = bas,
        komutKimligi = cid, sentetikKabul = sentetikKabul)
}
