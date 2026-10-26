# ==========================================
# web/dashboard.py — Blade X Dashboard (new)
# Mounts on the existing Flask app in bot3.py.
# Uses the bot's asyncpg pool via the bot's event loop.
# No direct DB credentials ever reach the browser.
# ==========================================
import os
import json
import time
import secrets
import asyncio
import functools
from datetime import datetime, timezone

import requests
from flask import (
    Blueprint, request, session, redirect, url_for, jsonify,
    render_template, abort, current_app,
)

# These are injected by bot3.py at registration time to avoid a circular import.
_BOT = None
_POOL = None
_GET_EMOJI_REGISTRY = None
_SAVE_EMOJI_REGISTRY = None
_VALIDATE_EMOJI = None


def init_dashboard(bot, pool, get_emoji_registry, save_emoji_registry, validate_emoji):
    """Called once from bot3.py after BOT and _db_pool are created."""
    global _BOT, _POOL, _GET_EMOJI_REGISTRY, _SAVE_EMOJI_REGISTRY, _VALIDATE_EMOJI
    _BOT = bot
    _POOL = pool
    _GET_EMOJI_REGISTRY = get_emoji_registry
    _SAVE_EMOJI_REGISTRY = save_emoji_registry
    _VALIDATE_EMOJI = validate_emoji


# ---------- async bridge (Flask thread -> bot loop) ----------

def run_async(coro, timeout=30):
    loop = getattr(_BOT, "loop", None)
    if loop is None or not loop.is_running():
        raise RuntimeError("Bot event loop is not ready yet")
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return fut.result(timeout=timeout)


async def _fetch(sql, *args):
    async with _POOL.acquire() as conn:
        return await conn.fetch(sql, *args)


async def _fetchrow(sql, *args):
    async with _POOL.acquire() as conn:
        return await conn.fetchrow(sql, *args)


async def _fetchval(sql, *args):
    async with _POOL.acquire() as conn:
        return await conn.fetchval(sql, *args)


async def _execute(sql, *args):
    async with _POOL.acquire() as conn:
        return await conn.execute(sql, *args)


# ---------- config ----------

DISCORD_API = "https://discord.com/api/v10"


def _env_list(name):
    raw = os.getenv(name, "")
    return {x.strip() for x in raw.split(",") if x.strip().isdigit()}


ADMIN_IDS = _env_list("DASHBOARD_ADMIN_IDS")
DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "")
DISCORD_OAUTH_REDIRECT = os.getenv(
    "DISCORD_OAUTH_REDIRECT", "https://suliman33-bladex-bot.hf.space/dash/callback"
)

bp = Blueprint(
    "dash", __name__,
    url_prefix="/dash",
    template_folder="templates",
    static_folder="static",
)


# ---------- auth helpers ----------

def _is_admin(user_id):
    return str(user_id) in ADMIN_IDS


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        uid = session.get("discord_user_id")
        if not uid or not _is_admin(uid):
            if request.path.startswith("/dash/api"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("dash.login"))
        return fn(*a, **kw)
    return wrapper


def csrf_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        token = request.headers.get("X-CSRF-Token", "")
        if not token or token != session.get("csrf"):
            return jsonify({"error": "csrf"}), 403
        return fn(*a, **kw)
    return wrapper


# ---------- OAuth ----------

@bp.route("/login")
def login():
    if not DISCORD_CLIENT_ID or not DISCORD_CLIENT_SECRET:
        return "Dashboard OAuth is not configured (DISCORD_CLIENT_ID / DISCORD_CLIENT_SECRET).", 503
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    url = (
        f"{DISCORD_API}/oauth2/authorize?client_id={DISCORD_CLIENT_ID}"
        f"&redirect_uri={requests.utils.quote(DISCORD_OAUTH_REDIRECT, safe='')}"
        f"&response_type=code&scope=identify&state={state}"
    )
    return redirect(url)


@bp.route("/callback")
def callback():
    code = request.args.get("code")
    state = request.args.get("state")
    if not code or state != session.pop("oauth_state", None):
        return "Invalid OAuth state.", 400
    data = {
        "client_id": DISCORD_CLIENT_ID,
        "client_secret": DISCORD_CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": DISCORD_OAUTH_REDIRECT,
    }
    try:
        r = requests.post(f"{DISCORD_API}/oauth2/token", data=data, timeout=15)
        r.raise_for_status()
        token = r.json()["access_token"]
        me = requests.get(
            f"{DISCORD_API}/users/@me",
            headers={"Authorization": f"Bearer {token}"}, timeout=15,
        )
        me.raise_for_status()
        me = me.json()
    except Exception as exc:
        current_app.logger.error(f"OAuth failure: {exc}")
        return "OAuth failed.", 400

    if not _is_admin(me["id"]):
        return "Access denied: your Discord ID is not on the dashboard allowlist.", 403

    session.permanent = True
    session["discord_user_id"] = me["id"]
    session["discord_username"] = f"{me.get('username','')}"
    session["csrf"] = secrets.token_urlsafe(24)
    return redirect(url_for("dash.index"))


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("dash.login"))


