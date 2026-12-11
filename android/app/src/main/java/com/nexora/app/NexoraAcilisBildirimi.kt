package com.nexora.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.os.Build
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.remember
import kotlinx.coroutines.flow.MutableStateFlow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.sp
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * NEXORA işlem AÇILIŞ bildirimleri (master doc 09).
 * - Sunucu yalnız commit edilmiş PENDING→OPEN geçişi için olay üretir (outbox).
 * - İstemci: kalıcı inbox (event_id UNIQUE) + deterministik bildirim id/tag → aynı işlem için ikinci kart yok.
 * - FCM yapılandırılmadı (BLOCKED): ön plan servis yoklaması + ekrana dönüşte senkron. Uygulama zorla
 *   durdurulursa/OEM batarya kısıtında anlık teslim garanti değildir; ekranda açıkça yazılır.
 * - Yeni cihaz geçmişi push olarak almaz (sunucu push=false döndürür), yalnız inbox'ta görür.
 * - Bildirim intent'i değişmez (IMMUTABLE) ve yalnız trade_id taşır; payload'tan komut üretilmez.
 */
object NexoraAcilis {
    const val KANAL_SCALP = "nexora_scalp_open"
    const val KANAL_HL = "nexora_hl_open"
    const val EXTRA_TRADE = "nexora_trade_id"
    const val TESLIM_NOTU = "Arka plan push (FCM) kurulu değil: bildirimler uygulama/izleme servisi açıkken gelir, gecikebilir."
    internal val inboxRevision = MutableStateFlow(0L)
    private const val SP_CURSOR = "nx_open_cursor"
    private const val SP_DEVICE = "nx_device_id"
    private val TRADE_ID = Regex("^[A-Za-z0-9]{1,64}$")

    fun kanallariKur(ctx: Context) {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = ctx.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(KANAL_SCALP, "Scalping işlem açılışı", NotificationManager.IMPORTANCE_HIGH))
            nm.createNotificationChannel(NotificationChannel(KANAL_HL, "Hyperliquid işlem açılışı", NotificationManager.IMPORTANCE_HIGH))
        }
    }

    /** Deterministik NotificationManager id: aynı event_id → aynı kart (yeniden gösterim günceller, çoğaltmaz). */
    fun bildirimId(eventId: String): Int = eventId.take(8).toLongOrNull(16)?.toInt() ?: eventId.hashCode()

    fun izinVar(ctx: Context): Boolean = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.POST_NOTIFICATIONS) ==
        android.content.pm.PackageManager.PERMISSION_GRANTED

    /** Servis döngüsünden çağrılır. Ağ hatası istisna fırlatır; çağıran mevcut hata akışına bırakır. */
    fun yokla(ctx: Context, url: String, key: String, oturum: String) {
        kanallariKur(ctx)
        val sp = ctx.getSharedPreferences("nx", Context.MODE_PRIVATE)
        var cihaz = sp.getString(SP_DEVICE, null)
        if (cihaz == null) {
            cihaz = "and-" + UUID.randomUUID().toString().replace("-", "").take(24)
            val r = JSONObject(api(url, key, "/nexora-robot/devices/register", post = true,
                govde = JSONObject().put("device_id", cihaz).put("platform", "android").toString(), oturum = oturum))
            val baslangic = r.optJSONObject("data")?.optLong("start_cursor", -1) ?: -1
            if (baslangic < 0) return                                   // sözleşme dışı yanıt: fail closed
            sp.edit().putString(SP_DEVICE, cihaz).putLong(SP_CURSOR, baslangic).apply()
        }
        var cursor = sp.getLong(SP_CURSOR, 0)
        Inbox(ctx).use { inbox ->
            repeat(5) {                                                     // en fazla 5 sayfa/tur
                val yanit = JSONObject(api(url, key, "/nexora-robot/events?cursor=$cursor&limit=50&device_id=$cihaz", oturum = oturum))
                if (yanit.optBoolean("orders_enabled", true) || yanit.optString("scope") != "VIRTUAL_PROXY_ONLY") return
                val d = yanit.optJSONObject("data") ?: return
                val arr = d.optJSONArray("events") ?: JSONArray()
                val ack = JSONArray()
                for (i in 0 until arr.length()) {
                    val e = arr.getJSONObject(i)
                    val eid = e.optString("event_id")
                    if (eid.length != 64 || e.optString("type") != "TRADE_OPENED") continue
                    val yeni = inbox.ekle(eid, e)
                    if (yeni) {
                        inboxRevision.value += 1
                        if (e.optBoolean("push") && izinVar(ctx)) goster(ctx, inbox, eid, e)
                    }
                    ack.put(eid)
                }
                if (ack.length() > 0) api(url, key, "/nexora-robot/events/ack", post = true,
                    govde = JSONObject().put("device_id", cihaz).put("event_ids", ack).toString(), oturum = oturum)
                cursor = maxOf(cursor, d.optLong("next_cursor", cursor))
                sp.edit().putLong(SP_CURSOR, cursor).apply()
                if (!d.optBoolean("has_more")) return
            }
        }
    }

    fun metin(e: JSONObject): Pair<String, String> {
        val hl = e.optString("group") == "hl"
        val baslik = (if (hl) "Hyperliquid" else "Scalping") + " · " + e.optString("asset") + " " +
            e.optString("direction") + " açıldı"
        val govde = if (hl) "Vade ${e.optInt("horizon_min")} dk · Nominal ${e.optString("nominal_usd")} USD · " +
            "${e.optInt("leverage")}x (teminat ${e.optString("margin_usd")}) · TP +${e.optString("tp_target_usd")} / " +
            "SL ${e.optString("sl_target_usd")} USD · Giriş ${e.optString("entry_price")} · SANAL"
        else "Vade ${e.optInt("horizon_min")} dk · Tutar ${e.optString("stake_usd")} USD · Getiri %85 · " +
            "Giriş ${e.optString("entry_price")} · SANAL"
        return baslik to govde
    }

    private fun goster(ctx: Context, inbox: Inbox, eid: String, e: JSONObject) {
        val (baslik, govde) = metin(e)
        val tid = e.optString("trade_id").takeIf { TRADE_ID.matches(it) }
        val intent = Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (tid != null) intent.putExtra(EXTRA_TRADE, tid)
        val pi = PendingIntent.getActivity(ctx, bildirimId(eid), intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(ctx, if (e.optString("group") == "hl") KANAL_HL else KANAL_SCALP)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(baslik).setContentText(govde)
            .setStyle(NotificationCompat.BigTextStyle().bigText(govde))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_EVENT)
            .setAutoCancel(true).setOnlyAlertOnce(true).setContentIntent(pi)
            .build()
        try {
            NotificationManagerCompat.from(ctx).notify(eid, bildirimId(eid), n)
            inbox.gosterildi(eid)
        } catch (_: SecurityException) { /* izin çalışma anında geri alındı: inbox yine çalışır */ }
    }

    /** Uygulamaya dönüşte yalnız auth sonrası çağrılmalı; trade_id doğrulanmış değilse null. */
    fun derinBaglanti(intent: Intent?): String? =
        intent?.getStringExtra(EXTRA_TRADE)?.takeIf { TRADE_ID.matches(it) }
}

