#!/usr/bin/env python3
# ============================================================
#  BLZ ARENA v8.6
#  - Online games: Tic-Tac-Toe only (Mines Duel removed)
#  - Blackjack Online removed (solo still works)
#  - Discord webhook logging: async, deduplicated, non-blocking
#    * Gunicorn-safe worker: queue + thread are created lazily
#      inside the request-handling worker process (after fork),
#      not at module import time.
#    * Detects pid mismatch (fork) and re-initializes queue+thread.
#    * All [discord-log] prints carry pid= for traceability.
#    * Every stage logged: queued → enqueue → queue put →
#      worker got → POST → status=<code> body=<500 chars>.
#    * flipcoin + slot use real DB play_id for dedup.
#  - Solo result logging on every real game finalization
#  - All server-authoritative
# ============================================================

import os, sys, json, time, hashlib, secrets, random, string
import threading
import queue as _queue
from functools import wraps
from datetime import timedelta
from urllib.parse import urlencode, urlparse, urlunparse, parse_qs

import requests
from dotenv import load_dotenv
from flask import Flask, request, session, redirect, jsonify, Response, send_from_directory

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# Force line-buffered stdout so [discord-log] prints show up
# immediately in Gunicorn/Render log streams.
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

load_dotenv(override=True, encoding="utf-8")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is required")

DISCORD_CLIENT_ID     = os.getenv("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "")
DISCORD_REDIRECT_URI  = os.getenv("DISCORD_REDIRECT_URI", "http://localhost:8100/auth/callback")
BOT_TOKEN             = os.getenv("DISCORD_TOKEN", "")
DISCORD_LOG_WEBHOOK   = os.getenv("DISCORD_LOG_WEBHOOK", "").strip()
DISCORD_LOG_CHANNEL   = os.getenv("DISCORD_LOG_CHANNEL_ID", "1552768519270305902")

def _stable_secret():
    return hashlib.sha256((DATABASE_URL + "::blz-arena::v8.6").encode()).hexdigest()

FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or _stable_secret()
ARENA_PORT = int(os.getenv("ARENA_PORT", "8100"))
ARENA_FEE_PERCENT = float(os.getenv("ARENA_FEE_PERCENT", "5"))

STANDARD_BETS = [100, 200, 300, 400, 500, 1000]

def valid_standard_bet(bet):
    return isinstance(bet, int) and bet in STANDARD_BETS

print(f"[BLZ ARENA v8.6] Python {sys.version.split()[0]} | psycopg {psycopg.__version__}", flush=True)
print(f"[BLZ ARENA] discord-log={'ON' if DISCORD_LOG_WEBHOOK else 'OFF'}", flush=True)

# ------------------------------------------------------------
#  DB POOL
# ------------------------------------------------------------
def _ci(raw):
    p = urlparse(raw)
    if p.scheme not in ("postgresql", "post"):
        return raw
    qs = parse_qs(p.query)
    if "sslmode" not in qs: qs["sslmode"] = ["require"]
    return urlunparse(("postgresql", p.netloc, p.path, p.params, urlencode(qs, doseq=True), p.fragment))

_pool = ConnectionPool(
    conninfo=_ci(DATABASE_URL), min_size=1, max_size=5,
    kwargs={"row_factory": dict_row, "autocommit": False},
    open=True, timeout=15,
)
with _pool.connection() as _c: _c.execute("SELECT 1")
print("[DB] pool ready", flush=True)

# ------------------------------------------------------------
#  SCHEMA
# ------------------------------------------------------------
def _schema():
    with _pool.connection() as c:
        with c.transaction():
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_solo_games (
                    id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL, game TEXT NOT NULL,
                    bet BIGINT NOT NULL, state_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'active', payout BIGINT DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), finished_at TIMESTAMPTZ)
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_solo_user ON arena_solo_games(user_id)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_casino_plays (
                    id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL, game TEXT NOT NULL,
                    bet BIGINT NOT NULL, payout BIGINT NOT NULL DEFAULT 0,
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_casino_user ON arena_casino_plays(user_id)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_lobbies (
                    code TEXT PRIMARY KEY, host_id BIGINT NOT NULL, guest_id BIGINT,
                    game TEXT, stake BIGINT NOT NULL, match_id BIGINT,
                    status TEXT NOT NULL DEFAULT 'waiting',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())
            """)
            for stmt in [
                "ALTER TABLE arena_lobbies ALTER COLUMN game DROP NOT NULL",
                "ALTER TABLE arena_lobbies ADD COLUMN IF NOT EXISTS current_match_id BIGINT",
                "ALTER TABLE arena_lobbies ADD COLUMN IF NOT EXISTS round_count INT DEFAULT 0",
                "ALTER TABLE arena_lobbies ADD COLUMN IF NOT EXISTS last_winner_id BIGINT",
                "ALTER TABLE arena_lobbies ADD COLUMN IF NOT EXISTS round_history TEXT DEFAULT '[]'",
                "ALTER TABLE arena_lobbies ADD COLUMN IF NOT EXISTS max_players INT DEFAULT 2",
            ]:
                try: c.execute(stmt)
                except Exception as e: print(f"[migration] {e}", flush=True)
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_lobby_players (
                    code TEXT NOT NULL, user_id BIGINT NOT NULL, seat INT NOT NULL,
                    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (code, user_id))
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_lobby_players_code ON arena_lobby_players(code)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_matches (
                    id BIGSERIAL PRIMARY KEY, game TEXT NOT NULL,
                    challenger_id BIGINT NOT NULL, opponent_id BIGINT NOT NULL,
                    stake BIGINT NOT NULL, fee_percent NUMERIC(5,2) NOT NULL,
                    prize BIGINT NOT NULL, status TEXT NOT NULL, winner_id BIGINT,
                    state_json TEXT NOT NULL DEFAULT '{}',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ)
            """)
            try: c.execute("ALTER TABLE arena_matches ADD COLUMN IF NOT EXISTS players_json TEXT DEFAULT '[]'")
            except Exception as e: print(f"[migration] {e}", flush=True)
            try: c.execute("ALTER TABLE arena_matches ADD COLUMN IF NOT EXISTS lobby_code TEXT")
            except Exception as e: print(f"[migration] {e}", flush=True)
            c.execute("""
                CREATE TABLE IF NOT EXISTS arena_log (
                    id BIGSERIAL PRIMARY KEY, user_id BIGINT, action TEXT NOT NULL,
                    details TEXT NOT NULL, timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW())
            """)

_schema()
print("[DB] schema verified", flush=True)

# ------------------------------------------------------------
#  DISCORD USER CACHE
# ------------------------------------------------------------
_uc = {}; _UC_TTL = 600

def _duser(uid):
    now = time.time()
    hit = _uc.get(uid)
    if hit and hit[2] > now: return hit[0], hit[1]
    name = f"User {uid}"; avatar = None
    if BOT_TOKEN:
        try:
            r = requests.get(f"https://discord.com/api/v10/users/{uid}",
                             headers={"Authorization": f"Bot {BOT_TOKEN}"}, timeout=4)
            if r.status_code == 200:
                d = r.json()
                name = d.get("global_name") or d.get("username") or name
                av = d.get("avatar")
                if av:
                    ext = "gif" if av.startswith("a_") else "png"
                    avatar = f"https://cdn.discordapp.com/avatars/{uid}/{av}.{ext}?size=128"
                else:
                    avatar = "https://cdn.discordapp.com/embed/avatars/0.png"
        except Exception as e: print(f"[DiscordAPI] {uid}: {e}", flush=True)
    _uc[uid] = (name, avatar, now + _UC_TTL)
    return name, avatar

def dname(uid):   return _duser(uid)[0]
def davatar(uid): return _duser(uid)[1]

# ------------------------------------------------------------
<<<<<<< HEAD
#  DISCORD MATCH LOGGER  (async Â· non-blocking Â· deduplicated)
=======
#  DISCORD LOGGER — Gunicorn-safe lazy worker
#  ------------------------------------------------------------------
#  IMPORTANT: do NOT create the queue or the worker thread at module
#  import time. Gunicorn (especially with --preload) imports the app
#  module in the MASTER process and then forks. A thread started in
#  the master does not survive fork, and a queue created in the master
#  is a different object than the one used in the child. That is
#  exactly the observed symptom: qsize grows in the child while the
#  worker "never got" any item.
#
#  Fix: create the queue + worker lazily, inside the process that
#  actually handles requests. Detect fork via os.getpid() and rebuild
#  if the pid changed.
>>>>>>> 89fd15b3bd290583bfc1809f627a6799896f931b
# ------------------------------------------------------------
_log_q = None
_log_worker_thread = None
_log_worker_pid = None
_log_worker_started = False
_log_worker_lock = threading.Lock()

_log_sent: set = set()
_log_sent_lock = threading.Lock()

def _post_embed(embed: dict):
    if not DISCORD_LOG_WEBHOOK:
        print("[discord-log] _post_embed skipped: no webhook configured", flush=True)
        return
<<<<<<< HEAD

    try:
=======
    title = embed.get("title", "?")
    try:
        print(f"[discord-log] POST pid={os.getpid()} title={title!r}", flush=True)
