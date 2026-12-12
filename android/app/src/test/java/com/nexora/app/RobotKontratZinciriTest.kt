package com.nexora.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * V21 P0: cihaz–backend eşdeğer sözleşme zinciri. Fixture'lar backend/tests_nexora_claude/test_kontrol_zinciri.py
 * tarafından GERÇEK backend zinciriyle (api → yetki → depo → işçi) üretilir; burada APK'nın karar fonksiyonları
 * aynı yanıtlara uygulanır. Ağ/cihaz katmanı (HttpURLConnection, Compose) bu testte YOKTUR.
 */
class RobotKontratZinciriTest {
    private fun fx(ad: String): JSONObject {
        val m = javaClass.classLoader!!.getResource("robot_contract/$ad.json") ?: error("fixture yok: $ad")
        return JSONObject(m.readText())
    }

    /** MainActivity.robotKomut'un aynısı: POST → (HTTP≠200 ise api() istisnası) → taze GET → komutSonucu. */
    private fun zincir(ad: String): Pair<KomutSonuc, JSONObject?> {
        val f = fx(ad)
        val http = f.getInt("http")
        val ctl = f.getJSONObject("control")
        val grup = ctl.optString("group").ifEmpty { "hl" }
        val sonra = robotKaydi(f.getJSONObject("state"), grup)
        val s = if (http == 200) komutSonucu(f.getString("action"), ctl, null, sonra)
        else komutSonucu(f.getString("action"), null, ApiHttpHatasi(http, "HTTP $http: " + hataNedeni(ctl)), null)
        return s to sonra
    }

    @Test fun gecerliBaslatmaIkiMotorAyri() {
        for (ad in listOf("start_ok_hl", "start_ok_scalp")) {
            val (s, r) = zincir(ad)
            assertTrue(ad, s.basarili); assertEquals("RUNNING", s.kod)
            assertEquals(RobotDurum.RUNNING, robotDurumu(r))
            assertTrue(r!!.getBoolean("worker_fresh") && r.getBoolean("trading_ready"))
        }
        val diger = robotKaydi(fx("start_ok_hl").getJSONObject("state"), "scalp")
        assertEquals(RobotDurum.STOPPED, robotDurumu(diger))                    // diğer grup etkilenmedi
    }

    @Test fun gecerliDurdurma() {
        val (s, r) = zincir("stop_ok_hl")
        assertTrue(s.basarili); assertEquals("STOPPED", s.kod); assertEquals(RobotDurum.STOPPED, robotDurumu(r))
    }

    @Test fun tekrarTiklamaBasariliVeTekIsci() {
        val (s, r) = zincir("start_tekrar_scalp")
        assertTrue(s.basarili); assertEquals(RobotDurum.RUNNING, robotDurumu(r))
    }

    @Test fun yanlisGrupKodluRed() {
        val (s, _) = zincir("yanlis_grup")
        assertFalse(s.basarili); assertEquals("HTTP_400", s.kod); assertTrue(s.mesaj, "BAD_GROUP" in s.mesaj)
    }

    @Test fun modelEksikBaslatmaz() {
        val (s, r) = zincir("model_eksik_hl")
        assertFalse(s.basarili); assertEquals("HTTP_409", s.kod); assertTrue("MODEL_MISSING" in s.mesaj)
        assertEquals(RobotDurum.STOPPED, robotDurumu(r))
    }

    @Test fun riskVetosuGorunurEngel() {
        val (s, r) = zincir("risk_vetosu_scalp")
        assertFalse(s.basarili); assertTrue(s.mesaj, "LATCHED" in s.mesaj)
        assertEquals(RobotDurum.BLOCKED, robotDurumu(r))
        assertEquals("Güvenlik kilidi: RISK_STOP", baslatmaEngeli(r, null, mesgul = false, gecerli = true))
    }

