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
BAD = ["reverb", "slowed", "sped up", "speed up", "nightcore", "8d", "cover", "커버", "remix", "instrumental", "inst", "karaoke", "mr", "lofi", "lo-fi", "piano", "acoustic", "live", "loop", "1 hour", "1시간", "edit", "mashup", "bass boost"]
def filt(q):
    ql = q.lower(); bad = [b for b in BAD if b not in ql]
    rx = "|".join(re.escape(b) for b in bad)
    return f"duration>=60 & duration<=900 & !is_live & title !~= '(?i)({rx})'"
SRC = [("soundcloud", "scsearch12:{q}", True), ("soundcloud", "scsearch12:{q}", False), ("youtube", "ytsearch5:{q}", True)]
for i, q in enumerate(songs):
    rec = {"i": i, "q": q, "ok": False}
    for src, pat, strict in SRC:
        shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
        r = sh("yt-dlp", "--no-playlist", "--max-downloads", "1", "-x", "--audio-format", "mp3", "--audio-quality", "0",
               "--embed-metadata", "--match-filter", filt(q) if strict else "duration>=60 & duration<=900 & !is_live",
               "--print", "after_move:%(title)s\t%(uploader)s\t%(duration)s", "-o", f"{T}/a.%(ext)s",
               "--retries", "3", "--socket-timeout", "20", pat.format(q=q), check=False)
        f = glob.glob(f"{T}/a.mp3")
        if f and os.path.getsize(f[0]) > 50000:
            name = f"{i:03d}.mp3"; shutil.move(f[0], f"{W}/{name}")
            meta = (r.stdout.strip().splitlines() or [""])[-1].split("\t")
            rec.pop("err", None); rec.update(ok=True, file=name, src=src, title=meta[0] if meta else "", by=meta[1] if len(meta) > 1 else "",
                       size=os.path.getsize(f"{W}/{name}"))
            break
        rec["err"] = (r.stderr.strip().splitlines() or ["not found"])[-1][-200:]
    idx["done"].append(rec); print(i, q, rec.get("src") or rec.get("err"))
    push(f"{i+1}/{len(songs)}")
idx["finished"] = True
push("done")
