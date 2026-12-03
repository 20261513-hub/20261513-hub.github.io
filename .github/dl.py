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
BAD = ["reverb", "slowed", "sped", "speed up", "speedup", "spedup", "nightcore", "8d", "cover", "커버", "remix", "instrumental", "inst.", "karaoke", "lofi", "lo-fi", "piano", "acoustic", "live", "loop", "1 hour", "1시간", "mashup", "medley", "메들리", "bass boost", "teaser", "preview", "snippet", "反", "tiktok", "좌우음성", "outro", "intro", "side b", "snippet", " mix", "mix)", "flip", "bootleg", "rework", "vip", "edit)", "version", "ver.", "jersey", "phonk", "fanmade"]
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

# ---- 뮤직비디오 (Dailymotion) ----
import urllib.request, urllib.parse
MVBAD = ["reaction", "리액션", "cover", "커버", "piano", "remix", "dance practice", "안무", "teaser", "티저", "behind", "비하인드", "lyrics", "가사", "karaoke", "instrumental", "8d", "slowed", "sped", "nightcore", "fancam", "직캠", "shorts", "tiktok", "making", "메이킹", "1 hour", "1시간", "mashup", "medley"]
def mv_candidates(q):
    seen, out = set(), []
    for extra in (" official MV", " MV", ""):
        try:
            u = "https://api.dailymotion.com/videos?" + urllib.parse.urlencode({"search": q + extra, "fields": "id,title,duration,owner.screenname,views_total", "limit": 20, "sort": "relevance"})
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                for e in json.load(r).get("list", []):
                    if e["id"] not in seen: seen.add(e["id"]); out.append(e)
        except Exception as ex: print("dm", ex)
    def sc(e):
        parts = q.split(" - ", 1); art, song = (parts[0], parts[1]) if len(parts) == 2 else ("", q)
        t = norm(e.get("title")); tl = (e.get("title") or "").lower(); ql = q.lower()
        ns, na = norm(song), norm(art); v = 0
        if ns and ns in t: v += 6
        elif ns and all(w in t for w in ns.split()): v += 4
        else: v -= 6
        if na: v += 4 if (na in t or na.replace(" ", "") in t.replace(" ", "")) else -7
        if re.search(r"\b(m/?v|music video|official video)\b|뮤직비디오|뮤비", tl): v += 4
        if "official" in tl: v += 1
        if "performance" in tl: v -= 1
        v -= 6 * sum(1 for b in MVBAD if b in tl and b not in ql)
        d = e.get("duration") or 0
        if d < 90 or d > 600: v -= 5
        v += min(2, (e.get("views_total") or 0) ** 0.25 / 6)
        return v
    ranked = sorted(out, key=lambda e: -sc(e))
    return [e for e in ranked if sc(e) > 2][:4]
def get_mv(i, q, rec, T):
    for e in mv_candidates(q):
        for fmt in ("hls-720/best[height<=720]", "hls-480/best[height<=480]"):
            shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
            r = sh("yt-dlp", "-f", fmt, "-N", "8", "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", f"{T}/v.%(ext)s",
                   "--retries", "3", "--socket-timeout", "20", f"https://www.dailymotion.com/video/{e['id']}", check=False)
            f = glob.glob(f"{T}/v.mp4")
            if f and 3e5 < os.path.getsize(f[0]) < 95e6:
                name = f"{i:03d}.mp4"; shutil.move(f[0], f"{W}/{name}"); rec.pop("err", None)
                rec.update(ok=True, file=name, src="dailymotion", kind="mv", title=e.get("title", ""), by=e.get("owner.screenname", ""),
                           dur=e.get("duration"), size=os.path.getsize(f"{W}/{name}"))
                return
            rec["err"] = "too big" if f else (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]
    rec.setdefault("err", "not found")
