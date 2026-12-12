package com.nexora.app

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import org.json.JSONArray

private fun robotState(d: UcDurum, g: String): JSONObject? = robotKaydi(d.veri, g)
private fun robVal(j: JSONObject?, k: String) = if (j == null || j.isNull(k)) "—" else j.optString(k, "—")
private fun robotLabel(r: JSONObject?, error: Boolean): String = when {
    r == null || error -> "Durum doğrulanmadı"
    r.opt("running") !is Boolean -> "Durum doğrulanmadı"
    r.optString("reason") == "USER_PAUSE" -> "Kullanıcı duraklattı"
    r.optString("reason") == "USER_STOP" -> "Kullanıcı durdurdu"
    r.optString("reason") == "PAUSED_DATA" -> "Veri bekleniyor · " + veriNedeniMetni(r)
    r.optString("reason") == "LOSS_LIMIT" || r.optString("reason") == "LOSS_BUDGET" -> "Zarar sınırında durdu"
    !r.optBoolean("running") -> "Durduruldu · " + robVal(r, "reason")
    !r.optBoolean("worker_fresh") -> "Veri güncelliği doğrulanmadı · " + veriNedeniMetni(r)
    r.optString("reason") == "ENTRY_LIQUIDITY" -> "Son girişte likidite yetersiz · yeni sinyal bekleniyor"
    r.optJSONObject("pending") != null -> "Sanal pozisyon · " + robVal(r.optJSONObject("pending"), "status")
    else -> when (r.optString("model_state")) {
        "WARMUP" -> "Model 21 dakikalık geçmişi bekliyor"
        "HOLD" -> "Model HOLD · uygun sinyal yok"
        "SIGNAL" -> "Model sinyali var · giriş bekleniyor"
        "DATA_ERROR" -> "Model verisi doğrulanamadı"
        else -> "Sinyal bekleniyor"
    }
}

