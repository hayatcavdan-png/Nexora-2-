
def genesis_ozet():
    import json,time
    from pathlib import Path
    root=Path("/opt/nexora-genesis")
    now=time.time()
    limits={"latest.json":262144,"memory_status.json":262144,
            "api_archive_summary.json":65536}
    def oku(name):
        p=root/name
        with p.open("rb") as f:
            raw=f.read(limits[name]+1)
        if len(raw)>limits[name]:
            raise ValueError("size")
        return json.loads(raw)
    x=oku("latest.json")
    m=oku("memory_status.json")
    a=oku("api_archive_summary.json")
    if any(v.get("activation") is not False for v in (x,m,a)):
        raise ValueError("activation")
    if len(x["profiles"])!=12:
        raise ValueError("profiles")
    ages={"research":now-x["updated_utc"],
          "memory":now-m["updated_utc"]}
    stale=any(v<0 or v>150 for v in ages.values())
    return {
        "schema":1,
        "mode":"RESEARCH_ONLY",
        "activation":False,
        "financial_approval":False,
        "independent_validation":False,
        "stale":stale,
        "ages":ages,
        "research":x,
        "memory":m,
        "archive":a
    }