>>>>>>> 89fd15b3bd290583bfc1809f627a6799896f931b
        response = requests.post(
            DISCORD_LOG_WEBHOOK,
            json={"embeds": [embed]},
            timeout=6,
        )
<<<<<<< HEAD

        print(
            f"[discord-log] status={response.status_code} "
            f"body={response.text[:500]}"
        )

        response.raise_for_status()

=======
        body = (response.text or "")[:500]
        print(
            f"[discord-log] status={response.status_code} body={body} pid={os.getpid()}",
            flush=True,
        )
        response.raise_for_status()
>>>>>>> 89fd15b3bd290583bfc1809f627a6799896f931b
    except Exception as e:
        print(
            f"[discord-log] POST failed pid={os.getpid()} "
            f"{type(e).__name__}: {e}",
            flush=True,
        )

def _log_worker(q):
    """Consume embeds from the given queue. Runs as a daemon thread
    in the request-handling Gunicorn worker process."""
    print(
        f"[discord-log] worker thread running pid={os.getpid()} "
        f"thread={threading.current_thread().name}",
        flush=True,
    )
    while True:
        try:
            embed = q.get()
            print(
                f"[discord-log] worker got pid={os.getpid()} qsize={q.qsize()}",
                flush=True,
            )
            try:
                _post_embed(embed)
            except Exception as e:
                print(
                    f"[discord-log-worker] {type(e).__name__}: {e} pid={os.getpid()}",
                    flush=True,
                )
            finally:
                try:
                    q.task_done()
                except Exception:
                    pass
        except Exception as e:
            print(
                f"[discord-log-worker] outer {type(e).__name__}: {e} pid={os.getpid()}",
                flush=True,
            )

def _ensure_log_worker():
    """Create the queue + worker thread once, in the current process.
    Idempotent. Safe to call on every request. Detects fork via pid."""
    global _log_q, _log_worker_thread, _log_worker_pid, _log_worker_started
    if not DISCORD_LOG_WEBHOOK:
        return
    pid = os.getpid()
    with _log_worker_lock:
        # Already have a live worker bound to THIS process.
        if (_log_worker_started
                and _log_worker_thread is not None
                and _log_worker_thread.is_alive()
                and _log_worker_pid == pid
                and _log_q is not None):
            print(
                f"[discord-log] worker_alive=True pid={pid} "
                f"qsize={_log_q.qsize()}",
                flush=True,
            )
            return
        # Otherwise (first call in this process, or we forked) → rebuild.
        _log_q = _queue.Queue(maxsize=500)
        _log_worker_pid = pid
        _log_worker_thread = threading.Thread(
            target=_log_worker,
            args=(_log_q,),
            daemon=True,
            name=f"blz-discord-log-{pid}",
        )
        _log_worker_thread.start()
        _log_worker_started = True
        print(
            f"[discord-log] worker started pid={pid} "
            f"thread={_log_worker_thread.name}",
            flush=True,
        )

def _enqueue_embed(embed: dict, dedup_key: str = None):
    if not DISCORD_LOG_WEBHOOK:
        print(f"[discord-log] enqueue skipped (no webhook) key={dedup_key}", flush=True)
        return
    if dedup_key:
        with _log_sent_lock:
            if dedup_key in _log_sent:
                print(f"[discord-log] dedup skip key={dedup_key}", flush=True)
                return
            _log_sent.add(dedup_key)
            if len(_log_sent) > 2000:
                for k in list(_log_sent)[:500]:
                    _log_sent.discard(k)
    # Make sure the worker exists in THIS process before we put.
    _ensure_log_worker()
    if _log_q is None:
        print(f"[discord-log] enqueue failed: no queue key={dedup_key}", flush=True)
        return
    print(f"[discord-log] enqueue key={dedup_key}", flush=True)
    try:
        _log_q.put_nowait(embed)
        print(
            f"[discord-log] queue put pid={os.getpid()} key={dedup_key} "
            f"qsize={_log_q.qsize()}",
            flush=True,
        )
    except _queue.Full:
        print(f"[discord-log] queue full key={dedup_key}", flush=True)

def _money_field(n) -> str:
    try:
        return f"ðŸª™ **{int(n):,}**"
    except Exception:
        return f"ðŸª™ **{n}**"

def log_match_start(m: dict, player_ids: list):
<<<<<<< HEAD
    if not DISCORD_LOG_WEBHOOK: return
    lines = [f"â€¢ **{dname(p)}** (`{p}`)" for p in player_ids]
=======
    if not DISCORD_LOG_WEBHOOK:
        print(f"[discord-log] match_start skipped (no webhook) match={m.get('id')}", flush=True)
        return
    lines = [f"• **{dname(p)}** (`{p}`)" for p in player_ids]
>>>>>>> 89fd15b3bd290583bfc1809f627a6799896f931b
    embed = {
        "title": f"ðŸŽ® Match Started â€” {m.get('game','?')}",
        "color": 0x4D7FFF,
        "fields": [
            {"name": "Match ID", "value": f"`{m.get('id')}`", "inline": True},
            {"name": "Lobby",     "value": f"`{m.get('lobby_code') or 'â€”'}`", "inline": True},
            {"name": "Bet",       "value": _money_field(m.get("stake")), "inline": True},
            {"name": "Players",   "value": "\n".join(lines) or "â€”", "inline": False},
            {"name": "Prize Pool","value": _money_field(m.get("prize")), "inline": True},
            {"name": "Fee",       "value": f"{m.get('fee_percent','?')}%", "inline": True},
            {"name": "Status",    "value": "`active`", "inline": True},
        ],
    }
    print(f"[discord-log] match_start queued match={m.get('id')} game={m.get('game')}", flush=True)
    _enqueue_embed(embed, dedup_key=f"match-start:{m.get('id')}")

def log_match_result(m: dict, player_ids: list, outcome: str):
    if not DISCORD_LOG_WEBHOOK:
        print(f"[discord-log] match_result skipped (no webhook) match={m.get('id')}", flush=True)
        return
    names = {p: dname(p) for p in player_ids}
    winner = m.get("winner_id")
    stake  = int(m.get("stake") or 0)
    prize  = int(m.get("prize") or 0)

    if outcome == "cancelled" or not winner:
        result_line = "ðŸ¤ **Draw / Refund**"
        color = 0x9AA1AD
    else:
        result_line = f"ðŸ† **{names.get(winner, winner)}** won"
        color = 0x3ECF8E

    fields = [
        {"name": "Match ID", "value": f"`{m.get('id')}`", "inline": True},
        {"name": "Lobby",    "value": f"`{m.get('lobby_code') or 'â€”'}`", "inline": True},
        {"name": "Bet",      "value": _money_field(stake), "inline": True},
        {"name": "Result",   "value": result_line, "inline": False},
    ]

    if winner:
        for p in player_ids:
            nm = names.get(p, p)
            if p == winner:
                fields.append({"name": f"ðŸ… Winner â€” {nm}",
                               "value": f"Reward: {_money_field(prize)}", "inline": True})
            else:
                fields.append({"name": f"ðŸ’€ Loser â€” {nm}",
                               "value": f"Loss: {_money_field(-stake)}", "inline": True})
    else:
        for p in player_ids:
            fields.append({"name": f"â†©ï¸ Refund â€” {names.get(p,p)}",
                           "value": _money_field(stake), "inline": True})

    fields.append({"name": "Status", "value": f"`{outcome}`", "inline": True})

    print(f"[discord-log] match_result queued match={m.get('id')} outcome={outcome}", flush=True)
    _enqueue_embed({
        "title": f"ðŸ Game Result â€” {m.get('game','?')}",
        "color": color,
        "fields": fields,
    }, dedup_key=f"match-result:{m.get('id')}")

def log_solo_result(uid: int, game: str, gid, bet: int, payout: int, extra: dict = None):
    if not DISCORD_LOG_WEBHOOK:
        print(f"[discord-log] solo_result skipped (no webhook) game={game} gid={gid}", flush=True)
        return
    print(
        f"[discord-log] solo_result queued game={game} gid={gid} uid={uid} "
        f"bet={bet} payout={payout}",
        flush=True,
    )
    net = int(payout) - int(bet)
    color = 0x3ECF8E if net > 0 else (0x9AA1AD if net == 0 else 0xFF5A6C)
    fields = [
        {"name": "User",   "value": f"**{dname(uid)}** (`{uid}`)", "inline": False},
        {"name": "Game",   "value": f"`{game}`", "inline": True},
        {"name": "Session","value": f"`{gid}`", "inline": True},
        {"name": "Bet",    "value": _money_field(bet), "inline": True},
        {"name": "Payout", "value": _money_field(payout), "inline": True},
        {"name": "Net",    "value": ("+" if net>=0 else "") + f"ðŸª™ **{net:,}**", "inline": True},
    ]
    if extra:
        for k, v in extra.items():
            fields.append({"name": str(k), "value": str(v), "inline": True})
    dedup_key = f"solo:{game}:{gid}:{uid}"
    _enqueue_embed({
        "title": f"ðŸŽ¯ Solo Result â€” {game}",
        "color": color,
        "fields": fields,
    }, dedup_key=dedup_key)

