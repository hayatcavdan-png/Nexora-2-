package com.nexora.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.BeforeClass
import org.junit.Test
import java.io.File
import java.util.UUID
import java.util.concurrent.TimeUnit

/**
 * V22-12: izole APK–API–motor uçtan uca testi. APK'nin GERÇEK ağ katmanı (api(): HttpURLConnection, ETag, hata gövdesi)
 * ve komut zinciri (robotKomutCalistir → gecisiBekle → komutSonucu), GERÇEK server.py işleyicisine (kontrol zinciri açık,
 * geliştirme motoru, geçici DB, 127.0.0.1) karşı çalışır. Üretim yok, emir yok. python3 yoksa test ATLANIR (geçti sayılmaz).
 */
class RobotE2ETest {
    companion object {
        private var surec: Process? = null
        private lateinit var url: String
        private val anahtar = "e2e-" + UUID.randomUUID().toString().replace("-", "")

        private fun betik(): File? {
            var d: File? = File(System.getProperty("user.dir")).absoluteFile
            while (d != null) {
                File(d, "backend/robot_e2e_sunucu.py").takeIf { it.isFile }?.let { return it }
                d = d.parentFile
            }
            return null
        }

        @BeforeClass @JvmStatic fun kur() {
            val b = betik() ?: return
            val pb = ProcessBuilder("python3", "-I", b.absolutePath).redirectErrorStream(false)
            pb.environment()["NEXORA_E2E_KEY"] = anahtar
            val p = try { pb.start() } catch (e: Exception) { return }
            val satir = p.inputStream.bufferedReader().readLine()
            if (satir == null || !satir.startsWith("PORT ")) { p.destroy(); return }
            surec = p
            url = "http://127.0.0.1:" + satir.removePrefix("PORT ").trim()
        }

        @AfterClass @JvmStatic fun kapat() {
            surec?.let { it.outputStream.close(); if (!it.waitFor(5, TimeUnit.SECONDS)) it.destroyForcibly() }
        }
    }

    private fun hazir() = assumeTrue("python3 / backend sunucusu yok: E2E çalıştırılamadı", surec != null)

    private fun kayit(g: String): JSONObject? = robotKaydi(JSONObject(api(url, anahtar, "/nexora-robot", zamanAsimi = 10_000)), g)

    private fun baslat(g: String) = if (g == "scalp")
        JSONObject().put("group", "scalp").put("action", "start").put("mode", "auto").put("horizons", JSONArray(listOf(1, 3, 5)))
            .put("stake", 10.0).put("risk_enabled", true).put("loss_pct", 10.0).put("leverage", 1)
            .put("daily_profit_pct", JSONObject.NULL).put("loss_streak_limit", JSONObject.NULL)
    else JSONObject().put("group", "hl").put("action", "start").put("mode", "auto").put("horizons", JSONArray(listOf(15, 30, 60, 120, 180, 240)))
        .put("stake", 100.0).put("risk_enabled", true).put("loss_pct", 10.0).put("leverage", 2).put("tp_pct", 5)

    private fun yasamDongusu(g: String) {
        hazir()
        val diger = if (g == "scalp") "hl" else "scalp"
        val ilk = kayit(g)
        assertNotNull("sözleşmeye uygun durum (mode+scope, emir kapalı)", ilk)
        assertEquals(RobotDurum.STOPPED, robotDurumu(ilk, sentetikKabul = true))
        assertEquals("uygulama sentetik motoru doğrulanmış saymaz", RobotDurum.NOT_VERIFIED, robotDurumu(ilk))
        assertFalse(robotButonlari(ilk, null, false, true).baslat)
        assertTrue(robotButonlari(ilk, null, false, true, sentetikKabul = true).baslat)

        val adimlar = listOf(
            Triple(baslat(g), "RUNNING", RobotDurum.RUNNING),
            Triple(JSONObject().put("group", g).put("action", "pause"), "PAUSED", RobotDurum.PAUSED),
            Triple(JSONObject().put("group", g).put("action", "resume"), "RUNNING", RobotDurum.RUNNING),
            Triple(JSONObject().put("group", g).put("action", "stop"), "STOPPED", RobotDurum.STOPPED))
        for ((govde, kod, durum) in adimlar) {
            val girdi = govde.toString()
            val s = robotKomutCalistir(url, anahtar, govde, sinirMs = 10_000, sentetikKabul = true)
            assertTrue("$g ${govde.getString("action")}: ${s.kod} ${s.mesaj}", s.basarili)
            assertEquals(kod, s.kod)
            assertEquals("girdi değişmemeli", girdi, govde.toString())
            val r = kayit(g)
            assertEquals(durum, robotDurumu(r, sentetikKabul = true))
            assertEquals(r!!.getInt("intent_revision"), r.getInt("worker_revision"))         // V23-07: motor bu komutu uyguladı
            assertEquals("DEVELOPMENT_SYNTHETIC", r.getString("telemetry_source"))
            assertFalse("diğer robot etkilenmez", kayit(diger)!!.getBoolean("running"))
        }
        val son = kayit(g)!!
        assertEquals(ilk!!.getInt("intent_revision") + 4, son.getInt("intent_revision"))   // 4 komut = 4 niyet sürümü
        assertEquals("USER_STOP", son.getString("reason"))
    }

    @Test fun scalpingUctanUca() = yasamDongusu("scalp")

    @Test fun hyperliquidUctanUca() = yasamDongusu("hl")

    @Test fun uygulamaVarsayilaniSentetikMotoruBasariSaymaz() {     // V23-04: üretim APK yolu (sentetikKabul=false)
        hazir()
        val s = robotKomutCalistir(url, anahtar, baslat("hl"), sinirMs = 5_000)
        assertFalse(s.basarili); assertEquals("SYNTHETIC_ENGINE", s.kod)
        assertTrue(robotKomutCalistir(url, anahtar, JSONObject().put("group", "hl").put("action", "stop"), sinirMs = 5_000, sentetikKabul = true).basarili)
    }

    @Test fun yanlisAnahtarVeCalismayanRobotuDuraklatma() {
        hazir()
        val yanlis = robotKomutCalistir(url, "yanlis-anahtar-0000000000", JSONObject().put("group", "hl").put("action", "start"))
        assertFalse(yanlis.basarili); assertEquals("HTTP_401", yanlis.kod)
        val p = robotKomutCalistir(url, anahtar, JSONObject().put("group", "scalp").put("action", "pause"))
        assertFalse(p.basarili); assertEquals("HTTP_409", p.kod); assertTrue(p.mesaj, "NOT_RUNNING" in p.mesaj)
        val g = robotKomutCalistir(url, anahtar, JSONObject().put("group", "btc").put("action", "start"))
        assertFalse(g.basarili); assertEquals("HTTP_400", g.kod)
    }
}
