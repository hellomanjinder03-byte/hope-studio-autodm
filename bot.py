"""Comment keyword -> private DM + public reply, for our Instagram pages.

Runs on a GitHub Actions schedule. For each page:
  1. read the page's reels from the last 7 days (Instagram only allows a private reply within 7 days of a comment)
  2. read their comments; a comment whose text contains a keyword for that page (whole word, any case) gets
     ONE private DM (the guide link) and ONE public reply. Each comment is handled once (state/done.json).
Keywords come from the reels repo (guides/keywords.json), so the nightly studio adds them without anyone touching this repo.

Tokens: Instagram API with Instagram Login, long lived (60 days). First run takes them from the TOKEN_<PAGE> secrets,
then keeps them refreshed in state/tokens.enc, encrypted with the ENC_KEY secret. Nothing secret is ever written in plain text.
"""
import json, os, re, sys, time, datetime as dt
import requests
from cryptography.fernet import Fernet

API = "https://graph.instagram.com/v21.0"
KEYWORDS_URL = os.environ.get("KEYWORDS_URL", "https://raw.githubusercontent.com/hellomanjinder03-byte/hope-studio-reels/main/explainer/guides/keywords.json")
PAGES = [p.strip() for p in os.environ.get("PAGES", "xau,xauhi").split(",") if p.strip()]
DRY = os.environ.get("DRY_RUN") == "1"
HERE = os.path.dirname(os.path.abspath(__file__))
DONE = os.path.join(HERE, "state", "done.json")
TOK = os.path.join(HERE, "state", "tokens.enc")
MAX_PER_RUN = 150                       # stay well under Instagram's messaging rate limit
REPLY = {"en": "Sent! Check your DMs 📩", "hi": "Bhej diya! DM check karo 📩"}


def log(*a): print(dt.datetime.utcnow().strftime("%H:%M:%S"), *a, flush=True)


def load_json(p, d):
    try: return json.load(open(p))
    except Exception: return d


def tokens_load():
    f = Fernet(os.environ["ENC_KEY"].encode())
    toks = json.loads(f.decrypt(open(TOK, "rb").read())) if os.path.exists(TOK) else {}
    for p in PAGES:                      # a new or replaced secret always wins
        s = os.environ.get("TOKEN_" + p.upper(), "").strip()
        if s and toks.get(p, {}).get("seed") != s[-12:]:
            toks[p] = {"token": s, "seed": s[-12:], "refreshed": 0}
    return toks


def tokens_save(toks):
    f = Fernet(os.environ["ENC_KEY"].encode())
    open(TOK, "wb").write(f.encrypt(json.dumps(toks).encode()))


def refresh(toks):
    now = time.time()
    for p, t in toks.items():
        if now - t.get("refreshed", 0) < 5 * 86400: continue
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": t["token"]}, timeout=30)
        if r.ok and r.json().get("access_token"):
            t["token"] = r.json()["access_token"]; t["refreshed"] = now; log(p, "token refreshed")
        else:
            log(p, "TOKEN REFRESH FAILED", r.status_code, r.text[:200])


def get(path, tok, **params):
    out, url, params = [], f"{API}/{path}", dict(params, access_token=tok)
    while url:
        r = requests.get(url, params=params, timeout=30); r.raise_for_status(); j = r.json()
        out += j.get("data", []); url = j.get("paging", {}).get("next"); params = None
    return out


def match(text, kws):
    up = (text or "").upper()
    for k in kws:
        if re.search(r"(?<![A-Z0-9])" + re.escape(k["keyword"].upper()) + r"(?![A-Z0-9])", up): return k
    return None


def main():
    kw_all = requests.get(KEYWORDS_URL, timeout=30).json()
    done = load_json(DONE, {})
    toks = tokens_load(); refresh(toks)
    sent = 0; since = time.time() - 7 * 86400 + 600
    for page in PAGES:
        t = toks.get(page)
        if not t: log(page, "no token yet, skipped"); continue
        kws = [k for k in kw_all if k["page"] == page]
        if not kws: continue
        tok = t["token"]
        try:
            me = requests.get(f"{API}/me", params={"fields": "user_id,username", "access_token": tok}, timeout=30).json()
            media = get("me/media", tok, fields="id,timestamp,media_product_type", limit=25)
        except Exception as e:
            log(page, "read failed:", e); continue
        for m in media:
            if dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp() < since: break
            try: comments = get(f"{m['id']}/comments", tok, fields="id,text,username,timestamp", limit=50)
            except Exception as e: log(page, m["id"], "comments failed:", e); continue
            for c in comments:
                if c["id"] in done or c.get("username") == me.get("username"): continue
                k = match(c.get("text"), kws)
                if not k: done[c["id"]] = ["no", time.time()]; continue
                if sent >= MAX_PER_RUN: break
                if DRY: log(page, "WOULD DM", c.get("username"), k["keyword"]); continue
                dm = f'{k["dm"]}\n\n{k["link"]}'
                r = requests.post(f"{API}/me/messages", params={"access_token": tok},
                                  json={"recipient": {"comment_id": c["id"]}, "message": {"text": dm}}, timeout=30)
                ok = r.ok
                if not ok: log(page, "DM failed", c["id"], r.status_code, r.text[:200])
                rr = requests.post(f"{API}/{c['id']}/replies", params={"access_token": tok, "message": REPLY.get(k.get("lang", "en"), REPLY["en"])}, timeout=30)
                if not rr.ok: log(page, "reply failed", c["id"], rr.status_code, rr.text[:200])
                done[c["id"]] = ["dm" if ok else "fail", time.time()]; sent += 1
                log(page, "sent", k["keyword"], "dm" if ok else "dm FAILED")
    # forget comments older than 10 days so the file stays small
    cut = time.time() - 10 * 86400
    done = {k: v for k, v in done.items() if isinstance(v, list) and v[1] > cut}
    json.dump(done, open(DONE, "w"))
    tokens_save(toks)
    log("done, sent", sent)


if __name__ == "__main__":
    main()
