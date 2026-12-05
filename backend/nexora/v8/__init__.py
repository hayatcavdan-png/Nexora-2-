"""NEXORA 8.0.2 çekirdeği: sözleşme, zaman, manifest, istatistik, profil kaydı, şampiyon–aday kapısı, yerel ajan.

Bu paket İZOLE ve yalnız standart kütüphane + (laboratuvar tarafında) NumPy kullanır. Hiçbir modül emir göndermez, ağ çağrısı
yapmaz, üretim veritabanına yazmaz. Mevcut motorlar (Solana, üyelik/güvenlik, BTC rejim, HL kopya) bu paketi yalnız okuma ve
kapı (gate) olarak kullanır; davranışları sürüm bayrağıyla korunur.
"""
SURUM = "8.0.2"
FORMUL_ESKI = "8.0.1"        # mevcut karnenin (havuz_karne.json) formül sürümü — eski varyantlar bununla birebir korunur
FORMUL_YENI = "8.0.2"        # TRIX/DPO/RWI/KVO/McGinley/düz seri/UTC tamlık düzeltmeleri
DURUM_SURUM = "v8-durum-1"   # profil durum makinesi sürümü

DURUMLAR = ("MISSING", "DATA_BLOCKED", "RESEARCH", "VALIDATED", "SHADOW", "REJECTED", "QUARANTINED", "APPROVED")
