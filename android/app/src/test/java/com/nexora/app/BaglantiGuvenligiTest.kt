package com.nexora.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** V23-12: kimlik bilgisi (API anahtarı, oturum, borsa anahtarları) şifresiz genel ağa gönderilmez. */
class BaglantiGuvenligiTest {
    @Test fun guvenliAdresler() {
        for (u in listOf("https://ornek.com", "https://1.2.3.4:8443", "http://100.64.0.1:8000", "http://100.127.255.254:8000",
                         "http://127.0.0.1:8000", "http://localhost:8000", "http://10.0.2.2:8000", "http://192.168.1.20:8000",
                         "http://172.16.0.5:8000", "http://172.31.9.9", "http://nexora.tail1234.ts.net:8000", "http://[::1]:8000",
                         " http://100.100.1.1:8000/ "))
            assertTrue(u, gizliBilgiGonderilebilir(u))
    }

    @Test fun guvensizAdresler() {
        for (u in listOf("http://8.8.8.8:8000", "http://100.128.0.1:8000", "http://100.63.255.255", "http://172.32.0.1",
                         "http://ornek.com:8000", "http://ts.net.evil.com", "http://192.169.1.1", "ftp://100.64.0.1",
                         "http://1.2.3", "http://100.64.0.1.evil.com", "", "x"))
            assertFalse(u, gizliBilgiGonderilebilir(u))
    }

    @Test fun apiAnahtarliIstekGenelHttpyeGitmez() {
        try {
            api("http://203.0.113.7:8000", "gizli-anahtar", "/durum")
            fail("istek gönderilmemeliydi")
        } catch (e: GuvensizBaglanti) {
            assertTrue(e.message!!.contains("GUVENSIZ_BAGLANTI")); assertFalse(e.message!!.contains("gizli-anahtar"))
        }
        assertEquals("GUVENSIZ_BAGLANTI", hataKodu(GuvensizBaglanti("203.0.113.7")))
    }

    @Test fun anahtarsizGirisKayitGovdesiGenelHttpyeGitmez() {
        // Giriş/kayıt/parola sıfırlama gövdesinde parola, TOTP ve kod taşınır; anahtar/oturum olmasa da gönderilmez.
        Oturum.deger = ""
        for ((yol, post) in listOf("/uye/giris" to true, "/uye/kayit" to true, "/uye/sifre-sifirla" to true, "/herhangi" to true)) {
            try {
                api("http://203.0.113.7:8000", "", yol, post, "{\"parola\":\"gizli-parola\"}")
                fail("$yol gönderilmemeliydi")
            } catch (e: GuvensizBaglanti) { assertFalse(e.message!!.contains("gizli-parola")) }
        }
    }
}