    @Test fun staleVeGapYokSayilmaz() {                    // V22-04: çalışıyor ama hazır değil → başarı DEĞİL
        for ((ad, neden) in listOf("stale_hl" to "FEED_STALE", "gap_scalp" to "CONTINUITY_LOST", "future_ts_hl" to "FUTURE_TIMESTAMP")) {
            val (s, r) = zincir(ad)
            assertFalse(ad, s.basarili); assertEquals("RUNNING_NOT_READY", s.kod); assertTrue(s.mesaj, neden in s.mesaj)
            assertEquals(RobotDurum.PAUSED, robotDurumu(r))
            assertFalse(r!!.getBoolean("trading_ready"))
        }
    }

    @Test fun warmupCalisiyor() {
        val (s, r) = zincir("warmup_scalp")
        assertTrue(s.basarili); assertEquals("RUNNING_WARMUP", s.kod)
        assertEquals(RobotDurum.RUNNING, robotDurumu(r)); assertEquals("WARMUP", r!!.getString("model_state"))
    }

    @Test fun duraklatDevamGercekZincir() {                 // V22-10: backend'in ürettiği yanıtlar
        val (p, rp) = zincir("pause_ok_hl")
        assertTrue(p.mesaj, p.basarili); assertEquals("PAUSED", p.kod); assertEquals(RobotDurum.PAUSED, robotDurumu(rp))
        val (d, rd) = zincir("resume_ok_scalp")
        assertTrue(d.mesaj, d.basarili); assertEquals("RUNNING", d.kod); assertEquals(RobotDurum.RUNNING, robotDurumu(rd))
        val (red, _) = zincir("pause_red_scalp")
        assertFalse(red.basarili); assertEquals("HTTP_409", red.kod); assertTrue("NOT_RUNNING" in red.mesaj)
    }

    @Test fun zarfModeVeScopeBirlikte() {                   // V22-03
        for (ad in listOf("start_ok_hl", "pause_ok_hl", "yanlis_grup")) {
            val f = fx(ad)
            for (j in listOf(f.getJSONObject("control"), f.getJSONObject("state"))) {
                assertEquals(ad, "VIRTUAL_PROXY_ONLY", j.getString("mode")); assertEquals(ad, "VIRTUAL_PROXY_ONLY", j.getString("scope"))
                assertTrue(sanalKapsamGecerli(j))
            }
        }
    }

    @Test fun isciHatasiAckRunningDegil() {
        val (s, r) = zincir("isci_hata_hl")
        assertFalse(s.basarili); assertEquals("HTTP_503", s.kod); assertTrue("ENGINE_START_FAILED" in s.mesaj)
        assertEquals(RobotDurum.ERROR, robotDurumu(r))                         // niyet RUNNING, işçi değil
    }

    @Test fun manuelStopVeriToparlanincaKalkmaz() {
        val (s, r) = zincir("manuel_stop_hl")
        assertTrue(s.basarili); assertEquals("USER_STOP", r!!.getString("reason")); assertEquals(RobotDurum.STOPPED, robotDurumu(r))
    }

    @Test fun eskiDurumGecisKanitiSayilmaz() {
        val f = fx("start_ok_hl")
        val eski = robotKaydi(f.getJSONObject("state"), "hl")!!.put("intent_revision", 0).put("worker_revision", 0)
        val s = komutSonucu("start", f.getJSONObject("control"), null, eski)
        assertFalse(s.basarili); assertEquals("STATE_UNVERIFIED", s.kod)
    }

    @Test fun yanlisSemaVeZamanAsimi() {
        val ctl = fx("start_ok_hl").getJSONObject("control").put("schema", "nexora.robot.proxy.v0")
        assertEquals("SCHEMA_MISMATCH", komutSonucu("start", ctl, null, null).kod)
        assertEquals("TIMEOUT", komutSonucu("start", null, java.net.SocketTimeoutException("timeout"), null).kod)
        val st = fx("start_ok_hl").getJSONObject("state").put("orders_enabled", true)
        assertNull(robotKaydi(st, "hl"))                                          // emir açık görünen yanıt reddedilir
    }

    @Test fun telemetriAlanlariMevcut() {
        val r = robotKaydi(fx("start_ok_hl").getJSONObject("state"), "hl")!!
        assertNotNull(r.optString("worker_heartbeat_utc").takeIf { it.endsWith("Z") })
        assertTrue(r.has("model_hash") && r.has("feed_age_s") && r.has("intent_revision"))
    }
}