print(
    f"[discord-log] configured={'yes' if DISCORD_LOG_WEBHOOK else 'no'} "
    f"pid={os.getpid()}",
    flush=True,
)

# ------------------------------------------------------------
#  DB HELPERS
# ------------------------------------------------------------
def db_user(uid):
    with _pool.connection() as c:
        cur = c.execute("SELECT user_id, balance FROM users WHERE user_id=%s", (uid,))
        return cur.fetchone()

def db_log(uid, action, details):
    try:
        with _pool.connection() as c:
            with c.transaction():
                c.execute("INSERT INTO arena_log (user_id, action, details) VALUES (%s,%s,%s)",
                          (uid, action, details))
    except Exception as e:
        print(f"[log] {e}", flush=True)

def _rng(): return secrets.SystemRandom()

def _lock_balance(c, uid):
    cur = c.execute("SELECT balance FROM users WHERE user_id=%s FOR UPDATE", (uid,))
    return cur.fetchone()

# ============================================================
#  SOLO: BLACKJACK
# ============================================================
BJ_SUITS = ["â™ ","â™¥","â™¦","â™£"]
BJ_RANKS = {"A":11,"2":2,"3":3,"4":4,"5":5,"6":6,"7":7,"8":8,"9":9,"10":10,"J":10,"Q":10,"K":10}

def bj_new_deck():
    d = [{"r": r, "s": s} for r in BJ_RANKS for s in BJ_SUITS]
    _rng().shuffle(d); return d

def bj_score(hand):
    total = sum(BJ_RANKS[c["r"]] for c in hand)
    aces = sum(1 for c in hand if c["r"] == "A")
    while total > 21 and aces > 0: total -= 10; aces -= 1
    return total

def bj_public(st):
    phase = st["phase"]
    dealer = st["dealer"] if phase == "done" else [st["dealer"][0], {"r":"?","s":"?"}]
    return {"player": st["player"], "dealer": dealer,
            "player_score": bj_score(st["player"]),
            "dealer_score": bj_score(st["dealer"]) if phase == "done" else bj_score(st["dealer"][:1]),
            "phase": phase, "result": st.get("result"),
            "bet": st["bet"], "payout": st.get("payout", 0),
            "can_double": phase == "player_turn" and len(st["player"]) == 2 and not st.get("doubled")}

def bj_start(uid, bet):
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    log_it = False
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s", (bet, uid))
            deck = bj_new_deck()
            player = [deck.pop(), deck.pop()]
            dealer = [deck.pop(), deck.pop()]
            st = {"deck": deck, "player": player, "dealer": dealer, "bet": bet,
                  "phase": "player_turn", "doubled": False}
            if bj_score(player) == 21:
                if bj_score(dealer) == 21:
                    st["phase"]="done"; st["result"]="push"; st["payout"]=bet
                    c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(bet,uid))
                else:
                    prize = int(bet*2.5)
                    st["phase"]="done"; st["result"]="blackjack"; st["payout"]=prize
                    c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(prize,uid))
                log_it = True
            cur = c.execute("""INSERT INTO arena_solo_games (user_id, game, bet, state_json, status, payout)
                VALUES (%s,'blackjack',%s,%s,%s,%s) RETURNING id""",
                (uid, bet, json.dumps(st),
                 "finished" if st["phase"]=="done" else "active", st.get("payout",0)))
            gid = cur.fetchone()["id"]
    db_log(uid, "BJ_START", f"id={gid} bet={bet}")
    if log_it:
        log_solo_result(uid, "blackjack", gid, bet, st.get("payout",0),
                        {"Result": st.get("result"), "Hand": "natural"})
    return {"id": gid, "state": bj_public(st)}, None

def _bj_settle(c, uid, gid, st):
    ps = bj_score(st["player"]); ds = bj_score(st["dealer"])
    payout = 0; result = "loss"
    if ps > 21: result = "bust"
    elif ds > 21 or ps > ds: payout = st["bet"]*2; result = "win"
    elif ps == ds: payout = st["bet"]; result = "push"
    if payout > 0:
        c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s", (payout, uid))
    st["phase"]="done"; st["result"]=result; st["payout"]=payout
    c.execute("""UPDATE arena_solo_games SET state_json=%s, status='finished',
        payout=%s, finished_at=NOW() WHERE id=%s""", (json.dumps(st), payout, gid))

def bj_action(uid, gid, action):
    final = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE", (gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            st = json.loads(g["state_json"])
            if st["phase"] != "player_turn": return None, "Not your turn"
            if action == "hit":
                st["player"].append(st["deck"].pop())
                if bj_score(st["player"]) > 21: _bj_settle(c, uid, gid, st)
            elif action == "stand":
                while bj_score(st["dealer"]) < 17: st["dealer"].append(st["deck"].pop())
                _bj_settle(c, uid, gid, st)
            elif action == "double":
                if len(st["player"]) != 2 or st.get("doubled"): return None, "Cannot double"
                u = _lock_balance(c, uid)
                if u["balance"] < st["bet"]: return None, "Insufficient BLZ to double"
                c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(st["bet"],uid))
                st["bet"] *= 2; st["doubled"] = True
                st["player"].append(st["deck"].pop())
                if bj_score(st["player"]) > 21: _bj_settle(c, uid, gid, st)
                else:
                    while bj_score(st["dealer"]) < 17: st["dealer"].append(st["deck"].pop())
                    _bj_settle(c, uid, gid, st)
            else: return None, "Unknown action"
            status = "finished" if st["phase"]=="done" else "active"
            c.execute("""UPDATE arena_solo_games SET state_json=%s, status=%s, payout=%s,
                finished_at=CASE WHEN %s='finished' THEN NOW() ELSE finished_at END
                WHERE id=%s""", (json.dumps(st), status, st.get("payout",0), status, gid))
            if st["phase"] == "done":
                final = {"bet": st["bet"], "payout": st.get("payout",0),
                         "result": st.get("result"),
                         "ps": bj_score(st["player"]), "ds": bj_score(st["dealer"])}
    if final:
        log_solo_result(uid, "blackjack", gid, final["bet"], final["payout"],
                        {"Result": final["result"], "Player": final["ps"], "Dealer": final["ds"]})
    return {"id": gid, "state": bj_public(st)}, None

# ============================================================
#  SOLO: FLIP COIN
# ============================================================
FC_WIN_PROB = 0.48; FC_PAYOUT_MULT = 2.0

def flip_coin(uid, bet, side):
    if side not in ("heads", "tails"): return None, "Invalid side"
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    play_id = None
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            won = _rng().random() < FC_WIN_PROB
            result = side if won else ("tails" if side == "heads" else "heads")
            payout = int(bet*FC_PAYOUT_MULT) if won else 0
            if payout: c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
            cur = c.execute("""INSERT INTO arena_casino_plays (user_id, game, bet, payout, result_json)
                VALUES (%s,'flipcoin',%s,%s,%s) RETURNING id""",
                (uid, bet, payout, json.dumps({"side":side,"result":result,"won":won})))
            play_id = cur.fetchone()["id"]
    db_log(uid, "FC_PLAY", f"id={play_id} bet={bet} side={side} won={won}")
    log_solo_result(uid, "flipcoin", play_id, bet, payout,
                    {"Side": side, "Result": result, "Won": won})
    u = db_user(uid)
    return {"side":side,"result":result,"won":won,"payout":payout,
            "balance": u["balance"] if u else 0}, None

# ============================================================
#  SOLO: MINES
# ============================================================
MINES_TILES = 25; MINES_EDGE = 0.97

def _mines_bomb_count(bet):
    if bet <= 100: return 3
    if bet <= 300: return 4
    if bet <= 500: return 5
    return 6

def mines_mult(k, bombs):
    if k <= 0: return 1.0
    m = 1.0
    for i in range(k): m *= (MINES_TILES - i) / (MINES_TILES - bombs - i)
    return round(m * MINES_EDGE, 4)

def _mines_public(st):
    bombs = st["bombs_total"]
    return {"revealed": st["revealed"], "bet": st["bet"],
            "multiplier": mines_mult(len(st["revealed"]), bombs),
            "next_multiplier": mines_mult(len(st["revealed"])+1, bombs),
            "phase": st["phase"], "bombs_hit": st.get("bombs_hit"),
            "payout": st.get("payout",0), "total_bombs": bombs}

def mines_start(uid, bet):
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            bombs_n = _mines_bomb_count(bet)
            bombs = set(_rng().sample(range(MINES_TILES), bombs_n))
            st = {"bombs": list(bombs), "bombs_total": bombs_n,
                  "revealed": [], "bet": bet, "phase": "playing"}
            cur = c.execute("""INSERT INTO arena_solo_games (user_id, game, bet, state_json, status)
                VALUES (%s,'mines',%s,%s,'active') RETURNING id""", (uid, bet, json.dumps(st)))
            gid = cur.fetchone()["id"]
    db_log(uid, "MINES_START", f"id={gid} bet={bet} bombs={bombs_n}")
    return {"id": gid, "state": _mines_public(st)}, None

