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
BAD = [" ver)", " ver ", "guitar", "기타 커버", "drum", "tutorial", "lesson", "반주", "(mr)", " mr)", "inst)", "(inst", "reverb", "slowed", "sped", "speed up", "speedup", "spedup", "nightcore", "8d", "cover", "커버", "remix", "instrumental", "inst.", "karaoke", "lofi", "lo-fi", "piano", "acoustic", "live", "loop", "1 hour", "1시간", "mashup", "medley", "메들리", "bass boost", "teaser", "preview", "snippet", "反", "tiktok", "좌우음성", "outro", "intro", "side b", "snippet", " mix", "mix)", "flip", "bootleg", "rework", "vip", "edit)", "version", "ver.", "jersey", "phonk", "fanmade", "원곡", "original by", "orig by", "covered"]
import unicodedata
def norm(x):
    x = unicodedata.normalize("NFKD", (x or "").lower())
    x = unicodedata.normalize("NFC", "".join(c for c in x if not unicodedata.combining(c)))   # 한글은 다시 붙임
    return re.sub(r"[^0-9a-z가-힣ぁ-んァ-ン一-龥]+", " ", x).strip()
def _nosp(x): return x.replace(" ", "")
def score(e, q, exp=0, alt=""):
    parts = q.split(" - ", 1); art, song = (parts[0], parts[1]) if len(parts) == 2 else ("", q)
    song = re.sub(r"\s*[\(\[](feat|ft|with|prod)[^\)\]]*[\)\]]", "", song, flags=re.I)
    t, up, ql = norm(e.get("title")), norm(e.get("uploader")), q.lower()
    sc = 0; ns, na = norm(song), norm(art)
    d = e.get("duration") or 0
    dur_ok = bool(exp and d and abs(d - exp) <= 4)
    # 제목
    tt = t
    if na: tt = _nosp(t).replace(_nosp(na), " ")
    at = [w for w in norm(alt).split() if len(w) > 1] if alt else []
    alt_hit = bool(at) and all(w in (t + " " + up) for w in at)
    if alt_hit and ns and (_nosp(ns) in _nosp(t)): sc += 9
    elif alt_hit: sc += 5
    elif ns and (_nosp(ns) == _nosp(t) or _nosp(ns) == _nosp(tt).strip()): sc += 9
    elif ns and _nosp(ns) in _nosp(t): sc += 6
    elif ns and all(w in t for w in ns.split()): sc += 4
    else: sc -= 8
    # 제목에 곡·가수 말고 다른 말이 많으면 (다른 버전일 가능성)
    OKW = {"official", "audio", "mv", "m", "v", "lyrics", "lyric", "가사", "feat", "ft", "prod", "with", "the", "and", "by", "full", "hq", "hd", "music", "video", "single", "album", "track", "song", "kpop", "k", "pop"}
    extra = [w for w in t.split() if w not in ns.split() and w not in na.split() and w not in at and len(w) > 1 and w not in OKW and not re.fullmatch(r"\d{2,4}", w)]
    sc -= min(6, 2 * len(extra))
    # 가수
    if na:
        hit = _nosp(na) in _nosp(t) or _nosp(na) in _nosp(up) or (_nosp(up) and _nosp(up) in _nosp(na))
        if hit or alt_hit: sc += 3 + (2 if _nosp(na) in _nosp(up) else 0)
        else: sc -= 2 if dur_ok else 6
    # 길이 (검색 결과의 원곡 길이와 비교)
    if exp and d:
        diff = abs(d - exp)
        sc += 5 if diff <= 4 else 2 if diff <= 8 else -4 if diff <= 15 else -12
    elif d and (d < 90 or d > 480): sc -= 4
    tl = unicodedata.normalize("NFKD", (e.get("title") or "")).lower()
    sc -= 15 * sum(1 for b in BAD if b in tl and b not in ql)
    if re.search(r"\s[+&x×]\s", tl) and not re.search(r"\s[+&x×]\s", ql): sc -= 5
    return sc
