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
    private val ok = JSONObject("""{"schema":"nexora.robot.proxy.v1"}""")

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
        assertEquals(RobotDurum.STOPPED, robotDurumu(JSONObject("""{"running":false}""")))
        assertEquals(RobotDurum.STARTING, robotDurumu(JSONObject("""{"running":false}"""), "start"))
        assertEquals(RobotDurum.STOPPING, robotDurumu(JSONObject("""{"running":true}"""), "stop"))
        assertEquals(RobotDurum.RUNNING, robotDurumu(JSONObject("""{"running":true,"worker_fresh":true}""")))
        assertEquals(RobotDurum.PAUSED, robotDurumu(JSONObject("""{"running":true,"reason":"PAUSED_DATA"}""")))
        assertEquals(RobotDurum.ERROR, robotDurumu(JSONObject("""{"running":true,"worker_fresh":false}""")))
        assertEquals(RobotDurum.BLOCKED, robotDurumu(JSONObject("""{"running":false,"reason":"LOSS_LIMIT"}""")))
    }

    @Test fun sahteBasariYok() {
        val calismiyor = JSONObject("""{"running":false,"reason":"PAUSED_DATA"}""")
        val s = komutSonucu("start", ok, null, calismiyor)
        assertFalse(s.basarili); assertEquals("NOT_STARTED", s.kod)
        assertTrue(komutSonucu("start", ok, null, JSONObject("""{"running":true}""")).basarili)
        assertEquals("STATE_UNVERIFIED", komutSonucu("start", ok, null, null).kod)
        assertTrue(komutSonucu("stop", ok, null, JSONObject("""{"running":false}""")).basarili)
    }

    @Test fun sunucuReddiVeAgHatasiKodlu() {
        val red = JSONObject("""{"schema":"nexora.robot.proxy.v1","ok":false,"error":{"code":"LATCHED","message":"risk kilidi"}}""")
        val s = komutSonucu("start", red, null, JSONObject("""{"running":true}"""))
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
