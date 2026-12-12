package com.nexora.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** V25: GERÇEK nexora_robot motoru + adaptör + gerçek server.py'nin ürettiği yanıtlar (test_v25_gercek_motor_e2e.py yazar).
 *  Uygulama varsayılanlarıyla (sentetikKabul=false, komut kimliği bağlı) değerlendirilir; Scalping ve Hyperliquid ayrı. */
class RobotGercekMotorKontratTest {
    private fun fx(ad: String): JSONObject =
        JSONObject((javaClass.classLoader!!.getResource("robot_contract/$ad.json") ?: error("fixture yok: $ad")).readText())

    private fun sonuc(ad: String, g: String, cid: String): Pair<KomutSonuc, JSONObject?> {
        val f = fx(ad); val http = f.getInt("http"); val ctl = f.getJSONObject("control")
        val sonra = robotKaydi(f.getJSONObject("state"), g)
        val s = if (http == 200) komutSonucu(f.getString("action"), ctl, null, sonra, komutKimligi = cid)
                else komutSonucu(f.getString("action"), null, ApiHttpHatasi(http, "HTTP $http: " + hataNedeni(ctl)), null)
        return s to sonra
    }

    @Test fun gercekMotorBaslatmaIkiRobotAyriDogrulanir() {
        for (g in listOf("scalp", "hl")) {
            val (s, r) = sonuc("real_start_ok_$g", g, "v25-e2e-start-$g")
            assertTrue(g + ": " + s.mesaj, s.basarili); assertEquals("RUNNING", s.kod)
            assertEquals(RobotDurum.RUNNING, robotDurumu(r!!, null))
            assertNull(durumCeliskisi(r))
            assertEquals("NEXORA_ROBOT_PROXY_V1", r.getString("telemetry_source"))      // sentetik değil: üretimde kabul
            val diger = robotKaydi(fx("real_start_ok_$g").getJSONObject("state"), if (g == "scalp") "hl" else "scalp")
            assertEquals(RobotDurum.STOPPED, robotDurumu(diger!!, null))
        }
    }

    @Test fun gercekMotorDurdurma() {
        for (g in listOf("scalp", "hl")) {
            val (s, r) = sonuc("real_stop_ok_$g", g, "v25-e2e-stop-$g")
            assertTrue(g + ": " + s.mesaj, s.basarili); assertEquals("STOPPED", s.kod)
            assertEquals(RobotDurum.STOPPED, robotDurumu(r!!, null))
        }
    }

    @Test fun duraklatmaDesteklenmiyorBasariSayilmaz() {
        for (g in listOf("scalp", "hl")) {
            val (s, _) = sonuc("real_pause_unsupported_$g", g, "v25-e2e-pause-$g")
            assertFalse(s.basarili); assertTrue(s.mesaj, s.mesaj.contains("PAUSE_UNSUPPORTED"))
            val r = robotKaydi(fx("real_pause_unsupported_$g").getJSONObject("state"), g)
            assertEquals(RobotDurum.RUNNING, robotDurumu(r!!, null))                    // motor hâlâ çalışıyor, öyle gösterilir
        }
    }

    @Test fun motorKilidiGorunurVeBaslatmaz() {
        val (s, _) = sonuc("real_latched_hl", "hl", "v25-e2e-latched")
        assertFalse(s.basarili); assertTrue(s.mesaj, s.mesaj.contains("LOSS_LIMIT"))
    }
}
