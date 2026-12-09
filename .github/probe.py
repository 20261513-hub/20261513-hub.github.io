import sys, os, glob, subprocess, json
sys.argv=["x"]; os.environ.update(JOB="jprobe00001-aaa", SONGS="x", REPO="x", GH_TOKEN="x")
src = open(".github/dl.py").read()
src = src[:src.index("os.makedirs(W, exist_ok=True)")] + src[src.index("BAD = ["):src.index("# ---- 멜론 차트")]
src = src.replace("try:\n    for line in sh(\"git\"", "if 0:\n    for line in sh(\"git\"")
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
        for r in [0.94, 0.95, 0.96, 0.97, 0.98, 0.99, 1.01, 1.02, 1.03, 1.04, 1.05, 1.06]:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/c.wav", "-af", f"asetrate=44100*{r},aresample=44100", "/tmp/r.wav"])
            res.append((r, round(g["fp_dist"](ref, g["fprint"]("/tmp/r.wav")), 3)))
        tres = []
        for r in [0.95, 0.97, 0.99, 1.01, 1.03, 1.05]:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/c.wav", "-af", f"atempo={r}", "/tmp/r.wav"])
            tres.append((r, round(g["fp_dist"](ref, g["fprint"]("/tmp/r.wav")), 3)))
        print(" ", t["title"], round(base, 3), "rate:", min(res, key=lambda x: x[1]), "tempo:", min(tres, key=lambda x: x[1]), flush=True)
for q in ["아이유 - 바이 썸머", "임영웅 - 사랑은 늘 도망가", "DAY6 - 한 페이지가 될 수 있게"]: run(q)