# ---------- pages ----------

@bp.route("/")
@login_required
def index():
    return render_template("index.html")


@bp.route("/api/me")
@login_required
def api_me():
    return jsonify({
        "id": session.get("discord_user_id"),
        "username": session.get("discord_username"),
        "csrf": session.get("csrf"),
    })


# ---------- read-only stats ----------

@bp.route("/api/overview")
@login_required
def api_overview():
    async def q():
        users = await _fetchval("SELECT COUNT(*) FROM users")
        total_bal = await _fetchval("SELECT COALESCE(SUM(balance),0) FROM users")
        miners_total = await _fetchval("SELECT COUNT(*) FROM miners")
        miners_working = await _fetchval("SELECT COUNT(*) FROM miners WHERE status='working'")
        miners_broken = await _fetchval("SELECT COUNT(*) FROM miners WHERE status='broken'")
        mined = await _fetchval("SELECT COALESCE(SUM(total_mined),0) FROM miners")
        repairs = await _fetchval("SELECT COALESCE(SUM(total_repair_cost),0) FROM miners")
        roles_due = await _fetchval(
            "SELECT COUNT(*) FROM managed_temp_roles WHERE state='pending' AND expire_at <= NOW()"
        )
        purchases_today = await _fetchval(
            "SELECT COUNT(*) FROM logs_history WHERE action_type='BUY_SHOP' AND timestamp LIKE $1",
            datetime.now(timezone.utc).strftime("%Y-%m-%d") + "%",
        )
        return {
            "users": users, "total_balance": total_bal,
            "miners_total": miners_total,
            "miners_working": miners_working, "miners_broken": miners_broken,
            "miners_mined": mined, "miners_repair_spend": repairs,
            "roles_due": roles_due, "purchases_today": purchases_today,
        }
    try:
        return jsonify(run_async(q()))
    except Exception as exc:
        current_app.logger.exception("overview failed")
        return jsonify({"error": str(exc)}), 500


# ---------- shop ----------

