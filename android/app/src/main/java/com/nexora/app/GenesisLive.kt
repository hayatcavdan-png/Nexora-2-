
package com.nexora.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.util.Locale

private fun gf(x:Double):String =
    if(x.isFinite()) String.format(Locale.US,"%.2f",x) else "—"

internal fun LazyListScope.genesisLivePanel(d:UcDurum) {
    item(key="genesis_live_v11") { GenesisLive(d) }
}

@Composable
private fun GenesisLive(d:UcDurum) {
    val opened=d.acik                      // G12: panel durumu yükleyicide; kapalıyken ağ isteği yapılmaz
    val j=d.veri
    var simdi by remember { mutableStateOf(System.currentTimeMillis()/1000.0) }
    LaunchedEffect(opened) { while(opened) { simdi=System.currentTimeMillis()/1000.0; kotlinx.coroutines.delay(5_000) } }

    Card(Modifier.fillMaxWidth().padding(8.dp)) {
        Column(
            Modifier.padding(14.dp),
            verticalArrangement=Arrangement.spacedBy(10.dp)
        ) {
            Text("NEXORA GENESIS LIVE",style=MaterialTheme.typography.titleLarge)
            Text("V11 · Canlı AI araştırması")
            Text("İşlem yetkisi yok · Finansal onay bekleniyor",
                color=MaterialTheme.colorScheme.tertiary)

            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick={d.acik=!d.acik}) {
                    Text(if(opened) "Paneli kapat" else "Paneli aç")
                }
                OutlinedButton(onClick={d.yenile()}) {
                    Text("Yenile")
                }
            }

            if(opened) {
                if(d.hata!=null) {
                    Text("Canlı veri doğrulanamadı: ${g121HataMetni(d.hata)}",
                        color=MaterialTheme.colorScheme.error)
                } else if(j==null) {
                    CircularProgressIndicator()
                } else if(
                    j.optInt("schema")!=1 ||
                    j.optBoolean("activation",true) ||
                    j.optBoolean("financial_approval",true) ||
                    j.optBoolean("independent_validation",true) ||
                    j.optBoolean("stale",true) ||
                    j.optString("mode")!="RESEARCH_ONLY"
                ) {
                    Text(if (j.optBoolean("stale", true)) "Veri bayat: GENESIS özeti güncel değil (HTTP 503 sözleşmesi); değerler gösterilmiyor."
                         else "GENESIS güvenlik kontrolü başarısız (aktivasyon/onay bayrağı beklenmedik); değerler gösterilmiyor.",
                         color=MaterialTheme.colorScheme.error)
                } else {
                    val research=j.optJSONObject("research")
                    val memory=j.optJSONObject("memory")
                    val archive=j.optJSONObject("archive")
                    val profiles=research?.optJSONArray("profiles")
                    val metrics=memory?.optJSONArray("metrics")
                    val states=memory?.optJSONObject("states")

                    Text("ARAŞTIRMA MERKEZİ",
                        style=MaterialTheme.typography.titleMedium)

                    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                        GenesisStat("Canlı profil",
                            "${profiles?.length() ?: 0}",Modifier.weight(1f))
                        GenesisStat("Model arşivi",
                            "${archive?.optInt("unique_model_sha256") ?: 0}",
                            Modifier.weight(1f))
                    }

                    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                        GenesisStat("Tahmin hafızası",
                            "${memory?.optInt("predictions") ?: 0}",
                            Modifier.weight(1f))
                        GenesisStat("Sonuçlanan",
                            "${states?.optInt("RESOLVED") ?: 0}",
                            Modifier.weight(1f))
                    }

                    Text("Bekleyen: ${states?.optInt("PENDING") ?: 0}")
                    Text("İndekslenen araştırma: ${archive?.optInt("indexed_archive_members") ?: 0}")

                    val ages=j.optJSONObject("ages")
                    Text("Sunucuda veri yaşı: ${gf(ages?.optDouble("research") ?: Double.NaN)} sn")
                    Text("Telefonda son yenileme: ${d.ts?.let { gf(simdi-it) } ?: "—"} sn önce")

                    HorizontalDivider()
                    Text("CANLI UZMAN PROFİLLERİ",
                        style=MaterialTheme.typography.titleMedium)

                    val rows=(0 until (profiles?.length() ?: 0))
                        .mapNotNull { profiles?.optJSONObject(it) }

                    for(coin in listOf("BTC","ETH","SOL")) {
                        Text(coin,style=MaterialTheme.typography.titleLarge)

                        for(p in rows.filter{it.optString("coin")==coin}
                            .sortedBy{it.optInt("tf")}) {

                            val tf=p.optInt("tf")
                            val probability=p.optDouble("probability_diagnostic")
                            val metric=(0 until (metrics?.length() ?: 0))
                                .mapNotNull{metrics?.optJSONObject(it)}
                                .firstOrNull{
                                    it.optString("coin")==coin &&
                                    it.optInt("tf")==tf &&
                                    it.optString("model_sha")==p.optString("model_sha256")
                                }

                            Card(Modifier.fillMaxWidth()) {
                                Column(
                                    Modifier.padding(12.dp),
                                    verticalArrangement=Arrangement.spacedBy(6.dp)
                                ) {
                                    Text("$tf dk · WAIT",
                                        style=MaterialTheme.typography.titleMedium)
                                    Text("Araştırma yön olasılığı: %${gf(probability*100)}")
                                    if(probability.isFinite() && probability in 0.0..1.0) {
                                        LinearProgressIndicator(
                                            progress={probability.toFloat()},
                                            modifier=Modifier.fillMaxWidth()
                                        )
                                    }

                                    Text("Örnek: ${metric?.optInt("samples") ?: 0}")
                                    Text("Brier: ${gf(metric?.optDouble("brier") ?: Double.NaN)}")
                                    Text("Yön doğruluğu: %${gf((metric?.optDouble("direction_accuracy") ?: Double.NaN)*100)}")
                                    Text("Bağımsız doğrulama bekleniyor")
                                }
                            }
                        }
                    }
                    HorizontalDivider()
                    Text("Sonuçlar gecikmeli araştırma ölçümleridir. Kârlılık veya gerçek işlem kanıtı değildir.")
                }
            }
        }
    }
}

@Composable
private fun GenesisStat(label:String,value:String,modifier:Modifier) {
    Card(modifier) {
        Column(Modifier.padding(12.dp)) {
            Text(label,style=MaterialTheme.typography.labelMedium)
            Text(value,style=MaterialTheme.typography.headlineSmall)
        }
    }
}