MIN_SCORE = 6
def candidates(src, q, exp=0, alt=""):
    parts = q.split(" - ", 1)
    queries = ([alt] if alt else []) + [q.replace(" - ", " ")] + ([f"{parts[1]} {parts[0]}"] if len(parts) == 2 else [])
    seen, ents = set(), []
    for qq in queries:
        pat = {"soundcloud": f"scsearch15:{qq}", "youtube": f"ytsearch8:{qq}"}[src]
        r = sh("yt-dlp", "--flat-playlist", "-J", "--socket-timeout", "20", pat, check=False)
        try: found = [e for e in json.loads(r.stdout).get("entries", []) if e]
        except Exception: found = []
        for e in found:
            k = e.get("url") or e.get("id")
            if k in seen: continue
            seen.add(k); ents.append(e)
        if any(score(e, q, exp, alt) >= MIN_SCORE + 6 for e in ents): break
    ents = [e for e in ents if not e.get("duration") or 60 <= e["duration"] <= 900]
    ranked = sorted(enumerate(ents), key=lambda x: (-score(x[1], q, exp, alt), x[0]))
    return [e for _, e in ranked if score(e, q, exp, alt) >= MIN_SCORE][:4]

# ---- 뮤직비디오 (Dailymotion) ----
import urllib.request, urllib.parse, urllib.error, threading
MVBAD = ["umani", "saksi", "news", "뉴스", "papuri", "reaction", "리액션", "cover", "커버", "piano", "remix", "dance practice", "안무", "teaser", "티저", "behind", "비하인드", "lyrics", "가사", "karaoke", "instrumental", "8d", "slowed", "sped", "nightcore", "fancam", "직캠", "shorts", "tiktok", "making", "메이킹", "1 hour", "1시간", "mashup", "medley"]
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
    try: ref = reference(q, 0, "", rec)[0]   # 원곡 미리듣기 소리 → 뮤비 소리와 맞는지 확인
    except Exception: ref = []
    for e in mv_candidates(q):
        for fmt in ("hls-720/best[height<=720]", "hls-480/best[height<=480]"):
            shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
            r = sh("yt-dlp", "-f", fmt, "-N", "8", "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", f"{T}/v.%(ext)s",
                   "--retries", "3", "--socket-timeout", "20", f"https://www.dailymotion.com/video/{e['id']}", check=False)
            f = glob.glob(f"{T}/v.mp4")
            if f and ref:
                dist = fp_dist(ref, fprint(f[0])); print(i, "  mv", round(dist, 3), e.get("title"), flush=True)
                if dist > 0.15: rec["err"] = "같은 곡 아님"; break
                rec["match"] = round(dist, 3)
            if f and 3e5 < os.path.getsize(f[0]) < 95e6:
                name = f"{i:03d}.mp4"; shutil.move(f[0], f"{W}/{name}"); rec.pop("err", None)
                rec.update(ok=True, file=name, src="dailymotion", kind="mv", title=e.get("title", ""), by=e.get("owner.screenname", ""),
                           dur=e.get("duration"), size=os.path.getsize(f"{W}/{name}"))
                return
            rec["err"] = "too big" if f else (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]
    rec.setdefault("err", "not found")
def get_video(i, vid, rec, T):
    if not re.fullmatch(r"[a-zA-Z0-9]{5,12}", vid): rec["err"] = "bad id"; return
    for fmt in ("hls-720/best[height<=720]", "hls-480/best[height<=480]", "best"):
        shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
        r = sh("yt-dlp", "-f", fmt, "-N", "8", "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", f"{T}/v.%(ext)s",
               "--print", "after_move:%(title)s\t%(uploader)s\t%(duration)s", "--retries", "3", "--socket-timeout", "20",
               f"https://www.dailymotion.com/video/{vid}", check=False)
        f = glob.glob(f"{T}/v.mp4")
        if f and 3e5 < os.path.getsize(f[0]) < 95e6:
            meta = (r.stdout.strip().splitlines() or [""])[-1].split("\t")
            name = f"{i:03d}.mp4"; shutil.move(f[0], f"{W}/{name}"); rec.pop("err", None)
            rec.update(ok=True, file=name, src="dailymotion", kind="video", title=meta[0] if meta else "", by=meta[1] if len(meta) > 1 else "", size=os.path.getsize(f"{W}/{name}"))
            return
        rec["err"] = "too big" if f else (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]
    rec.setdefault("err", "not found")