@bp.route("/api/shop/items")
@login_required
def api_shop_items():
    async def q():
        prices = await _fetch("SELECT key, value_int FROM config WHERE key LIKE 'price_%'")
        limits = await _fetch("SELECT key, value_int FROM config WHERE key LIKE 'daily_limit_%'")
        return {
            "prices": {r["key"]: r["value_int"] for r in prices},
            "limits": {r["key"]: r["value_int"] for r in limits},
        }
    try:
        return jsonify(run_async(q()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.route("/api/shop/items/<key>", methods=["POST"])
@login_required
@csrf_required
def api_shop_item_update(key):
    body = request.get_json(silent=True) or {}
    price = body.get("price")
    limit = body.get("limit")
    if price is not None and (not isinstance(price, int) or price <= 0):
        return jsonify({"error": "price must be a positive integer"}), 400
    if limit is not None and (not isinstance(limit, int) or limit < 0):
        return jsonify({"error": "limit must be a non-negative integer"}), 400

    async def q():
        if price is not None:
            await _execute(
                "INSERT INTO config (key, value_str, value_int) VALUES ($1, NULL, $2) "
                "ON CONFLICT (key) DO UPDATE SET value_str=NULL, value_int=EXCLUDED.value_int",
                f"price_{key}", price,
            )
        if limit is not None:
            await _execute(
                "INSERT INTO config (key, value_str, value_int) VALUES ($1, NULL, $2) "
                "ON CONFLICT (key) DO UPDATE SET value_str=NULL, value_int=EXCLUDED.value_int",
                f"daily_limit_{key}", limit,
            )
        await _execute(
            "INSERT INTO logs_history (user_id, action_type, details, timestamp) VALUES ($1,$2,$3,$4)",
            int(session["discord_user_id"]), "DASHBOARD_SHOP_EDIT",
            f"{key}: price={price} limit={limit}",
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        )
    try:
        run_async(q())
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ---------- users ----------

@bp.route("/api/users")
@login_required
def api_users():
    q = (request.args.get("q") or "").strip()
    page = max(1, int(request.args.get("page", 1)))
    per = 25
    offset = (page - 1) * per

    async def run():
        if q.isdigit():
            rows = await _fetch(
                "SELECT user_id, balance, total_spent FROM users WHERE user_id = $1", int(q)
            )
        else:
            rows = await _fetch(
                "SELECT user_id, balance, total_spent FROM users "
                "ORDER BY balance DESC LIMIT $1 OFFSET $2", per, offset,
            )
        return [dict(r) for r in rows]
    try:
        return jsonify(run_async(run()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.route("/api/users/<int:uid>")
@login_required
def api_user_detail(uid):
    async def run():
        u = await _fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if not u:
            return None
        inv = {k: u[k] for k in u.keys() if k.endswith("_count")}
        hist = await _fetch(
            "SELECT change_amount, reason, timestamp FROM user_balance_history "
            "WHERE user_id=$1 ORDER BY id DESC LIMIT 20", uid,
        )
        return {
            "user": {"user_id": u["user_id"], "balance": u["balance"], "total_spent": u["total_spent"]},
            "inventory": inv,
            "history": [dict(h) for h in hist],
        }
    res = run_async(run())
    if res is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(res)


# ---------- miners ----------

@bp.route("/api/miners")
@login_required
def api_miners():
    async def run():
        rows = await _fetch(
            "SELECT owner_id, status, next_eligible_at, total_mined, breakdowns, "
            "repairs, total_repair_cost, last_production_at FROM miners "
            "ORDER BY total_mined DESC LIMIT 100"
        )
        return [
            {**dict(r), "next_eligible_at": r["next_eligible_at"].isoformat() if r["next_eligible_at"] else None,
             "last_production_at": r["last_production_at"].isoformat() if r["last_production_at"] else None}
            for r in rows
        ]
    try:
        return jsonify(run_async(run()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ---------- emoji registry ----------

@bp.route("/api/emoji")
@login_required
def api_emoji_list():
    try:
        return jsonify(run_async(_GET_EMOJI_REGISTRY()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.route("/api/emoji", methods=["POST"])
@login_required
@csrf_required
def api_emoji_set():
    body = request.get_json(silent=True) or {}
    key = (body.get("key") or "").strip().lower()
    value = (body.get("value") or "").strip()
    if not key or not value:
        return jsonify({"error": "key and value required"}), 400
    if not _VALIDATE_EMOJI(value):
        return jsonify({"error": "invalid emoji reference"}), 400

    async def run():
        reg = await _GET_EMOJI_REGISTRY()
        reg[key] = value
        await _SAVE_EMOJI_REGISTRY(reg)
    try:
        run_async(run())
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.route("/api/emoji/<key>", methods=["DELETE"])
@login_required
@csrf_required
def api_emoji_delete(key):
    async def run():
        reg = await _GET_EMOJI_REGISTRY()
        reg.pop(key, None)
        await _SAVE_EMOJI_REGISTRY(reg)
    try:
        run_async(run())
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ---------- messages / text ----------

_MESSAGE_KEYS = [
    "info_text_ar", "info_text_en", "cp_info_text_ar", "cp_info_text_en",
]


@bp.route("/api/messages")
@login_required
def api_messages():
    async def run():
        out = {}
        for k in _MESSAGE_KEYS:
            r = await _fetchrow("SELECT value_str FROM config WHERE key=$1", k)
            out[k] = r["value_str"] if r else ""
        return out
    try:
        return jsonify(run_async(run()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.route("/api/messages", methods=["POST"])
@login_required
@csrf_required
def api_messages_save():
    body = request.get_json(silent=True) or {}
    allowed = {k: str(v) for k, v in body.items() if k in _MESSAGE_KEYS}

    async def run():
        for k, v in allowed.items():
            await _execute(
                "INSERT INTO config (key, value_str, value_int) VALUES ($1,$2,NULL) "
                "ON CONFLICT (key) DO UPDATE SET value_str=EXCLUDED.value_str, value_int=NULL",
                k, v,
            )
        await _execute(
            "INSERT INTO logs_history (user_id, action_type, details, timestamp) VALUES ($1,$2,$3,$4)",
            int(session["discord_user_id"]), "DASHBOARD_MESSAGES_EDIT",
            f"keys={list(allowed.keys())}",
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        )
    try:
        run_async(run())
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ---------- logs ----------

@bp.route("/api/logs")
@login_required
def api_logs():
    async def run():
        rows = await _fetch(
            "SELECT user_id, action_type, details, timestamp FROM logs_history "
            "ORDER BY id DESC LIMIT 100"
        )
        return [dict(r) for r in rows]
    try:
        return jsonify(run_async(run()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500