def get_audio(i, q, rec, T):
    for e in candidates("soundcloud", q):
        shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
        link = e.get("webpage_url") or e.get("url")
        r = sh("yt-dlp", "--no-playlist", "-f", "http_mp3_1_0/hls_mp3_1_0/bestaudio", "-N", "4", "-x", "--audio-format", "mp3",
               "--embed-metadata", "-o", f"{T}/a.%(ext)s", "--retries", "3", "--socket-timeout", "20", link, check=False)
        f = glob.glob(f"{T}/a.mp3")
        ln = 0
        try:
            from mutagen.mp3 import MP3; ln = MP3(f[0]).info.length if f else 0
        except Exception: ln = 0
        if f and ln and (ln < 60 or (e.get("duration") and ln < 0.7 * e["duration"])):
            rec["err"] = f"preview only ({int(ln)}s)"; continue
        if f and os.path.getsize(f[0]) > 50000:
            name = f"{i:03d}.mp3"; shutil.move(f[0], f"{W}/{name}"); rec.pop("err", None)
            rec.update(ok=True, file=name, src="soundcloud", title=e.get("title") or "", by=e.get("uploader") or "",
                       dur=e.get("duration"), size=os.path.getsize(f"{W}/{name}"))
            return
        rec["err"] = (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]
    rec.setdefault("err", "not found")

# ---- 멜론 차트 (TOP100) ----
import html as _html
def get_melon(i, rec):
    u = "https://www.melon.com/chart/index.htm"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept-Language": "ko-KR,ko;q=0.9"})
    s = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    items = []
    for sid, r in re.findall(r'<tr class="lst(?:50|100)"[^>]*data-song-no="(\d+)"(.*?)</tr>', s, re.S):
        rk = re.search(r'<span class="rank ?">(\d+)</span>', r)
        t = re.search(r'class="ellipsis rank01">.*?<a[^>]*>(.*?)</a>', r, re.S)
        a = re.findall(r'class="ellipsis rank02">.*?<a[^>]*>(.*?)</a>', r, re.S)
        al = re.search(r'class="ellipsis rank03">.*?<a[^>]*>(.*?)</a>', r, re.S)
        img = re.search(r'<img[^>]*src="([^"]+)"', r)
        up = re.search(r'bullet_icons rank_(up|down|static|new)".*?</span></span>\s*<span class="(?:up|down|none)">(\d*)', r, re.S)
        if not t: continue
        items.append({"rank": int(rk.group(1)) if rk else len(items) + 1, "title": _html.unescape(re.sub("<[^>]+>", "", t.group(1))).strip(),
                      "artist": _html.unescape(re.sub("<[^>]+>", "", a[0])).replace("\xa0", " ").strip() if a else "",
                      "album": _html.unescape(re.sub("<[^>]+>", "", al.group(1))).strip() if al else "",
                      "art": (img.group(1).split(".jpg")[0] + ".jpg/melon/resize/240/quality/80/optimize") if img else "",
                      "id": sid, "move": up.group(1) if up else "", "by": int(up.group(2)) if up and up.group(2) else 0})
    if len(items) < 50: raise Exception(f"melon parse failed ({len(items)})")
    kst = time.gmtime(time.time() + 9 * 3600)
    json.dump({"at": time.strftime("%Y-%m-%d %H:00", kst), "items": items}, open(f"{W}/melon.json", "w"), ensure_ascii=False, separators=(",", ":"))
    rec.update(ok=True, file="melon.json", kind="melon", n=len(items))

# ---- 여러 곡을 동시에 받고, 몇 초마다 묶어서 올림 ----
import threading
from concurrent.futures import ThreadPoolExecutor
LOCK = threading.Lock(); state = {"dirty": False, "last": 0.0}
def work(i, q):
    rec = {"i": i, "q": q, "ok": False}; T = f"/tmp/w{i}"
    try:
        if q.strip() == "@melon":
            get_melon(i, rec)
        elif q.startswith("@mv "):
            q = q[4:].strip(); rec.update(q=q, kind="mv"); get_mv(i, q, rec, T)
        else: get_audio(i, q, rec, T)
    except Exception as ex: rec["err"] = str(ex)[-200:]
    finally: shutil.rmtree(T, ignore_errors=True)
    with LOCK: idx["done"].append(rec); state["dirty"] = True
    print(i, q, rec.get("src") or rec.get("err"), flush=True)
def pusher(stop):
    while not stop.is_set():
        stop.wait(4)
        with LOCK:
            if state["dirty"]: state["dirty"] = False; push(f"{len(idx['done'])}/{len(songs)}")
nmv = sum(1 for q in songs if q.startswith("@mv "))
workers = 3 if nmv > len(songs) / 2 else 6
stop = threading.Event(); th = threading.Thread(target=pusher, args=(stop,), daemon=True); th.start()
with ThreadPoolExecutor(max_workers=min(workers, max(1, len(songs)))) as ex:
    list(ex.map(lambda a: work(*a), enumerate(songs)))
stop.set(); th.join()
with LOCK:
    idx["finished"] = True; push("done")
