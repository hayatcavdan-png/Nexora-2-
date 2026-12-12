package com.nexora.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** V27-3: tazelik/veri nedenleri kullanıcıya AYRI gösterilir (kod korunur); bilinmeyen neden asla "taze" sayılmaz. */
class RobotTazelikNedeniTest {
    private val ok = JSONObject("""{"schema":"nexora.robot.proxy.v1","mode":"VIRTUAL_PROXY_ONLY","scope":"VIRTUAL_PROXY_ONLY","orders_enabled":false,"ack":{"intent_revision":2,"worker_revision":2}}""")
    private fun r(vararg p: Pair<String, Any?>) = JSONObject().apply { p.forEach { (k, v) -> put(k, v ?: JSONObject.NULL) } }

    @Test fun herNedenAyriMetinVeKod() {
        val kodlar = listOf("WORKER_STALE", "FEED_STALE", "FUTURE_TIMESTAMP", "CONTINUITY_LOST", "QUOTE_GAP",
            "SOURCE_UNAVAILABLE", "MODEL_MISSING")
        val metinler = kodlar.map { veriNedeniMetni(r("worker_fresh" to false, "data_reason" to it)) }
        kodlar.zip(metinler).forEach { (k, m) -> assertTrue(m, "[$k]" in m) }
        assertEquals(kodlar.size, metinler.map { it.substringBefore(" [") }.toSet().size)   // metinler birbirinden farklı
    }

    @Test fun pauseCauseOncelikli() {
        val m = veriNedeniMetni(r("pause_cause" to "CONTINUITY_LOST", "data_reason" to "FEED_STALE"))
        assertTrue(m, "[CONTINUITY_LOST]" in m)
    }

    @Test fun bilinmeyenKodGizlenmez() {
        val m = veriNedeniMetni(r("data_reason" to "YENI_KOD"))
        assertTrue(m, "[YENI_KOD]" in m); assertTrue(m, "bilinmeyen" in m)
        assertTrue(veriNedeniMetni(r()), "bilinmiyor" in veriNedeniMetni(r()))
        assertTrue(veriNedeniMetni(r("data_reason" to null)), "bilinmiyor" in veriNedeniMetni(r("data_reason" to null)))
    }

    @Test fun calisiyorAmaHazirDegilMesajiNedeniAyirir() {
        for (k in listOf("WORKER_STALE", "FEED_STALE", "FUTURE_TIMESTAMP", "CONTINUITY_LOST")) {
            val sonra = r("running" to true, "worker_fresh" to false, "data_reason" to k, "intent_revision" to 2, "worker_revision" to 2)
            val s = komutSonucu("start", ok, null, sonra)
            assertFalse(s.basarili); assertEquals("RUNNING_NOT_READY", s.kod); assertTrue(s.mesaj, "[$k]" in s.mesaj)
        }
    }
}