# ---- 미리듣기와 같은 곡인지 소리로 확인 (chromaprint) ----
NEAR_OK = 0.34  # 확인은 안 됐지만 제목·가수·길이가 딱 맞을 때 받아 주는 한계 (표시해서 알려 줌)
FP_OK = 0.1   # 같은 녹음이면 보통 0.01~0.07, 반주·커버·라이브·다른 곡은 0.12 이상
def get_json(u, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r: return json.load(r)
def fprint(f):
    # ffmpeg에 들어 있는 chromaprint 먼저, 없으면 fpcalc
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-f", "chromaprint", "-fp_format", "raw", "-"], capture_output=True, timeout=120)
        if r.returncode == 0 and len(r.stdout) >= 400:
            import array; a = array.array("I"); a.frombytes(r.stdout[: len(r.stdout) // 4 * 4]); return list(a)
    except Exception: pass
    try: r = sh("fpcalc", "-raw", "-length", "0", f, check=False)
    except Exception: return []
    m = re.search(r"FINGERPRINT=([\d,\-]+)", r.stdout or "")
    return [int(x) & 0xffffffff for x in m.group(1).split(",")] if m else []
def fp_dist(p, full):
    if len(p) < 30 or not full: return 1.0
    if len(full) < len(p): p, full = full, p
    n, best = len(p), 1.0
    for off in range(0, len(full) - n + 1):
        s = 0
        for a, b in zip(p, full[off:off + n]): s += (a ^ b).bit_count()
        v = s / (32 * n)
        if v < best: best = v
    return best
HAN = re.compile(r"[가-힣]")
def ref_pick(art, song, exp):
    """미리듣기 주소가 없을 때: Deezer·iTunes에서 같은 곡(원곡)을 찾음 → (미리듣기, deezer id, 가수, 제목, 길이)"""
    base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", song).strip() or song
    ns, nb, na = _nosp(norm(song)), _nosp(norm(base)), _nosp(norm(art))
    cands = []
    def add(src, pos, title, artist, dur, prev, did=0):
        tn, an = _nosp(norm(title)), _nosp(norm(artist))
        if not prev or not tn: return
        alias = False
        if tn == ns: sc = 8
        elif nb and tn == nb and ns == nb: sc = 8
        elif ns and (ns in tn or tn in ns) and min(len(ns), len(tn)) >= 3: sc = 4
        elif bool(HAN.search(song)) != bool(HAN.search(title)) and pos < 3: sc, alias = 6 - 2 * pos, True   # 한글 제목 ↔ 영어 제목 (검색이 같은 곡으로 이어 준 것)
        else: return
        # 괄호 속 말(Instrumental, Remix …)이 서로 다르면 다른 곡
        pq = set(norm(" ".join(re.findall(r"[\(\[]([^\)\]]*)[\)\]]", song))).split()) - {"feat", "ft", "with", "prod"}
        pt = set(norm(" ".join(re.findall(r"[\(\[]([^\)\]]*)[\)\]]", title))).split()) - {"feat", "ft", "with", "prod"}
        for w in ("instrumental", "inst", "mr", "remix", "live", "acoustic", "ver", "version", "sped", "slowed", "english", "japanese", "korean"):
            if (w in pq) != (w in pt): sc -= 6
        if na and an and (na in an or an in na): sc += 5
        elif na and HAN.search(art) and not HAN.search(artist): sc += 2 if pos < 3 else -2   # 한글 가수 이름 ↔ 영어 이름
        elif na: sc -= 6
        if exp and dur: sc += 3 if abs(dur - exp) <= 3 else 0 if abs(dur - exp) <= 10 else -4
        sc -= pos * 0.3
        cands.append([sc, src, prev, did, artist, title, dur, alias])
    qs = [f"{art} {song}".strip()] + ([f"{art} {base}"] if base != song else [])
    for qq in qs:
        try:
            for k, t in enumerate(get_json("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": qq, "limit": 15})).get("data", [])):
                add("dz", k, t.get("title") or "", (t.get("artist") or {}).get("name", ""), t.get("duration") or 0, t.get("preview"), t.get("id"))
                if (t.get("title_short") or "") != (t.get("title") or ""): add("dz", k, t.get("title_short"), (t.get("artist") or {}).get("name", ""), t.get("duration") or 0, t.get("preview"), t.get("id"))
        except Exception as ex: print("dz", ex)
        for cc in ("US", "JP"):
            try:
                for k, t in enumerate(get_json("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": qq, "country": cc, "media": "music", "entity": "song", "limit": 15})).get("results", [])):
                    add("it", k, t.get("trackName") or "", t.get("artistName") or "", (t.get("trackTimeMillis") or 0) / 1000, t.get("previewUrl"))
            except Exception as ex: print("it", ex)
        if any(c[0] >= 11 and not c[7] for c in cands): break
    if not cands: return None
    votes = {}
    for c in cands: votes[_nosp(norm(c[4] + c[5]))] = votes.get(_nosp(norm(c[4] + c[5])), 0) + 1
    for c in cands: c[0] += 1.5 * min(3, votes[_nosp(norm(c[4] + c[5]))] - 1)
    cands.sort(key=lambda c: -c[0])
    c = cands[0]
    return c[:7] if c[0] >= (7 if c[7] else 9) else None
