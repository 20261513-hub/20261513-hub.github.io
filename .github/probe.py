import sys, os, glob, subprocess, json
sys.argv=["x"]; os.environ.update(JOB="jprobe00001-aaa", SONGS="x", REPO="x", GH_TOKEN="x")
src = open(".github/dl.py").read()
src = src[src.index("BAD = ["):src.index("# ---- 멜론 차트")]
import threading; g = {"threading": threading}
exec("import os, re, json, glob, shutil, subprocess, time\nimport urllib.request, urllib.parse, urllib.error\ndef sh(*a, check=True, **k): return subprocess.run(a, check=check, text=True, capture_output=True, **k)\n" + src, g)
def run(q, n=3):
    rec = {"i": 0}
    ref, isrc, exp, names = g["reference"](q, 0, "", rec)
    print("==", q, rec.get("refn"), len(ref), flush=True)
    for s, t in g["sc_candidates"](q, exp, "", isrc, True, names)[:n]:
        for f in glob.glob("/tmp/c.*"): os.remove(f)
        subprocess.run(["yt-dlp", "-q", "-x", "--audio-format", "wav", "-o", "/tmp/c.%(ext)s", t["permalink_url"]])
        if not glob.glob("/tmp/c.wav"): continue
        base = g["fp_dist"](ref, g["fprint"]("/tmp/c.wav"))
        res = []
        for r in [0.94, 0.955, 0.97, 0.98, 0.99, 1.01, 1.02, 1.03, 1.045, 1.06]:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/c.wav", "-af", f"asetrate=44100*{r},aresample=44100,atempo={1/r:.5f}", "/tmp/r.wav"])
            res.append((r, round(g["fp_dist"](ref, g["fprint"]("/tmp/r.wav")), 3)))
        tres = [0]
        print(" ", t["title"], round(base, 3), "pitch:", min(res, key=lambda x: x[1]), "tempo:", min(tres, key=lambda x: x[1]), flush=True)
import urllib.request, urllib.parse
def gj(u): return json.load(urllib.request.urlopen(u, timeout=20))
it = gj("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": "Lim Young Woong Love Always Run Away", "entity": "song", "limit": 3}))["results"]
dz = gj("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": "Lim Young Woong Love Always Run Away"}))["data"]
for x in it[:2]: open("/tmp/a.m4a", "wb").write(urllib.request.urlopen(x["previewUrl"]).read()); fa = g["fprint"]("/tmp/a.m4a"); print("it", x["trackName"], x["collectionName"])
for x in dz[:3]:
    open("/tmp/b.mp3", "wb").write(urllib.request.urlopen(x["preview"]).read()); fb = g["fprint"]("/tmp/b.mp3"); print("dz", x["title"], x["album"]["title"], "vs it", round(g["fp_dist"](fa, fb), 3), len(fa), len(fb))
for q in ["임영웅 - 사랑은 늘 도망가", "아이유 - 바이 썸머"]: run(q, 2)