def mines_reveal(uid, gid, cell):
    try: cell = int(cell)
    except Exception: return None, "Invalid cell"
    if not (0 <= cell < MINES_TILES): return None, "Cell out of range"
    final = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE",(gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            st = json.loads(g["state_json"])
            if cell in st["revealed"]: return None, "Cell already revealed"
            if cell in st["bombs"]:
                st["phase"]="done"; st["bombs_hit"]=cell; st["payout"]=0
                c.execute("""UPDATE arena_solo_games SET state_json=%s, status='finished',
                    payout=0, finished_at=NOW() WHERE id=%s""", (json.dumps(st), gid))
                final = {"bet": st["bet"], "payout": 0,
                         "revealed": len(st["revealed"]), "bombs": st["bombs_total"]}
            else:
                st["revealed"].append(cell)
                c.execute("UPDATE arena_solo_games SET state_json=%s WHERE id=%s",(json.dumps(st),gid))
    if final:
        log_solo_result(uid, "mines", gid, final["bet"], final["payout"],
                        {"Revealed": final["revealed"], "Bombs": final["bombs"], "Result": "bust"})
    return {"id": gid, "state": _mines_public(st)}, None

def mines_cashout(uid, gid):
    final = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE",(gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            st = json.loads(g["state_json"])
            k = len(st["revealed"])
            if k == 0: return None, "Reveal at least one cell first"
            payout = int(st["bet"] * mines_mult(k, st["bombs_total"]))
            st["phase"]="done"; st["payout"]=payout
            c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
            c.execute("""UPDATE arena_solo_games SET state_json=%s, status='finished',
                payout=%s, finished_at=NOW() WHERE id=%s""", (json.dumps(st), payout, gid))
            final = {"bet": st["bet"], "payout": payout,
                     "revealed": k, "bombs": st["bombs_total"],
                     "mult": mines_mult(k, st["bombs_total"])}
    db_log(uid, "MINES_CASHOUT", f"id={gid} payout={final['payout']}")
    log_solo_result(uid, "mines", gid, final["bet"], final["payout"],
                    {"Revealed": final["revealed"], "Bombs": final["bombs"],
                     "Multiplier": final["mult"]})
    return {"id": gid, "state": _mines_public(st)}, None

# ============================================================
#  SOLO: MEMORY
# ============================================================
def _mem_cfg(bet):
    if bet == 100:  return (4, 3, 3.0)
    if bet == 200:  return (4, 3, 3.5)
    if bet == 300:  return (6, 4, 4.5)
    if bet == 400:  return (6, 4, 5.0)
    if bet == 500:  return (9, 4, 6.0)
    return (9, 5, 8.0)

def memory_start(uid, bet):
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    base_tiles, base_seq, mult = _mem_cfg(bet)
    rounds = []
    for i in range(5):
        tiles = base_tiles + (1 if i >= 3 else 0)
        seq_len = base_seq + (1 if i >= 4 else 0)
        seq = _rng().sample(range(tiles), min(seq_len, tiles))
        rounds.append({"tiles": tiles, "sequence": seq})
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            st = {"rounds": rounds, "current_round": 0, "completed": 0,
                  "bet": bet, "mult": mult, "phase": "playing"}
            cur = c.execute("""INSERT INTO arena_solo_games (user_id, game, bet, state_json, status)
                VALUES (%s,'memory',%s,%s,'active') RETURNING id""", (uid, bet, json.dumps(st)))
            gid = cur.fetchone()["id"]
    db_log(uid, "MEM_START", f"id={gid} bet={bet}")
    return {"id": gid, "state": {
        "tiles": rounds[0]["tiles"], "sequence": rounds[0]["sequence"],
        "round": 1, "total_rounds": 5, "bet": bet,
        "phase": "playing", "completed": 0}}, None

def memory_submit(uid, gid, submitted):
    if not isinstance(submitted, list): return None, "Invalid submission"
    try: submitted = [int(x) for x in submitted]
    except Exception: return None, "Invalid submission"
    final = None
    correct = False
    current = None
    st = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE",(gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            st = json.loads(g["state_json"])
            round_idx = st["current_round"]
            if round_idx >= len(st["rounds"]): return None, "No more rounds"
            current = st["rounds"][round_idx]
            correct = (submitted == current["sequence"])
            if not correct:
                st["phase"] = "lost"; st["payout"] = 0
                c.execute("""UPDATE arena_solo_games SET state_json=%s, status='finished',
                    payout=0, finished_at=NOW() WHERE id=%s""", (json.dumps(st), gid))
                final = {"phase":"lost","payout":0,"completed":st["completed"],"bet":st["bet"]}
            else:
                st["completed"] += 1
                st["current_round"] += 1
                if st["current_round"] >= len(st["rounds"]):
                    payout = int(st["bet"] * st["mult"])
                    st["phase"] = "won"; st["payout"] = payout
                    c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
                    c.execute("""UPDATE arena_solo_games SET state_json=%s, status='finished',
                        payout=%s, finished_at=NOW() WHERE id=%s""",
                        (json.dumps(st), payout, gid))
                    final = {"phase":"won","payout":payout,"completed":st["completed"],"bet":st["bet"]}
                else:
                    nxt = st["rounds"][st["current_round"]]
                    c.execute("UPDATE arena_solo_games SET state_json=%s WHERE id=%s",
                              (json.dumps(st), gid))
    if final:
        log_solo_result(uid, "memory", gid, final["bet"], final["payout"],
                        {"Rounds Completed": final["completed"], "Result": final["phase"]})
    if not correct:
        return {"correct": False, "payout": 0, "completed": st["completed"],
                "phase": "lost", "sequence": current["sequence"],
                "submitted": submitted}, None
    if st["current_round"] >= len(st["rounds"]):
        return {"correct": True, "payout": st["payout"], "completed": st["completed"],
                "phase": "won", "total_rounds": 5,
                "sequence": current["sequence"], "submitted": submitted}, None
    nxt = st["rounds"][st["current_round"]]
    return {"correct": True, "payout": 0, "completed": st["completed"],
            "phase": "playing",
            "round": st["current_round"]+1, "total_rounds": 5,
            "tiles": nxt["tiles"], "sequence": nxt["sequence"],
            "sequence_prev": current["sequence"], "submitted": submitted}, None

# ============================================================
#  SOLO: SNAKE
# ============================================================
SNAKE_MAX_SCORE = 800

def _snake_payout_mult(score):
    if score >= 500: return 6.0
    if score >= 350: return 4.0
    if score >= 220: return 2.5
    if score >= 120: return 1.4
    if score >= 50:  return 0.8
    return 0

def _snake_cfg(bet):
    return {
        100:  {"base_speed": 130, "speed_step": 6,  "walls": 10, "bomb_every": 70, "label": "Easy"},
        200:  {"base_speed": 120, "speed_step": 7,  "walls": 14, "bomb_every": 60, "label": "Normal"},
        300:  {"base_speed": 110, "speed_step": 8,  "walls": 18, "bomb_every": 50, "label": "Hard"},
        400:  {"base_speed": 100, "speed_step": 9,  "walls": 22, "bomb_every": 45, "label": "Harder"},
        500:  {"base_speed": 90,  "speed_step": 10, "walls": 26, "bomb_every": 40, "label": "Expert"},
        1000: {"base_speed": 80,  "speed_step": 11, "walls": 30, "bomb_every": 35, "label": "Master"},
    }.get(bet, {"base_speed": 120, "speed_step": 7, "walls": 14, "bomb_every": 60, "label": "Normal"})

def snake_start(uid, bet):
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            cur = c.execute("""INSERT INTO arena_solo_games (user_id, game, bet, state_json, status)
                VALUES (%s,'snake',%s,'{}','active') RETURNING id""", (uid, bet))
            gid = cur.fetchone()["id"]
    db_log(uid, "SNAKE_START", f"id={gid} bet={bet}")
    cfg = _snake_cfg(bet)
    return {"id": gid, "bet": bet, "config": cfg}, None

def snake_finish(uid, gid, score):
    try: score = int(score)
    except Exception: return None, "Invalid score"
    if score < 0 or score > SNAKE_MAX_SCORE: return None, "Invalid score"
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE",(gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            mult = _snake_payout_mult(score)
            payout = int(g["bet"] * mult)
            if payout: c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
            c.execute("""UPDATE arena_solo_games SET status='finished', payout=%s,
                state_json=%s, finished_at=NOW() WHERE id=%s""",
                (payout, json.dumps({"score":score,"mult":mult}), gid))
            bet_used = g["bet"]
    db_log(uid, "SNAKE_FINISH", f"id={gid} score={score} payout={payout}")
    log_solo_result(uid, "snake", gid, bet_used, payout,
                    {"Score": score, "Multiplier": mult})
    u = db_user(uid)
    return {"score":score,"payout":payout,"multiplier":mult,
            "balance":u["balance"] if u else 0}, None

# ============================================================
#  SOLO: AIM RUSH
# ============================================================
AIM_MAX_SCORE = 800

def _aim_payout_mult(score, bet):
    scale = {100: 1.0, 200: 1.15, 300: 1.3, 400: 1.45, 500: 1.6, 1000: 2.0}.get(bet, 1.0)
    if score >= 500: base = 6.0
    elif score >= 350: base = 4.0
    elif score >= 220: base = 2.5
    elif score >= 120: base = 1.4
    elif score >= 50:  base = 0.8
    else: base = 0
    return round(base * scale, 3)

