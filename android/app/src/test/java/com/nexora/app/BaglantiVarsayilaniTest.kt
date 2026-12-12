package com.nexora.app

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** V31: APK'da sabit özel IP yok; varsayılan sunucu yalnız derleme özelliğinden gelir (varsayılan boş). */
class BaglantiVarsayilaniTest {
    @Test fun yerelAdresVarsayilanBossaBosKalir() = assertEquals("", baglantiOnerisi("http://127.0.0.1:8000", ""))

    @Test fun yerelAdresDerlemeVarsayilaniniOnerir() =
        assertEquals("https://sunucu.ornek:8443", baglantiOnerisi("http://127.0.0.1:8000", " https://sunucu.ornek:8443 "))

    @Test fun kayitliAdresAynenKorunur() =
        assertEquals("https://kendi.sunucum:8000", baglantiOnerisi("https://kendi.sunucum:8000", "https://baska:1"))

    @Test fun varsayilanDerlemedeBos() = assertEquals("", BuildConfig.NEXORA_VARSAYILAN_SUNUCU)

    @Test fun kaynaktaSabitIpAdresliUrlYok() {
        val kok = File("src/main/java")
        assertTrue("kaynak bulunamadı: ${kok.absolutePath}", kok.isDirectory)
        val desen = Regex("""https?://(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})""")
        val bulgular = kok.walkTopDown().filter { it.extension == "kt" }.flatMap { f ->
            desen.findAll(f.readText()).map { it.value }.filter { it != "http://127.0.0.1" }.map { "${f.name}: $it" }
        }.toList()
        assertEquals(emptyList<String>(), bulgular)
    }
}
