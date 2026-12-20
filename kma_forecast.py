"""기상청 단기예보·중기예보를 받아 forecast.json 으로 정리합니다 (GitHub Actions에서 매일 실행).
출처: 기상청 단기예보 조회서비스·중기예보 조회서비스 (공공데이터포털, 공공누리 제1유형)
필요: 저장소 Secret KMA_KEY = 공공데이터포털 일반 인증키
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
# 예보 지역: (id, 탭 이름, 대표 지점, 단기예보 격자 nx, ny, 중기기온 regId, 지점명, 중기육상 regId, 구역명)
REGIONS = [
    ("seoul", "서울", "서울특별시 (서울시청)", 60, 127, "11B10101", "서울", "11B00000", "서울·인천·경기"),
    ("gyeonggi", "경기", "경기도 수원시 (수원시청)", 61, 120, "11B20601", "수원", "11B00000", "서울·인천·경기"),
    ("chungnam", "충남", "충청남도 천안시 (천안시청)", 62, 110, "11C20301", "천안", "11C20000", "대전·세종·충남"),
    ("chungbuk", "충북", "충청북도 청주시 (청주시청)", 69, 107, "11C10301", "청주", "11C10000", "충청북도"),
]
SITE_URL = os.environ.get("SITE_URL", "")
OUT = os.environ.get("OUT", "forecast.json")
BASE = "https://apis.data.go.kr/1360000"

def key():
    k = os.environ.get("KMA_KEY", "").strip()
    if not k: return None
    if k.lower().startswith("servicekey="): k = k.split("=", 1)[1]
    k = k.strip().strip('"').strip("'")
    print(f"KMA_KEY 길이 {len(k)}자, 형태: {'Encoding' if '%' in k else 'Decoding'}")
    return k if "%" in k else urllib.parse.quote(k, safe="")

def get(url, tries=3):
    import time
    for i in range(tries):
        try:
            return _get(url)
        except RuntimeError:
            raise
        except Exception:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))

def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SafetyPrompt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            txt = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        import re
        m = re.search(r'"?(errMsg|returnAuthMsg|resultMsg)"?\s*[:>]\s*"?([^"<,}]+)', body)
        raise RuntimeError(f"HTTP {e.code} {m.group(2).strip() if m else body[:120].strip()}")
    try:
        j = json.loads(txt)
    except Exception:
        raise RuntimeError("JSON 아님: " + txt[:200].replace("\n", " "))
    h = j.get("response", {}).get("header", {})
    if h.get("resultCode") not in ("00", None):
        raise RuntimeError(f"API 오류 {h.get('resultCode')}: {h.get('resultMsg')}")
    items = j.get("response", {}).get("body", {}).get("items", {})
    return items.get("item", []) if isinstance(items, dict) else []

def vilage_base(now):
    # 02,05,...,23시 발표, 발표 후 15분 이후 제공
    t = now - timedelta(minutes=15)
    for h in (23, 20, 17, 14, 11, 8, 5, 2):
        if t.hour >= h:
            return t.strftime("%Y%m%d"), f"{h:02d}00"
    y = t - timedelta(days=1)
    return y.strftime("%Y%m%d"), "2300"

def mid_base(now):
    # 2026-11-12 상세 중기예보 시행 이후 중기예보 통보문은 하루 1번(18시) 발표
    t = now - timedelta(minutes=40)
    if t.hour >= 18: return t.strftime("%Y%m%d") + "1800"
    return (t - timedelta(days=1)).strftime("%Y%m%d") + "1800"

def num(v):
    try: return float(str(v).replace("mm", "").replace("cm", "").strip())
    except Exception: return None

def pcp(v):
    s = str(v)
    if "없음" in s or s in ("0", "-"): return 0.0
    if "미만" in s: return 0.5
    if "이상" in s: return num(s.split("mm")[0].split("cm")[0])
    if "~" in s: a, b = s.replace("mm", "").replace("cm", "").split("~"); return (num(a) + num(b)) / 2
    return num(s)

SKY = {"1": "맑음", "3": "구름많음", "4": "흐림"}
PTY = {"1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}

def short_term(k, now, NX, NY):
    bd, bt = vilage_base(now)
    url = f"{BASE}/VilageFcstInfoService_2.0/getVilageFcst?serviceKey={k}&pageNo=1&numOfRows=1500&dataType=JSON&base_date={bd}&base_time={bt}&nx={NX}&ny={NY}"
    items = get(url)
    days = {}
    for it in items:
        d = it["fcstDate"]; c = it["category"]; v = it["fcstValue"]; hh = int(it["fcstTime"][:2])
        D = days.setdefault(d, {"tmp": [], "reh": [], "pop": [], "wsd": [], "pcp": 0.0, "sno": 0.0, "sky": [], "pty": [], "tmn": None, "tmx": None})
        if c == "TMP": D["tmp"].append(num(v))
        elif c == "REH": D["reh"].append(num(v))
        elif c == "POP": D["pop"].append(num(v))
        elif c == "WSD": D["wsd"].append(num(v))
        elif c == "PCP": D["pcp"] += pcp(v) or 0
        elif c == "SNO": D["sno"] += pcp(v) or 0
        elif c == "TMN": D["tmn"] = num(v)
        elif c == "TMX": D["tmx"] = num(v)
        elif c == "SKY" and 6 <= hh <= 18: D["sky"].append(str(v))
        elif c == "PTY" and str(v) != "0": D["pty"].append(str(v))
    out = {}
    for d, D in days.items():
        t = [x for x in D["tmp"] if x is not None]
        if not t: continue
        sky = max(set(D["sky"]), key=D["sky"].count) if D["sky"] else None
        pty = max(set(D["pty"]), key=D["pty"].count) if D["pty"] else None
        out[d] = {
            "src": "단기예보", "full": len(t) >= 20,
            "tmin": D["tmn"] if D["tmn"] is not None else min(t),
            "tmax": D["tmx"] if D["tmx"] is not None else max(t),
            "tavg": round(sum(t) / len(t), 1),
            "reh": round(sum(D["reh"]) / len(D["reh"])) if D["reh"] else None,
            "pop": max(D["pop"]) if D["pop"] else None,
            "rain": round(D["pcp"], 1), "snow": round(D["sno"], 1),
            "wind": max(D["wsd"]) if D["wsd"] else None,
            "wx": PTY.get(pty) if pty else SKY.get(sky),
        }
    return out, f"{bd[:4]}-{bd[4:6]}-{bd[6:]} {bt[:2]}:{bt[2:]}"

def mid_term(k, now, MID_TA_REG, MID_LAND_REG):
    tm = mid_base(now)
    try:
        get(f"{BASE}/MidFcstInfoService/getMidTa?serviceKey={k}&pageNo=1&numOfRows=1&dataType=JSON&regId={MID_TA_REG}&tmFc={tm}")
    except RuntimeError as e:
        if "NO_DATA" not in str(e): raise
        tm = (now - timedelta(minutes=40)).strftime("%Y%m%d") + "0600"
    ta = get(f"{BASE}/MidFcstInfoService/getMidTa?serviceKey={k}&pageNo=1&numOfRows=10&dataType=JSON&regId={MID_TA_REG}&tmFc={tm}")
    ld = get(f"{BASE}/MidFcstInfoService/getMidLandFcst?serviceKey={k}&pageNo=1&numOfRows=10&dataType=JSON&regId={MID_LAND_REG}&tmFc={tm}")
    ta = ta[0] if ta else {}; ld = ld[0] if ld else {}
    base = datetime.strptime(tm[:8], "%Y%m%d")
    out = {}
    for n in range(3, 11):
        lo, hi = num(ta.get(f"taMin{n}")), num(ta.get(f"taMax{n}"))
        if lo is None or hi is None: continue
        am = ld.get(f"wf{n}Am") or ld.get(f"wf{n}"); pm = ld.get(f"wf{n}Pm") or ld.get(f"wf{n}")
        pa = num(ld.get(f"rnSt{n}Am", ld.get(f"rnSt{n}"))); pp = num(ld.get(f"rnSt{n}Pm", ld.get(f"rnSt{n}")))
        d = (base + timedelta(days=n)).strftime("%Y%m%d")
        out[d] = {"src": "중기예보", "full": True, "tmin": lo, "tmax": hi, "tavg": round((lo + hi) / 2, 1),
                  "reh": None, "pop": max([x for x in (pa, pp) if x is not None], default=None),
                  "rain": None, "snow": None, "wind": None,
                  "wx": am if am == pm else f"{am} → {pm}" if am and pm else (am or pm)}
    return out, f"{tm[:4]}-{tm[4:6]}-{tm[6:8]} {tm[8:10]}:{tm[10:]}"

def previous():
    if not SITE_URL: return None
    try:
        with urllib.request.urlopen(SITE_URL.rstrip("/") + "/forecast.json", timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None

def one(k, now, reg, prev):
    rid, name, place, nx, ny, ta, ta_name, land, land_name = reg
    r = {"id": rid, "name": name, "place": place, "grid": [nx, ny], "mid_ta": ta_name, "mid_land": land_name,
         "short_issued": None, "mid_issued": None, "days": [], "errors": []}
    days = {}
    if not k:
        r["errors"].append("KMA_KEY 미설정")
    else:
        try:
            o, r["mid_issued"] = mid_term(k, now, ta, land); days.update(o)
        except Exception as e:
            r["errors"].append(f"중기예보: {e}")
        try:
            o, r["short_issued"] = short_term(k, now, nx, ny)
            td = now.strftime("%Y%m%d")
            for d, v in o.items():
                # 단기예보 마지막 날처럼 몇 시간치만 있는 날은 중기예보가 있으면 중기예보를 씁니다
                if not v["full"] and d != td and (v["tmin"] == v["tmax"] or v["wx"] is None):
                    continue
                days[d] = v
        except Exception as e:
            r["errors"].append(f"단기예보: {e}")
    today = now.strftime("%Y%m%d")
    if prev and prev.get("days"):
        pmap = {d["date"].replace("-", ""): d for d in prev["days"]}
        for d, v in days.items():
            p = pmap.get(d)
            if p and p.get("src") == "단기예보" and v.get("src") == "단기예보" and not v.get("full") and p.get("full"):
                v["tmin"], v["tmax"] = min(v["tmin"], p["tmin"]), max(v["tmax"], p["tmax"])
    if not days and prev and prev.get("days"):
        prev["errors"] = r["errors"] + ["새 예보를 받지 못해 이전 예보를 유지"]
        prev["days"] = [d for d in prev["days"] if d["date"].replace("-", "") >= today]
        return prev
    r["days"] = [{"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", **days[d]} for d in sorted(days) if d >= today][:11]
    return r

def main():
    now = datetime.now(KST)
    k = key()
    prev = previous() or {}
    pregs = {r.get("id"): r for r in prev.get("regions", [])}
    res = {"updated": now.strftime("%Y-%m-%d %H:%M"),
           "source": "기상청 단기예보·중기예보 (공공데이터포털 오픈API)",
           "license": "공공누리 제1유형 (출처표시)", "regions": []}
    for reg in REGIONS:
        res["regions"].append(one(k, now, reg, pregs.get(reg[0])))
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in res["regions"]:
        print(r["name"], len(r["days"]), "일", r["errors"])

if __name__ == "__main__":
    main()