@Composable
fun NexoraRobotNav(d: UcDurum, scalp: () -> Unit, hl: () -> Unit, ai: () -> Unit) {
    CamKart {
        Text("NEXORA", color = Nx.Nane, fontSize = 26.sp, fontWeight = FontWeight.Bold)
        Text("Özgün indikatör · Bağımsız sanal robotlar", color = Nx.Soluk, fontSize = 13.sp)
        Button(onClick = scalp, modifier = Modifier.fillMaxWidth()) { Text("SCALPING · 1 / 3 / 5 dk") }
        Button(onClick = hl, modifier = Modifier.fillMaxWidth()) { Text("HYPERLIQUID · LONG / SHORT") }
        TextButton(onClick = ai) { Text("Mevcut yapay zekâ merkezi") }
        for (g in listOf("scalp", "hl")) {
            val r = robotState(d, g)
            Text((if (g == "scalp") "Scalping" else "Hyperliquid") + ": " +
                robotLabel(r, d.hata != null),
                color = Nx.Soluk, fontSize = 13.sp)
        }
    }
}
@Composable
fun NexoraRobotPanel(d: UcDurum, group: String, send: (JSONObject, (String) -> Unit) -> Unit) {
    val r = robotState(d, group)
    val cfg = r?.optJSONObject("config")
    val scalp = group == "scalp"
    val running = r?.optBoolean("running") == true
    val pending = r?.optJSONObject("pending")
    var auto by rememberSaveable(group) { mutableStateOf(true) }
    var one by rememberSaveable(group) { mutableStateOf(true) }
    var three by rememberSaveable(group) { mutableStateOf(true) }
    var five by rememberSaveable(group) { mutableStateOf(true) }
    var stake by rememberSaveable(group) { mutableStateOf(if (scalp) "10" else "100") }
    var risk by rememberSaveable(group) { mutableStateOf(true) }
    var limit by rememberSaveable(group) { mutableStateOf("10") }
    var lev by rememberSaveable(group) { mutableStateOf("1") }
    var tp by rememberSaveable(group) { mutableStateOf(5) }
    var dailyProfit by rememberSaveable(group) { mutableStateOf("") }
    var streak by rememberSaveable(group) { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    // Server configuration is authoritative. Local state is only an editable draft.
    val savedLev = cfg?.optDouble("leverage", Double.NaN)?.takeIf { it in listOf(1.0, 2.0, 3.0) }?.toInt()?.toString()
    val savedStake = cfg?.optDouble("stake", Double.NaN)?.takeIf { it.isFinite() }?.toString()
    val savedLimit = cfg?.optDouble("loss_pct", Double.NaN)?.takeIf { it.isFinite() }?.toString()
    val savedRisk = cfg?.let { if (it.has("risk_enabled") && !it.isNull("risk_enabled")) it.optBoolean("risk_enabled") else null }
    val savedAuto = cfg?.optString("mode")?.let { if (it == "auto") true else if (it == "manual") false else null }
    val savedTf = cfg?.optJSONArray("horizons")?.let { a -> (0 until a.length()).map { a.optInt(it) }.toSet() }
    val savedTp = cfg?.optInt("tp_pct")?.takeIf { it in listOf(3,5,10,20) }
    val savedDaily = cfg?.optDouble("daily_profit_pct", Double.NaN)?.takeIf { it.isFinite() }?.toString()
    val savedStreak = cfg?.optInt("loss_streak_limit")?.takeIf { it in 1..100 }?.toString()
    val locked = running || pending != null
    LaunchedEffect(group, savedLev, savedStake, savedLimit, savedRisk, savedAuto, savedTf, savedTp, savedDaily, savedStreak, locked) {
        savedLev?.let { lev = it }
        tp = savedTp ?: 5
        dailyProfit = savedDaily ?: ""
        streak = savedStreak ?: ""
        savedStake?.let { stake = it }
        savedLimit?.let { limit = it }
        savedRisk?.let { risk = it }
        savedAuto?.let { auto = it }
        savedTf?.let { one = 1 in it; three = 3 in it; five = 5 in it }
    }
    val shownLev = if (locked) savedLev else lev
    val shownStake = if (locked) savedStake ?: "—" else stake
    val shownLimit = if (locked) savedLimit ?: "—" else limit
    val shownRisk = if (locked) savedRisk == true else risk
    val shownAuto = if (locked) savedAuto == true else auto
    val tf = listOfNotNull(1.takeIf { one }, 3.takeIf { three }, 5.takeIf { five })
    val amount = stake.replace(',', '.').toDoubleOrNull()
    val loss = limit.replace(',', '.').toDoubleOrNull()
    val leverage = lev.toDoubleOrNull()
    val daily = dailyProfit.replace(',', '.').toDoubleOrNull()
    val streakLimit = streak.toIntOrNull()
    val scalpValid = (dailyProfit.isBlank() || (daily != null && daily in 0.1..100.0)) &&
        (streak.isBlank() || (streakLimit != null && streakLimit in 1..100))
    val valid = (!scalp || scalpValid) && amount != null && amount in 1.0..1000.0 && loss != null && loss in 0.1..100.0 &&
        leverage != null && leverage in 1.0..3.0 && (!scalp || auto || tf.isNotEmpty())
    // V20 P0: eksik sunucu config'i başlatmayı kalıcı olarak kilitliyordu (cfg != null şartı). Sunucu doğrular.
    val butonlar = robotButonlari(r, d.hata, busy, valid)          // V22-07: tek merkezden etkinlik + engel
    val editable = butonlar.duzenle
    val engel = butonlar.engel
    CamKart {
        Text(if (scalp) "SCALPING AI ROBOT" else "HYPERLIQUID AI ROBOT", color = Nx.Nane, fontSize = 20.sp, fontWeight = FontWeight.Bold)
        Text("SANAL GÖZLEM SİMÜLASYONU · Gerçek emir yok", color = Nx.Kehribar, fontSize = 13.sp)
        VeriDurumu(d.ts, d.hata) { d.yenile() }
        if (d.hata != null && r != null) Text("Son doğrulanmış robot görünümü", color = Nx.Kehribar, fontSize = 12.sp)
        Text(robotLabel(r, d.hata != null), color = if (d.hata == null && r?.optBoolean("worker_fresh") == true && running && r?.optString("reason") != "PAUSED_DATA") Nx.Nane else Nx.Kehribar)
        Text("Sanal bakiye: " + robVal(r, "equity") + " USD", color = Nx.Metin, fontSize = 21.sp, fontWeight = FontWeight.Bold)
        val daily = r?.optJSONObject("daily")
        Text("Bugün (UTC) K/Z: " + robVal(daily, "net_usd") + " USD", color = Nx.Metin, fontSize = 15.sp)
        Text("Kazanç " + robVal(daily,"win") + " · Kayıp " + robVal(daily,"loss") + " · Geçersiz " + robVal(daily,"invalid"), color = Nx.Soluk, fontSize = 12.sp)
        val models = r?.optJSONObject("model")
        if (models != null) {
            for (asset in models.keys().asSequence().sorted()) {
                val horizons = models.optJSONObject(asset)?.optJSONObject("horizons") ?: continue
                val labels = (if (scalp) listOf(1, 3, 5) else listOf(15, 30, 60, 120, 180, 240)).mapNotNull { tf ->
                    val slot = horizons.optJSONObject(tf.toString()) ?: return@mapNotNull null
                    val state = slot.optString("state", "DATA_ERROR")
                    "$tf dk " + if (state == "SIGNAL") robVal(slot, "direction") else state
                }
                if (labels.isNotEmpty()) Text("$asset · " + labels.joinToString(" · "), color = Nx.Soluk, fontSize = 12.sp)
            }
        }
        val position = r?.optJSONObject("position")
        if (position != null) {
            val remaining = if (d.hata == null) position.optLong("remaining_ms", -1) else -1
            Text("Giriş " + robVal(position, "entry_price") + " · Güncel " + robVal(position, "mark_price") +
                " · K/Z " + robVal(position, "mark_pnl") + " USD", color = Nx.Soluk, fontSize = 12.sp)
            Text("Nominal " + robVal(position, "nominal_usd") + " USD · Teminat " + robVal(position, "margin_usd") +
                " USD · Kalan " + (if (remaining >= 0) "${remaining / 60000} dk ${remaining / 1000 % 60} sn" else "—"),
                color = Nx.Soluk, fontSize = 12.sp)
        }
        if (pending != null) Text("Sanal pozisyon: " + robVal(pending,"asset") + " " + robVal(pending,"direction") + " · " + robVal(pending,"horizon") + " dk · " + robVal(pending,"status"), color = Nx.Metin)
        if (!scalp && cfg != null) Text("Sunucuda kayıtlı kaldıraç: " + (savedLev?.let { it + "x" } ?: "—") + if (d.hata != null) " (son alınan)" else "", color = Nx.Metin, fontSize = 14.sp)
        if (running || pending != null) Text("Sunucudaki tutar: " + robVal(cfg,"stake") + " USD · Zarar sınırı: " + if (cfg?.optBoolean("risk_enabled") == true) robVal(cfg,"loss_pct") + "%" else "kapalı", color = Nx.Soluk, fontSize = 12.sp)
    }
    Spacer(Modifier.height(12.dp))
    CamKart {
        Text("İşlem ve risk ayarları", color = Nx.Metin, fontWeight = FontWeight.Bold)
        if (scalp) {
            Row { Checkbox(checked = shownAuto, onCheckedChange = { auto = it }, enabled = editable); Text("NEXORA otomatik vade seçimi", color = Nx.Metin, modifier = Modifier.padding(top = 14.dp)) }
            Row { Checkbox(if (locked) savedTf?.contains(1) == true else one, { one = it }, enabled = editable && !auto); Text("1 dk", color = Nx.Metin, modifier = Modifier.padding(top = 14.dp))
                Checkbox(if (locked) savedTf?.contains(3) == true else three, { three = it }, enabled = editable && !auto); Text("3 dk", color = Nx.Metin, modifier = Modifier.padding(top = 14.dp))
                Checkbox(if (locked) savedTf?.contains(5) == true else five, { five = it }, enabled = editable && !auto); Text("5 dk", color = Nx.Metin, modifier = Modifier.padding(top = 14.dp)) }
        } else {
            Text("Otomatik LONG / SHORT · 15 / 30 / 60 / 120 / 180 / 240 dk", color = Nx.Nane, fontSize = 13.sp)
            Text("Sanal kaldıraç (nominal / teminat)", color = Nx.Soluk)
            Text("Nominal sabit kalır; kaldıraç yalnız teminatı değiştirir.", color = Nx.Soluk, fontSize = 12.sp)
            val displayMargin = shownStake.toDoubleOrNull()?.let { n -> shownLev?.toDoubleOrNull()?.let { l -> n / l } }
            if (displayMargin != null) Text("Sanal teminat: " + String.format(java.util.Locale.US, "%.2f", displayMargin) + " USD", color = Nx.Metin, fontSize = 13.sp)
            Row { listOf("1","2","3").forEach { x -> TextButton(onClick = { lev = x }, enabled = editable) { Text(x + "x" + if (shownLev == x) " ✓" else "") } } }
        }
        if (scalp) {
            OutlinedTextField(value = if (locked) savedDaily.orEmpty() else dailyProfit,
                onValueChange = { dailyProfit = it }, enabled = editable, singleLine = true,
                label = { Text("Günlük kâr hedefi % (isteğe bağlı)") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = if (locked) savedStreak.orEmpty() else streak,
                onValueChange = { streak = it }, enabled = editable, singleLine = true,
                label = { Text("Ardışık kayıp sınırı (isteğe bağlı)") }, modifier = Modifier.fillMaxWidth())
        } else {
            Text("Nominal kâr alma hedefi · Zarar kesme %10", color = Nx.Soluk)
            Row {
                listOf(3, 5, 10, 20).forEach { value ->
                    TextButton(onClick = { tp = value }, enabled = editable) {
                        Text("%$value" + if (value == (if (locked) savedTp else tp)) " ✓" else "")
                    }
                }
            }
        }
        OutlinedTextField(value = shownStake, onValueChange = { stake = it }, enabled = editable, singleLine = true, label = { Text(if (scalp) "Sanal işlem tutarı USD" else "Sanal nominal USD") }, modifier = Modifier.fillMaxWidth())
        Row { Checkbox(shownRisk, { risk = it }, enabled = editable); Text("Zarar sınırında durdur", color = Nx.Metin, modifier = Modifier.padding(top = 14.dp)) }
        if (shownRisk) OutlinedTextField(value = shownLimit, onValueChange = { limit = it }, enabled = editable, singleLine = true, label = { Text("Zarar sınırı %") }, modifier = Modifier.fillMaxWidth())
        Text("Tek açık pozisyon/robot. Stop yeni girişleri keser; açık simülasyon vadesinde sonuçlanır. Funding ve ek kayma hariç.", color = Nx.Soluk, fontSize = 12.sp)
        val durdurModu = running || butonlar.durdur          // V22: duraklatılmış/hatalı robot da durdurulabilir
        Button(onClick = { if (durdurModu) {
            busy = true; send(JSONObject().put("group", group).put("action","stop")) { message = it; busy = false }
        } else confirm = true }, enabled = if (durdurModu) butonlar.durdur else butonlar.baslat, modifier = Modifier.fillMaxWidth()) { Text(if (durdurModu) "ROBOTU DURDUR" else "SANAL ROBOTU BAŞLAT") }
        if (!durdurModu && engel != null && message.isBlank()) Text(engel, color = Nx.Kehribar, fontSize = 12.sp)
        if (message.isNotBlank()) Text(message, color = Nx.Kehribar, fontSize = 12.sp)
    }
    if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("Sanal robot başlatılsın mı?") },
        text = { Text("Gerçek emir veya eski PAPER işlemi açılmaz. Sinyal fiyatları gözlemseldir; performans garantisi yoktur.") },
        confirmButton = { TextButton(onClick = {
            confirm = false; busy = true
            val horizons = if (scalp && !auto) tf else if (scalp) listOf(1,3,5) else listOf(15,30,60,120,180,240)
            val p = JSONObject().put("group",group).put("action","start").put("mode",if (scalp && !auto) "manual" else "auto").put("horizons",JSONArray(horizons)).put("stake",amount).put("risk_enabled",risk).put("loss_pct",loss).put("leverage",leverage)
            if (scalp) {
                p.put("daily_profit_pct", daily ?: JSONObject.NULL)
                p.put("loss_streak_limit", streakLimit ?: JSONObject.NULL)
            } else {
                p.put("tp_pct", tp)
            }
            send(p) { message = it; busy = false }
        }) { Text("Sanal başlat") } }, dismissButton = { TextButton(onClick = { confirm = false }) { Text("Vazgeç") } })
    val equityCurve = r?.optJSONArray("equity_curve")
    val points = equityCurve?.let { values ->
        (0 until values.length()).mapNotNull { index ->
            val point = values.optJSONObject(index) ?: return@mapNotNull null
            val ts = point.optDouble("ts")
            val equity = point.optDouble("equity")
            if (ts.isFinite() && equity.isFinite()) (ts / 1000.0) to equity else null
        }
    }.orEmpty()
    Spacer(Modifier.height(12.dp))
    CamKart {
        Text("NEXORA sanal portföyü", color = Nx.Metin, fontWeight = FontWeight.Bold)
        if (points.size >= 2) EtkilesimliGrafik(points, Nx.Nane, Nx.Gok, Modifier.fillMaxWidth().height(140.dp))
        else Text("Grafik için en az iki sonuçlanmış işlem gerekir.", color = Nx.Soluk, fontSize = 12.sp)
    }
    Spacer(Modifier.height(12.dp))
    AcilisInboxKart(group)
    val recent = r?.optJSONArray("recent")
    if (recent != null) {
        Spacer(Modifier.height(12.dp))
        CamKart {
            Text("Son sanal işlemler", color = Nx.Metin, fontWeight = FontWeight.Bold)
            for (i in 0 until minOf(recent.length(), 20)) {
                val p = recent.optJSONObject(i) ?: continue
                Text(robVal(p,"asset") + " " + robVal(p,"direction") + " · " + robVal(p,"horizon") + " dk · " + robVal(p,"status") + " · " + robVal(p,"pnl") + " USD" + (if (p.isNull("invalid_reason")) "" else " · " + robVal(p,"invalid_reason")), color = Nx.Soluk, fontSize = 12.sp)
            }
        }
    }
}
