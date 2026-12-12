package com.nexora.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** V20 P0 başlatma zinciri: izole JVM testleri (üretim robotu yok, sentetik JSON). */
class RobotSozlesmeTest {
    private fun durum(grup: String, kayit: String, orders: Boolean = false) = JSONObject(
        """{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","orders_enabled":$orders,"robots":{"$grup":$kayit}}""")
    private val ok = JSONObject("""{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","scope":"VIRTUAL_PROXY_ONLY","orders_enabled":false,"ack":{"intent_revision":2,"worker_revision":2}}""")
    private fun k(s: String) = JSONObject(s)

    @Test fun sozlesmeDisiYanitFailClosed() {
        assertNull(robotKaydi(durum("hl", "{}", orders = true), "hl"))
        assertNull(robotKaydi(JSONObject("""{"schema":"x","robots":{"hl":{}}}"""), "hl"))
        assertNull(robotKaydi(null, "hl"))
        assertNotNull(robotKaydi(durum("hl", """{"running":false}"""), "hl"))
    }

    @Test fun eksikConfigBaslatmayiKilitlemez() {          // 8.0.10 kök neden
        val r = robotKaydi(durum("scalp", """{"running":false,"reason":"USER_STOP"}"""), "scalp")
        assertNull(baslatmaEngeli(r, null, mesgul = false, gecerli = true))
    }

    @Test fun engelNedeniSessizDegil() {
        assertEquals("Robot durumu henüz doğrulanmadı", baslatmaEngeli(null, null, false, true))
        assertTrue(baslatmaEngeli(null, "zaman aşımı", false, true)!!.contains("zaman aşımı"))
        assertEquals("Komut gönderiliyor…", baslatmaEngeli(null, null, true, true))
        val kilit = JSONObject("""{"running":false,"reason":"RISK_STOP"}""")
        assertTrue(baslatmaEngeli(kilit, null, false, true)!!.startsWith("Güvenlik kilidi"))
        val acik = JSONObject("""{"running":false,"pending":{"status":"OPEN"}}""")
        assertNotNull(baslatmaEngeli(acik, null, false, true))
        assertNotNull(baslatmaEngeli(JSONObject("""{"running":false}"""), null, false, false))
        assertNull(baslatmaEngeli(JSONObject("""{"running":true}"""), null, false, true))   // durdurma serbest
    }

