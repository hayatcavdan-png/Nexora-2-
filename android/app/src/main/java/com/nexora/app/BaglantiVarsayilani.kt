package com.nexora.app

/**
 * V31: Bağlantı kartında önerilecek sunucu adresi. APK'ya sabit özel IP gömülmez.
 * Kayıtlı adres hâlâ telefonun kendisiyse (127.0.0.1) yalnız derleme anında verilmiş varsayılan önerilir;
 * varsayılan boşsa alan boş kalır ve kullanıcı adresi kendisi girer. Diğer tüm kayıtlı adresler aynen korunur.
 */
fun baglantiOnerisi(kayitli: String, varsayilan: String = BuildConfig.NEXORA_VARSAYILAN_SUNUCU): String =
    if (kayitli.contains("127.0.0.1")) varsayilan.trim() else kayitli
