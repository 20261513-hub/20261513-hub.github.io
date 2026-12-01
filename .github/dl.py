# Music Player: GitHub Actions downloader. Each job writes to its own branch dl-<job>.
import os, re, json, glob, shutil, subprocess, time
job = os.environ["JOB"].strip().lower()
assert re.fullmatch(r"j[a-z0-9]{6,12}-[a-z0-9]{3,8}", job), "bad job id"
songs = [s.strip() for s in os.environ["SONGS"].replace("\r", "").split("\n") if s.strip()][:300]
repo, tok = os.environ["REPO"], os.environ["GH_TOKEN"]
url = f"https://x-access-token:{tok}@github.com/{repo}.git"
W = "/tmp/out"; T = "/tmp/tmp"
def sh(*a, check=True, **k): return subprocess.run(a, check=check, text=True, capture_output=True, **k)
# remove dl-* branches older than 2 days
try:
    for line in sh("git", "ls-remote", "--heads", url).stdout.splitlines():
        ref = line.split()[1]; name = ref.rsplit("/", 1)[-1]
        m = re.fullmatch(r"dl-j([a-z0-9]+)-[a-z0-9]+", name)
        if m and time.time() * 1000 - int(m.group(1), 36) > 2 * 86400e3:
            sh("git", "push", url, "--delete", name, check=False)
except Exception as e: print("cleanup", e)
os.makedirs(W, exist_ok=True)
sh("git", "init", "-q", "-b", f"dl-{job}", W)
for k, v in (("user.name", "music-player-bot"), ("user.email", "bot@users.noreply.github.com")):
    sh("git", "-C", W, "config", k, v)
idx = {"job": job, "total": len(songs), "done": [], "finished": False}
def push(msg):
    json.dump(idx, open(f"{W}/index.json", "w"), ensure_ascii=False)
    sh("git", "-C", W, "add", "-A"); sh("git", "-C", W, "commit", "-q", "-m", msg, check=False)
    for _ in range(4):
        if sh("git", "-C", W, "push", "-q", "-f", url, f"dl-{job}", check=False).returncode == 0: return
        time.sleep(3)
push("start")
BAD = ["reverb", "slowed", "sped", "speed up", "speedup", "spedup", "nightcore", "8d", "cover", "커버", "remix", "instrumental", "inst.", "karaoke", "lofi", "lo-fi", "piano", "acoustic", "live", "loop", "1 hour", "1시간", "mashup", "medley", "메들리", "bass boost", "teaser", "preview", "snippet", "反", "tiktok", " mix", "mix)", "flip", "bootleg", "rework", "vip", "edit)", "version", "ver.", "jersey", "phonk", "fanmade"]
def norm(x): return re.sub(r"[^0-9a-z가-힣ぁ-んァ-ン一-龥]+", " ", (x or "").lower()).strip()
def score(e, q):
    parts = q.split(" - ", 1); art, song = (parts[0], parts[1]) if len(parts) == 2 else ("", q)
    t, up, ql = norm(e.get("title")), norm(e.get("uploader")), q.lower()
    sc = 0; ns, na = norm(song), norm(art)
    if ns and ns in t: sc += 6
    elif ns and all(w in t for w in ns.split()): sc += 4
    else: sc -= 4
    if na and (na in t or na in up): sc += 3
    if na and na in up: sc += 2
    tl = (e.get("title") or "").lower()
    sc -= 6 * sum(1 for b in BAD if b in tl and b not in ql)
    if re.search(r"\s[+&x×]\s", tl) and not re.search(r"\s[+&x×]\s", ql): sc -= 5
    d = e.get("duration") or 0
    if d and (d < 90 or d > 480): sc -= 4
    return sc
def candidates(src, q):
    pat = {"soundcloud": f"scsearch15:{q}", "youtube": f"ytsearch8:{q}"}[src]
    r = sh("yt-dlp", "--flat-playlist", "-J", "--socket-timeout", "20", pat, check=False)
    try: ents = [e for e in json.loads(r.stdout).get("entries", []) if e]
    except Exception: return []
    ents = [e for e in ents if not e.get("duration") or 60 <= e["duration"] <= 900]
    ranked = sorted(enumerate(ents), key=lambda x: (-score(x[1], q), x[0]))
    return [e for _, e in ranked if score(e, q) > -2][:4]
for i, q in enumerate(songs):
    rec = {"i": i, "q": q, "ok": False}
    for src in ("soundcloud", "youtube"):
        for e in candidates(src, q):
            shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
            link = e.get("webpage_url") or e.get("url")
            r = sh("yt-dlp", "--no-playlist", "-x", "--audio-format", "mp3", "--audio-quality", "0", "--embed-metadata",
                   "-o", f"{T}/a.%(ext)s", "--retries", "3", "--socket-timeout", "20", link, check=False)
            f = glob.glob(f"{T}/a.mp3")
            if f and os.path.getsize(f[0]) > 50000:
                name = f"{i:03d}.mp3"; shutil.move(f[0], f"{W}/{name}")
                rec.pop("err", None)
                rec.update(ok=True, file=name, src=src, title=e.get("title") or "", by=e.get("uploader") or "",
                           dur=e.get("duration"), size=os.path.getsize(f"{W}/{name}"))
                break
            rec["err"] = (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]
        if rec["ok"]: break
    if not rec["ok"]: rec.setdefault("err", "not found")
    idx["done"].append(rec); print(i, q, rec.get("src") or rec.get("err"))
    push(f"{i+1}/{len(songs)}")
idx["finished"] = True
push("done")
