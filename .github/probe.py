import json, re, subprocess, urllib.request, urllib.parse, os, glob
def get(u, h=None):
    req = urllib.request.Request(u, headers=h or {"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=25).read()
def sh(*a): return subprocess.run(a, text=True, capture_output=True)
def fp(f):
    r = sh("fpcalc", "-raw", "-length", "0", f)
    m = re.search(r"FINGERPRINT=(.*)", r.stdout); return [int(x) & 0xffffffff for x in m.group(1).split(",")] if m else []
def ber(p, full):
    best = (1, -1)
    if len(p) < 20 or len(full) < len(p): return best
    for off in range(0, len(full) - len(p) + 1):
        s = 0
        for a, b in zip(p, full[off:off+len(p)]): s += bin(a ^ b).count("1")
        v = s / (32 * len(p))
        if v < best[0]: best = (v, off)
    return best
# 1. soundcloud api v2
from yt_dlp import YoutubeDL
from yt_dlp.extractor.soundcloud import SoundcloudIE
ydl = YoutubeDL({"quiet": True}); ie = SoundcloudIE(ydl); ie._update_client_id(); cid = ie._CLIENT_ID
print("client_id", bool(cid))
for q in ["IU Love Poem", "10CM Bye Babe Instrumental", "NewJeans Hype Boy", "BTS Dynamite", "aespa Supernova"]:
    d = json.loads(get("https://api-v2.soundcloud.com/search/tracks?" + urllib.parse.urlencode({"q": q, "client_id": cid, "limit": 15})))
    print("== SC", q, d.get("total_results"))
    for t in d.get("collection", []):
        pm = t.get("publisher_metadata") or {}
        print("  ", t.get("policy"), t.get("monetization_model"), round(t.get("full_duration", 0)/1000), "|", t.get("title"), "|", (t.get("user") or {}).get("username"), "| isrc", pm.get("isrc"), "| pm.artist", pm.get("artist"), "| plays", t.get("playback_count"))
# 2. jiosaavn
for q in ["IU Love Poem", "10CM Bye Babe", "NewJeans Hype Boy", "aespa Supernova", "아이유 사랑이 잘"]:
    try:
        d = json.loads(get("https://www.jiosaavn.com/api.php?" + urllib.parse.urlencode({"__call": "search.getResults", "_format": "json", "_marker": "0", "api_version": "4", "ctx": "web6dot0", "n": "8", "p": "1", "q": q})))
        print("== JS", q, d.get("total"))
        for s in d.get("results", [])[:8]:
            mi = s.get("more_info", {})
            print("  ", s.get("title"), "|", s.get("subtitle"), "|", mi.get("duration"), "|", s.get("perma_url"))
    except Exception as e: print("JS err", q, e)
# 3. deezer isrc
d = json.loads(get("https://api.deezer.com/search?q=" + urllib.parse.quote("IU Love Poem")))
t = d["data"][0]; tt = json.loads(get(f"https://api.deezer.com/track/{t['id']}")); print("DZ", tt.get("title"), tt.get("isrc"), tt.get("duration"), tt.get("preview"))
# 4. itunes preview + fingerprint vs soundcloud official & cover
it = json.loads(get("https://itunes.apple.com/search?term=IU+Love+Poem&country=US&entity=song&limit=3"))["results"][0]
print("IT", it["trackName"], it["artistName"], it["previewUrl"])
open("/tmp/prev.m4a", "wb").write(get(it["previewUrl"]))
pv = fp("/tmp/prev.m4a"); print("prev fp", len(pv))
d = json.loads(get("https://api-v2.soundcloud.com/search/tracks?" + urllib.parse.urlencode({"q": "IU Love Poem", "client_id": cid, "limit": 10})))
for t in d["collection"][:6]:
    if t.get("policy") == "SNIP": continue
    for f in glob.glob("/tmp/sc.*"): os.remove(f)
    r = sh("yt-dlp", "-q", "-x", "--audio-format", "mp3", "-o", "/tmp/sc.%(ext)s", t["permalink_url"])
    f = glob.glob("/tmp/sc.mp3")
    if not f: print("dl fail", t["title"], r.stderr[-200:]); continue
    print("FP", t["title"], "|", t["user"]["username"], ber(pv, fp(f[0])))
# 5. jiosaavn download test
try:
    d = json.loads(get("https://www.jiosaavn.com/api.php?" + urllib.parse.urlencode({"__call": "search.getResults", "_format": "json", "_marker": "0", "api_version": "4", "ctx": "web6dot0", "n": "3", "p": "1", "q": "IU Love Poem"})))
    u = d["results"][0]["perma_url"]
    for f in glob.glob("/tmp/js.*"): os.remove(f)
    r = sh("yt-dlp", "-x", "--audio-format", "mp3", "-o", "/tmp/js.%(ext)s", u); print("JS dl", r.returncode, r.stderr[-300:])
    f = glob.glob("/tmp/js.mp3")
    if f: print("JS FP", ber(pv, fp(f[0])), os.path.getsize(f[0]))
except Exception as e: print("JS dl err", e)
