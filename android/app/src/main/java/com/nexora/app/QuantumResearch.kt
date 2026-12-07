package com.nexora.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.Locale

private data class QRow(val task:String,val coin:String,val tf:Int,val regime:Int,val formula:String,val threshold:String,val n:Int,val wr:Double?,val pf:Double?,val net:Double,val lag:Int,val status:String)
private data class QData(val profiles:Int,val blocked:Int,val files:Int,val rows:List<QRow>)
private fun JSONObject.num(k:String):Double? = if (isNull(k)) null else optDouble(k).takeIf { it.isFinite() }
private fun qfmt(v:Double?):String = v?.let { String.format(Locale.US,"%.2f",it) } ?: "—"
internal fun LazyListScope.quantumResearchPanel() {
    item(key="quantum_research_v3") { QuantumResearchPanel() }
}
@Composable private fun QuantumResearchPanel() {
    val ctx=LocalContext.current.applicationContext
    var opened by remember { mutableStateOf(false) }
    var data by remember { mutableStateOf<QData?>(null) }
    var error by remember { mutableStateOf(false) }
    var task by remember { mutableStateOf("V2.2") }
    var coin by remember { mutableStateOf("Tümü") }
    var onlyPositive by remember { mutableStateOf(false) }
    var page by remember { mutableIntStateOf(0) }
    LaunchedEffect(opened) {
        if(opened && data==null) {
            error=false
            try {
                data=withContext(Dispatchers.IO) {
                    val j=JSONObject(ctx.assets.open("quantum_research.json").bufferedReader().use { it.readText() })
                    require(j.getInt("schema")==1 && !j.getBoolean("activation"))
                    val a=j.getJSONArray("rows"); val p=j.getJSONArray("profiles")
                    val r=(0 until a.length()).map { i -> val x=a.getJSONObject(i)
                        require(!x.getBoolean("activation"))
                        QRow(x.getString("task"),x.getString("coin"),x.getInt("tf"),x.optInt("regime",-1),x.getString("formula"),if(x.isNull("threshold")) "—" else x.optString("threshold"),x.optInt("n"),x.num("winrate"),x.num("pf"),x.getDouble("net"),x.optInt("lag"),x.getString("status")) }
                    QData(p.length(),(0 until p.length()).count{p.getJSONObject(it).optString("status")=="DATA_BLOCKED"},j.getInt("verified_files"),r)
                }
            } catch(e:kotlinx.coroutines.CancellationException) { throw e } catch(e:Exception) { error=true }
        }
    }
    Card(modifier=Modifier.fillMaxWidth().padding(8.dp)) {
        Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Text("NEXORA QUANTUM · Araştırma",style=MaterialTheme.typography.titleLarge)
            Text("V2.2 + V3 • Tarihsel araştırma • İşlem yetkisi yok")
            OutlinedButton(onClick={opened=!opened}) { Text(if(opened) "Paneli kapat" else "Eğitim sonuçlarını aç") }
            if(opened) {
                val d=data
                if(error) Text("Araştırma arşivi okunamadı. Mevcut işlem motorları etkilenmedi.")
                else if(d==null) CircularProgressIndicator()
                else {
                    Text("${d.profiles} profil kaydı · ${d.blocked} DATA_BLOCKED · ${d.files} doğrulanan dosya")
                    Text("${d.rows.size} değerlendirme · Bağımsız dış test eksik · Finansal onay 0")
                    Text("Kaggle tarihsel sonuçlarıdır; canlı SHADOW performansı değildir. Stres senaryoları bağımsız işlem sayılmaz.")
                    QSelect("Araştırma",task,listOf("V2.2","V3_MEGA","PARAMETER","ADAPTIVE","INTELLIGENCE","FACTORY")){task=it;page=0}
                    QSelect("Coin",coin,listOf("Tümü","BTC","ETH","SOL")){coin=it;page=0}
                    Row { Checkbox(checked=onlyPositive,onCheckedChange={onlyPositive=it;page=0}); Text("Yalnız pozitif tarihsel sonuçlar",modifier=Modifier.padding(top=12.dp)) }
                    val filtered=remember(d,task,coin,onlyPositive){d.rows.filter{it.task==task&&(coin=="Tümü"||it.coin==coin)&&(!onlyPositive||it.net>0)}.sortedByDescending{it.net}}
                    val totalPages=maxOf(1,(filtered.size+14)/15)
                    val safePage=page.coerceIn(0,totalPages-1)
                    Text("${filtered.size} kayıt · Sayfa ${safePage+1}/$totalPages")
                    for(r in filtered.drop(safePage*15).take(15)) {
                        HorizontalDivider()
                        Text("${r.coin} · ${r.tf} dk · Rejim ${r.regime} · ${r.status}",style=MaterialTheme.typography.titleSmall)
                        Text(r.formula)
                        Text("Eşik ${r.threshold} · Gecikme ${r.lag} mum · n=${r.n}")
                        Text("Başarı %${qfmt(r.wr?.times(100))} · PF ${qfmt(r.pf)} · Net birim ${qfmt(r.net)}")
                    }
                    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(enabled=safePage>0,onClick={page=safePage-1}){Text("Önceki")}
                        OutlinedButton(enabled=safePage+1<totalPages,onClick={page=safePage+1}){Text("Sonraki")}
                    }
                }
            }
        }
    }
}
@Composable private fun QSelect(label:String,value:String,options:List<String>,select:(String)->Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box { OutlinedButton(onClick={expanded=true}){Text("$label: $value")}; DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}) { options.forEach { v -> DropdownMenuItem(text={Text(v)},onClick={expanded=false;select(v)}) } } }
}