def reference(q, exp, prev, rec):
    """곡의 '정답 소리'(미리듣기 30초)와 ISRC, 원래 가수·제목"""
    parts = q.split(" - ", 1); art, song = (parts[0], parts[1]) if len(parts) == 2 else ("", q)
    isrc, url, did, names = "", "", 0, []
    if prev.startswith("dz:"): did = int(re.sub(r"\D", "", prev[3:]) or 0)
    elif prev.startswith("~i/"): url = "https://audio-ssl.itunes.apple.com/itunes-assets/" + prev[3:]
    elif prev.startswith("http"): url = prev
    if not url and not did:
        c = ref_pick(art, song, exp)
        if c:
            sc, src, url, did, a2, t2, d2 = c
            exp = exp or int(d2 or 0); names.append(f"{a2} - {t2}")
            rec["refn"] = f"{a2} - {t2} ({src})"
    if did:
        try:
            t = get_json(f"https://api.deezer.com/track/{did}")
            url = url or t.get("preview") or ""; isrc = t.get("isrc") or ""; exp = exp or t.get("duration") or 0
            n = f"{(t.get('artist') or {}).get('name', '')} - {t.get('title_short') or t.get('title')}"
            if n not in names: names.append(n)
        except Exception: pass
    fp = []
    if url:
        try:
            f = f"/tmp/ref{rec['i']}.audio"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r: open(f, "wb").write(r.read())
            fp = fprint(f); os.remove(f)
        except Exception as ex: print("ref", ex)
    if fp: rec["ref"] = 1
    if isrc: rec["isrc"] = isrc
    print(rec["i"], "  ref", bool(fp), rec.get("refn", ""), flush=True)
    return fp, isrc, exp, [n for n in names if _nosp(norm(n)) != _nosp(norm(q))]
# ---- SoundCloud 검색 (공식 정보까지 보는 API) ----
SC = {"id": None}; SCL = threading.Lock()
def sc_id(refresh=False):
    with SCL:
        if refresh or not SC["id"]:
            from yt_dlp import YoutubeDL
            from yt_dlp.extractor.soundcloud import SoundcloudIE
            ie = SoundcloudIE(YoutubeDL({"quiet": True})); ie._update_client_id(); SC["id"] = ie._CLIENT_ID
        return SC["id"]