/** Kalıcı istemci inbox'u: event_id PRIMARY KEY → idempotent. */
class Inbox(ctx: Context) : SQLiteOpenHelper(ctx.applicationContext, "nexora_inbox.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE inbox(event_id TEXT PRIMARY KEY, grp TEXT NOT NULL, trade_id TEXT NOT NULL, " +
            "payload TEXT NOT NULL, received_ms INTEGER NOT NULL, shown INTEGER NOT NULL DEFAULT 0)")
    }
    override fun onUpgrade(db: SQLiteDatabase, o: Int, n: Int) { /* yalnız eklemeli sürümler */ }

    /** true: ilk kez eklendi (bildirim gösterilebilir); false: daha önce görülmüş. */
    fun ekle(eid: String, e: JSONObject): Boolean {
        val v = ContentValues().apply {
            put("event_id", eid); put("grp", e.optString("group")); put("trade_id", e.optString("trade_id"))
            put("payload", e.toString()); put("received_ms", System.currentTimeMillis())
        }
        return writableDatabase.insertWithOnConflict("inbox", null, v, SQLiteDatabase.CONFLICT_IGNORE) != -1L
    }
    fun gosterildi(eid: String) {
        writableDatabase.execSQL("UPDATE inbox SET shown=1 WHERE event_id=?", arrayOf(eid))
    }
    fun son(group: String, limit: Int = 10): List<JSONObject> = readableDatabase.rawQuery(
        "SELECT payload FROM inbox WHERE grp=? ORDER BY received_ms DESC LIMIT ?", arrayOf(group, limit.toString())).use { c ->
        buildList { while (c.moveToNext()) add(JSONObject(c.getString(0))) }
    }
}

/** Robot panelinde son açılış olayları (inbox) ve teslim kısıtı. Push izni yoksa inbox yine dolar. */
@Composable
fun AcilisInboxKart(group: String) {
    val ctx = LocalContext.current
    val revision = NexoraAcilis.inboxRevision.collectAsState().value
    val olaylar = remember(ctx, group, revision) {
        runCatching { Inbox(ctx).use { it.son(group) } }.getOrDefault(emptyList())
    }
    CamKart {
        Text("İşlem açılış bildirimleri", color = Nx.Metin)
        Text(NexoraAcilis.TESLIM_NOTU, color = Nx.Kehribar, fontSize = 12.sp)
        if (!NexoraAcilis.izinVar(ctx)) Text("Bildirim izni kapalı: olaylar yalnız burada listelenir. Ayarlar > Bildirimler.", color = Nx.Kehribar, fontSize = 12.sp)
        if (olaylar.isEmpty()) Text("Henüz açılış olayı yok.", color = Nx.Soluk, fontSize = 12.sp)
        for (e in olaylar) {
            val (b, g) = NexoraAcilis.metin(e)
            Text(b, color = Nx.Nane, fontSize = 13.sp)
            Text(g, color = Nx.Soluk, fontSize = 11.sp)
        }
    }
}