def aim_start(uid, bet):
    if not valid_standard_bet(bet): return None, f"Bet must be one of {STANDARD_BETS}"
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            cur = c.execute("""INSERT INTO arena_solo_games (user_id, game, bet, state_json, status)
                VALUES (%s,'aimrush',%s,'{}','active') RETURNING id""", (uid, bet))
            gid = cur.fetchone()["id"]
    db_log(uid, "AIM_START", f"id={gid} bet={bet}")
    return {"id": gid, "bet": bet}, None

def aim_finish(uid, gid, score):
    try: score = int(score)
    except Exception: return None, "Invalid score"
    if score < 0 or score > AIM_MAX_SCORE: return None, "Invalid score"
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_solo_games WHERE id=%s AND user_id=%s FOR UPDATE",(gid,uid))
            g = cur.fetchone()
            if not g: return None, "Game not found"
            if g["status"] != "active": return None, "Game already finished"
            mult = _aim_payout_mult(score, g["bet"])
            payout = int(g["bet"] * mult)
            if payout: c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
            c.execute("""UPDATE arena_solo_games SET status='finished', payout=%s,
                state_json=%s, finished_at=NOW() WHERE id=%s""",
                (payout, json.dumps({"score":score,"mult":mult}), gid))
            bet_used = g["bet"]
    db_log(uid, "AIM_FINISH", f"id={gid} score={score} payout={payout}")
    log_solo_result(uid, "aimrush", gid, bet_used, payout,
                    {"Score": score, "Multiplier": mult})
    u = db_user(uid)
    return {"score":score,"payout":payout,"multiplier":mult,
            "balance":u["balance"] if u else None}, None

# ============================================================
#  CASINO: SLOT
# ============================================================
SLOT_MIN_BET = 50; SLOT_MAX_BET = 5000

SLOT_OUTCOMES = [
    (520, 0.0,   "loss"), (200, 0.5,   "two_low"), (150, 1.0,   "two_mid"),
    (60,  2.0,   "three_low"), (35,  3.0,   "three_mid"), (20,  5.0,   "three_high"),
    (10,  10.0,  "three_prem"), (3,   25.0,  "three_diamond"), (2,   100.0, "jackpot"),
]
SLOT_SYMBOLS = ["ðŸ’","ðŸ‹","ðŸ””","ðŸ’Ž","7ï¸âƒ£","ðŸŽ°"]

def _slot_pick(style):
    rng = _rng()
    if style == "loss":
        pool = SLOT_SYMBOLS[:4]
        while True:
            reels = [rng.choice(pool) for _ in range(3)]
            if not (reels[0]==reels[1]==reels[2]): return reels
    if style == "two_low":
        s = rng.choice(["ðŸ’","ðŸ‹"]); other = rng.choice([x for x in SLOT_SYMBOLS if x != s])
        reels = [s,s,other]; rng.shuffle(reels); return reels
    if style == "two_mid":
        s = rng.choice(["ðŸ””","ðŸ’Ž"]); other = rng.choice([x for x in SLOT_SYMBOLS if x != s])
        reels = [s,s,other]; rng.shuffle(reels); return reels
    if style == "three_low":  return ["ðŸ’","ðŸ’","ðŸ’"]
    if style == "three_mid":  return ["ðŸ‹","ðŸ‹","ðŸ‹"]
    if style == "three_high": return ["ðŸ””","ðŸ””","ðŸ””"]
    if style == "three_prem": return ["ðŸ’Ž","ðŸ’Ž","ðŸ’Ž"]
    if style == "three_diamond": return ["7ï¸âƒ£","7ï¸âƒ£","7ï¸âƒ£"]
    if style == "jackpot": return ["ðŸŽ°","ðŸŽ°","ðŸŽ°"]
    return [rng.choice(SLOT_SYMBOLS) for _ in range(3)]

def slot_spin(uid, bet):
    if not (SLOT_MIN_BET <= bet <= SLOT_MAX_BET):
        return None, f"Bet must be {SLOT_MIN_BET}..{SLOT_MAX_BET}"
    play_id = None
    with _pool.connection() as c:
        with c.transaction():
            u = _lock_balance(c, uid)
            if not u: return None, "Account not registered"
            if u["balance"] < bet: return None, "Insufficient BLZ"
            c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s",(bet,uid))
            total = sum(w for w,_,_ in SLOT_OUTCOMES)
            roll = _rng().randrange(total); acc = 0; chosen = SLOT_OUTCOMES[0]
            for row in SLOT_OUTCOMES:
                acc += row[0]
                if roll < acc: chosen = row; break
            mult = chosen[1]; style = chosen[2]
            reels = _slot_pick(style)
            payout = int(bet*mult)
            if payout: c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",(payout,uid))
            cur = c.execute("""INSERT INTO arena_casino_plays (user_id, game, bet, payout, result_json)
                VALUES (%s,'slot',%s,%s,%s) RETURNING id""",
                (uid, bet, payout, json.dumps({"reels":reels,"mult":mult})))
            play_id = cur.fetchone()["id"]
    db_log(uid, "SLOT_SPIN", f"id={play_id} bet={bet} mult={mult}")
    log_solo_result(uid, "slot", play_id, bet, payout,
                    {"Reels": " ".join(reels), "Multiplier": mult})
    u = db_user(uid)
    return {"reels":reels,"multiplier":mult,"bet":bet,"payout":payout,
            "balance": u["balance"] if u else 0}, None

# ============================================================
#  ONLINE GAMES â€” only XO remains
# ============================================================
ONLINE_GAMES = {
    "xo": {
        "name_en":"Tic-Tac-Toe","name_ar":"Ø¥ÙƒØ³-Ø£Ùˆ","icon":"âŽ",
        "min_stake":100,"max_stake":1000,"players":2,
        "desc_en":"Classic 3Ã—3 duel.",
        "desc_ar":"Ù…Ø¨Ø§Ø±Ø²Ø© 3Ã—3 Ø§Ù„ÙƒÙ„Ø§Ø³ÙŠÙƒÙŠØ©."
    },
}

# ============================================================
#  LOBBY
# ============================================================
def _gen_code():
    a = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(a) for _ in range(6))

def lobby_create(host_id, stake):
    if not valid_standard_bet(stake):
        return None, f"Stake must be one of {STANDARD_BETS}"
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT balance FROM users WHERE user_id=%s", (host_id,))
            h = cur.fetchone()
            if not h: return None, "Account not registered"
            if h["balance"] < stake: return None, "Insufficient BLZ"
            c.execute("DELETE FROM arena_lobbies WHERE host_id=%s AND status='waiting'", (host_id,))
            c.execute("DELETE FROM arena_lobby_players WHERE user_id=%s AND code NOT IN (SELECT code FROM arena_lobbies)", (host_id,))
            code = None
            for _ in range(20):
                cand = _gen_code()
                try:
                    c.execute("""INSERT INTO arena_lobbies (code, host_id, stake, status, max_players)
                        VALUES (%s,%s,%s,'waiting',2)""", (cand, host_id, stake))
                    code = cand; break
                except psycopg.errors.UniqueViolation: continue
            if not code: return None, "Could not generate code"
            c.execute("""INSERT INTO arena_lobby_players (code, user_id, seat)
                VALUES (%s,%s,0) ON CONFLICT DO NOTHING""", (code, host_id))
    db_log(host_id, "LOBBY_CREATE", f"code={code} stake={stake}")
    return code, None

def _lobby_players(code):
    with _pool.connection() as c:
        cur = c.execute("""SELECT user_id, seat FROM arena_lobby_players
            WHERE code=%s ORDER BY seat ASC""", (code,))
        rows = list(cur.fetchall())
    for r in rows:
        r["name"] = dname(r["user_id"]); r["avatar"] = davatar(r["user_id"])
    return rows

def lobby_get(code):
    with _pool.connection() as c:
        cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s", (code,))
        lob = cur.fetchone()
        if not lob: return None
    lob["players"] = _lobby_players(code)
    lob["host_name"] = dname(lob["host_id"]); lob["host_avatar"] = davatar(lob["host_id"])
    if lob["guest_id"]:
        lob["guest_name"] = dname(lob["guest_id"]); lob["guest_avatar"] = davatar(lob["guest_id"])
    return lob

def lobby_join(code, guest_id):
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s FOR UPDATE", (code,))
            lob = cur.fetchone()
            if not lob: return False, "Lobby not found"
            if lob["status"] not in ("waiting","ready","game_select"): return False, "Lobby is not open"
            cur = c.execute("SELECT COUNT(*) AS cnt FROM arena_lobby_players WHERE code=%s", (code,))
            cnt = cur.fetchone()["cnt"]
            existing = [p["user_id"] for p in _lobby_players(code)]
            if cnt >= lob["max_players"] and guest_id not in existing:
                return False, "Lobby is full"
            cur = c.execute("SELECT balance FROM users WHERE user_id=%s", (guest_id,))
            g = cur.fetchone()
            if not g: return False, "Account not registered"
            if g["balance"] < lob["stake"]: return False, "Insufficient BLZ"
            seat = cnt
            try:
                c.execute("""INSERT INTO arena_lobby_players (code, user_id, seat)
                    VALUES (%s,%s,%s)""", (code, guest_id, seat))
            except psycopg.errors.UniqueViolation: pass
            if seat == 1 and not lob["guest_id"]:
                c.execute("UPDATE arena_lobbies SET guest_id=%s, status='ready' WHERE code=%s",
                          (guest_id, code))
    db_log(guest_id, "LOBBY_JOIN", f"code={code}")
    return True, None