def sc_search(qq, n=30):
    for k in range(2):
        try:
            return get_json("https://api-v2.soundcloud.com/search/tracks?" + urllib.parse.urlencode({"q": qq, "client_id": sc_id(k > 0), "limit": n})).get("collection", [])
        except urllib.error.HTTPError as ex:
            if ex.code not in (401, 403): break
        except Exception: break
    return []
def sc_score(t, q, exp, alt, isrc, loose=False):
    pm = t.get("publisher_metadata") or {}
    e = {"title": t.get("title"), "uploader": f"{(t.get('user') or {}).get('username', '')} {pm.get('artist') or ''}", "duration": (t.get("full_duration") or t.get("duration") or 0) / 1000}
    s = score(e, q, exp, alt)
    if loose:   # 소리로 확인하니까 제목 규칙은 순서 정하기에만 씀
        tl = unicodedata.normalize("NFKD", (t.get("title") or "")).lower(); ql = q.lower()
        s += 11 * sum(1 for b in BAD if b in tl and b not in ql)
    if isrc and pm.get("isrc") and pm["isrc"].upper() == isrc.upper(): s += 30
    art = norm(q.split(" - ", 1)[0]) if " - " in q else ""
    if pm.get("isrc") and t.get("monetization_model") == "AD_SUPPORTED" and art and _nosp(art) in _nosp(norm(pm.get("artist") or "") + norm((t.get("user") or {}).get("username"))): s += 6
    s += min(2, ((t.get("playback_count") or 0) ** 0.25) / 10)
    return s
def sc_candidates(q, exp, alt, isrc, loose, names=()):
    parts = q.split(" - ", 1)
    qs = [q.replace(" - ", " ")] + [n.replace(" - ", " ") for n in names] + ([f"{parts[1]} {parts[0]}", parts[1]] if len(parts) == 2 else []) + ([alt, f"{parts[0]} {alt}" if len(parts) == 2 else alt] if alt else [])
    seen, out = set(), []
    for qq in qs:
        for t in sc_search(qq):
            if t.get("id") in seen or t.get("policy") in ("SNIP", "BLOCK") or not t.get("permalink_url"): continue
            seen.add(t["id"]); d = (t.get("full_duration") or 0) / 1000
            if d and not (50 <= d <= 900): continue
            out.append((max(sc_score(t, qq, exp, alt, isrc, loose) for qq in [q, *names]), t))
        if not loose and any(s >= MIN_SCORE + 8 for s, _ in out): break
        if loose and len(out) >= 60: break
    out.sort(key=lambda x: -x[0])
    lim = MIN_SCORE - 14 if loose else MIN_SCORE
    return [(s, t) for s, t in out if s >= lim][:12 if loose else 4]
def dm_candidates(q, exp, names=()):
    """SoundCloud에 없을 때: Dailymotion 영상의 소리 (미리듣기로 같은 곡인지 확인된 것만)"""
    seen, out = set(), []
    for qq, extra in [(q, " official audio"), (q, " MV"), (q, "")] + [(n, x) for n in names[:1] for x in (" official audio", " MV")]:
        try: lst = get_json("https://api.dailymotion.com/videos?" + urllib.parse.urlencode({"search": qq.replace(" - ", " ") + extra, "fields": "id,title,duration,owner.screenname", "limit": 15}))["list"]
        except Exception: lst = []
        for e in lst:
            if e["id"] in seen: continue
            seen.add(e["id"]); d = e.get("duration") or 0
            if d < 60 or d > 720 or (exp and not (exp - 8 <= d <= exp + 120)): continue
            s = max(score({"title": e.get("title"), "uploader": e.get("owner.screenname"), "duration": 0}, qq, 0, "") for qq in [q, *names])
            if exp: s += 4 if abs(d - exp) <= 4 else 0
            out.append((s, e))
    out.sort(key=lambda x: -x[0])
    return [e for s, e in out if s >= MIN_SCORE - 10][:5]
def mp3_len(f):
    try:
        from mutagen.mp3 import MP3; return MP3(f).info.length
    except Exception: return 0
