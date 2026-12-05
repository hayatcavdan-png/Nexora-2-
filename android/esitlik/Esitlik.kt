import com.nexora.app.NexoraModel
import org.json.JSONObject
import java.io.File

fun main(args: Array<String>) {
    val d = File(args[0]); var hata = 0
    for (ad in listOf("lgb", "xgb", "skl")) {
        val bayt = File(d, "$ad.nexora-model.json").readBytes()
        val b = JSONObject(File(d, "$ad.beklenen.json").readText())
        val m = NexoraModel.yukle(bayt, b.getString("sha"))
        val X = b.getJSONArray("X"); val pe = b.getJSONArray("p"); var azami = 0.0
        for (i in 0 until X.length()) {
            val s = X.getJSONArray(i); val x = DoubleArray(s.length()) { if (s.isNull(it)) Double.NaN else s.getDouble(it) }
            azami = maxOf(azami, Math.abs(m.tahmin(x) - pe.getDouble(i)))
        }
        val ok = azami <= 1e-12 && m.isinmaBar == b.getInt("isinma") && !m.isinmaTamam(b.getInt("isinma") - 1) && m.isinmaTamam(b.getInt("isinma"))
        println("$ad n=${X.length()} azami_fark=$azami isinma=${m.isinmaBar} ${if (ok) "TAMAM" else "HATA"}"); if (!ok) hata++
        // kurcalama: tek bayt değişirse dosya SHA reddi
        val k = bayt.copyOf(); k[k.size / 2] = (k[k.size / 2] + 1).toByte()
        try { NexoraModel.yukle(k, b.getString("sha")); println("  kurcalama KABUL EDİLDİ (HATA)"); hata++ } catch (e: NexoraModel.GecersizPaket) { println("  kurcalama reddi: ${e.message}") }
    }
    // döngü/sınır saldırısı: çocuk indeksi kendine işaret eder
    val kotu = JSONObject(String(File(d, "lgb.nexora-model.json").readBytes()))
    kotu.getJSONObject("model").getJSONArray("agaclar").getJSONObject(0).getJSONArray("l").put(0, 0)
    try { NexoraModel.yukle(kotu.toString().toByteArray()); println("döngülü ağaç KABUL (HATA)"); hata++ } catch (e: NexoraModel.GecersizPaket) { println("döngülü ağaç reddi: ${e.message}") }
    val surum = JSONObject(String(File(d, "skl.nexora-model.json").readBytes())).put("surum", "nexora-model/2")
    try { NexoraModel.yukle(surum.toString().toByteArray()); hata++ } catch (e: NexoraModel.GecersizPaket) { println("sürüm reddi: ${e.message}") }
    println(if (hata == 0) "SONUÇ: TAMAM" else "SONUÇ: $hata HATA"); if (hata != 0) System.exit(1)
}
