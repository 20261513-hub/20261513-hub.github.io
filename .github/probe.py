import json, re, subprocess, urllib.request, urllib.parse, os, glob, time
def get(u, h=None):
    return urllib.request.urlopen(urllib.request.Request(u, headers=h or {"User-Agent": "Mozilla/5.0"}), timeout=25).read()
def sh(*a): return subprocess.run(a, text=True, capture_output=True)
def fp(f):
    r = sh("fpcalc", "-raw", "-length", "0", f)
    m = re.search(r"FINGERPRINT=(.*)", r.stdout); return [int(x) & 0xffffffff for x in m.group(1).split(",")] if m else []
def ber(p, full):
    best = 1
    for off in range(0, max(0, len(full) - len(p)) + 1):
        s = sum((a ^ b).bit_count() for a, b in zip(p, full[off:off+len(p)]))
        best = min(best, s / (32 * len(p)))
    return round(best, 3)
for q in ["IU Love wins all", "10CM Bye Babe", "BIGBANG Haru Haru", "Lim Young Woong Love Always Runs Away"]:
    it = json.loads(get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": q, "country": "US", "entity": "song", "limit": 1})))["results"]
    if not it: print("no itunes", q); continue
    it = it[0]; open("/tmp/p.m4a", "wb").write(get(it["previewUrl"])); pv = fp("/tmp/p.m4a")
    print("=====", q, it["trackName"], it["artistName"], it["trackTimeMillis"]//1000)
    for src, pat in (("bili", f"bilisearch6:{q}"), ("dm", None)):
        if src == "bili":
            t0 = time.time(); r = sh("yt-dlp", "--flat-playlist", "-J", pat)
            try: ents = json.loads(r.stdout)["entries"]
            except Exception: print("bili search fail", r.stderr[-300:]); continue
            ents = [(e.get("title"), e.get("url"), e.get("duration")) for e in ents]
        else:
            d = json.loads(get("https://api.dailymotion.com/videos?" + urllib.parse.urlencode({"search": q, "fields": "id,title,duration", "limit": 6})))
            ents = [(e["title"], "https://www.dailymotion.com/video/" + e["id"], e["duration"]) for e in d["list"]]
        for title, url, dur in ents[:4]:
            for f in glob.glob("/tmp/x.*"): os.remove(f)
            t0 = time.time()
            r = sh("yt-dlp", "-q", "-f", "ba/b[height<=360]/b", "-x", "--audio-format", "mp3", "-o", "/tmp/x.%(ext)s", url)
            f = glob.glob("/tmp/x.mp3")
            print(" ", src, title, dur, "->", ber(pv, fp(f[0])) if f else ("FAIL " + r.stderr[-150:]), round(time.time()-t0, 1), "s")