    @Test fun durumMakinesi() {
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(null))
        assertEquals(RobotDurum.STOPPED, robotDurumu(k("""{"running":false}""")))
        assertEquals(RobotDurum.STARTING, robotDurumu(k("""{"running":false}"""), "start"))
        assertEquals(RobotDurum.STOPPING, robotDurumu(k("""{"running":true,"worker_fresh":true}"""), "stop"))
        assertEquals(RobotDurum.PAUSING, robotDurumu(k("""{"running":true,"worker_fresh":true}"""), "pause"))
        assertEquals(RobotDurum.RUNNING, robotDurumu(k("""{"running":true,"worker_fresh":true}""")))
        assertEquals(RobotDurum.PAUSED, robotDurumu(k("""{"running":true,"reason":"PAUSED_DATA"}""")))
        assertEquals(RobotDurum.PAUSED, robotDurumu(k("""{"running":false,"intent":"PAUSED","worker_state":"PAUSED"}""")))
        assertEquals(RobotDurum.ERROR, robotDurumu(k("""{"running":true,"worker_fresh":false}""")))
        assertEquals(RobotDurum.BLOCKED, robotDurumu(k("""{"running":false,"reason":"LOSS_LIMIT"}""")))
        assertEquals(RobotDurum.STARTING, robotDurumu(k("""{"running":false,"worker_state":"STARTING"}""")))
        assertEquals(RobotDurum.ERROR, robotDurumu(k("""{"running":false,"worker_state":"ERROR","intent":"STOPPED"}""")))
    }

    @Test fun eksikRunningNotVerified() {                    // V22-05
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(k("""{"reason":""}""")))
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(k("""{"running":null}""")))
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(k("""{"running":"true"}""")))          // tip yanlış: doğrulanmadı
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(k("""{"running":true}""")))             // sağlık alanı yok
        assertEquals("STATE_UNVERIFIED", komutSonucu("start", ok, null, k("""{"intent_revision":2}""")).kod)
        assertNotNull(baslatmaEngeli(k("""{"reason":""}"""), null, false, true))
        val b = robotButonlari(k("""{"reason":""}"""), null, false, true)
        assertFalse(b.baslat || b.duzenle || b.durdur)
    }

    @Test fun runningTekBasinaBasariDegil() {               // V22-04
        val hazir = """"running":true,"worker_state":"RUNNING","worker_fresh":true,"intent_revision":2,"worker_revision":2"""
        assertTrue(komutSonucu("start", ok, null, k("{$hazir}")).basarili)
        assertEquals("HEALTH_UNVERIFIED", komutSonucu("start", ok, null, k("""{"running":true,"intent_revision":2,"worker_revision":2}""")).kod)
        val bayat = komutSonucu("start", ok, null, k("""{"running":true,"worker_fresh":false,"reason":"PAUSED_DATA","pause_cause":"FEED_STALE","intent_revision":2,"worker_revision":2}"""))
        assertFalse(bayat.basarili); assertEquals("RUNNING_NOT_READY", bayat.kod); assertTrue("FEED_STALE" in bayat.mesaj)
        assertEquals("STATE_CONTRADICTION", komutSonucu("start", ok, null, k("""{"running":true,"worker_state":"STARTING","worker_fresh":true,"intent_revision":2,"worker_revision":2}""")).kod)
        // geçiş kanıtı yok (ACK revizyonu yok, önceki durum yok) → çalışıyor görünse de bu komutun sonucu değil
        val ackYok = k("""{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","orders_enabled":false}""")
        // V23-07: ACK (niyet revizyonu) yoksa komut–durum–motor bağı kurulamaz; önceki durumdan fark artık YETMEZ
        assertEquals("ACK_MISSING", komutSonucu("start", ackYok, null, k("{$hazir}")).kod)
        assertEquals("ACK_MISSING", komutSonucu("start", ackYok, null, k("{$hazir}"), once = k("""{"running":false}""")).kod)
        assertEquals("RUNNING_WARMUP", komutSonucu("start", ok, null, k("""{$hazir,"reason":"WARMUP","model_state":"WARMUP"}""")).kod)
    }

    @Test fun sahteBasariYok() {
        val calismiyor = k("""{"running":false,"reason":"PAUSED_DATA","intent_revision":2,"worker_revision":2}""")
        val s = komutSonucu("start", ok, null, calismiyor)
        assertFalse(s.basarili); assertEquals("NOT_STARTED", s.kod)
        assertEquals("STATE_UNVERIFIED", komutSonucu("start", ok, null, null).kod)
        assertTrue(komutSonucu("stop", ok, null, k("""{"running":false,"worker_state":"STOPPED","intent_revision":2,"worker_revision":2}""")).basarili)
        assertEquals("NOT_STOPPED", komutSonucu("stop", ok, null, k("""{"running":false,"worker_state":"STOPPING","intent_revision":2,"worker_revision":2}""")).kod)
    }

    @Test fun duraklatDevamSozlesmesi() {                    // V22-10
        val dur = k("""{"running":false,"intent":"PAUSED","worker_state":"PAUSED","intent_revision":2,"worker_revision":2}""")
        assertEquals("PAUSED", komutSonucu("pause", ok, null, dur).kod)
        assertEquals("PAUSE_PENDING", komutSonucu("pause", ok, null, k("""{"running":true,"worker_fresh":true,"intent_revision":2,"worker_revision":2}""")).kod)
        assertEquals("NOT_PAUSED", komutSonucu("pause", ok, null, k("""{"running":false,"intent":"STOPPED","worker_state":"STOPPED","intent_revision":2,"worker_revision":2}""")).kod)
        val devam = k("""{"running":true,"worker_state":"RUNNING","worker_fresh":true,"intent_revision":3,"worker_revision":3}""")
        assertTrue(komutSonucu("resume", ok.put("ack", k("""{"intent_revision":3,"worker_revision":3}""")), null, devam).basarili)
    }

    @Test fun kapsamSozlesmesiTek() {                         // V22-03
        assertTrue(sanalKapsamGecerli(k("""{"mode":"VIRTUAL_PROXY_ONLY","orders_enabled":false}""")))
        assertTrue(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY","orders_enabled":false}""")))
        assertTrue(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY","mode":"VIRTUAL_PROXY_ONLY","orders_enabled":false}""")))
        assertFalse(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY","mode":"LIVE","orders_enabled":false}""")))   // çelişki
        assertFalse(sanalKapsamGecerli(k("""{"orders_enabled":false}""")))
        assertFalse(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY"}""")))                       // emir alanı yok
        assertFalse(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY","orders_enabled":"false"}""")))  // tip yanlış
        assertFalse(sanalKapsamGecerli(k("""{"scope":"VIRTUAL_PROXY_ONLY","orders_enabled":true}""")))
        assertEquals("SCOPE_MISMATCH", komutSonucu("start", k("""{"schema":"nexora.robot.proxy.v1","mode":"LIVE","orders_enabled":false}"""), null, null).kod)
        assertNotNull(robotKaydi(k("""{"schema":"nexora.robot.proxy.v1","scope":"VIRTUAL_PROXY_ONLY","orders_enabled":false,"robots":{"hl":{}}}"""), "hl"))
    }

    @Test fun butonlarMerkezi() {                             // V22-07
        val durmus = k("""{"running":false,"reason":"USER_STOP"}""")
        robotButonlari(durmus, null, false, true).let { assertTrue(it.baslat && it.duzenle && !it.durdur); assertNull(it.engel) }
        robotButonlari(durmus, null, false, false).let { assertFalse(it.baslat); assertTrue(it.duzenle); assertNotNull(it.engel) }
        robotButonlari(durmus, null, true, true).let { assertFalse(it.baslat || it.durdur || it.duzenle) }      // komut sürerken
        robotButonlari(durmus, "zaman aşımı", false, true).let { assertFalse(it.baslat || it.duzenle); assertTrue(it.engel!!.contains("zaman aşımı")) }
        val kilit = k("""{"running":false,"reason":"RISK_STOP"}""")
        robotButonlari(kilit, null, false, true).let { assertFalse(it.baslat || it.duzenle); assertEquals("Güvenlik kilidi: RISK_STOP", it.engel) }
        val calisan = k("""{"running":true,"worker_fresh":false,"reason":"PAUSED_DATA"}""")
        robotButonlari(calisan, "ağ", false, false).let { assertTrue(it.durdur); assertFalse(it.baslat || it.duzenle); assertNull(it.engel) }  // STOP önceliği
        val acik = k("""{"running":false,"pending":{"status":"OPEN"}}""")
        robotButonlari(acik, null, false, true).let { assertFalse(it.baslat || it.duzenle) }
    }

    @Test fun durdurmaHerDurdurulmamisDurumdaAcik() {          // V22 inceleme bulgusu 3: STOP önceliği
        for (j in listOf("""{"running":false,"intent":"PAUSED","worker_state":"PAUSED"}""",
                         """{"running":false,"intent":"RUNNING","worker_state":"ERROR","worker_code":"TRANSITION_TIMEOUT:STARTING"}""",
                         """{"running":false,"intent":"STOPPED","worker_state":"STARTING"}""",
                         """{"running":false,"intent":"PAUSED","worker_state":"PAUSED","reason":"RISK_STOP"}""")) {
            val b = robotButonlari(k(j), "ağ hatası", false, true)
            assertTrue(j, b.durdur); assertFalse(j, b.baslat || b.duzenle)
        }
        robotButonlari(k("""{"running":false,"intent":"STOPPED","worker_state":"STOPPED"}"""), null, false, true)
            .let { assertFalse(it.durdur); assertTrue(it.baslat) }
        assertFalse(robotButonlari(k("""{"running":false,"intent":"PAUSED","worker_state":"PAUSED"}"""), null, true, true).durdur)
    }

    @Test fun komutRevizyonMotorBagi() {                       // V23-07
        val cid = "apk-test-1"
        val cevap = { rev: Int -> k("""{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","scope":"VIRTUAL_PROXY_ONLY","orders_enabled":false,
            "ok":true,"command_id":"$cid","correlation":"${komutMaskesi(cid)}","ack":{"intent_revision":$rev}}""") }
        val hazir = { irev: Int, wrev: String, wk: String -> k("""{"running":true,"worker_state":"RUNNING","worker_fresh":true,
            "intent_revision":$irev,"worker_revision":$wrev,"worker_correlation":$wk}""") }
        val dogru = "\"${komutMaskesi(cid)}\""
        assertTrue(komutSonucu("start", cevap(3), null, hazir(3, "3", dogru), komutKimligi = cid).basarili)
        assertEquals("ENGINE_PENDING", komutSonucu("start", cevap(3), null, hazir(3, "2", dogru), komutKimligi = cid).kod)
        assertEquals("ENGINE_PENDING", komutSonucu("start", cevap(3), null, hazir(3, "null", "null"), komutKimligi = cid).kod)
        assertEquals("COMMAND_SUPERSEDED", komutSonucu("start", cevap(3), null, hazir(4, "4", "\"baska\""), komutKimligi = cid).kod)
        assertEquals("COMMAND_MISMATCH", komutSonucu("start", cevap(3), null, hazir(3, "3", "\"baskakomut01\""), komutKimligi = cid).kod)
        assertEquals("COMMAND_MISMATCH", komutSonucu("start", cevap(3), null, hazir(3, "3", dogru), komutKimligi = "apk-baska").kod)
        val eskiSunucu = k("""{"running":true,"worker_state":"RUNNING","worker_fresh":true,"intent_revision":3}""")
        assertEquals("ENGINE_REVISION_UNVERIFIED", komutSonucu("start", cevap(3), null, eskiSunucu, komutKimligi = cid).kod)
        assertTrue("ENGINE_PENDING" in GECICI_KODLAR); assertFalse("COMMAND_MISMATCH" in GECICI_KODLAR)
        assertEquals("6fde27d933d0", komutMaskesi("gizli-cmd-77"))   // backend kontrol.maske() ile aynı
        assertTrue(Regex("^[0-9a-f]{12}$").matches(komutMaskesi("apk-test-1")))
    }

    @Test fun celiskilerFailClosed() {                          // V23-08
        val celiskili = listOf(
            """{"running":true,"worker_state":"PAUSED","worker_fresh":true}""",
            """{"running":true,"intent":"STOPPED","worker_state":"RUNNING","worker_fresh":true}""",
            """{"running":false,"intent":"RUNNING","worker_state":"RUNNING"}""",
            """{"running":false,"trading_ready":true,"worker_fresh":true}""",
            """{"running":true,"worker_state":"RUNNING","worker_fresh":true,"first_missing_seq":4182}""",
            """{"running":true,"worker_state":"RUNNING","worker_fresh":true,"heartbeat_age_s":null}""",
            """{"running":true,"worker_state":"RUNNING","worker_fresh":true,"future_timestamp_fields":["feed_recv_ms"]}""",
            """{"running":true,"worker_state":"RUNNING","worker_fresh":true,"reason":"PAUSED_DATA"}""",
            """{"running":false,"intent_revision":2,"worker_revision":3}""")
        for (j in celiskili) {
            val r = k(j)
            assertNotNull(j, durumCeliskisi(r))
            assertEquals(j, RobotDurum.NOT_VERIFIED, robotDurumu(r))
            assertEquals(j, "STATE_CONTRADICTION", komutSonucu("stop", ok, null, r).kod)
            assertFalse(j, robotButonlari(r, null, false, true).baslat)
        }
        // çelişkili ama durdurulmamış robot yine DURDURULABİLİR
        assertTrue(robotButonlari(k(celiskili[0]), null, false, true).durdur)
        assertNull(durumCeliskisi(k("""{"running":true,"worker_state":"RUNNING","intent":"RUNNING","worker_fresh":true,"trading_ready":true,
            "first_missing_seq":null,"heartbeat_age_s":1.5,"future_timestamp_fields":[],"intent_revision":2,"worker_revision":2}""")))
    }

    @Test fun sentetikMotorUygulamadaDogrulanmaz() {           // V23-04 (istemci savunması)
        val r = k("""{"running":true,"worker_state":"RUNNING","worker_fresh":true,"telemetry_source":"DEVELOPMENT_SYNTHETIC","intent_revision":2,"worker_revision":2}""")
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(r))
        assertEquals(RobotDurum.RUNNING, robotDurumu(r, sentetikKabul = true))
        assertEquals("SYNTHETIC_ENGINE", komutSonucu("start", ok, null, r).kod)
        val durmus = k("""{"running":false,"telemetry_source":"DEVELOPMENT_SYNTHETIC"}""")
        robotButonlari(durmus, null, false, true).let { assertFalse(it.baslat || it.duzenle); assertTrue(it.engel!!.startsWith("Sentetik")) }
        assertTrue(robotButonlari(durmus, null, false, true, sentetikKabul = true).baslat)
    }

    @Test fun toplamSureTumIstekleriKapsarMonotonik() {        // V23-06
        var t = 0L
        val saat = { t }
        // her istek 4 sn sürüyor ve durum hiç doğrulanmıyor: toplam 15 sn'yi AŞMAMALI (eskiden 3×20 sn + beklemeler)
        val yavas: (String, Boolean, String, Int) -> String = { yol, post, _, za ->
            assertTrue("istek zaman aşımı kalan süreyi aşmamalı: $za", za <= 15_000)
            t += 4_000
            if (post) """{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","orders_enabled":false,"ok":true,"ack":{"intent_revision":1}}"""
            else """{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","orders_enabled":false,"robots":{"hl":{"running":false,"worker_state":"STARTING","intent_revision":1,"worker_revision":null}}}"""
        }
        val s = robotKomutCalistir("http://x", "k", k("""{"group":"hl","action":"start"}"""), bekle = { t += it }, simdi = saat, istek = yavas)
        assertEquals("TRANSITION_TIMEOUT", s.kod)
        assertTrue("toplam süre $t ms", t <= 15_000 + 4_000)          // son istek en çok kalan süre kadar (sureliCalistir keser)
        // gerçek zaman: asılı istek toplam sınırla kesilir
        val bas = System.nanoTime()
        val asili = robotKomutCalistir("http://x", "k", k("""{"group":"hl","action":"stop"}"""), sinirMs = 1_500,
            istek = { _, _, _, _ -> Thread.sleep(10_000); "{}" })
        val gecen = (System.nanoTime() - bas) / 1_000_000
        assertFalse(asili.basarili); assertTrue("asılı istek ${gecen} ms sürdü", gecen < 3_000)
    }

    @Test fun gecisZamanSinirli() {                           // V22-06
        var t = 0L; val beklemeler = mutableListOf<Long>()
        val bekle: (Long) -> Unit = { beklemeler += it; t += it }
        val hazir = k("""{"running":true,"worker_state":"RUNNING","worker_fresh":true,"intent_revision":2,"worker_revision":2}""")
        val okumalar = ArrayDeque(listOf(k("""{"running":false,"worker_state":"STARTING","intent_revision":2,"worker_revision":2}"""), null, hazir))
        val s = gecisiBekle("start", ok, null, null, { okumalar.removeFirst() }, bekle, { t })
        assertTrue(s.kod, s.basarili); assertEquals(listOf(1_000L, 2_000L), beklemeler)
        t = 0; beklemeler.clear()
        val asili = gecisiBekle("start", ok, null, null, { k("""{"running":false,"worker_state":"STARTING","intent_revision":2,"worker_revision":2}""") }, bekle, { t })
        assertEquals("TRANSITION_TIMEOUT", asili.kod); assertFalse(asili.basarili)
        assertTrue(t <= 15_000); assertTrue("NOT_STARTED" in asili.mesaj)
        t = 0
        val red = gecisiBekle("start", k("""{"schema":"nexora.robot.proxy.v1","ok":false,"error":{"code":"LATCHED"}}"""), null, null, { error("okunmamalı") }, bekle, { t })
        assertEquals("LATCHED", red.kod); assertEquals(0L, t)                                   // red beklenmez
        assertEquals("TIMEOUT", gecisiBekle("stop", null, java.net.SocketTimeoutException("timeout"), null, { error("x") }, bekle, { t }).kod)
        val istisna = gecisiBekle("stop", ok, null, null, { throw java.io.IOException("ağ") }, bekle, { t })
        assertEquals("TRANSITION_TIMEOUT", istisna.kod)
    }

    @Test fun sunucuReddiVeAgHatasiKodlu() {
        val red = JSONObject("""{"schema":"nexora.robot.proxy.v1","ok":false,"error":{"code":"LATCHED","message":"risk kilidi"}}""")
        val s = komutSonucu("start", red, null, k("""{"running":true,"worker_fresh":true}"""))
        assertFalse(s.basarili); assertEquals("LATCHED", s.kod)
        assertEquals("HTTP_409", komutSonucu("start", null, IllegalStateException("HTTP 409: LATCHED"), null).kod)
        assertEquals("TIMEOUT", komutSonucu("start", null, java.net.SocketTimeoutException("Read timed out"), null).kod)
        assertEquals("UNREACHABLE", komutSonucu("start", null, java.io.IOException("Failed to connect to /100.1.1.1"), null).kod)
        assertEquals("SCHEMA_MISMATCH", komutSonucu("start", JSONObject("{}"), null, null).kod)
    }

    @Test fun hataGovdesiAyristirma() {
        assertEquals("yetki yok", hataNedeni(JSONObject("""{"hata":"yetki yok"}""")))
        assertEquals("LATCHED · risk", hataNedeni(JSONObject("""{"error":{"code":"LATCHED","message":"risk"}}""")))
        assertEquals("DB_BUSY", hataNedeni(JSONObject("""{"code":"DB_BUSY"}""")))
        assertEquals("", hataNedeni(JSONObject("{}")))
    }
}
