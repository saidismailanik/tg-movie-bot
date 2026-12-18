import json, os, requests
from http.server import BaseHTTPRequestHandler

TOKEN  = os.environ["BOT_TOKEN"]
TMDB   = os.environ["TMDB_KEY"]
OWNER  = int(os.environ["OWNER_ID"])
SECRET = os.environ["WEBHOOK_SECRET"]
BASE   = os.environ["BASE_URL"].rstrip("/")   # e.g. https://your-project.vercel.app
# Check the exact embed format on the site itself and adjust:
PLAYER = os.environ.get("PLAYER_URL", "https://vidfast.vc/movie/{imdb}")

API = f"https://api.telegram.org/bot{TOKEN}"

def tg(method, **payload):
    return requests.post(f"{API}/{method}", json=payload, timeout=10)

def tmdb(path, **params):
    params["api_key"] = TMDB
    r = requests.get(f"https://api.themoviedb.org/3{path}", params=params, timeout=10)
    return r.json()

def on_message(msg):
    q = (msg.get("text") or "").strip()
    if not q or q.startswith("/"):
        tg("sendMessage", chat_id=msg["chat"]["id"], text="Send me a movie name.")
        return
    results = tmdb("/search/movie", query=q).get("results", [])[:6]
    if not results:
        tg("sendMessage", chat_id=msg["chat"]["id"], text="No results.")
        return
    rows = []
    for m in results:
        year = (m.get("release_date") or "")[:4] or "?"
        rows.append([{"text": f'{m["title"]} ({year})', "callback_data": f'm:{m["id"]}'}])
    tg("sendMessage", chat_id=msg["chat"]["id"], text="Pick one:",
       reply_markup={"inline_keyboard": rows})

def on_callback(cb):
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    chat_id = cb["message"]["chat"]["id"]
    tmdb_id = cb["data"].split(":")[1]
    m = tmdb(f"/movie/{tmdb_id}")
    imdb = m.get("imdb_id")
    if not imdb:
        tg("sendMessage", chat_id=chat_id, text="No IMDb ID for this one.")
        return
    year = (m.get("release_date") or "")[:4]
    caption = f'🎬 {m["title"]} ({year})  ⭐ {round(m.get("vote_average", 0), 1)}\n\n{(m.get("overview") or "")[:600]}'
    keyboard = {"inline_keyboard": [
        [{"text": "▶️ Watch in Telegram", "web_app": {"url": f"{BASE}/player.html?id={imdb}"}}],
        [{"text": "🌐 Open in browser", "url": PLAYER.format(imdb=imdb)}],
    ]}
    if m.get("poster_path"):
        tg("sendPhoto", chat_id=chat_id,
           photo=f'https://image.tmdb.org/t/p/w500{m["poster_path"]}',
           caption=caption, reply_markup=keyboard)
    else:
        tg("sendMessage", chat_id=chat_id, text=caption, reply_markup=keyboard)

def process(update):
    if "message" in update and update["message"]["from"]["id"] == OWNER:
        on_message(update["message"])
    elif "callback_query" in update and update["callback_query"]["from"]["id"] == OWNER:
        on_callback(update["callback_query"])
    # anyone else is silently ignored

class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
            self.send_response(403); self.end_headers(); return
        length = int(self.headers.get("Content-Length", 0))
        try:
            process(json.loads(self.rfile.read(length)))
        except Exception as e:
            print("error:", e)
        self.send_response(200); self.end_headers()
