"""TEST İKİZİ — üretimdeki nexora_claude/robot_bridge.py DEĞİLDİR (kaynak bu ortamda yok).
Gerçek nexora_robot motorunun yaşam döngüsünü izole sınamak için yalnız arabirimi taklit eder:
opened(c,p,now) · exit_reason(p,pnl,expired,risk_hit) → 'HOLD'|neden · scalp_risk(s,t,pnl=None) → kilit|None.
Risk/çıkış KARARLARI bu ikizle doğrulanmış sayılmaz."""
ACILAN = []
SCALP_KILIT = {"deger": None}


def opened(c, p, now):
    ACILAN.append(p["id"])


def exit_reason(p, pnl, expired, risk_hit):
    return "RISK" if risk_hit else "EXPIRY" if expired else "HOLD"


def scalp_risk(s, t, pnl=None):
    return SCALP_KILIT["deger"]