def get_audio(i, q, rec, T, exp=0, alt="", prev=""):
    ref, isrc, exp2, names = reference(q, exp, prev, rec)
    exp = exp or exp2
    verify = bool(ref)
    tried = 0; best_err = ""; near = None   # near: 소리로는 확인이 안 됐지만 제목·가수·길이가 원곡과 딱 맞는 것 중 가장 비슷한 것
    def finish(f, src, title, by, dur, dist):
        name = f"{i:03d}.mp3"; shutil.move(f, f"{W}/{name}"); rec.pop("err", None)
        rec.update(ok=True, file=name, src=src, title=title or "", by=by or "", dur=dur, size=os.path.getsize(f"{W}/{name}"))
        if dist is not None: rec["match"] = round(dist, 3)
    for s, t in sc_candidates(q, exp, alt, isrc, verify, names):
        shutil.rmtree(T, ignore_errors=True); os.makedirs(T); tried += 1
        r = sh("yt-dlp", "--no-playlist", "-f", "http_mp3_1_0/hls_mp3_1_0/bestaudio", "-N", "4", "-x", "--audio-format", "mp3",
               "--embed-metadata", "-o", f"{T}/a.%(ext)s", "--retries", "3", "--socket-timeout", "20", t["permalink_url"], check=False)
        f = glob.glob(f"{T}/a.mp3")
        if not f or os.path.getsize(f[0]) < 50000: best_err = (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]; continue
        ln = mp3_len(f[0]); full = (t.get("full_duration") or 0) / 1000
        if ln and (ln < 50 or (full and ln < 0.7 * full)): best_err = f"preview only ({int(ln)}s)"; continue
        dist = None
        if verify:
            dist = fp_dist(ref, fprint(f[0]))
            print(i, "  sc", round(dist, 3), t.get("title"), flush=True)
            if dist > FP_OK:
                best_err = "같은 곡 아님"
                strict = max(sc_score(t, qq, exp, alt, isrc, False) for qq in [q, *names])
                if dist < NEAR_OK and strict >= MIN_SCORE + 4 and (not exp or not ln or abs(ln - exp) <= 4) and (near is None or dist < near[0]):
                    keep = f"{T}_near.mp3"; shutil.move(f[0], keep); near = (dist, keep, t, ln, full)
                continue
            if exp and ln and abs(ln - exp) > (60 if dist <= 0.1 else max(20, 0.15 * exp)): best_err = f"length mismatch ({int(ln)}s vs {exp}s)"; continue
        elif ln and exp and abs(ln - exp) > max(15, 0.12 * exp): best_err = f"length mismatch ({int(ln)}s vs {exp}s)"; continue
        finish(f[0], "soundcloud", t.get("title"), (t.get("user") or {}).get("username"), full or ln, dist); return
    if verify:
        for e in dm_candidates(q, exp, names):
            shutil.rmtree(T, ignore_errors=True); os.makedirs(T); tried += 1
            r = sh("yt-dlp", "-f", "hls-380/hls-480/hls-240/worst", "-N", "8", "-x", "--audio-format", "mp3", "--audio-quality", "2",
                   "-o", f"{T}/a.%(ext)s", "--retries", "3", "--socket-timeout", "20", f"https://www.dailymotion.com/video/{e['id']}", check=False)
            f = glob.glob(f"{T}/a.mp3")
            if not f: best_err = (r.stderr.strip().splitlines() or ["download failed"])[-1][-200:]; continue
            dist = fp_dist(ref, fprint(f[0]))
            print(i, "  dm", round(dist, 3), e.get("title"), flush=True)
            if dist > FP_OK: best_err = "같은 곡 아님"; continue
            finish(f[0], "dailymotion", e.get("title"), e.get("owner.screenname"), e.get("duration"), dist); return
    if near:
        dist, keep, t, ln, full = near
        finish(keep, "soundcloud", t.get("title"), (t.get("user") or {}).get("username"), full or ln, dist); rec["approx"] = 1; return
    rec["err"] = ("같은 곡을 못 찾았어요" if verify and tried else best_err) or "not found"
    rec["tried"] = tried

