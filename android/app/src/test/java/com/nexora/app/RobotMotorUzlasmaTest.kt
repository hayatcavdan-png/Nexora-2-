package com.nexora.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** V26: APK durumu ↔ gerçek motor (engine_running) uzlaştırması ve motor kilitleri. Taban: V25 gerçek motor fikstürleri. */
class RobotMotorUzlasmaTest {
    private fun kayit(ad: String, g: String): JSONObject {
        val f = JSONObject((javaClass.classLoader!!.getResource("robot_contract/$ad.json") ?: error(ad)).readText())
        return robotKaydi(f.getJSONObject("state"), g)!!
    }

    @Test fun motorCalisirkenZincirDurmusGorunurseCeliskiVeStopAcik() {
        for (g in listOf("scalp", "hl")) {
            val r = kayit("real_stop_ok_$g", g).put("engine_running", true).put("reason", "ENGINE_STATE_MISMATCH")
            assertNotNull(g, durumCeliskisi(r))
            assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(r, null))
            val b = robotButonlari(r, null, mesgul = false, gecerli = true)
            assertTrue("$g: STOP motoru uzlaştırmak için açık olmalı", b.durdur)
            assertFalse("$g: çelişkide başlat kapalı", b.baslat)
        }
    }

    @Test fun zincirCalisiyorDerkenMotorDurmussaCeliski() {
        val r = kayit("real_start_ok_hl", "hl").put("engine_running", false)
        assertNotNull(durumCeliskisi(r))
        assertEquals(RobotDurum.NOT_VERIFIED, robotDurumu(r, null))
    }

    @Test fun motorKilitleriEngelSayilir() {
        for (k in listOf("LOSS_STREAK", "CAPITAL_LIMIT", "LATE_INVALIDATION", "ENGINE_DB_MISSING", "ENGINE_LATCH_UNKNOWN",
                         "UNKNOWN_HALT", "ENGINE_STOPPED_EXTERNALLY")) {
            val r = kayit("real_stop_ok_scalp", "scalp").put("reason", k).put("engine_running", false)
            assertEquals(k, RobotDurum.BLOCKED, robotDurumu(r, null))
            assertFalse(k, robotButonlari(r, null, mesgul = false, gecerli = true).baslat)
        }
    }

    @Test fun uyumluMotorDurumuDegismez() {
        val r = kayit("real_start_ok_scalp", "scalp").put("engine_running", true)
        assertEquals(RobotDurum.RUNNING, robotDurumu(r, null))
        val s = kayit("real_stop_ok_scalp", "scalp").put("engine_running", false)
        assertEquals(RobotDurum.STOPPED, robotDurumu(s, null))
    }
}