def lobby_set_game(code, uid, game):
    if game not in ONLINE_GAMES: return False, "Unknown game"
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s FOR UPDATE", (code,))
            lob = cur.fetchone()
            if not lob: return False, "Lobby not found"
            if lob["host_id"] != uid: return False, "Only the host can choose the game"
            cfg = ONLINE_GAMES[game]
            c.execute("UPDATE arena_lobbies SET game=%s, max_players=%s, status='game_select' WHERE code=%s",
                      (game, cfg["players"], code))
    return True, None

def lobby_leave(code, uid):
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s FOR UPDATE", (code,))
            lob = cur.fetchone()
            if not lob: return False, "Lobby not found"
            c.execute("DELETE FROM arena_lobby_players WHERE code=%s AND user_id=%s", (code, uid))
            cur = c.execute("SELECT user_id, seat FROM arena_lobby_players WHERE code=%s ORDER BY seat ASC LIMIT 1", (code,))
            first = cur.fetchone()
            if not first:
                c.execute("DELETE FROM arena_lobbies WHERE code=%s", (code,))
            else:
                c.execute("UPDATE arena_lobbies SET host_id=%s WHERE code=%s", (first["user_id"], code))
                cur = c.execute("SELECT COUNT(*) AS cnt FROM arena_lobby_players WHERE code=%s",(code,))
                if cur.fetchone()["cnt"] == 1:
                    c.execute("UPDATE arena_lobbies SET guest_id=NULL, status='waiting' WHERE code=%s",(code,))
    db_log(uid, "LOBBY_LEAVE", f"code={code}")
    return True, None

def lobby_start(code, uid):
    log_payload = None
    log_players = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s FOR UPDATE", (code,))
            lob = cur.fetchone()
            if not lob: return None, "Lobby not found"
            if lob["host_id"] != uid: return None, "Only the host can start"
            if not lob["game"]: return None, "Choose a game first"
            cfg = ONLINE_GAMES[lob["game"]]
            cur = c.execute("SELECT user_id FROM arena_lobby_players WHERE code=%s ORDER BY seat ASC",(code,))
            pids = [r["user_id"] for r in cur.fetchall()]
            if len(pids) < 2: return None, "Need at least 2 players"
            if len(pids) > cfg["players"]: return None, "Too many players"
            stake = lob["stake"]
            if not valid_standard_bet(stake):
                return None, f"Stake must be one of {STANDARD_BETS}"
            for pid in pids:
                u = _lock_balance(c, pid)
                if not u: return None, "Player not registered"
                if u["balance"] < stake: return None, "A player has insufficient BLZ"
            for pid in pids:
                c.execute("UPDATE users SET balance = balance - %s WHERE user_id=%s", (stake, pid))
            total_pot = stake * len(pids)
            fee = round(total_pot * ARENA_FEE_PERCENT / 100.0, 2)
            prize = int(total_pot - fee)

            if lob["game"] == "xo":
                st = {"phase":"playing","board":[None]*9,
                      "marks":{str(pids[0]):"X", str(pids[1]):"O"},
                      "turn":pids[0],"winner":None,"winning_line":None,"moves":0}
            else:
                st = {"phase":"active"}

            cur = c.execute("""INSERT INTO arena_matches
                (game, challenger_id, opponent_id, stake, fee_percent, prize,
                 status, state_json, started_at, players_json, lobby_code)
                VALUES (%s,%s,%s,%s,%s,%s,'active',%s,NOW(),%s,%s)
                RETURNING id""",
                (lob["game"], pids[0], pids[1], stake, ARENA_FEE_PERCENT, prize,
                 json.dumps(st), json.dumps(pids), code))
            mid = cur.fetchone()["id"]
            c.execute("""UPDATE arena_lobbies SET match_id=%s, current_match_id=%s,
                status='playing' WHERE code=%s""", (mid, mid, code))
            log_payload = {"id": mid, "game": lob["game"], "lobby_code": code,
                           "stake": stake, "prize": prize, "fee_percent": ARENA_FEE_PERCENT}
            log_players = list(pids)
    db_log(uid, "LOBBY_START", f"code={code} match={mid} players={pids}")
    try:
        log_match_start(log_payload, log_players)
    except Exception as e:
        print(f"[log_match_start] {type(e).__name__}: {e} pid={os.getpid()}", flush=True)
    return mid, None

def lobby_finish_round(code):
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_lobbies WHERE code=%s FOR UPDATE", (code,))
            lob = cur.fetchone()
            if not lob: return
            hist = json.loads(lob.get("round_history") or "[]")
            m = None
            if lob.get("current_match_id"):
                cur = c.execute("SELECT * FROM arena_matches WHERE id=%s",(lob["current_match_id"],))
                m = cur.fetchone()
            if m:
                hist.append({"match_id":m["id"],"game":m["game"],"winner_id":m["winner_id"],
                             "stake":m["stake"],"prize":m["prize"]})
            c.execute("""UPDATE arena_lobbies SET status='ready', game=NULL, match_id=NULL,
                current_match_id=NULL, round_count=COALESCE(round_count,0)+1,
                last_winner_id=%s, round_history=%s WHERE code=%s""",
                (m["winner_id"] if m else None, json.dumps(hist), code))

# ============================================================
#  ONLINE: XO
# ============================================================
XO_LINES = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]

def _xo_check_winner(board):
    for line in XO_LINES:
        a,b,c = line
        if board[a] and board[a] == board[b] == board[c]:
            return board[a], list(line)
    return None, None

def xo_move(mid, uid, cell):
    try: cell = int(cell)
    except Exception: return None, "Invalid cell"
    if not (0 <= cell < 9): return None, "Cell out of range"
    log_payload = None; log_players = None; log_outcome = None
    with _pool.connection() as c:
        with c.transaction():
            cur = c.execute("SELECT * FROM arena_matches WHERE id=%s FOR UPDATE",(mid,))
            m = cur.fetchone()
            if not m: return None, "Match not found"
            if m["game"] != "xo": return None, "Wrong game"
            if m["status"] != "active": return None, f"Match is {m['status']}"
            players = json.loads(m.get("players_json") or "[]")
            if uid not in players: return None, "Not a participant"
            st = json.loads(m["state_json"])
            if st["phase"] != "playing": return None, "Round not playing"
            if st["turn"] != uid: return None, "Not your turn"
            if st["board"][cell] is not None: return None, "Cell already taken"
            mark = st["marks"][str(uid)]
            st["board"][cell] = mark
            st["moves"] = st.get("moves", 0) + 1
            winner_mark, line = _xo_check_winner(st["board"])
            if winner_mark:
                winner_pid = None
                for p in players:
                    if st["marks"][str(p)] == winner_mark:
                        winner_pid = p; break
                st["phase"] = "done"; st["winner"] = winner_pid; st["winning_line"] = line
                c.execute("""UPDATE arena_matches SET status='settled', winner_id=%s,
                    state_json=%s, finished_at=NOW() WHERE id=%s""",
                    (winner_pid, json.dumps(st), mid))
                c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",
                          (m["prize"], winner_pid))
                log_outcome = "settled"
            elif st["moves"] >= 9:
                st["phase"] = "done"; st["winner"] = None
                c.execute("""UPDATE arena_matches SET status='cancelled',
                    state_json=%s, finished_at=NOW() WHERE id=%s""",(json.dumps(st), mid))
                for p in players:
                    c.execute("UPDATE users SET balance = balance + %s WHERE user_id=%s",
                              (m["stake"], p))
                log_outcome = "cancelled"
            else:
                other = [p for p in players if p != uid][0]
                st["turn"] = other
                c.execute("UPDATE arena_matches SET state_json=%s WHERE id=%s", (json.dumps(st), mid))
            if log_outcome:
                log_payload = {"id": m["id"], "game": m["game"], "lobby_code": m.get("lobby_code"),
                               "stake": m["stake"], "prize": m["prize"],
                               "winner_id": st.get("winner")}
                log_players = list(players)
    if st["phase"] == "done":
        with _pool.connection() as c:
            cur = c.execute("SELECT code FROM arena_lobbies WHERE current_match_id=%s",(mid,))
            row = cur.fetchone()
            if row: lobby_finish_round(row["code"])
        if log_payload:
            try: log_match_result(log_payload, log_players, log_outcome)
            except Exception as e: print(f"[log_match_result] {type(e).__name__}: {e} pid={os.getpid()}", flush=True)
    return {"match": _match_public(m), "state": st}, None

# ============================================================
#  HELPERS
# ============================================================
def match_get(mid):
    with _pool.connection() as c:
        cur = c.execute("SELECT * FROM arena_matches WHERE id=%s",(mid,))
        m = cur.fetchone()
        if not m: return None
        players = json.loads(m.get("players_json") or "[]") or [m["challenger_id"], m["opponent_id"]]
        m["players"] = [{"id":p,"name":dname(p),"avatar":davatar(p)} for p in players]
        return m