# ---- 스포티파이 링크 → 곡 목록 (미리듣기 주소 포함) ----
def get_spotify(i, url, rec):
    UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"}
    u = url.strip()
    m = re.search(r"(track|album|playlist)[/:]([A-Za-z0-9]{22})", u)
    if not m and re.match(r"https?://(spotify\.link|spotify\.app\.link)/", u):
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20) as r:
            body = r.read().decode("utf-8", "replace"); u = r.geturl()
        m = re.search(r"(track|album|playlist)[/:]([A-Za-z0-9]{22})", u) or re.search(r"open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist)/([A-Za-z0-9]{22})", body)
    if not m: raise Exception("스포티파이 곡·앨범·플레이리스트 링크가 아니에요")
    kind, sid = m.group(1), m.group(2)
    with urllib.request.urlopen(urllib.request.Request(f"https://open.spotify.com/embed/{kind}/{sid}", headers=UA), timeout=25) as r:
        h = r.read().decode("utf-8", "replace")
    j = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', h, re.S)
    if not j: raise Exception("스포티파이 페이지를 읽지 못했어요")
    e = json.loads(j.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    def pic(x):
        imgs = ((x.get("visualIdentity") or {}).get("image") or []) + [{"url": s.get("url"), "maxWidth": s.get("width") or 0} for s in ((x.get("coverArt") or {}).get("sources") or [])]
        imgs = [m for m in imgs if m.get("url")]
        if not imgs: return ""
        imgs.sort(key=lambda m: abs((m.get("maxWidth") or 300) - 300)); return imgs[0]["url"]
    art = pic(e); items = []
    if kind == "track":
        items.append({"title": e.get("name") or e.get("title") or "", "artist": ", ".join(a.get("name", "") for a in e.get("artists") or []),
                      "ms": e.get("duration") or 0, "prev": (e.get("audioPreview") or {}).get("url") or "", "art": art, "id": sid})
    else:
        for t in e.get("trackList") or []:
            if not t.get("title"): continue
            items.append({"title": t["title"], "artist": (t.get("subtitle") or "").replace(" ", " "), "ms": t.get("duration") or 0,
                          "prev": (t.get("audioPreview") or {}).get("url") or "", "art": art if kind == "album" else "",
                          "id": (t.get("uri") or "").rsplit(":", 1)[-1]})
    if not items: raise Exception("곡이 없어요")
    out = {"type": kind, "id": sid, "name": e.get("name") or e.get("title") or "", "by": e.get("subtitle") or ", ".join(a.get("name", "") for a in e.get("artists") or []),
           "art": art, "items": items, "capped": kind == "playlist" and len(items) >= 100}
    json.dump(out, open(f"{W}/spotify.json", "w"), ensure_ascii=False, separators=(",", ":"))
    rec.update(ok=True, file="spotify.json", kind="spotify", n=len(items))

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
        elif q.startswith("@spotify "):
            rec.update(q=q[9:].strip(), kind="spotify"); get_spotify(i, q[9:].strip(), rec)
        elif q.startswith("@video "):
            v = q[7:].strip(); rec.update(q=v, kind="video"); get_video(i, v, rec, T)
        elif q.startswith("@mv "):
            q = q[4:].strip(); rec.update(q=q, kind="mv"); get_mv(i, q, rec, T)
        else:
            exp, alt, prev = 0, "", ""
            while True:
                m = re.match(r"@(d|t|p)=(\S+)\s+(.*)$", q)
                if not m: break
                k, v, q = m.group(1), m.group(2), m.group(3).strip()
                if k == "d" and v.isdigit(): exp = int(v)
                elif k == "t": alt = v.replace("_", " ").strip()
                elif k == "p": prev = v
            rec["q"] = q; rec["exp"] = exp
            if alt: rec["alt"] = alt
            get_audio(i, q, rec, T, exp, alt, prev)
    except Exception as ex: rec["err"] = str(ex)[-200:]
    finally:
        shutil.rmtree(T, ignore_errors=True)
        if os.path.exists(f"{T}_near.mp3"): os.remove(f"{T}_near.mp3")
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