def _match_public(m):
    return {"id": m["id"], "game": m["game"],
            "challenger_id": m["challenger_id"], "opponent_id": m["opponent_id"],
            "players": m.get("players") or [],
            "stake": m["stake"], "prize": m["prize"], "fee_percent": float(m["fee_percent"]),
            "status": m["status"], "winner_id": m["winner_id"],
            "lobby_code": m.get("lobby_code")}

def _public_state(m, viewer_id):
    return json.loads(m["state_json"])

# ============================================================
#  FLASK
# ============================================================
app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=False,
    SESSION_COOKIE_NAME="blzarena", PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_REFRESH_EACH_REQUEST=True)

# Ensure the Discord worker exists in THIS Gunicorn worker process
# on the very first HTTP request. This runs after fork, in the
# process that actually serves traffic, so the queue + thread are
# guaranteed to be in the correct process.
@app.before_request
def _blz_ensure_discord_worker():
    if DISCORD_LOG_WEBHOOK:
        _ensure_log_worker()

def current_uid(): return session.get("user_id")

def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if not current_uid(): return jsonify({"error":"unauthorized"}), 401
        return f(*a, **kw)
    return w

@app.route("/auth/login")
def auth_login():
    if not DISCORD_CLIENT_ID or not DISCORD_CLIENT_SECRET:
        return "Discord OAuth not configured.", 500
    state = secrets.token_urlsafe(16)
    session["oauth_state"] = state; session.modified = True
    params = {"client_id":DISCORD_CLIENT_ID,"redirect_uri":DISCORD_REDIRECT_URI,
              "response_type":"code","scope":"identify","state":state,"prompt":"consent"}
    return redirect("https://discord.com/oauth2/authorize?" + urlencode(params))

@app.route("/auth/callback")
def auth_callback():
    if request.args.get("error"): return redirect("/?auth=error")
    code = request.args.get("code","")
    if not code: return redirect("/?auth=error&reason=no_code")
    try:
        r = requests.post("https://discord.com/api/v10/oauth2/token",
            data={"client_id":DISCORD_CLIENT_ID,"client_secret":DISCORD_CLIENT_SECRET,
                  "grant_type":"authorization_code","code":code,"redirect_uri":DISCORD_REDIRECT_URI},
            headers={"Content-Type":"application/x-www-form-urlencoded"}, timeout=15)
        r.raise_for_status()
        access = r.json()["access_token"]
        me = requests.get("https://discord.com/api/v10/users/@me",
            headers={"Authorization": f"Bearer {access}"}, timeout=15)
        me.raise_for_status(); ud = me.json()
    except Exception as e:
        print(f"[OAuth] token exchange failed: {e}", flush=True)
        return redirect("/?auth=error&reason=oauth_failed")
    uid = int(ud["id"])
    session.permanent = True
    session["user_id"] = uid
    session["username"] = ud.get("global_name") or ud.get("username") or str(uid)
    session["avatar"] = ud.get("avatar")
    session.modified = True
    av = ud.get("avatar")
    if av:
        ext = "gif" if str(av).startswith("a_") else "png"
        avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{av}.{ext}?size=128"
    else:
        avatar_url = "https://cdn.discordapp.com/embed/avatars/0.png"
    _uc[uid] = (session["username"], avatar_url, time.time() + _UC_TTL)
    return redirect("/")

@app.route("/auth/logout", methods=["POST"])
def auth_logout():
    session.clear(); return jsonify({"ok": True})

@app.route("/api/me")
@login_required
def api_me():
    uid = current_uid()
    try: u = db_user(uid)
    except Exception as e:
        print(f"[api_me] {e}", flush=True); return jsonify({"error":"database_error"}), 500
    if not u:
        return jsonify({"user_id":uid,"balance":0,
                        "username":session.get("username",str(uid)),
                        "avatar":None,"registered":False})
    avatar_url = davatar(uid)
    if not avatar_url:
        av = session.get("avatar")
        if av:
            ext = "gif" if str(av).startswith("a_") else "png"
            avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{av}.{ext}?size=128"
    return jsonify({"user_id":uid,"balance":u["balance"],
                    "username":session.get("username",str(uid)),
                    "avatar":avatar_url,"registered":True})

@app.route("/api/games")
def api_games():
    return jsonify({
        "standard_bets": STANDARD_BETS,
        "solo": [
            {"id":"blackjack","icon":"ðŸƒ","name_en":"Blackjack","name_ar":"Ø¨Ù„Ø§Ùƒ Ø¬Ø§Ùƒ",
             "desc_en":"Beat the dealer to 21.","desc_ar":"Ø§Ù‡Ø²Ù… Ø§Ù„Ù…ÙˆØ²Ø¹ Ù„Ù„ÙˆØµÙˆÙ„ Ø¥Ù„Ù‰ 21.","bets":STANDARD_BETS},
            {"id":"flipcoin","icon":"ðŸª™","name_en":"Flip Coin","name_ar":"Ù‚Ù„Ø¨ Ø§Ù„Ø¹Ù…Ù„Ø©",
             "desc_en":"Call it in the air.","desc_ar":"Ø®Ù…Ù‘Ù† Ø§Ù„ÙˆØ¬Ù‡.","bets":STANDARD_BETS},
            {"id":"mines","icon":"ðŸ’£","name_en":"Mines","name_ar":"Ø§Ù„Ø£Ù„ØºØ§Ù…",
             "desc_en":"Reveal safe tiles, cash out.","desc_ar":"Ø§ÙƒØ´Ù Ø§Ù„Ù…Ø±Ø¨Ø¹Ø§Øª Ø§Ù„Ø¢Ù…Ù†Ø© ÙˆØ§Ù†Ø³Ø­Ø¨.","bets":STANDARD_BETS},
            {"id":"memory","icon":"ðŸ§ ","name_en":"Memory Grid","name_ar":"Ø´Ø¨ÙƒØ© Ø§Ù„Ø°Ø§ÙƒØ±Ø©",
             "desc_en":"5 rounds. Higher bet = harder.","desc_ar":"5 Ø¬ÙˆÙ„Ø§Øª. Ø±Ù‡Ø§Ù† Ø£Ø¹Ù„Ù‰ = Ø£ØµØ¹Ø¨.","bets":STANDARD_BETS},
            {"id":"snake","icon":"ðŸ","name_en":"Snake Challenge","name_ar":"ØªØ­Ø¯ÙŠ Ø§Ù„Ø£ÙØ¹Ù‰",
             "desc_en":"30 seconds. Collect. Avoid walls.","desc_ar":"30 Ø«Ø§Ù†ÙŠØ©. Ø§Ø¬Ù…Ø¹. ØªØ¬Ù†Ø¨ Ø§Ù„Ø¬Ø¯Ø±Ø§Ù†.","bets":STANDARD_BETS},
            {"id":"aimrush","icon":"ðŸŽ¯","name_en":"Aim Rush","name_ar":"ØªØµÙˆÙŠØ¨ Ø³Ø±ÙŠØ¹",
             "desc_en":"Hit green. Avoid red.","desc_ar":"Ø§ØµØ¨ Ø§Ù„Ø£Ø®Ø¶Ø±. ØªØ¬Ù†Ø¨ Ø§Ù„Ø£Ø­Ù…Ø±.","bets":STANDARD_BETS},
        ],
        "online": [
            {"id":k, **{"icon":v["icon"],"name_en":v["name_en"],"name_ar":v["name_ar"],
                        "desc_en":v["desc_en"],"desc_ar":v["desc_ar"],
                        "min_stake":v["min_stake"],"max_stake":v["max_stake"],"players":v["players"]}}
            for k,v in ONLINE_GAMES.items()
        ],
        "casino": [
            {"id":"slot","icon":"ðŸŽ°","name_en":"Slot Machine","name_ar":"Ù…Ø§ÙƒÙŠÙ†Ø© Ø§Ù„Ø­Ø¸",
             "desc_en":"Spin the reels.","desc_ar":"Ø£Ø¯Ø± Ø§Ù„Ø¨ÙƒØ±Ø§Øª.",
             "min_bet":SLOT_MIN_BET,"max_bet":SLOT_MAX_BET},
        ],
        "fee_percent": ARENA_FEE_PERCENT,
    })

# ---------- SOLO ----------
@app.route("/api/solo/blackjack/start", methods=["POST"])
@login_required
def api_bj_start():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = bj_start(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/blackjack/<int:gid>/<action>", methods=["POST"])
@login_required
def api_bj_action(gid, action):
    if action not in ("hit","stand","double"): return jsonify({"error":"bad action"}),400
    res, err = bj_action(current_uid(), gid, action)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/flipcoin/play", methods=["POST"])
@login_required
def api_fc_play():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = flip_coin(current_uid(), bet, data.get("side"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/mines/start", methods=["POST"])
@login_required
def api_mines_start():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = mines_start(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/mines/<int:gid>/reveal", methods=["POST"])
@login_required
def api_mines_reveal(gid):
    data = request.get_json(force=True, silent=True) or {}
    res, err = mines_reveal(current_uid(), gid, data.get("cell"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/mines/<int:gid>/cashout", methods=["POST"])
@login_required
def api_mines_cashout(gid):
    res, err = mines_cashout(current_uid(), gid)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/memory/start", methods=["POST"])
@login_required
def api_mem_start():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad payload"}), 400
    res, err = memory_start(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/memory/<int:gid>/submit", methods=["POST"])
@login_required
def api_mem_submit(gid):
    data = request.get_json(force=True, silent=True) or {}
    res, err = memory_submit(current_uid(), gid, data.get("sequence"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/snake/start", methods=["POST"])
@login_required
def api_snake_start():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = snake_start(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/snake/<int:gid>/finish", methods=["POST"])
@login_required
def api_snake_finish(gid):
    data = request.get_json(force=True, silent=True) or {}
    res, err = snake_finish(current_uid(), gid, data.get("score"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/aimrush/start", methods=["POST"])
@login_required
def api_aim_start():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = aim_start(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

@app.route("/api/solo/aimrush/<int:gid>/finish", methods=["POST"])
@login_required
def api_aim_finish(gid):
    data = request.get_json(force=True, silent=True) or {}
    res, err = aim_finish(current_uid(), gid, data.get("score"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

# ---------- CASINO ----------
@app.route("/api/casino/slot/spin", methods=["POST"])
@login_required
def api_slot_spin():
    data = request.get_json(force=True, silent=True) or {}
    try: bet = int(data.get("bet"))
    except Exception: return jsonify({"error":"bad bet"}), 400
    res, err = slot_spin(current_uid(), bet)
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

# ---------- LOBBY ----------
@app.route("/api/lobby/create", methods=["POST"])
@login_required
def api_lobby_create():
    data = request.get_json(force=True, silent=True) or {}
    try: stake = int(data.get("stake"))
    except Exception: return jsonify({"error":"bad stake"}), 400
    try:
        code, err = lobby_create(current_uid(), stake)
        if err: return jsonify({"error":err}), 400
        return jsonify({"code":code})
    except Exception as e:
        print(f"[lobby_create] {type(e).__name__}: {e}", flush=True)
        return jsonify({"error":"lobby_create_failed: "+str(e)}), 500

@app.route("/api/lobby/<code>")
@login_required
def api_lobby_get(code):
    lob = lobby_get(code)
    if not lob: return jsonify({"error":"not found"}), 404
    hist = json.loads(lob.get("round_history") or "[]")
    for h in hist:
        if h.get("winner_id"):
            h["winner_name"] = dname(h["winner_id"]); h["winner_avatar"] = davatar(h["winner_id"])
    return jsonify({
        "code":lob["code"],
        "host_id":lob["host_id"],"host_name":lob.get("host_name"),"host_avatar":lob.get("host_avatar"),
        "guest_id":lob["guest_id"],"guest_name":lob.get("guest_name"),"guest_avatar":lob.get("guest_avatar"),
        "players":lob.get("players",[]),
        "game":lob.get("game"),"stake":lob["stake"],"status":lob["status"],
        "match_id":lob.get("match_id"),"current_match_id":lob.get("current_match_id"),
        "round_count":lob.get("round_count") or 0,
        "last_winner_id":lob.get("last_winner_id"),
        "round_history":hist,
        "max_players":lob.get("max_players",2),
        "available_games":[{"id":k,**v} for k,v in ONLINE_GAMES.items()],
    })

@app.route("/api/lobby/<code>/join", methods=["POST"])
@login_required
def api_lobby_join(code):
    ok, err = lobby_join(code, current_uid())
    if not ok: return jsonify({"error":err}), 400
    return jsonify({"ok":True})

@app.route("/api/lobby/<code>/select", methods=["POST"])
@login_required
def api_lobby_select(code):
    data = request.get_json(force=True, silent=True) or {}
    ok, err = lobby_set_game(code, current_uid(), data.get("game"))
    if not ok: return jsonify({"error":err}), 400
    return jsonify({"ok":True})

@app.route("/api/lobby/<code>/start", methods=["POST"])
@login_required
def api_lobby_start(code):
    mid, err = lobby_start(code, current_uid())
    if err: return jsonify({"error":err}), 400
    return jsonify({"match_id":mid})

@app.route("/api/lobby/<code>/leave", methods=["POST"])
@login_required
def api_lobby_leave(code):
    ok, err = lobby_leave(code, current_uid())
    if not ok: return jsonify({"error":err}), 400
    return jsonify({"ok":True})

# ---------- MATCH ----------
@app.route("/api/match/<int:mid>")
@login_required
def api_match_get(mid):
    uid = current_uid()
    m = match_get(mid)
    if not m: return jsonify({"error":"not found"}), 404
    player_ids = [p["id"] for p in (m.get("players") or [])]
    if uid not in player_ids and uid not in (m["challenger_id"], m["opponent_id"]):
        return jsonify({"error":"forbidden"}), 403
    st = _public_state(m, uid)
    return jsonify({"match":_match_public(m),"state":st,"lobby_code":m.get("lobby_code")})

@app.route("/api/match/<int:mid>/xo/move", methods=["POST"])
@login_required
def api_xo_move(mid):
    data = request.get_json(force=True, silent=True) or {}
    res, err = xo_move(mid, current_uid(), data.get("cell"))
    if err: return jsonify({"error":err}), 400
    return jsonify(res)

# ---------- HISTORY ----------
@app.route("/api/history")
@login_required
def api_history():
    uid = current_uid()
    out = []
    with _pool.connection() as c:
        cur = c.execute("""SELECT id, game, bet, payout FROM arena_casino_plays
            WHERE user_id=%s ORDER BY id DESC LIMIT 30""",(uid,))
        for r in cur.fetchall():
            out.append({"type":"casino","id":r["id"],"game":r["game"],
                        "bet":r["bet"],"payout":r["payout"]})
        cur = c.execute("""SELECT id, game, bet, payout, status FROM arena_solo_games
            WHERE user_id=%s ORDER BY id DESC LIMIT 30""",(uid,))
        for r in cur.fetchall():
            out.append({"type":"solo","id":r["id"],"game":r["game"],
                        "bet":r["bet"],"payout":r["payout"],"status":r["status"]})
        cur = c.execute("""SELECT id, game, players_json, challenger_id, opponent_id, stake, prize,
            winner_id, status FROM arena_matches
            WHERE (challenger_id=%s OR opponent_id=%s OR players_json LIKE %s)
              AND status IN ('settled','cancelled')
            ORDER BY id DESC LIMIT 30""",(uid,uid,f'%{uid}%'))
        for r in cur.fetchall():
            pids = json.loads(r.get("players_json") or "[]") or [r["challenger_id"], r["opponent_id"]]
            other = [p for p in pids if p != uid]
            r["other_name"] = dname(other[0]) if other else ""
            r["other_avatar"] = davatar(other[0]) if other else ""
            out.append({"type":"online","id":r["id"],"game":r["game"],
                        "stake":r["stake"],"prize":r["prize"],
                        "winner_id":r["winner_id"],"status":r["status"],
                        "other_name":r["other_name"],"other_avatar":r["other_avatar"]})
    return jsonify({"history":out[:60]})

@app.route("/api/leaderboard")
def api_lb():
    with _pool.connection() as c:
        cur = c.execute("""
            SELECT user_id, COUNT(*) FILTER (WHERE winner_id=user_id) AS wins,
                   COUNT(*) AS matches,
                   COALESCE(SUM(prize) FILTER (WHERE winner_id=user_id), 0) AS earned
            FROM (
                SELECT challenger_id AS user_id, winner_id, prize FROM arena_matches WHERE status='settled'
                UNION ALL
                SELECT opponent_id AS user_id, winner_id, prize FROM arena_matches WHERE status='settled'
            ) t GROUP BY user_id HAVING COUNT(*) > 0
            ORDER BY wins DESC, matches ASC LIMIT 25
        """)
        rows = list(cur.fetchall())
        for r in rows:
            r["username"] = dname(r["user_id"]); r["avatar"] = davatar(r["user_id"])
    return jsonify({"leaderboard":rows})

@app.route("/static/assets/<path:fn>")
def _static_asset(fn):
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    return send_from_directory(base, fn)

from arena_frontend import HTML  # noqa: E402

@app.route("/")
def index(): return Response(HTML, mimetype="text/html")

@app.route("/lobby/<code>")
def lobby_page(code): return Response(HTML, mimetype="text/html")

if __name__ == "__main__":
<<<<<<< HEAD
    print(f"[BLZ ARENA] listening on 0.0.0.0:{ARENA_PORT}")
    print(f"[BLZ ARENA] fee={ARENA_FEE_PERCENT}%  bets={STANDARD_BETS}")
=======
    print(f"[BLZ ARENA] listening on 0.0.0.0:{ARENA_PORT}", flush=True)
    print(f"[BLZ ARENA] fee={ARENA_FEE_PERCENT}%  bets={STANDARD_BETS}", flush=True)
>>>>>>> 89fd15b3bd290583bfc1809f627a6799896f931b
    app.run(host="0.0.0.0", port=ARENA_PORT, debug=False, use_reloader=False, threaded=True)
