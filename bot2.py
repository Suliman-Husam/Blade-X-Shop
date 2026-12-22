# ==========================================
# bot3.py – Production Build (Round 11)
# ------------------------------------------------------------
# Round 10 preserved + Round 11 additions:
#   ⑪-1 Components V2 compatibility layer + white accents
#   ⑪-2 Centralized emoji registry + /emoji command group
#   ⑪-3 Exact shield rules (Normal=1 Flash, Advanced=2 Flash+1 Joker)
#   ⑪-4 Durable managed temp-role expiration (Smuggler + others)
#   ⑪-5 Warrior's Rest daily-task exclusivity fix
#   ⑪-6 BLADZ Miner (20000 BLZ, 500/24h, 10% breakdown, 2000 repair)
#   ⑪-7 Auto-deletion removed from public item/action result messages
# ==========================================

import discord
from discord.ext import commands, tasks
from discord import app_commands
import random
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import threading
import warnings
import json
import os
import re as _re
import secrets
import aiohttp
from dotenv import load_dotenv

import io
from PIL import Image, ImageDraw, ImageFont

import asyncpg
from asyncpg import Pool, Connection

from flask import Flask

load_dotenv(override=True, encoding='utf-8')

warnings.filterwarnings("ignore", category=DeprecationWarning)
from threading import Thread
import time
import requests

# ==========================================
# Buyer Role Hierarchy (Auto-Role System)
# ==========================================

BUYER_ROLE_IDS = {
    'buyer':   1518329610599661588,
    'trusted': 1518330052918509588,
    'pro':     1518330180517761095,
    'master':  1518330314814918668,
}

# ==========================================
# PostgreSQL Database Setup
# ==========================================

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is not set")

_db_pool: Pool = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

COIN_EMOJI = "<:coin23Photoroom:1540370327199031366>"
DISCOUNT_EMOJI = "<:6188700:1546955932339015700>"

COIN_PARTIAL = discord.PartialEmoji(name="coin23Photoroom", id=1540370327199031366)
DISCOUNT_PARTIAL = discord.PartialEmoji(name="6188700", id=1546955932339015700)

FEEDBACK_CHANNEL_ID = 1548467288745967707
FEEDBACK_EMOJI_ID = 1548468297878605874
FEEDBACK_EMOJI_NAME = "feedback"

PURCHASE_CONFIRM_TTL_SECONDS = 10.0

# Round 10: Smuggler temporary message TTL + panel/break keys
SMUGGLER_MSG_TTL_SECONDS = 600
SMUGGLER_BUY_PANEL_KEY = "smuggler_buy_panel_msg_id"
SMUGGLER_SELL_PANEL_KEY = "smuggler_sell_panel_msg_id"
TASK_BREAK_RATE_KEY = "task_break_rate_percent"
DEFAULT_TASK_BREAK_RATE = 15

# Round 11: emoji registry + miner constants
EMOJI_REGISTRY_KEY = "emoji_registry"
MINER_DEFAULT_PRICE = 20000
MINER_REPAIR_COST = 2000
MINER_CYCLE_SECONDS = 24 * 60 * 60
MINER_REWARD = 500
MINER_BREAK_CHANCE = 0.10

# Daily Tasks: base rewards only — bonus reward rolls intentionally disabled.
# (The former TASK_BONUS_ROLLS table and its grant helper were removed; no
#  bonus items/coins are generated when a daily task is completed.)


async def init_db_pool():
    global _db_pool
    if _db_pool is None:
        _db_pool = await asyncpg.create_pool(
            DATABASE_URL,
            min_size=1,
            max_size=10,
            command_timeout=60,
            max_inactive_connection_lifetime=300,
            setup=lambda conn: conn.execute("SET timezone = 'UTC'"),
        )
    return _db_pool


async def get_db_connection():
    if _db_pool is None:
        await init_db_pool()
    return await _db_pool.acquire()


async def release_db_connection(conn):
    if conn:
        await _db_pool.release(conn)


# ==========================================
# Database Initialization (PostgreSQL)
# ==========================================

async def init_db():
    conn = await get_db_connection()
    try:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                balance BIGINT DEFAULT 1000,
                flashbang_count INTEGER DEFAULT 0,
                shield_count INTEGER DEFAULT 0,
                espresso_count INTEGER DEFAULT 0,
                ticket_count INTEGER DEFAULT 0,
                ghost_count INTEGER DEFAULT 0,
                siren_count INTEGER DEFAULT 0,
                mine_count INTEGER DEFAULT 0,
                kamikaze_uses INTEGER DEFAULT 0,
                joker_trolls INTEGER DEFAULT 0,
                shop_banned_until TIMESTAMP DEFAULT NULL,
                shop_ban_reason TEXT DEFAULT NULL,
                economy_banned_until TIMESTAMP DEFAULT NULL,
                economy_ban_reason TEXT DEFAULT NULL,
                lucky_arrow_count INTEGER DEFAULT 0,
                time_freeze_count INTEGER DEFAULT 0,
                advanced_shield_count INTEGER DEFAULT 0,
                espresso_pro_count INTEGER DEFAULT 0,
                total_spent BIGINT DEFAULT 0
            )
        """)
        try:
            await conn.execute(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS arrow_reflect_count INTEGER DEFAULT 0"
            )
        except Exception as e:
            print(f"[DB Migration] Failed to add arrow_reflect_count: {e}")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS active_effects (
                user_id BIGINT,
                guild_id BIGINT,
                effect_type TEXT,
                expire_time TIMESTAMP,
                extra_data TEXT,
                PRIMARY KEY (user_id, effect_type)
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS joker_targets (
                user_id BIGINT PRIMARY KEY,
                guild_id BIGINT,
                trolled_name TEXT,
                expire_time TIMESTAMP,
                original_name TEXT
            )
        """)
        try:
            await conn.execute(
                "ALTER TABLE joker_targets ADD COLUMN IF NOT EXISTS original_name TEXT"
            )
        except Exception as e:
            print(f"[DB Migration] Failed to add original_name: {e}")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS steam_keys (
                id SERIAL PRIMARY KEY,
                game_name TEXT,
                key_code TEXT UNIQUE,
                used INTEGER DEFAULT 0
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value_str TEXT,
                value_int BIGINT
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS voice_tracking (
                user_id BIGINT PRIMARY KEY,
                guild_id BIGINT,
                channel_id BIGINT,
                join_timestamp DOUBLE PRECISION,
                last_reward_timestamp DOUBLE PRECISION DEFAULT 0
            )
        """)
        try:
            await conn.execute(
                "ALTER TABLE voice_tracking ADD COLUMN IF NOT EXISTS voice_start_timestamp DOUBLE PRECISION DEFAULT 0"
            )
        except Exception as e:
            print(f"[DB Migration] Failed to add voice_start_timestamp: {e}")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS blacklisted_channels (
                channel_id BIGINT PRIMARY KEY
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS no_blz_channels (
                channel_id BIGINT PRIMARY KEY
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS no_blz_voice_channels (
                channel_id BIGINT PRIMARY KEY
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS logs_history (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                action_type TEXT,
                details TEXT,
                timestamp TEXT
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_daily_limits (
                user_id BIGINT,
                item_type TEXT,
                purchased_today INTEGER DEFAULT 0,
                last_purchase_date TEXT,
                PRIMARY KEY (user_id, item_type)
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_balance_history (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                change_amount BIGINT,
                reason TEXT,
                timestamp TEXT
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_tasks (
                user_id BIGINT PRIMARY KEY,
                task_id INTEGER NOT NULL,
                progress INTEGER DEFAULT 0,
                required INTEGER DEFAULT 0,
                reward_type TEXT NOT NULL,
                reward_value INTEGER NOT NULL,
                assigned_date TEXT NOT NULL,
                completed BOOLEAN DEFAULT FALSE,
                rewarded BOOLEAN DEFAULT FALSE
            )
        """)
        # Round 10: break feature columns
        for col_sql in [
            "ALTER TABLE daily_tasks ADD COLUMN IF NOT EXISTS break_available BOOLEAN DEFAULT FALSE",
            "ALTER TABLE daily_tasks ADD COLUMN IF NOT EXISTS break_used BOOLEAN DEFAULT FALSE",
        ]:
            try:
                await conn.execute(col_sql)
            except Exception as e:
                print(f"[DB Migration] daily_tasks: {e}")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS cooldowns (
                user_id BIGINT,
                action TEXT,
                expire_time BIGINT,
                PRIMARY KEY (user_id, action)
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS channel_earning_rates (
                channel_id BIGINT PRIMARY KEY,
                guild_id BIGINT NOT NULL,
                message_reward BIGINT DEFAULT NULL,
                voice_reward BIGINT DEFAULT NULL,
                interaction_reward BIGINT DEFAULT NULL,
                image_reward BIGINT DEFAULT NULL,
                video_reward BIGINT DEFAULT NULL
            )
        """)
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_cer_guild ON channel_earning_rates(guild_id)"
        )

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS reaction_rewards (
                user_id BIGINT NOT NULL,
                message_id BIGINT NOT NULL,
                emoji TEXT NOT NULL,
                rewarded_at TIMESTAMP DEFAULT NOW(),
                PRIMARY KEY (user_id, message_id, emoji)
            )
        """)

        # ---- Round 11: shield state, managed temp roles, miners ----
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS advanced_shield_state (
                user_id BIGINT PRIMARY KEY,
                flash_charges INTEGER DEFAULT 0,
                joker_charges INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS managed_temp_roles (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                guild_id BIGINT NOT NULL,
                role_id BIGINT NOT NULL,
                granted_at TIMESTAMP NOT NULL,
                expire_at TIMESTAMP NOT NULL,
                source TEXT,
                state TEXT NOT NULL DEFAULT 'pending',
                last_attempt_at TIMESTAMP,
                UNIQUE (user_id, guild_id, role_id, expire_at)
            )
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_mtr_due
            ON managed_temp_roles (state, expire_at)
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS miners (
                owner_id BIGINT PRIMARY KEY,
                purchased_at TIMESTAMP NOT NULL,
                status TEXT NOT NULL DEFAULT 'working',
                next_eligible_at TIMESTAMP NOT NULL,
                total_mined BIGINT DEFAULT 0,
                breakdowns INTEGER DEFAULT 0,
                repairs INTEGER DEFAULT 0,
                total_repair_cost BIGINT DEFAULT 0,
                last_production_at TIMESTAMP
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS miner_production_log (
                id SERIAL PRIMARY KEY,
                owner_id BIGINT NOT NULL,
                produced_at TIMESTAMP NOT NULL,
                amount BIGINT NOT NULL,
                cycle_epoch BIGINT NOT NULL,
                broke BOOLEAN DEFAULT FALSE,
                UNIQUE (owner_id, cycle_epoch)
            )
        """)

        # ---- Round 12: member activity stats, 30-day wipe state, DM reports ----
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS member_stats_period (
                id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
                period_id BIGINT NOT NULL,
                started_at TIMESTAMP NOT NULL,
                next_wipe_at TIMESTAMP NOT NULL,
                last_wipe_at TIMESTAMP
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS member_activity_stats (
                user_id BIGINT NOT NULL,
                period_id BIGINT NOT NULL,
                coins_earned BIGINT NOT NULL DEFAULT 0,
                actions_count INTEGER NOT NULL DEFAULT 0,
                tasks_completed INTEGER NOT NULL DEFAULT 0,
                messages_count INTEGER NOT NULL DEFAULT 0,
                images_count INTEGER NOT NULL DEFAULT 0,
                videos_count INTEGER NOT NULL DEFAULT 0,
                voice_seconds BIGINT NOT NULL DEFAULT 0,
                updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
                PRIMARY KEY (user_id, period_id)
            )
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_mas_period
            ON member_activity_stats (period_id)
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS member_wipe_runs (
                period_id BIGINT PRIMARY KEY,
                started_at TIMESTAMP NOT NULL DEFAULT NOW(),
                finished_at TIMESTAMP,
                reports_total INTEGER NOT NULL DEFAULT 0
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS member_wipe_reports (
                id SERIAL PRIMARY KEY,
                period_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                payload JSONB NOT NULL,
                score INTEGER NOT NULL DEFAULT 0,
                tier TEXT NOT NULL DEFAULT 'Beginner',
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                claimed_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                sent_at TIMESTAMP,
                UNIQUE (period_id, user_id)
            )
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_mwr_status
            ON member_wipe_reports (status, id)
        """)
        # Round 13: manual wipes share the same engine/tables as automatic ones.
        # member_wipe_runs.period_id is the wipe_id (positive = automatic period,
        # negative = manual wipe). Additive columns only; existing rows are kept.
        for _col_sql in [
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS mode TEXT DEFAULT 'auto'",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'completed'",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS created_by BIGINT",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS source_period_id BIGINT",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS period_start TIMESTAMP",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS period_end TIMESTAMP",
            "ALTER TABLE member_wipe_runs ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMP",
        ]:
            try:
                await conn.execute(_col_sql)
            except Exception as _exc:
                print(f"[DB Migration] member_wipe_runs: {_exc}")
        _mw_now = datetime.now(timezone.utc).replace(tzinfo=None)
        await conn.execute(
            """
            INSERT INTO member_stats_period (id, period_id, started_at, next_wipe_at)
            VALUES (TRUE, $1, $2, $3)
            ON CONFLICT (id) DO NOTHING
            """,
            int(_mw_now.timestamp()),
            _mw_now,
            _mw_now + timedelta(days=30),
        )

        default_config = [
            ('price_flashbang', None, 2500),
            ('price_shield', None, 2000),
            ('price_espresso', None, 3500),
            ('price_ticket', None, 500),
            ('price_ghost', None, 650),
            ('price_case', None, 1500),
            ('price_smuggle_role', None, 1500),
            ('price_kamikaze_role', None, 700),
            ('price_joker_role', None, 950),
            ('price_lucky_arrow', None, 1500),
            ('price_time_freeze', None, 2500),
            ('price_advanced_shield', None, 5000),
            # Bundle: 5000 + 2500 + 650 = 8150 when bought separately → 6990 (≈14% off)
            ('price_protection_bundle', None, 6990),
            ('price_espresso_basic', None, 2000),
            ('price_espresso_pro', None, 5000),
            ('price_arrow_reflect', None, 1200),
            ('price_bladz_miner', None, MINER_DEFAULT_PRICE),
            ('lang_default', None, 1),
            ('dashboard_channel', None, 0),
            ('log_channel', None, 0),
            ('dashboard_embed_img', "https://shorturl.at/jxSRx", None),
            ('enable_admin_dashboard', None, 0),
            ('admin_dashboard_port', None, 8080),
            ('admin_dashboard_token', "", None),
            ('cp_info_text_ar', "", None),
            ('cp_info_text_en', "", None),
            ('lucky_common', None, 50),
            ('lucky_rare', None, 30),
            ('lucky_uncle', None, 15),
            ('lucky_legendary', None, 5),
            ('lottery_win_percent', None, 50),
            ('lottery_spin_gif', 'https://media.discordapp.net/attachments/1515015394853785662/1517930572599787540/win1200blz.gif', None),
            ('webgame_enabled', None, 0),
            ('webgame_port', None, 8000),
            ('webgame_session1_time', "15:00", None),
            ('webgame_session2_time', "21:00", None),
            ('webgame_session_duration', 60, None),
            ('auto_role_enabled', None, 0),
            ('role_buyer_id', 1518329610599661588, None),
            ('role_trusted_id', 1518330052918509588, None),
            ('role_pro_id', 1518330180517761095, None),
            ('role_master_id', 1518330314814918668, None),
            ('trusted_threshold', 5000, None),
            ('pro_threshold', 15000, None),
            ('master_threshold', 50000, None),
            ('daily_offer_item', "", None),
            ('daily_offer_discount', 0, None),
            ('daily_offer_expiry', "", None),
            # Smuggler daily rotation (persistent state; safe INSERT-on-conflict)
            ('smuggler_daily_date', "", None),
            ('smuggler_daily_items', "[]", None),
            ('smuggler_daily_prices', "{}", None),
            ('smuggler_announced_date', "", None),
            ('smuggler_panel_date', "", None),
            ('smuggler_announce_msg_id', None, 0),
            ('smuggler_announce_channel_id', None, 0),
            ('joker_preset_names', '["😂 بطاطا", "🍟 شيبس", "🤡 مهرج", "🦆 بطة", "🐸 ضفدع", "Potato", "Clown", "Duck", "Frog", "Banana"]', None),
            ('joker_avatar_enabled', 0, None),
            ('daily_limit_flashbang', 5, None),
            ('daily_limit_shield', 3, None),
            ('daily_limit_espresso', 2, None),
            ('daily_limit_ticket', 5, None),
            ('daily_limit_ghost', 3, None),
            ('daily_limit_lucky_arrow', 2, None),
            ('daily_limit_time_freeze', 1, None),
            ('daily_limit_smuggle_role', 5, None),
            ('daily_limit_kamikaze_role', 3, None),
            ('daily_limit_joker_role', 3, None),
            ('daily_limit_arrow_reflect', 5, None),
            ('daily_limit_bladz_miner', 1, None),
            ('daily_limit_protection_bundle', 2, None),
            ('discount_item', "", None),
            ('discount_percent', 0, None),
            ('discount_start', "", None),
            ('use_items_image', "", None),
            ('message_reward', None, 30),
            ('voice_reward', None, 3),
            ('interaction_reward', None, 10),
            ('media_reward', None, 50),
            ('image_reward', None, 50),
            ('video_reward', None, 80),
            ('commands_channel', None, 0),
            ('discount_cycle_start', "", None),
            ('discount_cycle_expiry', "", None),
            ('discount_items', '[]', None),
            ('uncle_angry_percent', None, 20),
            ('uncle_normal_percent', None, 45),
            ('uncle_happy_percent', None, 35),
            ('uncle_angry_penalty', None, 200),
            ('uncle_angry_penalty_chance', None, 60),
            ('uncle_angry_forgive_chance', None, 40),
            ('uncle_normal_like_chance', None, 50),
            ('uncle_normal_reject_chance', None, 50),
            ('uncle_normal_rewards', '400,500,600,700,800', None),
            ('uncle_happy_rewards', '1000,1500,Flashbang,Shield,X4 Ticket', None),
            (TASK_BREAK_RATE_KEY, None, DEFAULT_TASK_BREAK_RATE),
            (MEMBER_SCORE_WEIGHTS_KEY, '{}', None),
        ]
        for key, v_str, v_int in default_config:
            if v_str is not None:
                v_str = str(v_str)
            await conn.execute(
                """
                INSERT INTO config (key, value_str, value_int)
                VALUES ($1, $2, $3)
                ON CONFLICT (key) DO NOTHING
                """,
                key, v_str, v_int,
            )

        for key, v_str in [
            ('info_text_ar',
             "## 📋 دليل Blade X الاقتصادي – الشامل\n\n"
             "### 💰 نظام العملات والمكافآت\n"
             "• **1000 BLZ** هدية ترحيبية عند الدخول.\n"
             "• تكسب العملات عبر: الرسائل، الميديا، التفاعلات، والتواجد الصوتي.\n"),
            ('info_text_en',
             "## 📋 Blade X Economy Guide – Complete\n\n"
             "### 💰 Currency & Rewards System\n"
             "• **1000 BLZ** welcome bonus upon joining.\n"
             "• Earn coins through messages, media, reactions, and voice activity.\n"),
        ]:
            await conn.execute(
                """
                INSERT INTO config (key, value_str, value_int)
                VALUES ($1, $2, NULL)
                ON CONFLICT (key) DO NOTHING
                """,
                key, v_str,
            )

        await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_balance ON users(balance)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_history_user_id ON logs_history(user_id)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_history_timestamp ON logs_history(timestamp)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_active_effects_expire_time ON active_effects(expire_time)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_user_balance_history_user_id ON user_balance_history(user_id)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_total_spent ON users(total_spent)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_udl_user_date ON user_daily_limits(user_id, item_type, last_purchase_date)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_action_ts ON logs_history(action_type, timestamp)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_miner_log_owner ON miner_production_log(owner_id, cycle_epoch)")
        
                # ---- Events System (paid ticket events) ----
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id SERIAL PRIMARY KEY,
                guild_id BIGINT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                image_url TEXT,
                ticket_price BIGINT NOT NULL,
                role_id BIGINT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                start_time TIMESTAMP NOT NULL,
                end_time TIMESTAMP NOT NULL,
                channel_id BIGINT NOT NULL,
                message_id BIGINT,
                button_text TEXT DEFAULT 'Buy Ticket',
                success_message TEXT,
                ended_message TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                ended_at TIMESTAMP,
                ended_reason TEXT,
                created_by BIGINT NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS event_tickets (
                id SERIAL PRIMARY KEY,
                event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                user_id BIGINT NOT NULL,
                purchased_at TIMESTAMP DEFAULT NOW(),
                amount_paid BIGINT NOT NULL,
                role_granted BOOLEAN DEFAULT FALSE,
                had_role_before BOOLEAN DEFAULT FALSE,
                role_removed BOOLEAN DEFAULT FALSE,
                role_removal_attempts INTEGER DEFAULT 0,
                role_removal_last_error TEXT,
                UNIQUE (event_id, user_id)
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_events_status ON events(status, end_time)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_events_guild ON events(guild_id, status)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_event_tickets_event ON event_tickets(event_id)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_event_tickets_user ON event_tickets(user_id)")
    finally:
        await release_db_connection(conn)


# ==========================================
# Async convenience wrappers
# ==========================================

async def async_get_price(item_key):
    return await get_price(item_key)

async def async_get_config_int(key_name):
    return await get_config_int(key_name)

async def async_get_config_str(key_name):
    return await get_config_str(key_name)

async def async_set_config_str(key_name, value):
    await set_config_str(key_name, value)

async def async_set_config_int(key_name, value):
    await set_config_int(key_name, value)

async def async_update_balance(user_id, amount, reason=""):
    await update_balance(user_id, amount, reason)

async def async_is_shop_banned(user_id):
    return await is_shop_banned(user_id)

async def async_is_economy_banned(user_id):
    return await is_economy_banned(user_id)

async def async_build_advanced_inventory(user_id, guild_id=None, lang="en"):
    return await build_advanced_inventory(user_id, guild_id, lang)

async def async_get_balance_progress(user_id):
    return await get_balance_progress(user_id)

async def async_get_next_goal(user_id):
    return await get_next_goal(user_id)

async def async_get_balance_log(user_id, limit=5):
    return await get_balance_log(user_id, limit)

async def async_get_user_rank(user_id):
    return await get_user_rank(user_id)

async def async_check_daily_purchase_limit(user_id, item_type, quantity=1):
    return await check_daily_purchase_limit(user_id, item_type, quantity)

async def async_record_daily_purchase(user_id, item_type, quantity=1):
    await record_daily_purchase(user_id, item_type, quantity)

async def async_get_current_discount():
    return await get_current_discount()

async def async_get_daily_limit(item_type):
    return await get_daily_limit(item_type)

async def async_get_lang(guild_id=None):
    return await get_lang(guild_id)

async def async_log_action(user_id, action_type, details):
    await log_action(user_id, action_type, details)

async def async_get_user_total_spending(user_id):
    return await get_user_total_spending(user_id)


async def get_all_prices() -> dict:
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch("SELECT key, value_int FROM config WHERE key LIKE 'price_%'")
    return {r["key"][len("price_"):]: r["value_int"] for r in rows}


async def get_all_daily_limits() -> dict:
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch("SELECT key, value_int FROM config WHERE key LIKE 'daily_limit_%'")
    return {r["key"][len("daily_limit_"):]: r["value_int"] for r in rows}


# ==========================================
# Discord Bot Setup
# ==========================================

INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True
INTENTS.voice_states = True
INTENTS.guilds = True


class CustomBot(commands.Bot):
    async def setup_hook(self):
        connector = aiohttp.TCPConnector(
            ssl=True,
            enable_cleanup_closed=True,
            force_close=True,
        )
        self.http.connector = connector
        await init_db_pool()
        await init_db()
        print("[Database] PostgreSQL pool initialized and tables created.")
        print("[Setup] Deferring command sync to on_ready (single-shot).")


BOT = CustomBot(command_prefix="!", intents=INTENTS)


# ==========================================
# Constants
# ==========================================

OWNER_USER_ID = 1236699128843599933
EPHEMERAL_CLEANUP_SECONDS = 40
INFO_BUTTON_CLEANUP_SECONDS = 60
ROLE_SHOP_ITEMS = {"smuggle_role", "kamikaze_role", "joker_role"}
COLOR_BROWN = discord.Color.from_rgb(139, 69, 19)
SMUGGLER_CHANNEL_ID = 1515452369121316895

# ==========================================
# Emojis
# ==========================================

EMOJI_BAL = "<:bal:1515329348666789964>"
EMOJI_INV = "<:inv:1515329298448253139>"
EMOJI_CASE = "<:case:1515329271118430468>"
EMOJI_SHOP = "<:shop:1515329325849903255>"
EMOJI_TRADE = "<:trade:1515329146803195904>"
EMOJI_ESPRESSO = "<:espresso:1515329180131262625>"
EMOJI_FLASH = "<:flash:1515329215216484374>"
EMOJI_LB = "<:lb:1515329115174076608>"
EMOJI_COIN = "<:coin23Photoroom:1540370327199031366>"
EMOJI_LOTTERY = "<:lottery:1515378161901109381>"
EMOJI_GHOST = "<:ghost:1515378133967306823>"
EMOJI_INFO = "<:info:1515378100056100915>"
EMOJI_CLOCK = "⏳"
EMOJI_TARGET = "🎯"
EMOJI_FIRE = "🔥"
EMOJI_GIFT = "<:gift:1515886157399986297>"
EMOJI_LANG = "<:lang:1516290853658693732>"
EMOJI_SEND = "<:send:1515960860793765918>"
EMOJI_BROOM = "<:mdibroom:1538562042988986518>"
EMOJI_BARSSOLID = "<:barssolid:1539237889026822264>"
EMOJI_LUCKY_ARROW = "<:octicongoal16:1539240358658052156>"
EMOJI_TIME_FREEZE = "<:mingcutesandglassfill:1539240356481077288>"
EMOJI_ITEMS_MENU = "<:screwdriverwrenchsolid:1539388113930035221>"
EMOJI_CALENDAR = "<:clocksolid:1540323750673907713>"
EMOJI_MIRROR = "🪞"
EMOJI_BREAK = "🏖️"

ROLE_SMUGGLER_ID = 1515442831202717706
ROLE_KAMIKAZE_ID = 1515444835262140516
ROLE_JOKER_ID = 1515445676975067297
GHOST_TARGET_CHANNEL_ID = 1257909845382664212


# ==========================================
# Components V2 compatibility + white accents
# ==========================================

WHITE_ACCENT = 0xFFFFFF

_V2_SUPPORTED = all(
    hasattr(discord.ui, n)
    for n in ("LayoutView", "Container", "TextDisplay", "Separator")
)


def v2_supported() -> bool:
    return _V2_SUPPORTED


async def send_panel(
    target,
    *,
    content: str,
    color: int = WHITE_ACCENT,
    view=None,
    file=None,
    ephemeral: bool = False,
):
    """
    Send a white-accented panel. Uses Components V2 when available,
    otherwise falls back to an embed with the same white accent.
    Applies registered emoji substitutions to `content` before sending.
    """
    content = render_emoji(content)
    is_interaction = hasattr(target, "response")

    if _V2_SUPPORTED and view is None:
        try:
            container = discord.ui.Container(
                discord.ui.TextDisplay(content),
                accent_color=discord.Color(color),
            )
            layout = discord.ui.LayoutView(timeout=None)
            layout.add_item(container)
            kwargs = {"view": layout, "ephemeral": ephemeral}
            if file is not None:
                kwargs["file"] = file
            if is_interaction:
                if not target.response.is_done():
                    return await target.response.send_message(**kwargs)
                return await target.followup.send(**kwargs)
            if hasattr(target, "send"):
                return await target.send(**kwargs)
        except Exception as exc:
            print(f"[V2] Layout fallback triggered: {exc}")

    embed = discord.Embed(description=content, color=discord.Color(color))
    if file is not None:
        embed.set_image(url=f"attachment://{file.filename}")
    kwargs = {"embed": embed, "ephemeral": ephemeral}
    if file is not None:
        kwargs["file"] = file
    if view is not None:
        kwargs["view"] = view
    if is_interaction:
        if not target.response.is_done():
            return await target.response.send_message(**kwargs)
        return await target.followup.send(**kwargs)
    if hasattr(target, "send"):
        return await target.send(**kwargs)


# ==========================================
# Centralized emoji / icon registry
# ==========================================

_EMOJI_MARKUP_RE = _re.compile(r"^<(a?):([A-Za-z0-9_~]+):(\d+)>$")

# ==========================================
# Emoji substitution cache (for /emoji set)
# ==========================================

_EMOJI_SUBS_CACHE = {}
_EMOJI_SUBS_CACHE_AT = 0.0


def _is_emoji_char(s):
    """Heuristic: is s a single emoji char or a custom emoji markup?"""
    if not isinstance(s, str) or not s or len(s) > 15:
        return False
    if _EMOJI_MARKUP_RE.match(s):
        return True
    emoji_hits = 0
    for ch in s:
        cp = ord(ch)
        if (0x1F000 <= cp <= 0x1FFFF or
                0x2600 <= cp <= 0x27BF or
                0x2190 <= cp <= 0x21FF or
                0x2B00 <= cp <= 0x2BFF or
                cp in (0x200D, 0xFE0F, 0x20E3)):
            emoji_hits += 1
    return emoji_hits > 0


async def refresh_emoji_subs_cache():
    """Reload emoji-char substitutions from the registry into a fast cache."""
    global _EMOJI_SUBS_CACHE, _EMOJI_SUBS_CACHE_AT
    try:
        registry = await get_emoji_registry()
        subs = {
            k: v for k, v in registry.items()
            if isinstance(k, str) and _is_emoji_char(k) and isinstance(v, str) and v
        }
        _EMOJI_SUBS_CACHE = subs
        _EMOJI_SUBS_CACHE_AT = time.time()
    except Exception as exc:
        print(f"[EmojiSubs] refresh failed: {exc}")


def render_emoji(text):
    """Apply registered emoji-char substitutions to a string (sync, cached)."""
    if not isinstance(text, str) or not _EMOJI_SUBS_CACHE:
        return text
    for src, dst in _EMOJI_SUBS_CACHE.items():
        if src and src in text:
            text = text.replace(src, dst)
    return text


def _apply_subs_to_embed(embed):
    """Apply emoji substitutions to an Embed's title, description, and fields."""
    if embed is None:
        return
    try:
        if getattr(embed, "title", None):
            embed.title = render_emoji(embed.title)
        if getattr(embed, "description", None):
            embed.description = render_emoji(embed.description)
        for field_dict in getattr(embed, "_fields", []):
            if isinstance(field_dict, dict):
                if "name" in field_dict and field_dict["name"]:
                    field_dict["name"] = render_emoji(field_dict["name"])
                if "value" in field_dict and field_dict["value"]:
                    field_dict["value"] = render_emoji(field_dict["value"])
    except Exception as exc:
        print(f"[EmojiSubs] embed rewrite failed: {exc}")


def validate_emoji_reference(value: str) -> bool:
    if not value:
        return False
    if _EMOJI_MARKUP_RE.match(value):
        return True
    if not value.startswith("<") and len(value) <= 12:
        return True
    return False


async def get_emoji_registry() -> dict:
    raw = await get_config_str(EMOJI_REGISTRY_KEY)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


async def save_emoji_registry(registry: dict) -> None:
    await set_config_str(EMOJI_REGISTRY_KEY, json.dumps(registry, ensure_ascii=False))


async def get_emoji(key: str, default: str = "🔧") -> str:
    registry = await get_emoji_registry()
    value = registry.get(key)
    return value if value and validate_emoji_reference(value) else default


# ==========================================
# Smuggler item catalogue (single source of truth)
# ==========================================

SMUGGLER_ITEM_MAP = {
    "flashbang":       ("flashbang",       "flashbang_count"),
    "shield":          ("shield",          "shield_count"),
    "espresso":        ("espresso",        "espresso_count"),
    "ticket":          ("ticket",          "ticket_count"),
    "ghost":           ("ghost",           "ghost_count"),
    "espresso pro":    ("espresso_pro",    "espresso_pro_count"),
    "lucky arrow":     ("lucky_arrow",     "lucky_arrow_count"),
    "time freeze":     ("time_freeze",     "time_freeze_count"),
    "advanced shield": ("advanced_shield", "advanced_shield_count"),
    "arrow reflect":   ("arrow_reflect",   "arrow_reflect_count"),
}

SMUGGLER_ITEM_CHOICES = [
    app_commands.Choice(name="Flashbang",       value="flashbang"),
    app_commands.Choice(name="Shield",          value="shield"),
    app_commands.Choice(name="Espresso",        value="espresso"),
    app_commands.Choice(name="Ticket",          value="ticket"),
    app_commands.Choice(name="Ghost",           value="ghost"),
    app_commands.Choice(name="Espresso Pro",    value="espresso pro"),
    app_commands.Choice(name="Lucky Arrow",     value="lucky arrow"),
    app_commands.Choice(name="Time Freeze",     value="time freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced shield"),
    app_commands.Choice(name="Arrow Reflect",   value="arrow reflect"),
]

SMUGGLER_PANEL_LABELS = {
    "flashbang":       "💥 Flashbang",
    "shield":          "🛡️ Shield",
    "espresso":        "☕ Espresso",
    "ticket":          "🎰 Lucky Ticket",
    "ghost":           "👻 Ghost",
    "espresso pro":    "☕ Espresso Pro",
    "lucky arrow":     "🎯 Lucky Arrow",
    "time freeze":     "⏳ Time Freeze",
    "advanced shield": "🛡️ Advanced Shield",
    "arrow reflect":   "🪞 Arrow Reflect",
}


# ==========================================
# Smuggler — daily rotating stock & fluctuating prices (UTC)
# ==========================================
# State is persisted in `config` keys (smuggler_daily_*). Rotation is idempotent
# per UTC date, so restarts never re-roll or duplicate the daily announcement.

SMUGGLER_DAILY_ITEM_COUNT = 3
SMUGGLER_PRICE_FLOOR = 0.85
SMUGGLER_PRICE_CEIL = 1.15
_SMUGLER_ROTATION_LOCK = asyncio.Lock()


def _smuggler_today() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%d')


async def get_smuggler_daily_offers():
    """Return (item_keys, {item_key: today's price}) for the current UTC day."""
    today = _smuggler_today()
    async with _SMUGLER_ROTATION_LOCK:
        try:
            date_str = await get_config_str('smuggler_daily_date')
            items_raw = await get_config_str('smuggler_daily_items')
            prices_raw = await get_config_str('smuggler_daily_prices')
            if date_str == today and items_raw and prices_raw:
                items = json.loads(items_raw)
                prices = json.loads(prices_raw)
                if (
                    isinstance(items, list)
                    and len(items) == SMUGGLER_DAILY_ITEM_COUNT
                    and all(i in SMUGGLER_ITEM_MAP for i in items)
                    and all(i in prices for i in items)
                ):
                    return items, prices
        except Exception as exc:
            print(f"[Smuggler] Failed to read daily state, rotating: {exc}")

        items = random.sample(list(SMUGGLER_ITEM_MAP.keys()), SMUGGLER_DAILY_ITEM_COUNT)
        prices = {}
        for key in items:
            price_key = SMUGGLER_ITEM_MAP[key][0]
            base_price = await get_price(price_key)
            price = int(round(base_price * random.uniform(SMUGGLER_PRICE_FLOOR, SMUGGLER_PRICE_CEIL)))
            prices[key] = max(1, price)
            # 2–3 units per player per day, tracked by the existing daily-limit table.
            await set_config_int(f'daily_limit_smuggler_{key}', random.choice((2, 3)))

        await set_config_str('smuggler_daily_date', today)
        await set_config_str('smuggler_daily_items', json.dumps(items))
        await set_config_str('smuggler_daily_prices', json.dumps(prices))
        print(f"[Smuggler] Rotated daily stock: {items} prices={prices}")
        return items, prices


async def smuggler_offer_price(item_key: str):
    """Return today's price for a smuggler item, or None if not in today's stock."""
    _items, prices = await get_smuggler_daily_offers()
    return prices.get(item_key)


async def _smuggler_announce_channel():
    channel_id = await get_config_int('smuggler_announce_channel_id')
    if not channel_id:
        channel_id = SMUGGLER_CHANNEL_ID
    return BOT.get_channel(channel_id)


async def _build_smuggler_daily_embed(items, prices):
    lines = []
    for key in items:
        label = SMUGGLER_PANEL_LABELS.get(key, key)
        limit = await get_daily_limit(f'smuggler_{key}') or 2
        lines.append(f"• {label} — **{prices[key]} {COIN_EMOJI}** (حد يومي / daily limit: {limit})")
    embed = discord.Embed(
        title="🕵️ عرض المهرب اليومي / Today's Smuggler Stock",
        description=(
            "**🧭 عروض اليوم / Today's offers (UTC)**\n"
            + "\n".join(lines)
            + "\n\nالأسعار تتغير كل 24 ساعة (85%–115% من السعر الأساسي).\n"
            "Prices refresh every 24h (85%–115% of base price)."
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_footer(text=f"Blade X · Smuggler · {_smuggler_today()} UTC")
    return embed


async def publish_smuggler_daily_announcement(items, prices, force: bool = False):
    """Keep ONE stock message: edit the stored one, recreate only if missing."""
    today = _smuggler_today()
    announced = await get_config_str('smuggler_announced_date')
    if announced == today and not force:
        return None
    async with _smuggler_message_lock:
        channel = await _smuggler_announce_channel()
        if channel is None:
            return None
        embed = await _build_smuggler_daily_embed(items, prices)
        view = SmugglerDailyView(items, prices)
        msg_id = await get_config_int('smuggler_announce_msg_id')
        if msg_id:
            try:
                msg = await channel.fetch_message(msg_id)
                await msg.edit(embed=embed, view=view)
                await set_config_str('smuggler_announced_date', today)
                return msg
            except discord.NotFound:
                print("[Smuggler] Stored stock message missing; creating one replacement.")
            except Exception as exc:
                print(f"[Smuggler] Stock message edit failed, keeping stored id: {exc}")
                return None
        try:
            msg = await channel.send(embed=embed, view=view)
        except Exception as exc:
            print(f"[Smuggler] Daily announcement failed: {exc}")
            return None
        await set_config_str('smuggler_announced_date', today)
        await set_config_int('smuggler_announce_msg_id', msg.id)
        return msg


@tasks.loop(minutes=10)
async def smuggler_daily_loop():
    await BOT.wait_until_ready()
    try:
        items, prices = await get_smuggler_daily_offers()
        today = _smuggler_today()
        channel = await _smuggler_announce_channel()
        need_post = (await get_config_str('smuggler_announced_date')) != today
        if channel and not need_post:
            msg_id = await get_config_int('smuggler_announce_msg_id')
            if msg_id:
                try:
                    await channel.fetch_message(msg_id)
                except Exception:
                    need_post = True  # auto recovery: announcement was deleted
        if need_post:
            await publish_smuggler_daily_announcement(items, prices, force=True)

        panel_date = await get_config_str('smuggler_panel_date')
        smuggler_channel = BOT.get_channel(SMUGGLER_CHANNEL_ID)
        if panel_date != today and smuggler_channel is not None:
            try:
                await _publish_smuggler_panels(smuggler_channel)
                await set_config_str('smuggler_panel_date', today)
            except Exception as exc:
                print(f"[Smuggler] Panel refresh failed: {exc}")
    except Exception as exc:
        print(f"[Smuggler] Daily loop error: {exc}")


# ==========================================
# Helper: Unicode combining strikethrough
# ==========================================

def strike_text(text: str) -> str:
    return ''.join(c + '\u0336' for c in text)


# ==========================================
# Database Functions (Async PostgreSQL)
# ==========================================

async def get_price(item_key):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT value_int FROM config WHERE key = $1", f"price_{item_key}"
        )
        return row['value_int'] if row else 1000


async def get_config_int(key_name):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT value_int FROM config WHERE key = $1", key_name
        )
        return row['value_int'] if row else 0


async def get_config_str(key_name):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT value_str FROM config WHERE key = $1", key_name
        )
        return row['value_str'] if row else ""


async def set_config_str(key_name, value):
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO config (key, value_str, value_int)
            VALUES ($1, $2, NULL)
            ON CONFLICT (key) DO UPDATE SET value_str = EXCLUDED.value_str, value_int = NULL
            """,
            key_name, value,
        )


async def set_config_int(key_name, value):
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO config (key, value_str, value_int)
            VALUES ($1, NULL, $2)
            ON CONFLICT (key) DO UPDATE SET value_str = NULL, value_int = EXCLUDED.value_int
            """,
            key_name, value,
        )


async def get_channel_earning_rate(channel_id, category):
    if not channel_id:
        return None
    key_map = {
        "message": "message_reward",
        "voice": "voice_reward",
        "interaction": "interaction_reward",
        "image": "image_reward",
        "video": "video_reward",
        "media": "image_reward",
    }
    col = key_map.get(category)
    if not col:
        return None
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                f"SELECT {col} FROM channel_earning_rates WHERE channel_id = $1",
                channel_id,
            )
            if row and row[col] is not None:
                return int(row[col])
    except Exception as e:
        print(f"[ChannelRates] lookup failed: {e}")
    return None


async def resolve_reward(channel_id, category, global_default):
    override = await get_channel_earning_rate(channel_id, category)
    if override is not None:
        return override
    return global_default


async def update_balance(user_id, amount, reason=""):
    async with _db_pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                user_id,
            )
            result = await conn.execute(
                "UPDATE users SET balance = GREATEST(0, balance + $1) WHERE user_id = $2",
                amount, user_id,
            )
            if result != "UPDATE 1":
                raise RuntimeError(f"Failed to update balance for user {user_id}")
            if amount != 0:
                now_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
                await conn.execute(
                    "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES ($1, $2, $3, $4)",
                    user_id, amount, reason if reason else "update", now_utc,
                )
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", user_id
            )
            if row and row['balance'] < 0:
                await conn.execute(
                    "UPDATE users SET balance = 0 WHERE user_id = $1", user_id
                )
                raise RuntimeError(f"Balance became negative for user {user_id}, reset to 0")
    if amount > 0:
        await record_member_activity(user_id, "coins", amount)


async def log_action(user_id, action_type, details):
    async with _db_pool.acquire() as conn:
        now_utc = datetime.now(timezone.utc)
        try:
            now_cest = now_utc.astimezone(ZoneInfo("Europe/Berlin")).strftime('%Y-%m-%d %H:%M:%S %Z')
        except Exception:
            now_cest = now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')
        user_tag = f"<@{user_id}>"
        formatted_details = f"{user_tag} | {now_cest} | {details}"
        await conn.execute(
            "INSERT INTO logs_history (user_id, action_type, details, timestamp) VALUES ($1, $2, $3, $4)",
            user_id, action_type, formatted_details, now_cest,
        )

    log_channel_id = await get_config_int("log_channel")
    if not log_channel_id:
        return
    try:
        embed = discord.Embed(
            title=f"📝 **{action_type}**",
            color=discord.Color(WHITE_ACCENT),
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"User ID: {user_id}")
        member = BOT.get_user(user_id)
        if member:
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.add_field(name="👤 User", value=f"{member.mention} (`{member.name}#{member.discriminator}`)", inline=True)
            embed.add_field(name="🆔 ID", value=str(user_id), inline=True)
        else:
            embed.add_field(name="👤 User", value=f"<@{user_id}>", inline=True)
            embed.add_field(name="🆔 ID", value=str(user_id), inline=True)
        embed.add_field(name="📌 Action", value=action_type, inline=True)
        embed.add_field(name="📋 Details", value=details if len(details) <= 1000 else details[:997] + '...', inline=False)
        embed.add_field(name="🕒 Time (CEST)", value=now_cest, inline=True)
        asyncio.create_task(dispatch_log_msg(log_channel_id, embed=embed))
    except Exception as exc:
        print(f"[Log] Failed to build/queue log embed: {exc}")


async def dispatch_log_msg(channel_id, embed=None, text=None):
    channel = BOT.get_channel(channel_id)
    if not channel:
        return
    try:
        if embed:
            await channel.send(embed=embed)
        elif text:
            await channel.send(text)
    except Exception as e:
        print(f"[Log] Failed to dispatch log: {e}")


async def check_and_update_buyer_role(member):
    enabled = await get_config_int('auto_role_enabled')
    if not enabled:
        return
    total_spent = await get_user_total_spending(member.id)
    trusted_threshold = await get_config_int('trusted_threshold') or 5000
    pro_threshold = await get_config_int('pro_threshold') or 15000
    master_threshold = await get_config_int('master_threshold') or 50000
    role_buyer_id = await get_config_int('role_buyer_id') or BUYER_ROLE_IDS['buyer']
    role_trusted_id = await get_config_int('role_trusted_id') or BUYER_ROLE_IDS['trusted']
    role_pro_id = await get_config_int('role_pro_id') or BUYER_ROLE_IDS['pro']
    role_master_id = await get_config_int('role_master_id') or BUYER_ROLE_IDS['master']

    guild = member.guild
    roles_to_add = []
    if total_spent >= master_threshold:
        roles_to_add.append(role_master_id)
    elif total_spent >= pro_threshold:
        roles_to_add.append(role_pro_id)
    elif total_spent >= trusted_threshold:
        roles_to_add.append(role_trusted_id)
    else:
        if total_spent > 0:
            roles_to_add.append(role_buyer_id)

    all_roles = [role_buyer_id, role_trusted_id, role_pro_id, role_master_id]
    for rid in all_roles:
        r = guild.get_role(rid)
        if not r:
            continue
        if rid in roles_to_add:
            if r not in member.roles:
                try:
                    await member.add_roles(r, reason="Auto-role update")
                except Exception as exc:
                    print(f"[AutoRole] add_roles failed: {exc}")
        else:
            if r in member.roles:
                try:
                    await member.remove_roles(r, reason="Auto-role update")
                except Exception as exc:
                    print(f"[AutoRole] remove_roles failed: {exc}")


async def is_shop_banned(user_id):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT shop_banned_until, shop_ban_reason FROM users WHERE user_id = $1",
            user_id,
        )
        if not row or not row['shop_banned_until']:
            return None
        ban_until = row['shop_banned_until']
        if ban_until and ban_until > datetime.now(timezone.utc).replace(tzinfo=None):
            return row['shop_ban_reason']
        await conn.execute(
            "UPDATE users SET shop_banned_until = NULL, shop_ban_reason = NULL WHERE user_id = $1",
            user_id,
        )
    try:
        user = BOT.get_user(user_id) or await BOT.fetch_user(user_id)
        if user:
            embed = discord.Embed(
                title="✅ انتهت مدة حظر المتجر / Shop Ban Expired",
                description=(
                    "انتهت مدة حظرك من المتجر. يمكنك الآن استخدام المتجر مجددًا.\n\n"
                    "Your shop ban has expired. You can use the shop again."
                ),
                color=discord.Color.green(),
            )
            await user.send(embed=embed)
    except Exception:
        pass
    return None


async def is_economy_banned(user_id):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT economy_banned_until, economy_ban_reason FROM users WHERE user_id = $1",
            user_id,
        )
        if not row or not row['economy_banned_until']:
            return None
        ban_until = row['economy_banned_until']
        if ban_until and ban_until > datetime.now(timezone.utc).replace(tzinfo=None):
            return row['economy_ban_reason']
        await conn.execute(
            "UPDATE users SET economy_banned_until = NULL, economy_ban_reason = NULL WHERE user_id = $1",
            user_id,
        )
        return None


async def get_user_total_spending(user_id):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT total_spent FROM users WHERE user_id = $1", user_id
        )
        if row and row['total_spent'] is not None:
            return row['total_spent']
        rows = await conn.fetch(
            "SELECT details FROM logs_history WHERE user_id = $1 AND action_type = 'PURCHASE'",
            user_id,
        )
        total = 0
        for r in rows:
            details = r['details']
            try:
                if 'BLZ' in details:
                    amount_str = details.split('BLZ')[0].split()[-1]
                    total += int(amount_str)
            except Exception:
                pass
        if total > 0:
            await conn.execute(
                "UPDATE users SET total_spent = $1 WHERE user_id = $2", total, user_id
            )
        return total


# ==========================================
# Round 11: Exact shield rules
# ==========================================

async def _ensure_adv_state(conn, user_id: int):
    st = await conn.fetchrow(
        "SELECT flash_charges, joker_charges FROM advanced_shield_state "
        "WHERE user_id=$1 FOR UPDATE", user_id,
    )
    if st is None:
        await conn.execute(
            "INSERT INTO advanced_shield_state (user_id, flash_charges, joker_charges) "
            "VALUES ($1, 2, 1) ON CONFLICT (user_id) DO NOTHING",
            user_id,
        )
        st = await conn.fetchrow(
            "SELECT flash_charges, joker_charges FROM advanced_shield_state "
            "WHERE user_id=$1", user_id,
        )
    return st


async def _consume_adv_shield_item_if_empty(conn, user_id: int, flash_left: int, joker_left: int):
    if flash_left == 0 and joker_left == 0:
        row = await conn.fetchrow(
            "SELECT advanced_shield_count FROM users WHERE user_id=$1 FOR UPDATE", user_id
        )
        remaining = max(0, (row["advanced_shield_count"] if row else 0) - 1)
        await conn.execute(
            "UPDATE users SET advanced_shield_count=$1 WHERE user_id=$2", remaining, user_id
        )
        if remaining > 0:
            await conn.execute(
                "UPDATE advanced_shield_state SET flash_charges=2, joker_charges=1, "
                "updated_at=NOW() WHERE user_id=$1", user_id,
            )
        else:
            await conn.execute(
                "DELETE FROM advanced_shield_state WHERE user_id=$1", user_id
            )


async def try_block_flash_with_shield(conn, target_id: int):
    row = await conn.fetchrow(
        "SELECT shield_count, advanced_shield_count FROM users WHERE user_id=$1 FOR UPDATE",
        target_id,
    )
    if not row:
        return False, None, None

    if (row["advanced_shield_count"] or 0) > 0:
        st = await _ensure_adv_state(conn, target_id)
        if st and st["flash_charges"] > 0:
            new_flash = st["flash_charges"] - 1
            new_joker = st["joker_charges"]
            await conn.execute(
                "UPDATE advanced_shield_state SET flash_charges=$1, joker_charges=$2, "
                "updated_at=NOW() WHERE user_id=$3",
                new_flash, new_joker, target_id,
            )
            await _consume_adv_shield_item_if_empty(conn, target_id, new_flash, new_joker)
            return True, "Advanced Shield", {"flash": new_flash, "joker": new_joker}

    if (row["shield_count"] or 0) > 0:
        await conn.execute(
            "UPDATE users SET shield_count = GREATEST(0, shield_count - 1) WHERE user_id=$1",
            target_id,
        )
        return True, "Normal Shield", None

    return False, None, None


async def try_block_joker_with_advanced_shield(conn, target_id: int) -> bool:
    row = await conn.fetchrow(
        "SELECT advanced_shield_count FROM users WHERE user_id=$1 FOR UPDATE", target_id
    )
    if not row or (row["advanced_shield_count"] or 0) <= 0:
        return False
    st = await _ensure_adv_state(conn, target_id)
    if st and st["joker_charges"] > 0:
        new_joker = st["joker_charges"] - 1
        new_flash = st["flash_charges"]
        await conn.execute(
            "UPDATE advanced_shield_state SET flash_charges=$1, joker_charges=$2, "
            "updated_at=NOW() WHERE user_id=$3",
            new_flash, new_joker, target_id,
        )
        await _consume_adv_shield_item_if_empty(conn, target_id, new_flash, new_joker)
        return True
    return False


# ==========================================
# Round 11: Managed temporary roles (durable expiry)
# ==========================================

async def register_managed_role(user_id, guild_id, role_id, expire_at, source="shop"):
    granted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO managed_temp_roles
                (user_id, guild_id, role_id, granted_at, expire_at, source, state)
            VALUES ($1, $2, $3, $4, $5, $6, 'pending')
            ON CONFLICT (user_id, guild_id, role_id, expire_at) DO NOTHING
            """,
            user_id, guild_id, role_id, granted_at, expire_at, source,
        )


@tasks.loop(seconds=30)
async def managed_role_expiry_loop():
    await BOT.wait_until_ready()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        async with _db_pool.acquire() as conn:
            due = await conn.fetch(
                "SELECT id, user_id, guild_id, role_id FROM managed_temp_roles "
                "WHERE state='pending' AND expire_at <= $1 LIMIT 50",
                now,
            )
        for row in due:
            guild = BOT.get_guild(row["guild_id"])
            if not guild:
                continue
            member = guild.get_member(row["user_id"])
            if member is None:
                try:
                    member = await guild.fetch_member(row["user_id"])
                except Exception:
                    continue
            role = guild.get_role(row["role_id"])
            if role is None:
                async with _db_pool.acquire() as conn:
                    await conn.execute(
                        "UPDATE managed_temp_roles SET state='done' WHERE id=$1", row["id"]
                    )
                continue
            async with _db_pool.acquire() as conn:
                other = await conn.fetchval(
                    "SELECT 1 FROM managed_temp_roles WHERE user_id=$1 AND guild_id=$2 "
                    "AND role_id=$3 AND state='pending' AND id <> $4 LIMIT 1",
                    row["user_id"], row["guild_id"], row["role_id"], row["id"],
                )
            if role in member.roles:
                try:
                    await member.remove_roles(role, reason="Managed role expired")
                except Exception as exc:
                    print(f"[RoleExpiry] removal failed for {member.id}/{role.id}: {exc}")
                    async with _db_pool.acquire() as conn:
                        await conn.execute(
                            "UPDATE managed_temp_roles SET last_attempt_at=NOW() WHERE id=$1",
                            row["id"],
                        )
                    continue
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE managed_temp_roles SET state='done', last_attempt_at=NOW() WHERE id=$1",
                    row["id"],
                )
                await conn.execute(
                    "DELETE FROM active_effects WHERE user_id=$1 AND guild_id=$2 "
                    "AND effect_type IN ('smuggler','smugpler')",
                    row["user_id"], row["guild_id"],
                )
    except Exception as exc:
        print(f"[RoleExpiry] loop error: {exc}")


# ==========================================
# Round 11: BLADZ Miner
# ==========================================

MINER_BROKEN_ASSET = os.path.join(BASE_DIR, "assets", "Miner broken.gif")
MINER_WORKING_ASSET = os.path.join(BASE_DIR, "assets", "Miner working.gif")


async def miner_price() -> int:
    value = await get_config_int("price_bladz_miner")
    return value if value and value > 0 else MINER_DEFAULT_PRICE


def _miner_asset(status: str):
    path = MINER_BROKEN_ASSET if status == "broken" else MINER_WORKING_ASSET
    if os.path.exists(path):
        try:
            return discord.File(path, filename=os.path.basename(path))
        except Exception as exc:
            print(f"[Miner] asset load failed: {exc}")
    return None


async def get_miner(owner_id: int):
    async with _db_pool.acquire() as conn:
        return await conn.fetchrow("SELECT * FROM miners WHERE owner_id=$1", owner_id)


async def purchase_miner(interaction: discord.Interaction):
    """Deprecated: BLADZ Miner is purchasable ONLY through the shop workflow."""
    msg = (
        "🛒 شراء BLADZ Miner متاح الآن من المتجر فقط.\n"
        "🛒 BLADZ Miner can only be purchased from the shop."
    )
    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)


async def repair_miner(interaction: discord.Interaction):
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                m = await conn.fetchrow(
                    "SELECT * FROM miners WHERE owner_id=$1 FOR UPDATE", interaction.user.id
                )
                if not m:
                    await interaction.followup.send("❌ You don't own a miner.", ephemeral=True)
                    return
                if m["status"] != "broken":
                    await interaction.followup.send("❌ Miner is not broken; no charge.", ephemeral=True)
                    return
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id=$1 FOR UPDATE", interaction.user.id
                )
                bal = row["balance"] if row else 0
                if bal < MINER_REPAIR_COST:
                    await interaction.followup.send(
                        f"❌ Repair costs {MINER_REPAIR_COST} {COIN_EMOJI}; you have {bal}.",
                        ephemeral=True,
                    )
                    return
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id=$2",
                    MINER_REPAIR_COST, interaction.user.id,
                )
                await conn.execute(
                    "UPDATE miners SET status='working', repairs=repairs+1, "
                    "total_repair_cost=total_repair_cost+$1, next_eligible_at=$2 WHERE owner_id=$3",
                    MINER_REPAIR_COST, now + timedelta(seconds=MINER_CYCLE_SECONDS),
                    interaction.user.id,
                )
    await async_log_action(interaction.user.id, "MINER_REPAIR", f"paid {MINER_REPAIR_COST}")
    await interaction.followup.send(
        f"🔧 Miner repaired for {MINER_REPAIR_COST} {COIN_EMOJI}. Next cycle in 24h.",
        ephemeral=True,
    )


async def process_miner_cycle(owner_id: int):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    broke = False
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                m = await conn.fetchrow(
                    "SELECT * FROM miners WHERE owner_id=$1 FOR UPDATE", owner_id
                )
                if not m or m["status"] != "working" or m["next_eligible_at"] > now:
                    return
                cycle_epoch = int(m["next_eligible_at"].timestamp())
                inserted = await conn.fetchval(
                    "INSERT INTO miner_production_log "
                    "(owner_id, produced_at, amount, cycle_epoch) VALUES ($1,$2,$3,$4) "
                    "ON CONFLICT (owner_id, cycle_epoch) DO NOTHING RETURNING id",
                    owner_id, now, MINER_REWARD, cycle_epoch,
                )
                if inserted is None:
                    return
                await conn.execute(
                    "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING", owner_id
                )
                await conn.execute(
                    "UPDATE users SET balance = balance + $1 WHERE user_id=$2",
                    MINER_REWARD, owner_id,
                )
                broke = random.random() < MINER_BREAK_CHANCE
                new_status = "broken" if broke else "working"
                await conn.execute(
                    "UPDATE miners SET total_mined=total_mined+$1, last_production_at=$2, "
                    "next_eligible_at=$3, status=$4, breakdowns=breakdowns+$5 WHERE owner_id=$6",
                    MINER_REWARD, now,
                    now + timedelta(seconds=MINER_CYCLE_SECONDS),
                    new_status, 1 if broke else 0, owner_id,
                )
                if broke:
                    await conn.execute(
                        "UPDATE miner_production_log SET broke=TRUE WHERE id=$1", inserted
                    )
    log_channel_id = await get_config_int("log_channel")
    if log_channel_id:
        ch = BOT.get_channel(log_channel_id)
        if ch:
            emoji = await get_emoji("miner_broken" if broke else "miner_working", "<:iconovenwashingmachineclock1:1563915274527445142>")
            try:
                await send_panel(
                    ch,
                    content=(
                        f"{emoji} <@{owner_id}> mined **{MINER_REWARD}** {COIN_EMOJI}."
                        + ("\n💥 The Miner broke down and needs repair." if broke else "")
                    ),
                )
            except Exception as exc:
                print(f"[Miner] log send failed: {exc}")


@tasks.loop(seconds=60)
async def miner_production_loop():
    await BOT.wait_until_ready()
    try:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        async with _db_pool.acquire() as conn:
            due = await conn.fetch(
                "SELECT owner_id FROM miners WHERE status='working' AND next_eligible_at <= $1 LIMIT 100",
                now,
            )
        for row in due:
            await process_miner_cycle(row["owner_id"])
    except Exception as exc:
        print(f"[Miner] loop error: {exc}")


def _miner_status_label(status: str) -> str:
    return "🟢 تعمل / Working" if status == "working" else "🔴 معطلة / Broken"


class MinerView(discord.ui.View):
    """Repair + refresh only. Purchasing is exclusively via the shop."""

    def __init__(self, owner_id: int, has_miner: bool):
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.has_miner = has_miner
        if not has_miner:
            for item in list(self.children):
                if getattr(item, 'custom_id', None) == "miner_repair":
                    self.remove_item(item)
                    break

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ هذه ليست ماكينتك / This is not your Miner.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Repair / إصلاح", style=discord.ButtonStyle.danger, custom_id="miner_repair")
    async def repair(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await repair_miner(interaction)

    @discord.ui.button(label="Refresh / تحديث", style=discord.ButtonStyle.secondary, custom_id="miner_refresh")
    async def refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await show_miner(interaction)


async def show_miner(interaction: discord.Interaction):
    m = await get_miner(interaction.user.id)
    price = await miner_price()
    working_emoji = await get_emoji("miner_working", "⚙️")
    broken_emoji = await get_emoji("miner_broken", "💥")

    if not m:
        content = (
            "<:iconovenwashingmachineclock1:1563915274527445142> **BLADZ Miner — ماكينة التعدين**\n\n"
            f"💵 السعر / Price: **{price}** {COIN_EMOJI}\n"
            f"⚙️ الإنتاج لكل دورة / Production per cycle: **{MINER_REWARD}** {COIN_EMOJI}\n"
            "⏱️ الدورة / Cycle: كل 24 ساعة / every 24h\n"
            "💥 احتمال العطل / Breakdown chance: 10%\n"
            f"🔧 تكلفة الإصلاح / Repair cost: **{MINER_REPAIR_COST}** {COIN_EMOJI}\n\n"
            "🛒 **الشراء متاح فقط من المتجر / Purchase is only available through the shop.**"
        )
        await send_panel(
            interaction, content=content,
            view=MinerView(interaction.user.id, has_miner=False),
            ephemeral=True,
        )
        return

    status_emoji = broken_emoji if m["status"] == "broken" else working_emoji
    status_label = _miner_status_label(m["status"])
    ts = int(m["next_eligible_at"].replace(tzinfo=timezone.utc).timestamp())

    if m["status"] == "broken":
        next_line = (
            "⏸️ الإنتاج متوقف — يلزم إصلاح / Production paused — repair required\n"
            f"🔧 تكلفة الإصلاح / Repair cost: **{MINER_REPAIR_COST}** {COIN_EMOJI}"
        )
    else:
        next_line = f"⏭️ الإنتاج القادم / Next production: <t:{ts}:R>"

    content = (
        f"{status_emoji} **BLADZ Miner — حالة ماكينة التعدين / Machine Status**\n\n"
        f"📌 الحالة / Status: **{status_label}**\n"
        f"👤 المالك / Owner: <@{m['owner_id']}>\n"
        "──────────────────\n"
        f"💰 إجمالي المعدن / Total mined: **{m['total_mined']}** {COIN_EMOJI}\n"
        f"⚙️ الإنتاج لكل دورة / Per cycle: **{MINER_REWARD}** {COIN_EMOJI}\n"
        "──────────────────\n"
        f"💥 الأعطال / Breakdowns: {m['breakdowns']}\n"
        f"🔧 الإصلاحات / Repairs: {m['repairs']}\n"
        f"💸 إجمالي تكاليف الإصلاح / Repair spend: **{m['total_repair_cost']}** {COIN_EMOJI}\n"
        "──────────────────\n"
        f"{next_line}"
    )
    file = _miner_asset(m["status"])
    await send_panel(
        interaction, content=content,
        view=MinerView(interaction.user.id, has_miner=True),
        file=file, ephemeral=True,
    )


async def user_exists(user_id):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT 1 FROM users WHERE user_id = $1", user_id)
        return row is not None


async def ensure_user_registered(interaction, ephemeral=True):
    if not await user_exists(interaction.user.id):
        msg = (
            "⚠️ يجب عليك التفاعل مع البوت أولًا (مثل إرسال رسالة) حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n\n"
            "⚠️ You must interact with the bot first (e.g., send a message) for your account to be registered before using this feature."
        )
        await interaction.response.send_message(msg, ephemeral=ephemeral)
        return False
    return True


# ==========================================
# Interaction guard helpers
# ==========================================

async def reject_if_economy_banned(interaction_or_ctx, send_callable=None):
    user_id = getattr(interaction_or_ctx, "user", None) or interaction_or_ctx.author
    ban_reason = await async_is_economy_banned(user_id.id)
    if not ban_reason:
        return None
    msg = f"❌ محظور اقتصادياً: {ban_reason}\n❌ Economy banned: {ban_reason}"
    if send_callable is not None:
        await send_callable(msg)
        return ban_reason
    interaction = interaction_or_ctx
    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)
    return ban_reason


async def reject_if_shop_banned(interaction_or_ctx, send_callable=None):
    user_id = getattr(interaction_or_ctx, "user", None) or interaction_or_ctx.author
    ban_reason = await async_is_shop_banned(user_id.id)
    if not ban_reason:
        return None
    msg = f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {ban_reason}\n❌ You are temporarily banned from using the shop! Reason: {ban_reason}"
    if send_callable is not None:
        await send_callable(msg)
        return ban_reason
    interaction = interaction_or_ctx
    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)
    return ban_reason


# ==========================================
# HTTP keep-alive & Flask
# ==========================================

def ping_self():
    URL = "https://blade-x-shop-aki1.onrender.com"
    time.sleep(30)
    while True:
        try:
            response = requests.get(URL)
            print(f"[Self-Ping] Status Code: {response.status_code}")
        except Exception as e:
            print(f"[Self-Ping] Error: {e}")
        time.sleep(600)


def keep_alive():
    t2 = Thread(target=ping_self)
    t2.daemon = True
    t2.start()


keep_alive()


def start_flask():
    app = Flask(__name__)
    app.secret_key = os.getenv("DASHBOARD_SECRET_KEY", secrets.token_urlsafe(32))
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )

    try:
        from web.dashboard import bp as dash_bp, init_dashboard
        init_dashboard(
            BOT, _db_pool,
            get_emoji_registry, save_emoji_registry, validate_emoji_reference,
        )
        app.register_blueprint(dash_bp)
        print("[Dashboard] /dash blueprint registered.")
    except Exception as _exc:
        print(f"[Dashboard] Blueprint not mounted (web/ folder missing?): {_exc}")

    @app.route('/')
    def home():
        return "OK"

    port = int(os.getenv("PORT", 5000))
    try:
        app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
    except OSError as exc:
        print(f"[Flask] ERROR: Could not bind to port {port}: {exc}")
        print(f"[Flask] The Discord bot keeps running; only the dashboard is unavailable.")
        print(f"[Flask] On Windows, port {port} may be reserved by Hyper-V/WSL/Docker.")
        print(f"[Flask] Check reserved ranges: netsh int ipv4 show excludedportrange protocol=tcp")
        print(f"[Flask] Fix: change PORT in your .env to 8080 or 5000 (Render sets PORT automatically).")


flask_thread = threading.Thread(target=start_flask, daemon=True)
flask_thread.start()


# ==========================================
# Localization
# ==========================================

async def get_lang(guild_id=None):
    return "ar"


def get_lang_sync(guild_id=None):
    return "ar"


# ==========================================
# Hub protection & Persistent Hub
# ==========================================

async def set_hub_message_id(message_id):
    await set_config_int("hub_message_id", int(message_id))

async def get_hub_message_id():
    return await get_config_int("hub_message_id")

async def get_hub_channel_id():
    return await get_config_int("hub_channel_id")

async def set_hub_channel_id(channel_id):
    await set_config_int("hub_channel_id", int(channel_id))

async def is_protected_hub_message(channel_id, message_id):
    try:
        protected = await get_hub_message_id()
        return bool(protected) and int(message_id) == int(protected)
    except Exception:
        return False


async def get_smuggler_buy_panel_id():
    return await get_config_int(SMUGGLER_BUY_PANEL_KEY)

async def set_smuggler_buy_panel_id(message_id):
    await set_config_int(SMUGGLER_BUY_PANEL_KEY, int(message_id))

async def get_smuggler_sell_panel_id():
    return await get_config_int(SMUGGLER_SELL_PANEL_KEY)

async def set_smuggler_sell_panel_id(message_id):
    await set_config_int(SMUGGLER_SELL_PANEL_KEY, int(message_id))


async def is_smuggler_panel_message(message_id):
    try:
        buy_id = await get_smuggler_buy_panel_id()
        sell_id = await get_smuggler_sell_panel_id()
        mid = int(message_id)
        return (buy_id and mid == int(buy_id)) or (sell_id and mid == int(sell_id))
    except Exception:
        return False


db_lock = asyncio.Lock()


PRICE_ITEM_ALIASES = {
    "flashbang": "flashbang", "flash": "flashbang",
    "shield": "shield",
    "espresso": "espresso",
    "ticket": "ticket", "lucky_ticket": "ticket",
    "ghost": "ghost", "ghost_whisper": "ghost",
    "case": "case", "lucky_box": "case",
    "smuggle_role": "smuggle_role", "smuggler": "smuggle_role", "the_smuggler": "smuggle_role",
    "kamikaze_role": "kamikaze_role", "kamikaze": "kamikaze_role", "the_kamikaze": "kamikaze_role",
    "joker_role": "joker_role", "joker": "joker_role", "the_joker": "joker_role",
    "lucky_arrow": "lucky_arrow", "arrow": "lucky_arrow",
    "time_freeze": "time_freeze", "freeze": "time_freeze",
    "advanced_shield": "advanced_shield", "adv_shield": "advanced_shield",
    "espresso_basic": "espresso_basic",
    "espresso_pro": "espresso_pro",
    "arrow_reflect": "arrow_reflect", "reflect": "arrow_reflect",
    "bladz_miner": "bladz_miner", "miner": "bladz_miner",
}

TRADE_ITEM_ALIASES = {
    "flashbang": "flashbang_count", "flash": "flashbang_count",
    "shield": "shield_count",
    "espresso": "espresso_count",
    "ticket": "ticket_count", "lucky_ticket": "ticket_count",
    "ghost": "ghost_count", "ghost_whisper": "ghost_count",
    "lucky_arrow": "lucky_arrow_count",
    "time_freeze": "time_freeze_count",
    "advanced_shield": "advanced_shield_count",
    "espresso_basic": "espresso_count",
    "espresso_pro": "espresso_pro_count",
    "arrow_reflect": "arrow_reflect_count", "reflect": "arrow_reflect_count",
}

ROLE_EFFECT_DISPLAY = {
    "smuggler": "🕵️ The Smuggler",
    "smugpler": "🕵️ The Smuggler",
    "joker": "🦹 The Joker",
}


def normalize_price_key(item_name: str):
    raw = item_name.lower().strip().replace("-", "_").replace(" ", "_")
    if raw in PRICE_ITEM_ALIASES:
        return PRICE_ITEM_ALIASES[raw]
    if not raw.endswith("_role"):
        role_variant = f"{raw}_role"
        if role_variant in PRICE_ITEM_ALIASES:
            return PRICE_ITEM_ALIASES[role_variant]
    return raw


def resolve_trade_column(item_name: str):
    raw = item_name.lower().strip().replace("-", "_").replace(" ", "_")
    if raw in TRADE_ITEM_ALIASES:
        return TRADE_ITEM_ALIASES[raw]
    for token, col in TRADE_ITEM_ALIASES.items():
        if token in raw:
            return col
    return None


# ==========================================
# Ephemeral message cache
# ==========================================

_user_ephemeral_messages = {}


async def safe_delete_message(message):
    if not message:
        return
    if not hasattr(message, 'channel') or not hasattr(message, 'id'):
        return
    if await is_protected_hub_message(message.channel.id, message.id):
        return
    if message.channel and message.channel.id == SMUGGLER_CHANNEL_ID:
        if await is_smuggler_panel_message(message.id):
            return
    try:
        await message.delete()
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        pass


async def schedule_delete(message, delay: float):
    if not message:
        return
    await asyncio.sleep(delay)
    await safe_delete_message(message)


async def schedule_ephemeral_cleanup(interaction, seconds=EPHEMERAL_CLEANUP_SECONDS,
                                     skip_if_shop=False, skip_if_info=False):
    if skip_if_shop or skip_if_info:
        return
    try:
        msg = await interaction.original_response()
        if msg:
            user_id = interaction.user.id
            _user_ephemeral_messages.setdefault(user_id, []).append(msg)
    except Exception:
        pass

    async def _delete_later():
        await asyncio.sleep(seconds)
        try:
            msg = await interaction.original_response()
            if msg:
                await safe_delete_message(msg)
                user_id = interaction.user.id
                if user_id in _user_ephemeral_messages and msg in _user_ephemeral_messages[user_id]:
                    _user_ephemeral_messages[user_id].remove(msg)
        except Exception:
            pass

    asyncio.create_task(_delete_later())


def clear_user_ephemeral(user_id):
    if user_id in _user_ephemeral_messages:
        for msg in _user_ephemeral_messages[user_id]:
            asyncio.create_task(safe_delete_message(msg))
        _user_ephemeral_messages[user_id].clear()


# ==========================================
# Smuggler webhook delivery + auto-delete (600s)
# ==========================================

async def _delete_webhook_message_delayed(webhook_url: str, message_id: int, delay: int = SMUGGLER_MSG_TTL_SECONDS):
    await asyncio.sleep(delay)
    try:
        async with aiohttp.ClientSession() as session:
            webhook = discord.Webhook.from_url(webhook_url, session=session)
            await webhook.delete_message(message_id)
    except Exception as e:
        print(f"[Smuggler Webhook] Failed to delete message: {type(e).__name__}")


async def send_smuggler_notification(content: str):
    webhook_url = os.getenv("THE_SMUGGLER_WEBHOOK_URL")
    sent_via_webhook = False
    if webhook_url:
        try:
            async with aiohttp.ClientSession() as session:
                webhook = discord.Webhook.from_url(webhook_url, session=session)
                msg = await webhook.send(content, wait=True)
            sent_via_webhook = True
            asyncio.create_task(_delete_webhook_message_delayed(webhook_url, msg.id, SMUGGLER_MSG_TTL_SECONDS))
        except Exception as e:
            print(f"[Smuggler Webhook] Send failed: {type(e).__name__}")

    if not sent_via_webhook:
        try:
            channel = BOT.get_channel(SMUGGLER_CHANNEL_ID)
            if channel:
                msg = await channel.send(content)
                asyncio.create_task(schedule_delete(msg, SMUGGLER_MSG_TTL_SECONDS))
        except Exception as e:
            print(f"[Smuggler] Fallback send failed: {e}")


# ==========================================
# Inventory rendering
# ==========================================

async def build_inventory_message(user_id, guild_id=None, lang="en"):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT flashbang_count, shield_count, espresso_count, ticket_count, ghost_count,
                   kamikaze_uses, lucky_arrow_count, time_freeze_count, advanced_shield_count,
                   espresso_pro_count, arrow_reflect_count
            FROM users WHERE user_id = $1
            """,
            user_id,
        )
        if row:
            f, s, e, t, g, kamikaze_uses, la, tf, adv_s, ep, ar = row
        else:
            f, s, e, t, g, kamikaze_uses, la, tf, adv_s, ep, ar = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        rows = await conn.fetch(
            "SELECT effect_type, expire_time FROM active_effects "
            "WHERE user_id = $1 AND effect_type IN ('smuggler', 'smugpler', 'joker', 'espresso')",
            user_id,
        )

    lines = [
        "💼 **حقيبتك الحالية:**\n💼 **Your Inventory:**",
        f"- 💥 فلاش: {f}\n- 💥 Flashbang: {f}",
        f"- 🛡️ دروع حماية: {s}\n- 🛡️ Shields: {s}",
        f"- ☕ كوب إسبريسو: {e}\n- ☕ Espresso: {e}",
        f"- 🎰 تذاكر اليانصيب: {t}\n- 🎰 Lucky Tickets: {t}",
        f"- 👻 الشبح الخفي: {g}\n- 👻 Ghosts: {g}",
    ]
    if la > 0:
        lines.append(f"- {EMOJI_TARGET} سهم الحظ: {la}\n- {EMOJI_TARGET} Lucky Arrows: {la}")
    if tf > 0:
        lines.append(f"- {EMOJI_CLOCK} تجميد الوقت: {tf}\n- {EMOJI_CLOCK} Time Freezes: {tf}")
    if adv_s > 0:
        lines.append(f"- 🛡️ درع متطور: {adv_s}\n- 🛡️ Advanced Shields: {adv_s}")
    if ep > 0:
        lines.append(f"- ☕ إسبريسو برو: {ep}\n- ☕ Espresso Pros: {ep}")
    if ar > 0:
        lines.append(f"- 🪞 انعكاس السهم: {ar}\n- 🪞 Arrow Reflect: {ar}")

    role_lines = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for effect_type, expire_time in rows:
        if now < expire_time:
            label = ROLE_EFFECT_DISPLAY.get(effect_type, effect_type)
            remaining = int((expire_time - now).total_seconds())
            mins = max(1, remaining // 60)
            role_lines.append(f"- {label} ({mins} min left)")
    if kamikaze_uses and kamikaze_uses > 0:
        role_lines.append(f"- 💣 المفجّر ({kamikaze_uses} استخدامات متبقية)\n- 💣 Kamikaze ({kamikaze_uses} uses left)")
    if role_lines:
        lines.append("**🎭 الرتب النشطة من المتجر:**\n**🎭 Active Shop Roles:**")
        lines.extend(role_lines)
    return "\n".join(lines)


async def alert_steam_key_jackpot(winner: discord.User, game_name: str):
    log_channel_id = await async_get_config_int("log_channel")
    if not log_channel_id:
        return
    alert = (
        f"🚨 **STEAM KEY JACKPOT — RESTOCK NEEDED** 🚨\n"
        f"<@{OWNER_USER_ID}> A player just won a Steam Key!\n"
        f"**Game:** {game_name}\n"
        f"**Winner:** {winner.mention} (`{winner.id}`)"
    )
    await dispatch_log_msg(log_channel_id, text=alert)


async def send_temporary_dm(user, embed=None, view=None, duration=None, file=None):
    try:
        if file is not None:
            msg = await user.send(embed=embed, view=view, file=file)
        else:
            msg = await user.send(embed=embed, view=view)
        if duration is not None and duration > 0:
            asyncio.create_task(schedule_delete(msg, duration))
        return True
    except discord.Forbidden:
        return False
    except Exception as exc:
        print(f"[DM] Failed to send DM to {getattr(user, 'id', '?')}: {exc}")
        return False


async def schedule_smuggler_role_removal(member: discord.Member, guild_id: int, expire_at: datetime):
    delay = max(0, (expire_at - datetime.now(timezone.utc).replace(tzinfo=None)).total_seconds())
    if delay > 600:
        await asyncio.sleep(delay - 600)
        try:
            await member.send("⏳ تنبيه: رتبة المهرب ستنتهي خلال 10 دقائق.\n⏳ Alert: Smuggler role expires in 10 minutes.")
        except Exception:
            pass
        await asyncio.sleep(600)
    else:
        await asyncio.sleep(delay)

    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT expire_time FROM active_effects WHERE user_id = $1 AND effect_type IN ('smuggler', 'smugpler')",
            member.id,
        )
        if row:
            stored_expire = row['expire_time']
            if datetime.now(timezone.utc).replace(tzinfo=None) >= stored_expire:
                role = member.guild.get_role(ROLE_SMUGGLER_ID)
                if role and role in member.roles:
                    try:
                        await member.remove_roles(role, reason="Smuggler role expired (45m)")
                        try:
                            await member.send("❌ انتهت صلاحية رتبة المهرب.\n❌ Smuggler role has expired.")
                        except Exception:
                            pass
                    except Exception as exc:
                        print(f"[ERROR] Smuggler role removal failed: {exc}")
                await conn.execute(
                    "DELETE FROM active_effects WHERE user_id = $1 AND effect_type IN ('smuggler', 'smugpler')",
                    member.id,
                )


# ==========================================
# Birthday Gift Image
# ==========================================

async def create_birthday_gift_image(member, amount, message):
    birthday_image_path = os.path.join(BASE_DIR, "Happy Birthday.png")
    if os.path.exists(birthday_image_path):
        return birthday_image_path
    return "https://cdn.discordapp.com/attachments/1515015394853785662/1515888443056590968/Beige_and_Grey_Modern_Minimalist_Student_ID_Card.png"


# ==========================================
# Uncle Shamshon Questions
# ==========================================

UNCLE_SHAMSHON_QUESTIONS = [
    {"ar": "ما هو أكثر شيء محرج حدث لك في المدرسة؟", "en": "What's the most embarrassing thing that happened to you in school?"},
    {"ar": "هل سبق لك أن ناديت شخصاً باسم خاطئ أمام الجميع؟ ماذا حدث؟", "en": "Have you ever called someone by the wrong name in front of everyone? What happened?"},
    {"ar": "ما هو أغرب حلم رأيته؟", "en": "What's the weirdest dream you've ever had?"},
    {"ar": "هل سبق لك أن تقيأت في مكان عام؟ أين؟", "en": "Have you ever thrown up in a public place? Where?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته وأنت طفل؟", "en": "What's the silliest thing you did as a child?"},
    {"ar": "هل سبق لك أن نطقت كلمة خاطئة في خطاب رسمي؟ ما هي؟", "en": "Have you ever said the wrong word during a formal speech? What was it?"},
    {"ar": "ما هو أكثر شيء حرج في هاتفك الآن؟", "en": "What's the most embarrassing thing on your phone right now?"},
    {"ar": "هل سبق لك أن وقعت أمام شخص تحبه؟", "en": "Have you ever fallen in front of someone you like?"},
    {"ar": "ما هو أغنى كذبة قلتها لوالديك؟", "en": "What's the biggest lie you ever told your parents?"},
    {"ar": "هل سبق لك أن سرقت شيئاً صغيراً؟ ماذا؟", "en": "Have you ever stolen something small? What?"},
    {"ar": "ما هو أكثر شيء محرج في تاريخ البحث لديك؟", "en": "What's the most embarrassing thing in your browser history?"},
    {"ar": "هل سبق لك أن أرسلت رسالة للشخص الخطأ؟ ماذا كانت؟", "en": "Have you ever sent a message to the wrong person? What was it?"},
    {"ar": "ما هو أغرب عادة لديك؟", "en": "What's your weirdest habit?"},
    {"ar": "هل سبق لك أن نطقت باسم حبيبك السابق بالخطأ؟", "en": "Have you ever accidentally called your ex's name?"},
    {"ar": "ما هو أكثر شيء سخيف اشتريته؟", "en": "What's the silliest thing you've ever bought?"},
    {"ar": "هل سبق لك أن بكيت في فيلم؟ أي فيلم؟", "en": "Have you ever cried during a movie? Which movie?"},
    {"ar": "ما هو أكثر شيء محرج قاله لك شخص؟", "en": "What's the most embarrassing thing someone has said to you?"},
    {"ar": "هل سبق لك أن ناديت معلمك بأبي/أمي؟", "en": "Have you ever called your teacher mom/dad?"},
    {"ar": "ما هو أغلى شيء كسرته؟", "en": "What's the most expensive thing you've broken?"},
    {"ar": "هل سبق لك أن أكلت شيئاً من الأرض؟", "en": "Have you ever eaten food off the ground?"},
    {"ar": "ما هو أكثر شيء محرج في صورك القديمة؟", "en": "What's the most embarrassing thing in your old photos?"},
    {"ar": "هل سبق لك أن نسيت اسم شخص تعرفه جيداً؟", "en": "Have you ever forgotten the name of someone you know well?"},
    {"ar": "ما هو أغرب شيء فعلته وأنت نائم؟", "en": "What's the weirdest thing you've done while sleeping?"},
    {"ar": "هل سبق لك أن ارتديت ملابس من الداخل للخارج؟", "en": "Have you ever worn your underwear inside out?"},
    {"ar": "ما هو أكثر شيء سخيف قلته في مقابلة عمل؟", "en": "What's the silliest thing you've said in a job interview?"},
    {"ar": "هل سبق لك أن شربت من كوب شخص آخر دون علمه؟", "en": "Have you ever drunk from someone else's cup without them knowing?"},
    {"ar": "ما هو أغنى سر تخفيه عن أصدقائك؟", "en": "What's the biggest secret you're hiding from your friends?"},
    {"ar": "هل سبق لك أن أرسلت صورة للشخص الخطأ؟", "en": "Have you ever sent a photo to the wrong person?"},
    {"ar": "ما هو أكثر شيء محرج في حسابات التواصل الاجتماعي الخاصة بك؟", "en": "What's the most embarrassing thing on your social media?"},
    {"ar": "هل سبق لك أن نطقت باسم حيوانك الأليف في مكان عام؟", "en": "Have you ever called your pet's name in public?"},
    {"ar": "ما هو أغرب شيء فعلته لتنال إعجاب شخص؟", "en": "What's the weirdest thing you've done to impress someone?"},
    {"ar": "هل سبق لك أن تظاهرت بأنك مريض؟", "en": "Have you ever pretended to be sick?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته في مطعم؟", "en": "What's the silliest thing you've done in a restaurant?"},
    {"ar": "هل سبق لك أن رقصت وحدك في غرفتك؟", "en": "Have you ever danced alone in your room?"},
    {"ar": "ما هو أغلى شيء خسرته؟", "en": "What's the most expensive thing you've lost?"},
    {"ar": "هل سبق لك أن قمت بشيء محرج في الحمام العام؟", "en": "Have you ever done something embarrassing in a public restroom?"},
    {"ar": "ما هو أكثر شيء محرج قاله لك طبيب؟", "en": "What's the most embarrassing thing a doctor has said to you?"},
    {"ar": "هل سبق لك أن ارتديت ملابس لا تناسب الموسم؟", "en": "Have you ever worn clothes that don't fit the season?"},
    {"ar": "ما هو أغرب شيء فعلته لتهرب من شيء؟", "en": "What's the weirdest thing you've done to avoid something?"},
    {"ar": "هل سبق لك أن أكلت طعاماً غير مطبوخ؟", "en": "Have you ever eaten raw food?"},
    {"ar": "ما هو أكثر شيء سخيف قلته لشخص تحبه؟", "en": "What's the silliest thing you've said to someone you like?"},
    {"ar": "هل سبق لك أن نسيت موعداً مهماً؟", "en": "Have you ever forgotten an important appointment?"},
    {"ar": "ما هو أغلى شيء سرقته؟", "en": "What's the most expensive thing you've stolen?"},
    {"ar": "هل سبق لك أن شتمت شخصاً بالخطأ؟", "en": "Have you ever insulted someone by mistake?"},
    {"ar": "ما هو أكثر شيء محرج في رسائلك الخاصة؟", "en": "What's the most embarrassing thing in your private messages?"},
    {"ar": "هل سبق لك أن فعلت شيئاً محرجاً أمام جيرانك؟", "en": "Have you ever done something embarrassing in front of your neighbors?"},
    {"ar": "ما هو أغنى شيء تخفيه عن عائلتك؟", "en": "What's the biggest secret you're hiding from your family?"},
    {"ar": "هل سبق لك أن قمت بشيء محرج في العمل؟", "en": "Have you ever done something embarrassing at work?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته في المدرسة؟", "en": "What's the silliest thing you've done in school?"},
]


# ==========================================
# Balance / Progress / Log helpers
# ==========================================

async def get_balance_progress(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", user_id
            )
            user_bal = row['balance'] if row else 1000
            max_row = await conn.fetchrow("SELECT MAX(balance) FROM users")
            max_bal = max_row['max'] if max_row and max_row['max'] else 1000
        if max_bal <= 0:
            return "█░░░░░░░░░ 0%", 0, 0
        percent = int((user_bal / max_bal) * 100)
        if percent > 100:
            percent = 100
        filled = int(percent / 10)
        bar = "█" * filled + "░" * (10 - filled)
        return f"{bar} {percent}%", user_bal, max_bal
    except Exception:
        return "█░░░░░░░░░ 0%", 0, 0


async def get_next_goal(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", user_id
            )
            bal = row['balance'] if row else 1000
        goals = [
            {"name": "Buyer Role", "threshold": 1, "description": "💼 Become a Buyer"},
            {"name": "Trusted Role", "threshold": 5000, "description": "🏅 Unlock Trusted Role"},
            {"name": "Pro Role", "threshold": 15000, "description": "⭐ Unlock Pro Role"},
            {"name": "Master Role", "threshold": 50000, "description": "👑 Unlock Master Role"},
            {"name": "Vault Access", "threshold": 30000, "description": "🗝️ Unlock Secret Chamber"},
            {"name": "Golden Council", "threshold": 75000, "description": "🏛️ Join Golden Council"},
        ]
        for goal in goals:
            if bal < goal["threshold"]:
                needed = goal["threshold"] - bal
                return (
                    f"{goal['description']}\nتحتاج: **{needed} {COIN_EMOJI}**\n"
                    f"{goal['description']}\nNeeded: **{needed} {COIN_EMOJI}**"
                )
        return "🎉 أنت في القمة! لا توجد أهداف متبقية.\n🎉 You're at the top! No more goals."
    except Exception:
        return ""


async def get_balance_log(user_id, limit=5):
    try:
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT change_amount, reason, timestamp FROM user_balance_history "
                "WHERE user_id = $1 ORDER BY id DESC LIMIT $2",
                user_id, limit,
            )
        if not rows:
            return "لا توجد سجلات حالياً.\nNo records yet."
        lines = []
        for row in rows:
            amount, reason, ts = row
            sign = "+" if amount > 0 else ""
            emoji = "📈" if amount > 0 else "📉"
            short_reason = reason[:30] + "..." if len(reason) > 30 else reason
            lines.append(f"{emoji} `{sign}{amount}` {COIN_EMOJI} | {short_reason}")
        return "\n".join(lines)
    except Exception:
        return ""


async def get_expiring_warnings(user_id):
    try:
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT effect_type, expire_time FROM active_effects WHERE user_id = $1",
                user_id,
            )
        warnings = []
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for row in rows:
            effect_type, expire = row
            remaining = (expire - now).total_seconds()
            if 0 < remaining < 600:
                minutes = int(remaining / 60)
                warnings.append(
                    f"⚠️ {effect_type} ينتهي خلال {minutes} دقيقة\n"
                    f"⚠️ {effect_type} expires in {minutes} minutes"
                )
        return warnings
    except Exception:
        return []


async def build_advanced_inventory(user_id, guild_id=None, lang="en"):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT flashbang_count, shield_count, espresso_count, ticket_count, ghost_count,
                   kamikaze_uses, lucky_arrow_count, time_freeze_count, advanced_shield_count,
                   espresso_pro_count, arrow_reflect_count, balance
            FROM users WHERE user_id = $1
            """,
            user_id,
        )
        if not row:
            return discord.Embed(
                title="❌ المستخدم غير موجود / User not found",
                color=discord.Color.red(),
            )
        f, s, e, t, g, kamikaze, la, tf, adv_s, ep, ar, balance = row
        rows = await conn.fetch(
            "SELECT effect_type, expire_time FROM active_effects WHERE user_id = $1 "
            "AND effect_type IN ('smuggler', 'smugpler', 'joker', 'espresso', 'espresso_pro')",
            user_id,
        )

    embed = discord.Embed(title="💼 **المخزون / Inventory** 💼", color=discord.Color(WHITE_ACCENT))
    categories = {
        "⚔️ هجومية / Offensive": [],
        "🛡️ دفاعية / Defensive": [],
        "⚡ تعزيز / Boost": [],
        "🎭 اجتماعية / Social": [],
        "👑 رتب / Roles": [],
    }
    if f > 0:
        categories["⚔️ هجومية / Offensive"].append(f"💥 Flashbang: {f}")
    if la > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_TARGET} Lucky Arrow: {la}")
    if tf > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_CLOCK} Time Freeze: {tf}")
    if s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Shield: {s}")
    if adv_s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Advanced Shield: {adv_s}")
    if ar > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🪞 Arrow Reflect: {ar}")
    if e > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso: {e}")
    if ep > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso Pro: {ep}")
    if t > 0:
        categories["🎭 اجتماعية / Social"].append(f"🎰 Lucky Ticket: {t}")
    if g > 0:
        categories["🎭 اجتماعية / Social"].append(f"👻 Ghost: {g}")
    if kamikaze > 0:
        categories["👑 رتب / Roles"].append(
            f"💣 Kamikaze: {kamikaze} use{'s' if kamikaze != 1 else ''}"
        )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for effect_type, expire in rows:
        if now < expire:
            label = ROLE_EFFECT_DISPLAY.get(effect_type, effect_type)
            secs_left = int((expire - now).total_seconds())
            mins_left = max(1, secs_left // 60)
            categories["👑 رتب / Roles"].append(f"{label} ({mins_left} min left)")

    for category, items in categories.items():
        if items:
            embed.add_field(name=category, value="\n".join(items), inline=False)

    warnings = await get_expiring_warnings(user_id)
    if warnings:
        embed.add_field(name="⚠️ تنبيهات / Warnings", value="\n".join(warnings), inline=False)
    if not any(categories.values()):
        embed.description = "📭 حقيبتك فارغة! / Your inventory is empty!"
    return embed

    # ==========================================
# No-BLZ Channels helper (text + voice)
# ==========================================

async def is_no_blz_channel(channel_id):
    if not channel_id:
        return False
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT channel_id FROM no_blz_channels WHERE channel_id = $1",
                channel_id,
            )
            if row:
                return True
            row = await conn.fetchrow(
                "SELECT channel_id FROM no_blz_voice_channels WHERE channel_id = $1",
                channel_id,
            )
            return row is not None
    except Exception as exc:
        print(f"[NoBLZ] Lookup failed for channel {channel_id}: {exc}")
        return False


# ==========================================
# Inventory Action View
# ==========================================

class InventoryActionView(discord.ui.View):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang

    def get_txt(self):
        return {
            "no_item": "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!\n❌ You don't own this item in your inventory!",
        }

    @discord.ui.button(emoji=EMOJI_FLASH, style=discord.ButtonStyle.danger, label="Flash")
    async def flash_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT flashbang_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['flashbang_count'] <= 0:
                await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
                return
        await interaction.response.send_modal(FlashbangModal())

    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.success, label="Espresso")
    async def espresso_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await handle_espresso_use(interaction, self.user_id, self.guild_id)

    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.primary, label="Ticket")
    async def ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT ticket_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['ticket_count'] <= 0:
                await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
                return
        await interaction.response.defer(ephemeral=True)
        await use_ticket_logic(interaction)

    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, label="Ghost")
    async def ghost_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT ghost_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['ghost_count'] <= 0:
                await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
                return
        await interaction.response.send_modal(GhostModal())


class EspressoChoiceView(discord.ui.View):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(timeout=60)
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang

    @discord.ui.select(
        placeholder="☕ اختر النوع / Choose type",
        options=[
            discord.SelectOption(label="Espresso", value="espresso", emoji="☕"),
            discord.SelectOption(label="Espresso Pro", value="espresso_pro", emoji="☕"),
        ],
    )
    async def espresso_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not await ensure_user_registered(interaction):
            return
        selected = select.values[0]
        await interaction.response.defer(ephemeral=True)
        await use_espresso_logic(interaction, self.user_id, self.guild_id, selected)
        self.stop()


async def handle_espresso_use(interaction: discord.Interaction, user_id: int, guild_id: int):
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT espresso_count, espresso_pro_count FROM users WHERE user_id = $1",
            user_id,
        )
        if not row or (row['espresso_count'] == 0 and row['espresso_pro_count'] == 0):
            msg = "❌ أنت لا تملك أي إسبريسو!\n❌ You don't have any Espresso!"
            if not interaction.response.is_done():
                await interaction.response.send_message(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)
            return
        espresso_count = row['espresso_count']
        espresso_pro_count = row['espresso_pro_count']

    if espresso_count > 0 and espresso_pro_count == 0:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        await use_espresso_logic(interaction, user_id, guild_id, "espresso")
    elif espresso_pro_count > 0 and espresso_count == 0:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        await use_espresso_logic(interaction, user_id, guild_id, "espresso_pro")
    else:
        view = EspressoChoiceView(user_id, guild_id, "ar")
        embed = discord.Embed(
            title="☕ اختيار الإسبريسو / Espresso Choice",
            description="☕ اختر نوع الإسبريسو:\n☕ Choose Espresso type:",
            color=discord.Color(WHITE_ACCENT),
        )
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)


async def use_espresso_logic(interaction: discord.Interaction, user_id: int, guild_id: int, espresso_type: str):
    shop_ban_reason = await async_is_shop_banned(user_id)
    if shop_ban_reason:
        msg = (
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return
    # Central, admin-configurable cooldown — checked BEFORE the item is consumed.
    if not await check_item_cooldown(interaction, user_id, "espresso_use"):
        return
    async with db_lock:
        async with _db_pool.acquire() as conn:
            if espresso_type == "espresso":
                row = await conn.fetchrow(
                    "SELECT espresso_count FROM users WHERE user_id = $1", user_id
                )
                if not row or row['espresso_count'] <= 0:
                    await interaction.followup.send(
                        "❌ أنت لا تملك إسبريسو عادي!\n❌ You don't have regular Espresso!",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id = $1",
                    user_id,
                )
                expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=2)
                effect_type = "espresso"
            else:
                row = await conn.fetchrow(
                    "SELECT espresso_pro_count FROM users WHERE user_id = $1", user_id
                )
                if not row or row['espresso_pro_count'] <= 0:
                    await interaction.followup.send(
                        "❌ أنت لا تملك إسبريسو برو!\n❌ You don't have Espresso Pro!",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET espresso_pro_count = espresso_pro_count - 1 WHERE user_id = $1",
                    user_id,
                )
                expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
                effect_type = "espresso_pro"
            await conn.execute(
                """
                INSERT INTO active_effects (user_id, guild_id, effect_type, expire_time)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (user_id, effect_type) DO UPDATE SET expire_time = EXCLUDED.expire_time
                """,
                user_id, guild_id, effect_type, expire_dt,
            )

    # Only record the cooldown after the item was actually consumed/effect applied.
    await consume_item_cooldown(user_id, "espresso_use")

    try:
        guild = interaction.guild or BOT.get_guild(guild_id)
        if guild:
            role = discord.utils.get(guild.roles, name="Active Barista")
            if not role:
                role = await guild.create_role(name="Active Barista", color=COLOR_BROWN)
            member = guild.get_member(user_id)
            if member:
                await member.add_roles(role)
    except Exception as exc:
        print(f"[Espresso] Failed to apply Barista role: {exc}")

    await async_log_action(user_id, "USE_ESPRESSO", f"Used {espresso_type}")
    if espresso_type == "espresso":
        await interaction.followup.send(
            "☕ شربت كوب إسبريسو! حصلت على مضاعف X2 لمدة ساعتين.\n"
            "☕ You drank an Espresso Shot! X2 Multiplier for 2 hours.",
            ephemeral=True,
        )
    else:
        await interaction.followup.send(
            "☕ شربت إسبريسو برو! حصلت على مضاعف X3 لمدة ساعة واحدة.\n"
            "☕ You drank Espresso Pro! X3 Multiplier for 1 hour.",
            ephemeral=True,
        )


async def use_ticket_logic(interaction):
    if not await ensure_user_registered(interaction):
        return
    shop_ban_reason = await async_is_shop_banned(interaction.user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    # Central, admin-configurable cooldown — checked before the ticket is consumed.
    if not await check_item_cooldown(interaction, interaction.user.id, "lucky_ticket"):
        return
    win_percent = await async_get_config_int('lottery_win_percent') or 50
    if win_percent < 0 or win_percent > 100:
        win_percent = 50
    WIN_GIF = 'Lottery/win spin.gif'
    LOSE_GIF = 'Lottery/lose spin.gif'

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT ticket_count FROM users WHERE user_id = $1", interaction.user.id
            )
            if not row or row['ticket_count'] <= 0:
                await interaction.followup.send(
                    "❌ أنت لا تملك تذكرة!\n❌ You don't own a ticket!", ephemeral=True
                )
                return
            await conn.execute(
                "UPDATE users SET ticket_count = ticket_count - 1 WHERE user_id = $1",
                interaction.user.id,
            )
            win = (random.randint(1, 100) <= win_percent)
            if win:
                await conn.execute(
                    "UPDATE users SET balance = balance + 850 WHERE user_id = $1",
                    interaction.user.id,
                )

    # Recorded only after the ticket was successfully consumed.
    await consume_item_cooldown(interaction.user.id, "lucky_ticket")

    first_embed = discord.Embed(
        title="🎰 تدور العجلة... / Spinning the wheel...",
        description="جاري السحب... ستظهر النتيجة خلال لحظات.\nGood luck! The result will appear in a few seconds.",
        color=discord.Color.gold(),
    )
    file = discord.File(WIN_GIF if win else LOSE_GIF, filename="spin.gif")
    first_embed.set_image(url="attachment://spin.gif")
    spin_msg = await interaction.followup.send(embed=first_embed, file=file, ephemeral=True)
    await asyncio.sleep(9)

    if win:
        await async_log_action(interaction.user.id, "LOTTERY_WIN", "فاز في السحب الفوري وحصل على 850 BLZ")
        result_embed = discord.Embed(
            title="🎉 جاكبوت! لقد ربحت 850 BLZ! / JACKPOT! You won 850 BLZ!",
            description="🎰 مبروك! فزت في السحب الفوري وتضاعفت تذكرتك إلى **850 BLZ**!\n"
                        "🎰 Congratulations! You won the instant draw and received **850 BLZ**!",
            color=discord.Color.green(),
        )
    else:
        await async_log_action(interaction.user.id, "LOTTERY_LOSE", "خسر في السحب الفوري")
        result_embed = discord.Embed(
            title="💸 لا حظ هذه المرة / No luck this time",
            description="🎰 للأسف خسرت السحب الفوري وذهبت الـ 500 BLZ أدراج الرياح!\n"
                        "🎰 Unfortunately you lost the instant draw and the 500 BLZ is gone!",
            color=discord.Color.red(),
        )

    result_msg = await interaction.followup.send(embed=result_embed, ephemeral=True)
    await safe_delete_message(spin_msg)

    async def _delete_result():
        await asyncio.sleep(5)
        await safe_delete_message(result_msg)

    asyncio.create_task(_delete_result())


# ==========================================
# Lucky Arrow + Arrow Reflect
# ==========================================

async def send_arrow_reflect_notifications(attacker, reflector, steal_amount: int):
    try:
        atk_embed = discord.Embed(
            title="🪞 انعكس سهمك! / Your Arrow Was Reflected!",
            description=(
                f"{reflector.mention} كان محمياً بـ 🪞 Arrow Reflect!\n"
                f"انعكس سهمك عليك وتم خصم **{steal_amount} {COIN_EMOJI}** منك.\n\n"
                f"{reflector.mention} was protected by 🪞 Arrow Reflect!\n"
                f"Your arrow bounced back and cost you **{steal_amount} {COIN_EMOJI}**."
            ),
            color=discord.Color.purple(),
        )
        atk_embed.set_author(name=reflector.name, icon_url=getattr(reflector.display_avatar, 'url', None) or None)
        atk_embed.set_footer(text="🪞 Arrow Reflect")
        await attacker.send(embed=atk_embed)
    except discord.Forbidden:
        pass
    except Exception as exc:
        print(f"[ArrowReflect] Attacker DM failed for {getattr(attacker, 'id', '?')}: {exc}")

    try:
        tgt_embed = discord.Embed(
            title="🪞 انعكس السهم! / Arrow Reflected!",
            description=(
                f"درعك 🪞 Arrow Reflect صد سهم {attacker.mention}!\n"
                f"انعكس السهم على المهاجم وحصلت على **{steal_amount} {COIN_EMOJI}**.\n\n"
                f"Your 🪞 Arrow Reflect blocked {attacker.mention}'s arrow!\n"
                f"The arrow bounced back and you gained **{steal_amount} {COIN_EMOJI}**."
            ),
            color=discord.Color.purple(),
        )
        tgt_embed.set_author(name=attacker.name, icon_url=getattr(attacker.display_avatar, 'url', None) or None)
        tgt_embed.set_footer(text="🪞 Arrow Reflect")
        await reflector.send(embed=tgt_embed)
    except discord.Forbidden:
        pass
    except Exception as exc:
        print(f"[ArrowReflect] Target DM failed for {getattr(reflector, 'id', '?')}: {exc}")


def _lucky_arrow_amount(target_balance: int) -> int:
    """Return a steal amount in [500, 1000] capped at balance, or 0 if balance < 500."""
    if target_balance < 500:
        return 0
    return random.randint(500, min(1000, target_balance))


async def use_lucky_arrow(interaction: discord.Interaction, target: discord.Member):
    user = interaction.user
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        msg = f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return
    if target.id == user.id:
        msg = "❌ لا يمكنك استهداف نفسك!\n❌ You cannot target yourself!"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return

    econ_ban_user = await async_is_economy_banned(user.id)
    if econ_ban_user:
        msg = f"❌ محظور اقتصادياً: {econ_ban_user}\n❌ Economy banned: {econ_ban_user}"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return

    # Central, admin-configurable cooldown — checked before any item/balance change.
    if not await check_item_cooldown(interaction, user.id, "lucky_arrow"):
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", target.id
            )
            target_bal = row['balance'] if row else 0
            if target_bal < 500:
                msg = (
                    f"❌ {target.mention} لديه رصيد أقل من 500 {COIN_EMOJI} ({target_bal})! لا يمكن استهدافه.\n"
                    f"❌ {target.mention} has less than 500 {COIN_EMOJI} ({target_bal})! Cannot target."
                )
                if not interaction.response.is_done():
                    await interaction.response.send_message(msg, ephemeral=True)
                else:
                    await interaction.followup.send(msg, ephemeral=True)
                return
            row = await conn.fetchrow(
                "SELECT lucky_arrow_count FROM users WHERE user_id = $1", user.id
            )
            if not row or row['lucky_arrow_count'] <= 0:
                msg = "❌ ليس لديك أسهم حظ!\n❌ You don't have Lucky Arrows!"
                if not interaction.response.is_done():
                    await interaction.response.send_message(msg, ephemeral=True)
                else:
                    await interaction.followup.send(msg, ephemeral=True)
                return
            reflect_row = await conn.fetchrow(
                "SELECT arrow_reflect_count FROM users WHERE user_id = $1",
                target.id,
            )
            if reflect_row and reflect_row['arrow_reflect_count'] and reflect_row['arrow_reflect_count'] > 0:
                await conn.execute(
                    "UPDATE users SET arrow_reflect_count = arrow_reflect_count - 1 WHERE user_id = $1",
                    target.id,
                )
                await conn.execute(
                    "UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id = $1",
                    user.id,
                )
                atk_row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user.id
                )
                atk_bal = atk_row['balance'] if atk_row else 0
                steal_amount = _lucky_arrow_amount(atk_bal)
                if steal_amount > 0:
                    await conn.execute(
                        "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                        steal_amount, user.id,
                    )
                    await conn.execute(
                        "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                        steal_amount, target.id,
                    )
                await conn.execute(
                    "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                    user.id,
                )
                await conn.execute(
                    "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                    target.id,
                )

                await async_log_action(
                    user.id, "ARROW_REFLECT_HIT",
                    f"arrow reflected by {target.name}, lost {steal_amount} BLZ"
                )
                await async_log_action(
                    target.id, "ARROW_REFLECT_BLOCK",
                    f"blocked arrow from {user.name}, gained {steal_amount} BLZ"
                )

                embed = discord.Embed(
                    title="🪞 انعكس السهم! / Arrow Reflected!",
                    description=(
                        f"{target.mention} كان محمياً بـ 🪞 Arrow Reflect!\n"
                        f"انعكس سهم {user.mention} عليه وخصم منه **{steal_amount} {COIN_EMOJI}**.\n\n"
                        f"{target.mention} was protected by 🪞 Arrow Reflect!\n"
                        f"The arrow bounced back and cost {user.mention} **{steal_amount} {COIN_EMOJI}**."
                    ),
                    color=discord.Color.purple(),
                )
                if not interaction.response.is_done():
                    await interaction.response.send_message(embed=embed)
                else:
                    await interaction.followup.send(embed=embed, ephemeral=False)

                await send_arrow_reflect_notifications(user, target, steal_amount)
                await record_member_activity(user.id, "action")
                await consume_item_cooldown(user.id, "lucky_arrow")
                return

            steal_amount = _lucky_arrow_amount(target_bal)
            await conn.execute(
                "UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id = $1",
                user.id,
            )
            await conn.execute(
                "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                steal_amount, target.id,
            )
            await conn.execute(
                "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                steal_amount, user.id,
            )
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                user.id,
            )
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                target.id,
            )

    await async_log_action(user.id, "LUCKY_ARROW", f"استخدم سهم حظ على {target.name} وسحب {steal_amount} BLZ")
    await async_log_action(target.id, "LUCKY_ARROW_VICTIM", f"تم استهدافه بسهم حظ من {user.name} وخصم {steal_amount} BLZ")

    embed = discord.Embed(
        title=f"{EMOJI_TARGET} سهم الحظ! / Lucky Arrow!",
        description=(
            f"{user.mention} استخدم سهم الحظ على {target.mention} وسحب **{steal_amount} {COIN_EMOJI}**!\n"
            f"{user.mention} used Lucky Arrow on {target.mention} and stole **{steal_amount} {COIN_EMOJI}**!"
        ),
        color=discord.Color.gold(),
    )
    if not interaction.response.is_done():
        msg = await interaction.response.send_message(embed=embed)
    else:
        msg = await interaction.followup.send(embed=embed, ephemeral=False)

    dm_embed = discord.Embed(title="🎯 سهم الحظ! / Lucky Arrow!", color=discord.Color.gold())
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل / User", value=user.mention, inline=True)
    dm_embed.add_field(name="💰 المبلغ المسحوب / Stolen Amount", value=f"{steal_amount} {COIN_EMOJI}", inline=True)
    dm_embed.set_footer(text=f"تم استهدافك بواسطة {user.name} / Targeted by {user.name}")
    try:
        await target.send(embed=dm_embed)
    except Exception as exc:
        print(f"[LuckyArrow] DM to target failed: {exc}")
    await record_member_activity(user.id, "action")

    await consume_item_cooldown(user.id, "lucky_arrow")


@BOT.tree.command(name="arrow", description="استخدم سهم الحظ على عضو آخر / Use a lucky arrow on another member")
@app_commands.describe(target="العضو المستهدف / Target member")
async def slash_arrow(interaction: discord.Interaction, target: discord.Member):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=False)
    await use_lucky_arrow(interaction, target)


@BOT.command(name="arrow")
@commands.guild_only()
async def text_arrow(ctx, target: discord.Member):
    user = ctx.author
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await ctx.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        return
    if target.id == user.id:
        await ctx.send("❌ لا يمكنك استهداف نفسك!\n❌ You cannot target yourself!")
        return
    if not await user_exists(user.id):
        await ctx.send(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await ctx.send(f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}")
        return

    # Central, admin-configurable cooldown — checked before any item/balance change.
    if not await check_item_cooldown(ctx.send, user.id, "lucky_arrow"):
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow("SELECT balance FROM users WHERE user_id = $1", target.id)
            target_bal = row['balance'] if row else 0
            if target_bal < 500:
                await ctx.send(
                    f"❌ {target.mention} لديه رصيد أقل من 500 {COIN_EMOJI} ({target_bal})! لا يمكن استهدافه.\n"
                    f"❌ {target.mention} has less than 500 {COIN_EMOJI} ({target_bal})! Cannot target."
                )
                return
            row = await conn.fetchrow(
                "SELECT lucky_arrow_count FROM users WHERE user_id = $1", user.id
            )
            if not row or row['lucky_arrow_count'] <= 0:
                await ctx.send("❌ ليس لديك أسهم حظ!\n❌ You don't have Lucky Arrows!")
                return
            reflect_row = await conn.fetchrow(
                "SELECT arrow_reflect_count FROM users WHERE user_id = $1", target.id
            )
            if reflect_row and reflect_row['arrow_reflect_count'] and reflect_row['arrow_reflect_count'] > 0:
                await conn.execute(
                    "UPDATE users SET arrow_reflect_count = arrow_reflect_count - 1 WHERE user_id = $1",
                    target.id,
                )
                await conn.execute(
                    "UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id = $1",
                    user.id,
                )
                atk_row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user.id
                )
                atk_bal = atk_row['balance'] if atk_row else 0
                steal_amount = _lucky_arrow_amount(atk_bal)
                if steal_amount > 0:
                    await conn.execute(
                        "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                        steal_amount, user.id,
                    )
                    await conn.execute(
                        "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                        steal_amount, target.id,
                    )
                await async_log_action(
                    user.id, "ARROW_REFLECT_HIT",
                    f"arrow reflected by {target.name}, lost {steal_amount} BLZ"
                )
                embed = discord.Embed(
                    title="🪞 انعكس السهم! / Arrow Reflected!",
                    description=(
                        f"{target.mention} كان محمياً بـ 🪞 Arrow Reflect!\n"
                        f"انعكس سهم {user.mention} عليه وخصم منه **{steal_amount} {COIN_EMOJI}**.\n\n"
                        f"{target.mention} was protected by 🪞 Arrow Reflect!\n"
                        f"The arrow bounced back and cost {user.mention} **{steal_amount} {COIN_EMOJI}**."
                    ),
                    color=discord.Color.purple(),
                )
                await ctx.send(embed=embed)
                await send_arrow_reflect_notifications(user, target, steal_amount)
                await record_member_activity(user.id, "action")
                await consume_item_cooldown(user.id, "lucky_arrow")
                return

            steal_amount = _lucky_arrow_amount(target_bal)
            await conn.execute(
                "UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id = $1",
                user.id,
            )
            await conn.execute(
                "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                steal_amount, target.id,
            )
            await conn.execute(
                "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                steal_amount, user.id,
            )
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                user.id,
            )
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                target.id,
            )

    await async_log_action(user.id, "LUCKY_ARROW", f"استخدم سهم حظ على {target.name} وسحب {steal_amount} BLZ")
    await async_log_action(target.id, "LUCKY_ARROW_VICTIM", f"تم استهدافه بسهم حظ من {user.name} وخصم {steal_amount} BLZ")

    embed = discord.Embed(
        title=f"{EMOJI_TARGET} سهم الحظ! / Lucky Arrow!",
        description=(
            f"{user.mention} استخدم سهم الحظ على {target.mention} وسحب **{steal_amount} {COIN_EMOJI}**!\n"
            f"{user.mention} used Lucky Arrow on {target.mention} and stole **{steal_amount} {COIN_EMOJI}**!"
        ),
        color=discord.Color.gold(),
    )
    msg = await ctx.send(embed=embed)

    dm_embed = discord.Embed(title="🎯 سهم الحظ! / Lucky Arrow!", color=discord.Color.gold())
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل / User", value=user.mention, inline=True)
    dm_embed.add_field(name="💰 المبلغ المسحوب / Stolen Amount", value=f"{steal_amount} {COIN_EMOJI}", inline=True)
    dm_embed.set_footer(text=f"تم استهدافك بواسطة {user.name} / Targeted by {user.name}")
    try:
        await target.send(embed=dm_embed)
    except Exception as exc:
        print(f"[LuckyArrow] DM to target failed: {exc}")
    await record_member_activity(user.id, "action")

    await consume_item_cooldown(user.id, "lucky_arrow")


# ==========================================
# Time Freeze
# ==========================================

_time_freeze_cache = {}
_time_freeze_cache_time = {}


async def is_time_frozen_async(user_id):
    now = time.time()
    if user_id in _time_freeze_cache:
        if now - _time_freeze_cache_time.get(user_id, 0) < 10:
            return _time_freeze_cache[user_id]
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT expire_time FROM active_effects WHERE user_id = $1 AND effect_type = 'frozen'",
            user_id,
        )
        frozen = False
        if row:
            expire = row['expire_time']
            if datetime.now(timezone.utc).replace(tzinfo=None) < expire:
                frozen = True
    _time_freeze_cache[user_id] = frozen
    _time_freeze_cache_time[user_id] = now
    return frozen


async def apply_time_freeze(interaction: discord.Interaction, target: discord.Member):
    user = interaction.user
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        msg = f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return
    if target.id == user.id:
        msg = "❌ لا يمكنك تجميد نفسك!\n❌ You cannot freeze yourself!"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return
    if not await ensure_user_registered(interaction):
        return

    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        msg = f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}"
        if not interaction.response.is_done():
            await interaction.response.send_message(msg, ephemeral=True)
        else:
            await interaction.followup.send(msg, ephemeral=True)
        return

    # Central, admin-configurable cooldown — checked before the item is consumed.
    if not await check_item_cooldown(interaction, user.id, "time_freeze"):
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT time_freeze_count FROM users WHERE user_id = $1", user.id
            )
            if not row or row['time_freeze_count'] <= 0:
                msg = "❌ ليس لديك Time Freeze!\n❌ You don't have Time Freeze!"
                if not interaction.response.is_done():
                    await interaction.response.send_message(msg, ephemeral=True)
                else:
                    await interaction.followup.send(msg, ephemeral=True)
                return
            if await is_time_frozen_async(target.id):
                msg = f"❌ {target.mention} مجمد بالفعل!\n❌ {target.mention} is already frozen!"
                if not interaction.response.is_done():
                    await interaction.response.send_message(msg, ephemeral=True)
                else:
                    await interaction.followup.send(msg, ephemeral=True)
                return
            await conn.execute(
                "UPDATE users SET time_freeze_count = time_freeze_count - 1 WHERE user_id = $1",
                user.id,
            )
            expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=60)
            await conn.execute(
                """
                INSERT INTO active_effects (user_id, guild_id, effect_type, expire_time)
                VALUES ($1, $2, 'frozen', $3)
                ON CONFLICT (user_id, effect_type) DO UPDATE SET expire_time = EXCLUDED.expire_time
                """,
                target.id, interaction.guild.id, expire_dt,
            )

    # Recorded only after the freeze item was successfully consumed.
    await consume_item_cooldown(user.id, "time_freeze")
    _time_freeze_cache[target.id] = True
    _time_freeze_cache_time[target.id] = time.time()
    await async_log_action(user.id, "TIME_FREEZE", f"جمد {target.name} لمدة ساعة واحدة")

    embed = discord.Embed(
        title=f"{EMOJI_CLOCK} تم تجميد الوقت! / Time Frozen!",
        description=(
            f"{user.mention} جمد {target.mention} لمدة ساعة واحدة! لن يكسب أي عملات خلال هذه الفترة.\n"
            f"{user.mention} froze {target.mention} for 1 hour! They won't earn any coins during this period."
        ),
        color=discord.Color.purple(),
    )
    if not interaction.response.is_done():
        msg = await interaction.response.send_message(embed=embed)
    else:
        msg = await interaction.followup.send(embed=embed, ephemeral=False)

    dm_embed = discord.Embed(title="⏳ تم تجميد الوقت! / Time Frozen!", color=discord.Color.purple())
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل / User", value=user.mention, inline=True)
    dm_embed.add_field(name="⏱️ المدة / Duration", value="ساعة واحدة / 1 hour", inline=True)
    dm_embed.set_footer(text=f"تم تجميدك بواسطة {user.name} / Frozen by {user.name}")
    try:
        await target.send(embed=dm_embed)
    except Exception as exc:
        print(f"[TimeFreeze] DM to target failed: {exc}")
    await record_member_activity(user.id, "action")


@BOT.tree.command(
    name="freeze",
    description="جمد عضو لمدة ساعة واحدة (يمنع كسب العملات) / Freeze a member for 1 hour (prevents earning)",
)
@app_commands.describe(target="العضو المستهدف / Target member")
async def slash_freeze(interaction: discord.Interaction, target: discord.Member):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=False)
    await apply_time_freeze(interaction, target)


@BOT.command(name="freeze")
@commands.guild_only()
async def text_freeze(ctx, target: discord.Member):
    user = ctx.author
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await ctx.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        return
    if target.id == user.id:
        await ctx.send("❌ لا يمكنك تجميد نفسك!\n❌ You cannot freeze yourself!")
        return
    if not await user_exists(user.id):
        await ctx.send(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await ctx.send(f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}")
        return

    # Central, admin-configurable cooldown — checked before the item is consumed.
    if not await check_item_cooldown(ctx.send, user.id, "time_freeze"):
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT time_freeze_count FROM users WHERE user_id = $1", user.id
            )
            if not row or row['time_freeze_count'] <= 0:
                await ctx.send("❌ ليس لديك Time Freeze!\n❌ You don't have Time Freeze!")
                return
            if await is_time_frozen_async(target.id):
                await ctx.send(f"❌ {target.mention} مجمد بالفعل!\n❌ {target.mention} is already frozen!")
                return
            await conn.execute(
                "UPDATE users SET time_freeze_count = time_freeze_count - 1 WHERE user_id = $1",
                user.id,
            )
            expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=60)
            await conn.execute(
                """
                INSERT INTO active_effects (user_id, guild_id, effect_type, expire_time)
                VALUES ($1, $2, 'frozen', $3)
                ON CONFLICT (user_id, effect_type) DO UPDATE SET expire_time = EXCLUDED.expire_time
                """,
                target.id, ctx.guild.id, expire_dt,
            )

    # Recorded only after the freeze item was successfully consumed.
    await consume_item_cooldown(user.id, "time_freeze")
    _time_freeze_cache[target.id] = True
    _time_freeze_cache_time[target.id] = time.time()
    await async_log_action(user.id, "TIME_FREEZE", f"جمد {target.name} لمدة ساعة واحدة")

    embed = discord.Embed(
        title=f"{EMOJI_CLOCK} تم تجميد الوقت! / Time Frozen!",
        description=(
            f"{user.mention} جمد {target.mention} لمدة ساعة واحدة! لن يكسب أي عملات خلال هذه الفترة.\n"
            f"{user.mention} froze {target.mention} for 1 hour! They won't earn any coins during this period."
        ),
        color=discord.Color.purple(),
    )
    msg = await ctx.send(embed=embed)

    dm_embed = discord.Embed(title="⏳ تم تجميد الوقت! / Time Frozen!", color=discord.Color.purple())
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل / User", value=user.mention, inline=True)
    dm_embed.add_field(name="⏱️ المدة / Duration", value="ساعة واحدة / 1 hour", inline=True)
    dm_embed.set_footer(text=f"تم تجميدك بواسطة {user.name} / Frozen by {user.name}")
    try:
        await target.send(embed=dm_embed)
    except Exception as exc:
        print(f"[TimeFreeze] DM to target failed: {exc}")
    await record_member_activity(user.id, "action")


# ==========================================
# Gift Shield
# ==========================================

async def gift_shield(interaction: discord.Interaction, target: discord.Member, shield_type: str = "normal"):
    user = interaction.user
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    if target.id == user.id:
        await interaction.followup.send("❌ لا يمكنك إهداء نفسك!\n❌ You cannot gift yourself!", ephemeral=True)
        return
    if not await ensure_user_registered(interaction):
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return

    # Central, admin-configurable cooldown — checked before the shield is transferred.
    if not await check_item_cooldown(interaction, user.id, "shield_use"):
        return

    if shield_type == "advanced":
        col = "advanced_shield_count"
        display = "درع متطور / Advanced Shield"
    else:
        col = "shield_count"
        display = "درع / Shield"

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(f"SELECT {col} FROM users WHERE user_id = $1", user.id)
            if not row or row[col] <= 0:
                await interaction.followup.send(
                    f"❌ ليس لديك {display} لإهدائها!\n❌ You don't have {display} to gift!",
                    ephemeral=True,
                )
                return
            await conn.execute(f"UPDATE users SET {col} = {col} - 1 WHERE user_id = $1", user.id)
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                target.id,
            )
            await conn.execute(f"UPDATE users SET {col} = {col} + 1 WHERE user_id = $1", target.id)

    # Recorded only after the shield was actually transferred.
    await consume_item_cooldown(user.id, "shield_use")
    await async_log_action(user.id, "GIFT_SHIELD", f"أهدى {display} إلى {target.name}")
    await record_member_activity(user.id, "action")
    embed = discord.Embed(
        title="🎁 إهداء درع! / Shield Gift!",
        description=(
            f"{user.mention} أهدى {display} إلى {target.mention}!\n"
            f"{user.mention} gifted {display} to {target.mention}!"
        ),
        color=discord.Color.green(),
    )
    await interaction.followup.send(embed=embed)


@BOT.tree.command(name="gift-shield", description="أهدي درعاً لعضو آخر / Gift a shield to another member")
@app_commands.describe(
    target="العضو المستلم / Recipient",
    shield_type="نوع الدرع (normal/advanced) / Shield type",
)
@app_commands.choices(shield_type=[
    app_commands.Choice(name="Normal Shield", value="normal"),
    app_commands.Choice(name="Advanced Shield", value="advanced"),
])
async def slash_gift_shield(interaction: discord.Interaction, target: discord.Member,
                            shield_type: app_commands.Choice[str] = None):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=False)
    shield_type_value = shield_type.value if shield_type else "normal"
    await gift_shield(interaction, target, shield_type_value)


@BOT.command(name="gift-shield")
@commands.guild_only()
async def text_gift_shield(ctx, target: discord.Member, shield_type: str = "normal"):
    user = ctx.author
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await ctx.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        return
    if target.id == user.id:
        await ctx.send("❌ لا يمكنك إهداء نفسك!\n❌ You cannot gift yourself!")
        return
    if not await user_exists(user.id):
        await ctx.send(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await ctx.send(f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}")
        return

    # Central, admin-configurable cooldown — checked before the shield is transferred.
    if not await check_item_cooldown(ctx.send, user.id, "shield_use"):
        return

    if shield_type == "advanced":
        col = "advanced_shield_count"
        display = "درع متطور / Advanced Shield"
    else:
        col = "shield_count"
        display = "درع / Shield"

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(f"SELECT {col} FROM users WHERE user_id = $1", user.id)
            if not row or row[col] <= 0:
                await ctx.send(f"❌ ليس لديك {display} لإهدائها!\n❌ You don't have {display} to gift!")
                return
            await conn.execute(f"UPDATE users SET {col} = {col} - 1 WHERE user_id = $1", user.id)
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                target.id,
            )
            await conn.execute(f"UPDATE users SET {col} = {col} + 1 WHERE user_id = $1", target.id)

    # Recorded only after the shield was actually transferred.
    await consume_item_cooldown(user.id, "shield_use")
    await async_log_action(user.id, "GIFT_SHIELD", f"أهدى {display} إلى {target.name}")
    await record_member_activity(user.id, "action")
    embed = discord.Embed(
        title="🎁 إهداء درع! / Shield Gift!",
        description=(
            f"{user.mention} أهدى {display} إلى {target.mention}!\n"
            f"{user.mention} gifted {display} to {target.mention}!"
        ),
        color=discord.Color.green(),
    )
    await ctx.send(embed=embed)


# ==========================================
# Kamikaze Extra Use purchase
# ==========================================

@BOT.tree.command(name="buy-kamikaze", description="شراء استخدام إضافي لرتبة المفجّر / Buy extra Kamikaze uses")
@app_commands.describe(quantity="عدد الاستخدامات (الحد الأقصى 3) / Number of uses (max 3)")
async def slash_buy_kamikaze(interaction: discord.Interaction, quantity: int = 1):
    await interaction.response.defer(ephemeral=True)
    if not await ensure_user_registered(interaction):
        return
    shop_ban_reason = await async_is_shop_banned(interaction.user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    if quantity < 1 or quantity > 3:
        await interaction.followup.send(
            "❌ الكمية يجب أن تكون بين 1 و 3!\n❌ Quantity must be between 1 and 3!", ephemeral=True
        )
        return
    price = 2000 * quantity
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
        )
        bal = row['balance'] if row else 1000
        if bal < price:
            await interaction.followup.send(
                f"❌ رصيدك غير كافٍ! تحتاج {price} {COIN_EMOJI}.\n"
                f"❌ Insufficient balance! Need {price} {COIN_EMOJI}.",
                ephemeral=True,
            )
            return
        await conn.execute(
            "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
            price, interaction.user.id,
        )
        await conn.execute(
            "UPDATE users SET kamikaze_uses = kamikaze_uses + $1 WHERE user_id = $2",
            quantity, interaction.user.id,
        )
    role = interaction.guild.get_role(ROLE_KAMIKAZE_ID)
    if role:
        try:
            await interaction.user.add_roles(role)
        except Exception as exc:
            print(f"[Kamikaze] add_roles failed: {exc}")
    await async_log_action(interaction.user.id, "BUY_KAMIKAZE", f"اشترى {quantity} استخدام Kamikaze")
    await interaction.followup.send(
        f"✅ تم شراء {quantity} استخدام Kamikaze مقابل {price} {COIN_EMOJI}!\n"
        f"✅ Bought {quantity} Kamikaze use(s) for {price} {COIN_EMOJI}!",
        ephemeral=True,
    )


# ==========================================
# Info Explanation View — BILINGUAL
# ==========================================

class InfoExplanationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="العربية", style=discord.ButtonStyle.primary, emoji="🇸🇦")
    async def explanation_ar(self, interaction: discord.Interaction, button: discord.ui.Button):
        info_ar = await get_config_str('info_text_ar')
        embed = discord.Embed(
            title="",
            description=info_ar if info_ar else "⚠️ لم يتم تعيين النص بعد.\n⚠️ Text not set yet.",
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        try:
            await safe_delete_message(interaction.message)
        except Exception:
            pass
        msg = await interaction.original_response()
        if msg:
            async def delete_info():
                await asyncio.sleep(180)
                await safe_delete_message(msg)
            asyncio.create_task(delete_info())

    @discord.ui.button(label="English", style=discord.ButtonStyle.secondary, emoji="🇺🇸")
    async def explanation_en(self, interaction: discord.Interaction, button: discord.ui.Button):
        info_en = await get_config_str('info_text_en')
        embed = discord.Embed(
            title="",
            description=info_en if info_en else "⚠️ لم يتم تعيين النص بعد.\n⚠️ Text not set yet.",
            color=discord.Color.blue(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        try:
            await safe_delete_message(interaction.message)
        except Exception:
            pass
        msg = await interaction.original_response()
        if msg:
            async def delete_info():
                await asyncio.sleep(180)
                await safe_delete_message(msg)
            asyncio.create_task(delete_info())


# ==========================================
# Trade System
# ==========================================

_pending_trades = {}
_trade_locks = {}


def get_trade_lock(trade_id):
    if trade_id not in _trade_locks:
        _trade_locks[trade_id] = asyncio.Lock()
    return _trade_locks[trade_id]


async def initiate_trade(interaction: discord.Interaction, target: discord.Member,
                         requested_item: str, quantity: int, offer: str):
    shop_ban_reason = await async_is_shop_banned(interaction.user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    if target.id == interaction.user.id:
        await interaction.followup.send(
            "❌ لا يمكنك التداول مع نفسك!\n❌ You cannot trade with yourself!", ephemeral=True
        )
        return
    if not await ensure_user_registered(interaction):
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return

    req_col = resolve_trade_column(requested_item)
    if not req_col:
        await interaction.followup.send(
            "❌ الأيتم المطلوب غير صحيح! استخدم: flash, shield, espresso, ticket, ghost, "
            "lucky_arrow, time_freeze, advanced_shield, espresso_basic, espresso_pro, arrow_reflect\n"
            "❌ Requested item is invalid! Use: flash, shield, espresso, ticket, ghost, "
            "lucky_arrow, time_freeze, advanced_shield, espresso_basic, espresso_pro, arrow_reflect",
            ephemeral=True,
        )
        return

    offer_items = {}
    offer_currency = 0
    import re
    currency_match = re.match(r'^\s*(\d+)\s*BLZ\s*$', offer, re.IGNORECASE)
    if currency_match:
        offer_currency = int(currency_match.group(1))
        if offer_currency <= 0:
            await interaction.followup.send(
                "❌ المبلغ يجب أن يكون موجباً!\n❌ Amount must be positive!", ephemeral=True
            )
            return
    else:
        parts = [p.strip() for p in offer.split('+') if p.strip()]
        for part in parts:
            m = re.match(r'^\s*(\d+)\s*([a-zA-Z_ ]+)\s*$', part)
            if not m:
                await interaction.followup.send(
                    f"❌ صيغة العرض غير صحيحة: `{part}`. استخدم مثلاً: 500 BLZ أو 5 espresso أو 2 flash + 3 shield\n"
                    f"❌ Invalid offer format: `{part}`. Example: 500 BLZ or 5 espresso or 2 flash + 3 shield",
                    ephemeral=True,
                )
                return
            qty = int(m.group(1))
            item_name = m.group(2).strip().lower()
            col = resolve_trade_column(item_name)
            if not col:
                await interaction.followup.send(
                    f"❌ الأيتم `{item_name}` غير صحيح!\n❌ Item `{item_name}` is invalid!",
                    ephemeral=True,
                )
                return
            if col in ['smuggle_role', 'kamikaze_role', 'joker_role']:
                await interaction.followup.send(
                    "❌ لا يمكن تداول الرتب!\n❌ Roles cannot be traded!", ephemeral=True
                )
                return
            offer_items[col] = offer_items.get(col, 0) + qty

    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
        )
        sender_balance = row['balance'] if row else 1000
        for col, qty in offer_items.items():
            row = await conn.fetchrow(f"SELECT {col} FROM users WHERE user_id = $1", interaction.user.id)
            have = row[col] if row else 0
            if not row or have < qty:
                await interaction.followup.send(
                    f"❌ ليس لديك كمية كافية من `{col}` (تحتاج {qty}, لديك {have})\n"
                    f"❌ You don't have enough `{col}` (need {qty}, have {have})",
                    ephemeral=True,
                )
                return
        if offer_currency > sender_balance:
            await interaction.followup.send(
                f"❌ رصيدك غير كافٍ! تحتاج {offer_currency} {COIN_EMOJI}, لديك {sender_balance} {COIN_EMOJI}\n"
                f"❌ Insufficient balance! Need {offer_currency} {COIN_EMOJI}, have {sender_balance} {COIN_EMOJI}",
                ephemeral=True,
            )
            return
        row = await conn.fetchrow(f"SELECT {req_col} FROM users WHERE user_id = $1", target.id)
        have_target = row[req_col] if row else 0
        if not row or have_target < quantity:
            await interaction.followup.send(
                f"❌ {target.mention} لا يملك كمية كافية من `{requested_item}` (لديه {have_target})\n"
                f"❌ {target.mention} doesn't have enough `{requested_item}` (has {have_target})",
                ephemeral=True,
            )
            return

    trade_id = secrets.token_urlsafe(8)
    _pending_trades[trade_id] = {
        'sender_id': interaction.user.id,
        'receiver_id': target.id,
        'guild_id': interaction.guild.id,
        'channel_id': interaction.channel.id,
        'requested_col': req_col,
        'requested_qty': quantity,
        'offer_items': offer_items,
        'offer_currency': offer_currency,
        'timestamp': datetime.now(timezone.utc),
        'reported': False,
    }

    embed = discord.Embed(
        title="🤝 طلب تداول جديد / New Trade Request",
        description=(
            f"📩 **من / From:** {interaction.user.mention}\n"
            f"**يريد منك / Wants from you:** {requested_item} x {quantity}\n"
            f"**يعرض / Offers:** {offer}"
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_footer(
        text=f"Trade ID: {trade_id} | هذا الطلب مفتوح حتى يتم الرد / This request is open until replied"
    )
    view = TradeResponseView(trade_id, "ar")
    file = None
    try:
        file = discord.File("Trade/Trade Request.png", filename="trade_request.png")
        embed.set_image(url="attachment://trade_request.png")
    except Exception:
        pass

    dm_sent = await send_temporary_dm(target, embed=embed, view=view, duration=None, file=file)
    if dm_sent:
        await async_log_action(
            interaction.user.id, "TRADE_REQUEST",
            f"طلب تداول: يريد {quantity}x {requested_item} من {target.name} ويعرض {offer}",
        )
        await interaction.followup.send(
            "✅ تم إرسال طلب التداول إلى الخاص الخاص بالعضو بنجاح!\n"
            "✅ Trade request successfully dispatched to target user's DMs!",
            ephemeral=True,
        )
    else:
        await interaction.followup.send(
            "❌ فشل إرسال رسالة خاصة للعضو!\n❌ Failed to send DM to the member!", ephemeral=True
        )
        _pending_trades.pop(trade_id, None)
        _trade_locks.pop(trade_id, None)


class TradeModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="طلب تداول الأيتمات / Item Trade Request")
        self.username_input = discord.ui.TextInput(label="اسم المستلم / Target Username", required=True)
        self.requested_item_input = discord.ui.TextInput(label="الأيتم المطلوب / Requested Item", required=True)
        self.requested_qty_input = discord.ui.TextInput(label="الكمية / Quantity", default="1", max_length=3, required=True)
        self.offer_input = discord.ui.TextInput(label="المقابل / Offer", style=discord.TextStyle.long, required=True)
        self.add_item(self.username_input)
        self.add_item(self.requested_item_input)
        self.add_item(self.requested_qty_input)
        self.add_item(self.offer_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        try:
            quantity = int(self.requested_qty_input.value.strip())
            if quantity < 1 or quantity > 99:
                raise ValueError
        except ValueError:
            await interaction.followup.send(
                "❌ الكمية غير صحيحة (1-99).\n❌ Quantity must be between 1 and 99.",
                ephemeral=True,
            )
            await schedule_ephemeral_cleanup(interaction)
            return
        target_username = self.username_input.value.strip()
        requested_item = self.requested_item_input.value.strip()
        offer_text = self.offer_input.value.strip()
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_username.lower()
            or m.display_name.lower() == target_username.lower(),
            interaction.guild.members,
        )
        if not target_member:
            await interaction.followup.send(
                "❌ لم يتم العثور على هذا العضو في السيرفر!\n❌ Member not found in this guild!",
                ephemeral=True,
            )
            await schedule_ephemeral_cleanup(interaction)
            return
        await initiate_trade(interaction, target_member, requested_item, quantity, offer_text)
        await schedule_ephemeral_cleanup(interaction)
        await asyncio.sleep(5)
        try:
            msg = await interaction.original_response()
            await safe_delete_message(msg)
        except Exception:
            pass


# ----------------------------------------------------------
# Modern ephemeral /trade panel (additive — legacy /trade args still work)
# ----------------------------------------------------------

TRADE_PANEL_OPTIONS = [
    ("flashbang",      "💥 Flashbang"),
    ("shield",         "🛡️ Shield"),
    ("espresso",       "☕ Espresso"),
    ("ticket",         "🎰 Lucky Ticket"),
    ("ghost",          "👻 Ghost"),
    ("lucky_arrow",    "🎯 Lucky Arrow"),
    ("time_freeze",    "⏳ Time Freeze"),
    ("advanced_shield","🛡️ Advanced Shield"),
    ("espresso_basic", "☕ Espresso Basic"),
    ("espresso_pro",   "☕ Espresso Pro"),
    ("arrow_reflect",  "🪞 Arrow Reflect"),
    ("BLZ",            "🪙 BLZ (coins)"),
]


def _trade_panel_build_embed(view: "TradePanelView") -> discord.Embed:
    target_text = f"<@{view.target_id}>" if view.target_id else "—"
    offer_text = f"{view.offer_qty}x {view.offer_key}" if view.offer_key else "—"
    request_text = f"{view.request_qty}x {view.request_key}" if view.request_key else "—"
    embed = discord.Embed(
        title="🤝 صانع طلب التداول / Trade Request Builder",
        description=(
            "اختر العضو، ما تقدمه، وما تطلبه، ثم اضغط إرسال.\n"
            "Select the member, your offer and your request, then press Send.\n\n"
            f"👤 **العضو / Member:** {target_text}\n"
            f"🎁 **تقدم / You offer:** {offer_text}\n"
            f"🎯 **تطلب / You request:** {request_text}\n\n"
            "*اللوحة خاصة بك فقط / This panel is visible only to you.*"
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_footer(text="Blade X · Trade Builder · Ephemeral")
    return embed


class TradePanelQuantitiesModal(discord.ui.Modal):
    def __init__(self, view: "TradePanelView"):
        super().__init__(title="🔢 تعديل الكميات / Set quantities")
        self.panel = view
        self.offer_qty_input = discord.ui.TextInput(
            label="كمية ما تقدمه / Offer amount", default=str(view.offer_qty),
            max_length=3, required=True,
        )
        self.request_qty_input = discord.ui.TextInput(
            label="كمية ما تطلبه / Request amount", default=str(view.request_qty),
            max_length=3, required=True,
        )
        self.add_item(self.offer_qty_input)
        self.add_item(self.request_qty_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await self.panel.interaction_check(interaction):
            return
        try:
            oq = int(self.offer_qty_input.value.strip())
            rq = int(self.request_qty_input.value.strip())
            if not (1 <= oq <= 99 and 1 <= rq <= 99):
                raise ValueError
        except (TypeError, ValueError):
            await interaction.response.send_message(
                "❌ الكميات يجب أن تكون بين 1 و99.\n❌ Quantities must be 1–99.",
                ephemeral=True,
            )
            return
        self.panel.offer_qty = oq
        self.panel.request_qty = rq
        await interaction.response.edit_message(
            embed=_trade_panel_build_embed(self.panel), view=self.panel
        )


async def initiate_panel_trade(interaction: discord.Interaction, target: discord.Member,
                               offer_key: str, offer_qty: int,
                               request_key: str, request_qty: int):
    """Create and dispatch a trade built by the ephemeral /trade panel.

    Uses the same pending-trade store, TradeResponseView and accept/reject/report
    buttons as the legacy trade engine. The trade payload is immutable once created.
    """
    user = interaction.user
    if target.id == user.id:
        await interaction.followup.send(
            "❌ لا يمكنك التداول مع نفسك!\n❌ You cannot trade with yourself!", ephemeral=True
        )
        return
    if getattr(target, "bot", False):
        await interaction.followup.send(
            "❌ لا يمكن التداول مع بوت!\n❌ You cannot trade with a bot!", ephemeral=True
        )
        return
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    if not (1 <= offer_qty <= 99 and 1 <= request_qty <= 99):
        await interaction.followup.send(
            "❌ الكميات يجب أن تكون بين 1 و99.\n❌ Quantities must be 1–99.", ephemeral=True
        )
        return

    offer_is_currency = (offer_key == "BLZ")
    request_is_currency = (request_key == "BLZ")
    offer_col = None if offer_is_currency else resolve_trade_column(offer_key)
    request_col = None if request_is_currency else resolve_trade_column(request_key)
    if (not offer_is_currency and not offer_col) or (not request_is_currency and not request_col):
        await interaction.followup.send(
            "❌ أيتم غير صالح!\n❌ Invalid item!", ephemeral=True
        )
        return

    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT balance FROM users WHERE user_id = $1", user.id)
        sender_balance = row['balance'] if row else 1000
        if offer_is_currency and sender_balance < offer_qty:
            await interaction.followup.send(
                f"❌ رصيدك غير كافٍ! تحتاج {offer_qty} {COIN_EMOJI}, لديك {sender_balance} {COIN_EMOJI}\n"
                f"❌ Insufficient balance! Need {offer_qty} {COIN_EMOJI}, have {sender_balance} {COIN_EMOJI}",
                ephemeral=True,
            )
            return
        if offer_col:
            row = await conn.fetchrow(f"SELECT {offer_col} FROM users WHERE user_id = $1", user.id)
            have = row[offer_col] if row else 0
            if have < offer_qty:
                await interaction.followup.send(
                    f"❌ ليس لديك كمية كافية من `{offer_col}` (تحتاج {offer_qty}, لديك {have})\n"
                    f"❌ You don't have enough `{offer_col}` (need {offer_qty}, have {have})",
                    ephemeral=True,
                )
                return
        if request_is_currency:
            row = await conn.fetchrow("SELECT balance FROM users WHERE user_id = $1", target.id)
            have_target = row['balance'] if row else 0
            if have_target < request_qty:
                await interaction.followup.send(
                    f"❌ {target.mention} لا يملك رصيداً كافياً ({have_target} {COIN_EMOJI})\n"
                    f"❌ {target.mention} doesn't have enough balance ({have_target} {COIN_EMOJI})",
                    ephemeral=True,
                )
                return
        else:
            row = await conn.fetchrow(f"SELECT {request_col} FROM users WHERE user_id = $1", target.id)
            have_target = row[request_col] if row else 0
            if have_target < request_qty:
                await interaction.followup.send(
                    f"❌ {target.mention} لا يملك كمية كافية من `{request_key}` (لديه {have_target})\n"
                    f"❌ {target.mention} doesn't have enough `{request_key}` (has {have_target})",
                    ephemeral=True,
                )
                return

    trade_id = secrets.token_urlsafe(8)
    _pending_trades[trade_id] = {
        'sender_id': user.id,
        'receiver_id': target.id,
        'guild_id': interaction.guild.id if interaction.guild else None,
        'channel_id': interaction.channel.id if interaction.channel else None,
        'requested_col': request_col,
        'requested_qty': request_qty,
        'requested_is_currency': request_is_currency,
        'offer_items': {} if offer_is_currency else {offer_col: offer_qty},
        'offer_currency': offer_qty if offer_is_currency else 0,
        'offer_label': offer_key,
        'request_label': request_key,
        'source': 'ephemeral_panel',
        'timestamp': datetime.now(timezone.utc),
        'reported': False,
    }

    offer_display = f"{offer_qty} {COIN_EMOJI}" if offer_is_currency else f"{offer_qty}x {offer_key}"
    request_display = f"{request_qty} {COIN_EMOJI}" if request_is_currency else f"{request_qty}x {request_key}"
    embed = discord.Embed(
        title="🤝 طلب تداول جديد / New Trade Request",
        description=(
            f"📩 **من / From:** {user.mention}\n"
            f"**يعرض / Offers:** {offer_display}\n"
            f"**يطلب منك / Requests from you:** {request_display}"
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_footer(
        text=f"Trade ID: {trade_id} | هذا الطلب مفتوح حتى يتم الرد / This request is open until replied"
    )
    view = TradeResponseView(trade_id, "ar")
    file = None
    try:
        file = discord.File("Trade/Trade Request.png", filename="trade_request.png")
        embed.set_image(url="attachment://trade_request.png")
    except Exception:
        pass

    dm_sent = await send_temporary_dm(target, embed=embed, view=view, duration=None, file=file)
    if not dm_sent:
        _pending_trades.pop(trade_id, None)
        _trade_locks.pop(trade_id, None)
        await interaction.followup.send(
            "❌ فشل إرسال رسالة خاصة للعضو!\n❌ Failed to send DM to the member!", ephemeral=True
        )
        return

    await async_log_action(
        user.id, "TRADE_REQUEST",
        f"Panel trade: offers {offer_display}, requests {request_display} from {target.name}",
    )
    await interaction.followup.send(
        f"✅ تم إرسال طلب التداول إلى {target.mention}!\n"
        f"✅ Trade request sent to {target.mention}!",
        ephemeral=True,
    )


class TradePanelView(discord.ui.View):
    """Ephemeral, owner-only builder for /trade."""

    def __init__(self, user_id: int, guild_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.guild_id = guild_id
        self.target_id = None
        self.offer_key = None
        self.offer_qty = 1
        self.request_key = None
        self.request_qty = 1
        self.submitted = False

        self.user_select = discord.ui.UserSelect(
            placeholder="👤 اختر العضو المقابل / Select the other member",
            row=0,
        )
        self.user_select.callback = self._on_user_select
        self.add_item(self.user_select)

        options = [
            discord.SelectOption(label=label, value=value)
            for value, label in TRADE_PANEL_OPTIONS
        ]
        self.offer_select = discord.ui.Select(
            placeholder="🎁 ما الذي تقدمه؟ / What do you offer?",
            options=options[:25], row=1,
        )
        self.offer_select.callback = self._on_offer_select
        self.add_item(self.offer_select)

        self.request_select = discord.ui.Select(
            placeholder="🎯 ماذا تطلب؟ / What do you request?",
            options=options[:25], row=2,
        )
        self.request_select.callback = self._on_request_select
        self.add_item(self.request_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذه اللوحة ليست لك!\n❌ This panel is not yours!", ephemeral=True
            )
            return False
        if self.submitted:
            await interaction.response.send_message(
                "⏳ تم إرسال الطلب بالفعل.\n⏳ This request was already sent.", ephemeral=True
            )
            return False
        return True

    async def _refresh(self, interaction):
        await interaction.response.edit_message(
            embed=_trade_panel_build_embed(self), view=self
        )

    async def _on_user_select(self, interaction: discord.Interaction):
        if not await self.interaction_check(interaction):
            return
        selected_id = int(self.user_select.values[0])
        if selected_id == self.user_id:
            await interaction.response.send_message(
                "❌ لا يمكنك التداول مع نفسك!\n❌ You cannot trade with yourself!", ephemeral=True
            )
            return
        self.target_id = selected_id
        await self._refresh(interaction)

    async def _on_offer_select(self, interaction: discord.Interaction):
        if not await self.interaction_check(interaction):
            return
        self.offer_key = self.offer_select.values[0]
        await self._refresh(interaction)

    async def _on_request_select(self, interaction: discord.Interaction):
        if not await self.interaction_check(interaction):
            return
        self.request_key = self.request_select.values[0]
        await self._refresh(interaction)

    @discord.ui.button(label="🔢 كميات / Quantities", style=discord.ButtonStyle.secondary, row=3)
    async def quantities_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.interaction_check(interaction):
            return
        await interaction.response.send_modal(TradePanelQuantitiesModal(self))

    @discord.ui.button(label="✅ إرسال / Send", style=discord.ButtonStyle.success, row=3)
    async def send_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.interaction_check(interaction):
            return
        if not (self.target_id and self.offer_key and self.request_key):
            await interaction.response.send_message(
                "❌ أكمل اختيار العضو والOffer والطلب أولاً.\n"
                "❌ Please select the member, your offer and your request first.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild or BOT.get_guild(self.guild_id)
        target = guild.get_member(self.target_id) if guild else None
        if target is None and guild:
            try:
                target = await guild.fetch_member(self.target_id)
            except Exception:
                target = None
        if target is None:
            await interaction.followup.send(
                "❌ لم يتم العثور على العضو!\n❌ Member not found!", ephemeral=True
            )
            return
        self.submitted = True
        try:
            await initiate_panel_trade(
                interaction, target, self.offer_key, self.offer_qty,
                self.request_key, self.request_qty,
            )
        finally:
            self.stop()

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger, row=3)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذه اللوحة ليست لك!\n❌ This panel is not yours!", ephemeral=True
            )
            return
        self.stop()
        await interaction.response.defer(ephemeral=True)
        try:
            await safe_delete_message(interaction.message)
        except Exception:
            pass


class TradeResponseView(discord.ui.View):
    def __init__(self, trade_id, lang):
        super().__init__(timeout=None)
        self.trade_id = trade_id
        self.lang = lang

    def get_trade_data(self):
        return _pending_trades.get(self.trade_id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        data = self.get_trade_data()
        if not data:
            await interaction.response.send_message(
                "⏳ انتهت صلاحية طلب التداول.\n⏳ Trade request has expired.", ephemeral=True
            )
            return False
        if interaction.user.id != data['receiver_id']:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return False
        if not await user_exists(interaction.user.id):
            await interaction.response.send_message(
                "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك.\n"
                "⚠️ You must interact with the bot first for your account to be registered.",
                ephemeral=True,
            )
            return False
        return True

    async def _send_dms_and_finalise(self, interaction, sender_embed, receiver_embed):
        data = self.get_trade_data()
        if not data:
            return
        guild = BOT.get_guild(data['guild_id'])
        if guild is None:
            await interaction.followup.send("❌ Guild not found.", ephemeral=True)
            return
        receiver = interaction.user
        sender = guild.get_member(data['sender_id'])
        if sender is None:
            try:
                sender = await guild.fetch_member(data['sender_id'])
            except Exception:
                sender = None
        if receiver:
            try:
                await receiver.send(embed=receiver_embed)
            except Exception as e:
                print(f"[Trade] Failed to send receiver DM: {e}")
        if sender:
            try:
                await sender.send(embed=sender_embed)
            except Exception as e:
                print(f"[Trade] Failed to send sender DM: {e}")

    @discord.ui.button(label="✅ قبول / Accept", style=discord.ButtonStyle.success, custom_id="trade_accept")
    async def accept_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        trade_lock = get_trade_lock(self.trade_id)
        async with trade_lock:
            data = self.get_trade_data()
            if not data:
                await interaction.response.send_message(
                    "⏳ انتهت صلاحية طلب التداول.\n⏳ Trade request has expired.", ephemeral=True
                )
                self.stop()
                return
            if interaction.user.id != data['receiver_id']:
                await interaction.response.send_message(
                    "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
                )
                self.stop()
                return
            await interaction.response.defer(ephemeral=True)

            async with db_lock:
                async with _db_pool.acquire() as conn:
                    for col, qty in data['offer_items'].items():
                        row = await conn.fetchrow(f"SELECT {col} FROM users WHERE user_id = $1", data['sender_id'])
                        have = row[col] if row else 0
                        if not row or have < qty:
                            await interaction.followup.send(
                                f"❌ المرسل لم يعد يملك كمية كافية من {col} (لديه {have})\n"
                                f"❌ Sender no longer has enough {col} (has {have})",
                                ephemeral=True,
                            )
                            self.stop()
                            _pending_trades.pop(self.trade_id, None)
                            _trade_locks.pop(self.trade_id, None)
                            return
                    if data['offer_currency'] > 0:
                        row = await conn.fetchrow("SELECT balance FROM users WHERE user_id = $1", data['sender_id'])
                        have = row['balance'] if row else 0
                        if not row or have < data['offer_currency']:
                            await interaction.followup.send(
                                f"❌ المرسل لم يعد يملك رصيداً كافياً (لديه {have})\n"
                                f"❌ Sender no longer has enough balance (has {have})",
                                ephemeral=True,
                            )
                            self.stop()
                            _pending_trades.pop(self.trade_id, None)
                            _trade_locks.pop(self.trade_id, None)
                            return
                    if data.get('requested_is_currency'):
                        # Panel-originated trade: the requested side is BLZ.
                        row = await conn.fetchrow(
                            "SELECT balance FROM users WHERE user_id = $1",
                            data['receiver_id'],
                        )
                        have = row['balance'] if row else 0
                        if have < data['requested_qty']:
                            await interaction.followup.send(
                                f"❌ لم تعد تملك رصيداً كافياً ({have} {COIN_EMOJI})\n"
                                f"❌ You no longer have enough balance ({have} {COIN_EMOJI})",
                                ephemeral=True,
                            )
                            self.stop()
                            _pending_trades.pop(self.trade_id, None)
                            _trade_locks.pop(self.trade_id, None)
                            return
                    else:
                        row = await conn.fetchrow(
                            f"SELECT {data['requested_col']} FROM users WHERE user_id = $1",
                            data['receiver_id'],
                        )
                        have = row[data['requested_col']] if row else 0
                        if not row or have < data['requested_qty']:
                            await interaction.followup.send(
                                f"❌ أنت لم تعد تملك كمية كافية من {data['requested_col']} (لديك {have})\n"
                                f"❌ You no longer have enough {data['requested_col']} (have {have})",
                                ephemeral=True,
                            )
                            self.stop()
                            _pending_trades.pop(self.trade_id, None)
                            _trade_locks.pop(self.trade_id, None)
                            return

                    for col, qty in data['offer_items'].items():
                        await conn.execute(f"UPDATE users SET {col} = {col} - $1 WHERE user_id = $2", qty, data['sender_id'])
                        await conn.execute(
                            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                            data['receiver_id'],
                        )
                        await conn.execute(f"UPDATE users SET {col} = {col} + $1 WHERE user_id = $2", qty, data['receiver_id'])
                    if data['offer_currency'] > 0:
                        await conn.execute(
                            "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                            data['offer_currency'], data['sender_id'],
                        )
                        await conn.execute(
                            "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                            data['offer_currency'], data['receiver_id'],
                        )
                    if data.get('requested_is_currency'):
                        await conn.execute(
                            "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                            data['requested_qty'], data['receiver_id'],
                        )
                        await conn.execute(
                            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                            data['sender_id'],
                        )
                        await conn.execute(
                            "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                            data['requested_qty'], data['sender_id'],
                        )
                    else:
                        await conn.execute(
                            f"UPDATE users SET {data['requested_col']} = {data['requested_col']} - $1 WHERE user_id = $2",
                            data['requested_qty'], data['receiver_id'],
                        )
                        await conn.execute(
                            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                            data['sender_id'],
                        )
                        await conn.execute(
                            f"UPDATE users SET {data['requested_col']} = {data['requested_col']} + $1 WHERE user_id = $2",
                            data['requested_qty'], data['sender_id'],
                        )

            await async_log_action(data['sender_id'], "TRADE_ACCEPT", f"تم قبول التداول مع {data['receiver_id']}")
            await async_log_action(data['receiver_id'], "TRADE_ACCEPT_RECV", f"تم قبول التداول مع {data['sender_id']}")

            receiver_embed = discord.Embed(
                title="✅ تمت الصفقة! / Trade Completed!",
                description=(
                    f"✅ **قبلت طلب التداول!**\nلقد وافقت على التداول مع <@{data['sender_id']}>.\nتم تنفيذ الصفقة بنجاح.\n\n"
                    f"✅ **Trade accepted!**\nYou accepted the trade with <@{data['sender_id']}>.\nThe trade was completed successfully."
                ),
                color=discord.Color.green(),
            )
            sender_embed = discord.Embed(
                title="✅ تمت الصفقة! / Trade Completed!",
                description=(
                    f"✅ **قبل <@{interaction.user.id}> طلب التداول!**\nتم تنفيذ الصفقة بنجاح.\n\n"
                    f"✅ **<@{interaction.user.id}> accepted your trade request!**\nThe trade was completed successfully."
                ),
                color=discord.Color.green(),
            )
            await self._send_dms_and_finalise(interaction, sender_embed, receiver_embed)

            await interaction.followup.send(
                "✅ تمت الصفقة بنجاح!\n✅ Trade completed successfully!", ephemeral=True
            )
            self.stop()
            _pending_trades.pop(self.trade_id, None)
            _trade_locks.pop(self.trade_id, None)
            await update_daily_task_progress(data['sender_id'], "trade", 1)
            await update_daily_task_progress(data['receiver_id'], "trade", 1)
            await asyncio.sleep(5)
            try:
                msg = await interaction.original_response()
                await safe_delete_message(msg)
            except Exception:
                pass

    @discord.ui.button(label="❌ رفض / Decline", style=discord.ButtonStyle.danger, custom_id="trade_decline")
    async def decline_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        trade_lock = get_trade_lock(self.trade_id)
        async with trade_lock:
            data = self.get_trade_data()
            if data:
                if interaction.user.id != data['receiver_id']:
                    await interaction.response.send_message(
                        "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
                    )
                    self.stop()
                    return
                await async_log_action(data['sender_id'], "TRADE_DECLINE", f"رفض {data['receiver_id']} التداول")
                await async_log_action(data['receiver_id'], "TRADE_DECLINE_RECV", f"رفض التداول مع {data['sender_id']}")

                try:
                    receiver = interaction.user
                    if receiver:
                        receiver_embed = discord.Embed(
                            title="❌ رفض التداول / Trade Declined",
                            description=(
                                f"❌ **رفضت طلب التداول!**\nلقد رفضت التداول مع <@{data['sender_id']}>.\n\n"
                                f"❌ **Trade declined!**\nYou declined the trade with <@{data['sender_id']}>."
                            ),
                            color=discord.Color.red(),
                        )
                        await receiver.send(embed=receiver_embed)
                except Exception as e:
                    print(f"[Trade] Failed to send receiver DM: {e}")

                guild = BOT.get_guild(data['guild_id'])
                if guild:
                    sender = guild.get_member(data['sender_id'])
                    if sender is None:
                        try:
                            sender = await guild.fetch_member(data['sender_id'])
                        except Exception:
                            sender = None
                    if sender:
                        sender_embed = discord.Embed(
                            title="❌ رفض التداول / Trade Declined",
                            description=(
                                f"❌ **رفض <@{interaction.user.id}> طلب التداول!**\n\n"
                                f"❌ **<@{interaction.user.id}> declined your trade request!**"
                            ),
                            color=discord.Color.red(),
                        )
                        try:
                            await sender.send(embed=sender_embed)
                        except Exception as e:
                            print(f"[Trade] Failed to send sender DM: {e}")

                _pending_trades.pop(self.trade_id, None)
                _trade_locks.pop(self.trade_id, None)

            await interaction.response.send_message(
                "❌ لقد رفضت طلب التداول.\n❌ You declined the trade request.", ephemeral=True
            )
            self.stop()
            await asyncio.sleep(5)
            try:
                msg = await interaction.original_response()
                await safe_delete_message(msg)
            except Exception:
                pass

    @discord.ui.button(label="🚨 بلاغ عن نصب / Report Scam", style=discord.ButtonStyle.danger, custom_id="trade_scam")
    async def report_scam(self, interaction: discord.Interaction, button: discord.ui.Button):
        trade_lock = get_trade_lock(self.trade_id)
        async with trade_lock:
            data = self.get_trade_data()
            if not data:
                await interaction.response.send_message(
                    "⏳ انتهت صلاحية طلب التداول.\n⏳ Trade request has expired.", ephemeral=True
                )
                return
            if data.get('reported', False):
                await interaction.response.send_message(
                    "❌ تم الإبلاغ عن هذه الصفقة مسبقاً.\n❌ This trade has already been reported.",
                    ephemeral=True,
                )
                return
            if interaction.user.id != data['receiver_id']:
                await interaction.response.send_message(
                    "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
                )
                return
            if not await user_exists(interaction.user.id):
                await interaction.response.send_message(
                    "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك.\n"
                    "⚠️ You must interact with the bot first for your account to be registered.",
                    ephemeral=True,
                )
                return
            econ_ban = await async_is_economy_banned(interaction.user.id)
            if econ_ban:
                await interaction.response.send_message(
                    f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
                )
                return

            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
                )
                balance = row['balance'] if row else 1000
                if balance < 200:
                    await interaction.response.send_message(
                        "❌ رصيدك غير كافٍ لدفع رسوم البلاغ (200 BLZ).\n"
                        "❌ Your balance is insufficient to pay the report fee (200 BLZ).",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET balance = balance - 200 WHERE user_id = $1",
                    interaction.user.id,
                )

            data['reported'] = True
            await async_log_action(
                interaction.user.id, "TRADE_SCAM_REPORT",
                f"أبلغ عن تداول مع {data['sender_id']}",
            )
            _pending_trades.pop(self.trade_id, None)
            _trade_locks.pop(self.trade_id, None)

            channel = BOT.get_channel(1257909845382664212)
            if channel:
                embed = discord.Embed(
                    title="🚨 بلاغ عن محاولة نصب / Scam Report",
                    description=(
                        f"قام <@{data['sender_id']}> بمحاولة نصب فاشلة على {interaction.user.mention}.\n"
                        f"تم خصم 200 BLZ من المبلغ.\n\n"
                        f"<@{data['sender_id']}> attempted a scam on {interaction.user.mention}.\n"
                        f"200 BLZ was deducted from the reporter."
                    ),
                    color=discord.Color.red(),
                )
                try:
                    file = discord.File("Trade/scam.png", filename="scam.png")
                    embed.set_image(url="attachment://scam.png")
                    await channel.send(embed=embed, file=file)
                except Exception:
                    await channel.send(embed=embed)

            await interaction.response.send_message(
                "🚨 تم إرسال البلاغ! تم خصم 200 BLZ.\n🚨 Report sent! 200 BLZ was deducted.",
                ephemeral=True,
            )
            self.stop()
            await asyncio.sleep(5)
            try:
                msg = await interaction.original_response()
                await safe_delete_message(msg)
            except Exception:
                pass

            # ==========================================
# Flashbang (pausable timer) — with Round 11 exact shield rules
# ==========================================

async def _flashbang_get(user_id):
    async with _db_pool.acquire() as conn:
        return await conn.fetchrow(
            "SELECT expire_time, extra_data FROM active_effects "
            "WHERE user_id=$1 AND effect_type='flashbang'",
            user_id,
        )


async def flashbang_pause(user_id):
    row = await _flashbang_get(user_id)
    if not row:
        return
    data = {}
    if row['extra_data']:
        try:
            data = json.loads(row['extra_data'])
        except Exception:
            data = {}
    if data.get('paused'):
        return
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    remaining = max(0, int((row['expire_time'] - now).total_seconds()))
    data['remaining'] = remaining
    data['paused'] = True
    sentinel = now + timedelta(days=3650)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE active_effects SET expire_time=$1, extra_data=$2 "
            "WHERE user_id=$3 AND effect_type='flashbang'",
            sentinel, json.dumps(data), user_id,
        )
    print(f"[Flashbang] Paused for {user_id}, remaining={remaining}s")


async def flashbang_resume(user_id):
    row = await _flashbang_get(user_id)
    if not row:
        return
    data = {}
    if row['extra_data']:
        try:
            data = json.loads(row['extra_data'])
        except Exception:
            data = {}
    if not data.get('paused'):
        return
    remaining = int(data.get('remaining', 0))
    data['paused'] = False
    data.pop('remaining', None)
    new_expire = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=remaining)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE active_effects SET expire_time=$1, extra_data=$2 "
            "WHERE user_id=$3 AND effect_type='flashbang'",
            new_expire, json.dumps(data), user_id,
        )
    print(f"[Flashbang] Resumed for {user_id}, remaining={remaining}s")


async def apply_flash(interaction: discord.Interaction, target: discord.Member):
    user = interaction.user
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    if target.id == user.id:
        await interaction.followup.send(
            "❌ لا يمكنك إلقاء فلاش على نفسك!\n❌ You cannot flash yourself!", ephemeral=True
        )
        return
    # Flashbang safety gate (Mod 5): no bots, no self-bot, no guild owner/admin,
    # no higher-or-equal role, and the bot must actually be able to mute the target.
    if getattr(target, "bot", False) or (BOT.user is not None and target.id == BOT.user.id):
        await interaction.followup.send(
            "❌ لا يمكن استخدام الفلاش على بوت!\n❌ You cannot use Flash on a bot!", ephemeral=True
        )
        return
    guild = interaction.guild
    if guild is None:
        await interaction.followup.send(
            "❌ هذا الأيتم متاح داخل السيرفر فقط!\n❌ This item can only be used in a server!",
            ephemeral=True,
        )
        return
    target_perms = getattr(target, "guild_permissions", None)
    if guild.owner_id == target.id or (target_perms and target_perms.administrator):
        await interaction.followup.send(
            "❌ لا يمكنك استخدام الفلاش على الأدمن أو صاحب السيرفر!\n"
            "❌ You cannot use Flash on an administrator or the server owner!",
            ephemeral=True,
        )
        return
    actor_top = getattr(user, "top_role", None)
    target_top = getattr(target, "top_role", None)
    if actor_top and target_top and actor_top <= target_top:
        await interaction.followup.send(
            "❌ لا يمكنك استخدام الفلاش على عضو رتبته أعلى أو مساوية لرتبتك!\n"
            "❌ You cannot use Flash on a member with an equal or higher role!",
            ephemeral=True,
        )
        return
    bot_member = guild.me or guild.get_member(BOT.user.id) if BOT.user else None
    if bot_member and target_top and bot_member.top_role <= target_top:
        await interaction.followup.send(
            "❌ رتبة البوت لا تسمح بكتم هذا العضو!\n"
            "❌ The bot's role is too low to mute this member!",
            ephemeral=True,
        )
        return
    if not await ensure_user_registered(interaction):
        return
    econ_ban = await async_is_economy_banned(user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    # Central, admin-configurable cooldown — checked BEFORE the item is consumed.
    if not await check_item_cooldown(interaction, user.id, "flashbang_use"):
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT flashbang_count FROM users WHERE user_id = $1", user.id
            )
            if not row or row['flashbang_count'] <= 0:
                await interaction.followup.send(
                    "❌ أنت لا تملك فلاش!\n❌ You don't have a Flashbang!", ephemeral=True
                )
                return
            blocked, shield_label, remaining = await try_block_flash_with_shield(conn, target.id)
            await conn.execute(
                "UPDATE users SET flashbang_count = flashbang_count - 1 WHERE user_id = $1",
                user.id,
            )
            # The item was successfully consumed (even if a shield blocked the effect).
            await consume_item_cooldown(user.id, "flashbang_use")
            if blocked:
                await async_log_action(
                    user.id, "FLASH_SHIELDED", f"فلاش على {target.name} تم صده بـ {shield_label}"
                )
                rem_txt = ""
                if remaining is not None:
                    rem_txt = f"\nFlash charges left: {remaining['flash']} | Joker charge left: {remaining['joker']}"
                await send_panel(
                    interaction.channel,
                    content=(
                        f"🛡️ {target.mention} — Flash blocked by **{shield_label}**!{rem_txt}\n"
                        f"🛡️ {target.mention} — تم صد الفلاش بواسطة **{shield_label}**!{rem_txt}"
                    ),
                )
                try:
                    await target.send(
                        f"🛡️ Flash blocked by your {shield_label} (from {user.name}).{rem_txt}"
                    )
                except Exception:
                    pass
                await interaction.followup.send(
                    "🛡️ تم صد الفلاش!\n🛡️ Flash was blocked!", ephemeral=True
                )
                return
            expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=2)
            initial_data = json.dumps({"paused": False})
            await conn.execute(
                """
                INSERT INTO active_effects (user_id, guild_id, effect_type, expire_time, extra_data)
                VALUES ($1, $2, 'flashbang', $3, $4)
                ON CONFLICT (user_id, effect_type) DO UPDATE SET
                    expire_time = EXCLUDED.expire_time,
                    extra_data = EXCLUDED.extra_data
                """,
                target.id, interaction.guild.id, expire_dt, initial_data,
            )

    await async_log_action(user.id, "USE_FLASHBANG", f"فلاش {target.name}")
    try:
        if target.voice:
            await target.edit(mute=True)
        public_msg = await interaction.channel.send(
            f"💥 تم إلقاء فلاش بانج على {target.mention} بنجاح وكتمه لمدة دقيقتين!\n"
            f"💥 Successfully flashed {target.mention} for 2 minutes!"
        )
        dm_embed = discord.Embed(
            title="💥 تم استخدام Flash عليك! / Flash used on you!",
            color=discord.Color.red(),
        )
        dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
        dm_embed.add_field(name="👤 الفاعل / User", value=user.mention, inline=True)
        dm_embed.add_field(name="⏱️ المدة / Duration", value="دقيقتان / 2 minutes", inline=True)
        dm_embed.set_footer(text=f"تم فلشك بواسطة {user.name} / Flashed by {user.name}")
        try:
            await target.send(embed=dm_embed)
        except Exception:
            pass
        async with _db_pool.acquire() as conn:
            extra_data = json.dumps({
                "paused": False,
                "message_id": public_msg.id,
                "channel_id": public_msg.channel.id,
            })
            await conn.execute(
                "UPDATE active_effects SET extra_data = $1 WHERE user_id = $2 AND effect_type = 'flashbang'",
                extra_data, target.id,
            )
    except Exception as e:
        print(f"[ERROR] Flashbang mute failed: {e}")
        await interaction.channel.send(f"💥 {target.mention} تم فلشه! / {target.mention} was flashed!")

    await interaction.followup.send(
        f"✅ تم استخدام الفلاش على {target.mention}!\n✅ Used Flash on {target.mention}!",
        ephemeral=True,
    )
    await record_member_activity(user.id, "action")


class FlashbangModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="💥 استخدام فلاش / Use Flash")
        self.target_input = discord.ui.TextInput(label="اسم المستخدم الضحية / Target Username", required=True)
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        target_username = self.target_input.value.strip()
        target_member = None
        for m in interaction.guild.members:
            if m.name == target_username:
                target_member = m
                break
        if not target_member:
            await interaction.followup.send(
                "❌ لم يتم العثور على العضو!\n❌ Member not found!", ephemeral=True
            )
            return
        await apply_flash(interaction, target_member)
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass


# ==========================================
# Ghost
# ==========================================

async def send_ghost_message(interaction: discord.Interaction, message: str,
                             channel: discord.TextChannel = None, media: str = None):
    if not await ensure_user_registered(interaction):
        return
    shop_ban_reason = await async_is_shop_banned(interaction.user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    # Central, admin-configurable cooldown — checked before the ghost item is consumed.
    if not await check_item_cooldown(interaction, interaction.user.id, "ghost_use"):
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT ghost_count FROM users WHERE user_id = $1", interaction.user.id
            )
            if not row or row['ghost_count'] <= 0:
                await interaction.followup.send(
                    "❌ لا تملك أيتم الشبح!\n❌ You don't have a Ghost item!", ephemeral=True
                )
                return
            await conn.execute(
                "UPDATE users SET ghost_count = ghost_count - 1 WHERE user_id = $1",
                interaction.user.id,
            )

    # Recorded only after the ghost item was successfully consumed.
    await consume_item_cooldown(interaction.user.id, "ghost_use")

    details = f"أرسل رسالة مجهولة: {message}"
    if media:
        details += f" | الرابط: {media}"
    await async_log_action(interaction.user.id, "USE_GHOST", details)

    try:
        names_str = await async_get_config_str('joker_preset_names')
        names = json.loads(names_str) if names_str else ["Ghost", "Shadow", "Mystery"]
        alias = random.choice(names)
    except Exception:
        alias = "Ghost"

    embed = discord.Embed(
        title=f"👻 {alias} يهمس... / whispers...",
        description=f"```\n{message}\n```",
        color=discord.Color.dark_gray(),
    )
    if media and media.startswith(('http://', 'https://')):
        embed.set_image(url=media)

    target_channel = channel or BOT.get_channel(GHOST_TARGET_CHANNEL_ID)
    if target_channel:
        msg = await target_channel.send(embed=embed)
        try:
            await msg.add_reaction("👍")
            await msg.add_reaction("😂")
            await msg.add_reaction("😱")
        except Exception:
            pass
    else:
        await interaction.channel.send(embed=embed)

    await interaction.followup.send(
        "✅ تم إرسال همستك الشبحية!\n✅ Your ghostly whisper has been sent!", ephemeral=True
    )
    await record_member_activity(interaction.user.id, "action")


class GhostModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="👻 همس الشبح / Ghost Whisper")
        self.msg_input = discord.ui.TextInput(
            label="Anonymous message / الرسالة",
            style=discord.TextStyle.long, required=True,
        )
        self.add_item(self.msg_input)
        self.channel_input = discord.ui.TextInput(
            label="Channel ID (optional)",
            required=False,
            placeholder="اترك فارغاً للقناة الافتراضية / Leave empty for default",
        )
        self.add_item(self.channel_input)
        self.media_input = discord.ui.TextInput(
            label="Media link (optional)",
            required=False, placeholder="https://...",
        )
        self.add_item(self.media_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        channel = None
        if self.channel_input.value:
            try:
                channel = BOT.get_channel(int(self.channel_input.value.strip()))
            except Exception:
                pass
        await send_ghost_message(
            interaction, self.msg_input.value, channel, self.media_input.value or None
        )
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass


# ==========================================
# Transfer Coins
# ==========================================

async def transfer_coins(interaction: discord.Interaction, target: discord.Member,
                         amount: int, reason: str):
    if not await ensure_user_registered(interaction):
        return
    shop_ban_reason = await async_is_shop_banned(interaction.user.id)
    if shop_ban_reason:
        await interaction.followup.send(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
            ephemeral=True,
        )
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    if amount <= 0:
        await interaction.followup.send(
            "❌ المبلغ يجب أن يكون موجباً!\n❌ Amount must be positive!", ephemeral=True
        )
        return
    if target.id == interaction.user.id:
        await interaction.followup.send(
            "❌ لا يمكنك التحويل لنفسك!\n❌ You cannot transfer to yourself!", ephemeral=True
        )
        return

    tax = int(amount * 0.1)
    total_deduction = amount + tax

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
            )
            sender_balance = row['balance'] if row else 1000
            if sender_balance < total_deduction:
                await interaction.followup.send(
                    f"❌ تحتاج {total_deduction} {COIN_EMOJI} (المبلغ {amount} + ضريبة {tax})!\n"
                    f"❌ Need {total_deduction} {COIN_EMOJI} (amount {amount} + tax {tax})!",
                    ephemeral=True,
                )
                return
            await conn.execute(
                "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                total_deduction, interaction.user.id,
            )
            await conn.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                target.id,
            )
            await conn.execute(
                "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                amount, target.id,
            )
            now_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
            await conn.execute(
                "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES ($1, $2, $3, $4)",
                interaction.user.id, -total_deduction, f"transfer to {target.id}: {reason}", now_utc,
            )
            await conn.execute(
                "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES ($1, $2, $3, $4)",
                target.id, amount, f"transfer from {interaction.user.id}: {reason}", now_utc,
            )

    embed = discord.Embed(
        title="💸 حوالة جديدة! / New Transfer!",
        description=(
            f"استلمت {amount} {COIN_EMOJI} من {interaction.user.mention}\n"
            f"Received {amount} {COIN_EMOJI} from {interaction.user.mention}"
        ),
        color=discord.Color.green(),
    )
    embed.add_field(name="السبب / Reason", value=reason, inline=False)
    transfer_image_path = os.path.join(BASE_DIR, "Coins Transfer", "Coins Transfer.png")
    try:
        if os.path.exists(transfer_image_path):
            file = discord.File(transfer_image_path, filename="coins_transfer.png")
            embed.set_image(url="attachment://coins_transfer.png")
            await target.send(embed=embed, file=file)
        else:
            await target.send(embed=embed)
    except discord.Forbidden:
        await interaction.followup.send(
            "✅ تم التحويل لكن المستلم لا يقبل DM!\n"
            "✅ Transfer completed but recipient does not accept DMs!",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        f"✅ تم تحويل {amount} {COIN_EMOJI} إلى {target.mention}!\n"
        f"✅ Transferred {amount} {COIN_EMOJI} to {target.mention}!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "TRANSFER_COINS", f"حول {amount} BLZ إلى {target.name}")


class TransferCoinsModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="💸 إرسال العملات / Transfer Coins")
        self.username_input = discord.ui.TextInput(
            label="Recipient / المستلم",
            style=discord.TextStyle.short, required=True,
        )
        self.amount_input = discord.ui.TextInput(
            label="Amount / المبلغ",
            style=discord.TextStyle.short, required=True,
        )
        self.reason_input = discord.ui.TextInput(
            label="Reason / السبب",
            style=discord.TextStyle.long, required=True,
        )
        self.add_item(self.username_input)
        self.add_item(self.amount_input)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            amount = int(self.amount_input.value)
        except ValueError:
            await interaction.followup.send(
                "❌ المبلغ غير صحيح!\n❌ Invalid amount!", ephemeral=True
            )
            return
        target_username = self.username_input.value.strip()
        target_member = None
        for member in interaction.guild.members:
            if member.name.lower() == target_username.lower() or member.display_name.lower() == target_username.lower():
                target_member = member
                break
        if not target_member:
            await interaction.followup.send(
                "❌ المستخدم غير موجود!\n❌ User not found!", ephemeral=True
            )
            return
        await transfer_coins(interaction, target_member, amount, self.reason_input.value)
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass


# ==========================================
# Birthday Gift Modal
# ==========================================

class BirthdayGiftModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="🎁 هدية عيد الميلاد / Birthday Gift")
        self.username_input = discord.ui.TextInput(
            label="Recipient / المستلم",
            style=discord.TextStyle.short, required=True,
        )
        self.amount_input = discord.ui.TextInput(
            label="Amount / المبلغ",
            style=discord.TextStyle.short, required=True,
        )
        self.message_input = discord.ui.TextInput(
            label="Message / رسالة",
            style=discord.TextStyle.long, required=False,
        )
        self.add_item(self.username_input)
        self.add_item(self.amount_input)
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.followup.send(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(
                f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
            )
            return
        try:
            amount = int(self.amount_input.value)
            if amount <= 0:
                await interaction.followup.send(
                    "❌ المبلغ يجب أن يكون أكبر من صفر!\n❌ Amount must be greater than zero!",
                    ephemeral=True,
                )
                return
        except ValueError:
            await interaction.followup.send(
                "❌ المبلغ غير صحيح!\n❌ Invalid amount!", ephemeral=True
            )
            return

        tax = int(amount * 0.15)
        total_cost = amount + tax

        async with db_lock:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
                )
                bal = row['balance'] if row else 1000
                if bal < total_cost:
                    await interaction.followup.send(
                        f"❌ تحتاج {total_cost} {COIN_EMOJI} (المبلغ {amount} + ضريبة {tax})!\n"
                        f"❌ Need {total_cost} {COIN_EMOJI} (amount {amount} + tax {tax})!",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                    total_cost, interaction.user.id,
                )

        username = self.username_input.value.strip()
        target_member = None
        if username.startswith("<@") and username.endswith(">"):
            user_id = int(username.strip("<@!>"))
            target_member = interaction.guild.get_member(user_id)
        else:
            for member in interaction.guild.members:
                if member.name.lower() == username.lower() or (
                    member.nick and member.nick.lower() == username.lower()
                ):
                    target_member = member
                    break

        if not target_member:
            await interaction.followup.send(
                "❌ لم يتم العثور على المستخدم!\n❌ User not found!", ephemeral=True
            )
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                    total_cost, interaction.user.id,
                )
            return

        recipient_amount = amount
        async with db_lock:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                    target_member.id,
                )
                await conn.execute(
                    "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                    recipient_amount, target_member.id,
                )

        birthday_image_path = os.path.join(BASE_DIR, "Happy Birthday.png")
        embed = discord.Embed(
            title="🎂 عيد ميلاد سعيد! 🎂 / Happy Birthday! 🎂",
            description=(
                f"{interaction.user.mention} أرسل هدية بقيمة **{recipient_amount} {COIN_EMOJI}** بمناسبة عيد ميلادك! 🎉\n"
                f"{interaction.user.mention} sent a gift worth **{recipient_amount} {COIN_EMOJI}** for your birthday! 🎉"
            ),
            color=discord.Color.pink(),
        )
        if self.message_input.value:
            embed.add_field(name="رسالة / Message", value=self.message_input.value, inline=False)

        log_details = (
            f"أرسل هدية: المبلغ {amount} BLZ، الضريبة {tax}، المستلم {target_member.name}، "
            f"الرسالة: {self.message_input.value}"
        )
        await async_log_action(interaction.user.id, "BDAY_GIFT", log_details)

        try:
            if os.path.exists(birthday_image_path):
                file = discord.File(birthday_image_path, filename="happy_birthday.png")
                embed.set_image(url="attachment://happy_birthday.png")
                await target_member.send(embed=embed, file=file)
            else:
                gift_image_url = await create_birthday_gift_image(
                    target_member, amount, self.message_input.value
                )
                if gift_image_url and gift_image_url.startswith(('http://', 'https://')):
                    embed.set_image(url=gift_image_url)
                await target_member.send(embed=embed)
            await interaction.followup.send(
                f"✅ تم إرسال الهدية إلى {target_member.mention}!\n"
                f"✅ Gift sent to {target_member.mention}!",
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "✅ تم التحويل لكن المستلم لا يقبل DM!\n"
                "✅ Transfer completed but recipient does not accept DMs!",
                ephemeral=True,
            )

        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass


# ==========================================
# Uncle Shamshon Views / Modal
# ==========================================

class UncleShamshonAnswerView(discord.ui.View):
    def __init__(self, user_id, mood, question_ar, question_en, initial_msg):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.mood = mood
        self.question_ar = question_ar
        self.question_en = question_en
        self.initial_msg = initial_msg

    @discord.ui.button(label="💬 الرد / Answer", style=discord.ButtonStyle.primary)
    async def answer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await async_log_action(
            self.user_id, "UNCLE_SHAMSHON_QUESTION",
            f"Samson mood={self.mood} | Question (AR): {self.question_ar} | Question (EN): {self.question_en}"
        )
        await interaction.response.send_modal(
            UncleShamshonAnswerModal(
                self.user_id, self.mood, self.question_ar, self.question_en,
                initial_msg=self.initial_msg,
            )
        )
        self.stop()

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await safe_delete_message(self.initial_msg)
        view = UncleShamshonCancelConfirmView(self.user_id, self.mood)
        embed = discord.Embed(
            title="⚠️ تأكيد الإلغاء / Cancel Confirmation",
            description="هل أنت متأكد من إلغاء التحدي؟\nAre you sure you want to cancel the challenge?",
            color=discord.Color.red(),
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        self.stop()


class UncleShamshonCancelConfirmView(discord.ui.View):
    def __init__(self, user_id, mood):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.mood = mood

    @discord.ui.button(label="✅ نعم، أريد الإلغاء / Yes, Cancel", style=discord.ButtonStyle.danger)
    async def confirm_cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send("❌ تم الإلغاء.\n❌ Cancelled.", ephemeral=True)
        self.stop()
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass

    @discord.ui.button(label="🔙 عودة / Back", style=discord.ButtonStyle.secondary)
    async def go_back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "❌ تم إلغاء الإلغاء.\n❌ Cancellation cancelled.", ephemeral=True
        )
        self.stop()
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass


class UncleShamshonAnswerModal(discord.ui.Modal):
    def __init__(self, user_id, mood, question_ar, question_en, initial_msg=None):
        super().__init__(title="🎭 Uncle Samson / العم شمشون")
        self.user_id = user_id
        self.mood = mood
        self.question_ar = question_ar
        self.question_en = question_en
        self.initial_msg = initial_msg
        self.answer_input = discord.ui.TextInput(
            label="Answer / أجب على السؤال",
            style=discord.TextStyle.long, required=True,
            placeholder="اكتب إجابتك هنا... / Write your answer here...",
        )
        self.add_item(self.answer_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await async_log_action(
            self.user_id, "UNCLE_SHAMSHON_SUBMIT",
            f"Mood: {self.mood} | Question (AR): {self.question_ar} | "
            f"Question (EN): {self.question_en} | Answer: {self.answer_input.value}"
        )
        embed = discord.Embed(
            title="🎭 العم شمشون يفكر... / Uncle Samson is thinking...",
            description=(
                f"إجابتك: {self.answer_input.value}\n\nالعم يقرر...\n"
                f"Your answer: {self.answer_input.value}\n\nHe decides..."
            ),
            color=discord.Color.orange(),
        )
        thinking_msg = await interaction.followup.send(embed=embed, ephemeral=True)
        await asyncio.sleep(2)
        await safe_delete_message(thinking_msg)

        if self.mood == "angry":
            penalty = await async_get_config_int('uncle_angry_penalty') or 200
            penalty_chance = await async_get_config_int('uncle_angry_penalty_chance') or 60
            if random.random() * 100 < penalty_chance:
                await async_update_balance(self.user_id, -penalty, "Uncle Samson angry penalty")
                result_msg = (
                    f"😡 العم شمشون غاضب! خصم {penalty} {COIN_EMOJI}.\n"
                    f"😡 Uncle Samson is angry! Deducted {penalty} {COIN_EMOJI}."
                )
                await async_log_action(self.user_id, "UNCLE_SHAMSHON_ANGRY_PENALTY", f"خصم {penalty}")
            else:
                result_msg = (
                    "😡 العم شمشون غاضب لكنه عفا عنك! لا خصم.\n"
                    "😡 Uncle Samson is angry but forgave you! No penalty."
                )
                await async_log_action(self.user_id, "UNCLE_SHAMSHON_ANGRY_FORGIVE", "عفا")
        elif self.mood == "normal":
            like_chance = await async_get_config_int('uncle_normal_like_chance') or 50
            rewards_str = await async_get_config_str('uncle_normal_rewards') or '400,500,600,700,800'
            rewards = [int(x.strip()) for x in rewards_str.split(',') if x.strip().isdigit()]
            if not rewards:
                rewards = [400, 500, 600, 700, 800]
            if random.random() * 100 < like_chance:
                reward = random.choice(rewards)
                await async_update_balance(self.user_id, reward, "Uncle Samson normal reward")
                result_msg = (
                    f"😐 العم شمشون بمزاج عادي، إجابتك جيدة! حصلت على {reward} {COIN_EMOJI}.\n"
                    f"😐 Uncle Samson is in a normal mood, your answer is good! You got {reward} {COIN_EMOJI}."
                )
                await async_log_action(self.user_id, "UNCLE_SHAMSHON_NORMAL_REWARD", f"مكافأة {reward}")
            else:
                result_msg = (
                    "😐 العم شمشون بمزاج عادي، لم تعجبه إجابتك. لا مكافأة ولا خصم.\n"
                    "😐 Uncle Samson is in a normal mood, he didn't like your answer. No reward or penalty."
                )
                await async_log_action(self.user_id, "UNCLE_SHAMSHON_NORMAL_REJECT", "رفض")
        else:
            rewards_str = await async_get_config_str('uncle_happy_rewards') or '1000,1500,Flashbang,Shield,X4 Ticket'
            rewards = [x.strip() for x in rewards_str.split(',') if x.strip()]
            if not rewards:
                rewards = ['1000', '1500', 'Flashbang', 'Shield', 'X4 Ticket']
            reward = random.choice(rewards)
            if reward.isdigit():
                reward_val = int(reward)
                await async_update_balance(self.user_id, reward_val, "Uncle Samson happy reward")
                result_msg = (
                    f"😊 العم شمشون سعيد جدًا! حصلت على {reward_val} {COIN_EMOJI}.\n"
                    f"😊 Uncle Samson is very happy! You got {reward_val} {COIN_EMOJI}."
                )
                await async_log_action(self.user_id, "UNCLE_SHAMSHON_HAPPY_REWARD_COINS", f"{reward_val} coins")
            else:
                item_map = {
                    "Flashbang": "flashbang_count",
                    "Shield": "shield_count",
                    "X4 Ticket": "ticket_count",
                }
                col = item_map.get(reward)
                if col:
                    async with _db_pool.acquire() as conn:
                        await conn.execute(
                            f"UPDATE users SET {col} = {col} + 1 WHERE user_id = $1", self.user_id
                        )
                    result_msg = (
                        f"😊 العم شمشون سعيد جدًا! حصلت على **{reward}**.\n"
                        f"😊 Uncle Samson is very happy! You got **{reward}**."
                    )
                    await async_log_action(self.user_id, "UNCLE_SHAMSHON_HAPPY_REWARD_ITEM", f"{reward}")
                else:
                    await async_update_balance(self.user_id, 1000, "Uncle Samson happy fallback")
                    result_msg = (
                        f"😊 العم شمشون سعيد جدًا! حصلت على 1000 {COIN_EMOJI} (بديل).\n"
                        f"😊 Uncle Samson is very happy! You got 1000 {COIN_EMOJI} (fallback)."
                    )
                    await async_log_action(self.user_id, "UNCLE_SHAMSHON_HAPPY_REWARD_FALLBACK", "1000 coins")

        result_embed = discord.Embed(
            title="🎭 قرار العم شمشون / Uncle Samson's Decision",
            description=result_msg,
            color=discord.Color.gold(),
        )
        result_msg_obj = await interaction.followup.send(embed=result_embed, ephemeral=True)

        if self.initial_msg is not None:
            await safe_delete_message(self.initial_msg)

        async def delete_result():
            await asyncio.sleep(10)
            await safe_delete_message(result_msg_obj)

        asyncio.create_task(delete_result())


# ==========================================
# Shop — items, discount cycle, dropdown, purchase
# ==========================================

SHOP_ITEMS_LIST = [
    'flashbang', 'shield', 'espresso_basic', 'espresso_pro',
    'ticket', 'ghost', 'lucky_arrow', 'time_freeze',
    'advanced_shield', 'arrow_reflect', 'protection_bundle',
    'smuggle_role', 'kamikaze_role', 'joker_role',
    'bladz_miner',
]

# Bundle product — one charge, three items, one atomic database transaction.
PROTECTION_BUNDLE_ITEMS = ("advanced_shield", "time_freeze", "ghost")
PROTECTION_BUNDLE_COLUMNS = (
    "advanced_shield_count", "time_freeze_count", "ghost_count",
)

DISCOUNT_GROUPS = [
    (0.7, [5, 10, 20]),
    (0.2, [25, 30, 35, 40]),
    (0.07, [45, 50, 55, 60]),
    (0.03, [65, 70]),
]


async def generate_discount_cycle():
    num_items = 1 if random.random() < 0.8 else 2
    available = [i for i in SHOP_ITEMS_LIST if i != 'bladz_miner']
    selected = random.sample(available, min(num_items, len(available)))
    discounts = {}
    for item in selected:
        r = random.random()
        cumulative = 0
        chosen_group = DISCOUNT_GROUPS[-1]
        for prob, values in DISCOUNT_GROUPS:
            cumulative += prob
            if r <= cumulative:
                chosen_group = (prob, values)
                break
        discounts[item] = random.choice(chosen_group[1])
    return discounts


async def get_discount_cycle():
    offer_item = await get_config_str('daily_offer_item')
    offer_discount = await get_config_int('daily_offer_discount')
    offer_expiry_str = await get_config_str('daily_offer_expiry')
    now_utc = datetime.now(timezone.utc)
    if offer_item and offer_discount > 0 and offer_expiry_str:
        try:
            expiry = datetime.fromisoformat(offer_expiry_str)
            if now_utc < expiry:
                return {offer_item: offer_discount}, expiry
        except Exception:
            pass

    async with db_lock:
        expiry_str = await get_config_str('discount_cycle_expiry')
        now_utc = datetime.now(timezone.utc)
        if expiry_str:
            try:
                expiry = datetime.fromisoformat(expiry_str)
                if now_utc < expiry:
                    items_str = await get_config_str('discount_items')
                    try:
                        discounts = json.loads(items_str) if items_str else {}
                        return discounts, expiry
                    except Exception:
                        pass
            except Exception:
                pass
        discounts = await generate_discount_cycle()
        new_expiry = now_utc + timedelta(hours=24)
        await set_config_str('discount_items', json.dumps(discounts))
        await set_config_str('discount_cycle_expiry', new_expiry.isoformat())
        return discounts, new_expiry


async def get_discounted_price(item_key):
    discounts, _expiry = await get_discount_cycle()
    if item_key in discounts:
        percent = discounts[item_key]
        base = await get_price(item_key)
        discounted = int(base * (1 - percent / 100))
        return discounted, percent
    return await get_price(item_key), 0


async def get_current_discount():
    discounts, _expiry = await get_discount_cycle()
    return discounts


# ==========================================
# Smuggler Buy / Sell Control Panels
# ==========================================

class SmugglerBuyPanelSelect(discord.ui.Select):
    def __init__(self, offers=None, prices=None):
        item_keys = list(offers) if offers else list(SMUGGLER_ITEM_MAP.keys())
        prices = prices or {}
        options = []
        for item_key in item_keys:
            label = SMUGGLER_PANEL_LABELS.get(item_key, item_key)
            if item_key in prices:
                label = f"{label} — {prices[item_key]} BLZ"
            options.append(discord.SelectOption(label=label[:100], value=item_key))
        super().__init__(
            custom_id="smuggler_buy_select",
            placeholder="🛒 اختر أيتم من عرض اليوم / Select today's item...",
            options=options[:25],
            min_values=1, max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        item_key = self.values[0]
        if item_key not in SMUGGLER_ITEM_MAP:
            await send_smuggler_notification(
                f"🤨 <@{interaction.user.id}>، هذا الأيتم موب في مخزني. جرّب شيء ثاني. 😂"
            )
            return

        if interaction.channel_id != SMUGGLER_CHANNEL_ID:
            try:
                await interaction.followup.send(
                    "❌ يجب استخدام هذا الزر في روم The Smuggler فقط.\n"
                    "❌ This control panel only works in The Smuggler room.",
                    ephemeral=True,
                )
            except Exception:
                pass
            return

        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await send_smuggler_notification(
                f"🚫 <@{interaction.user.id}> محظور اقتصادياً: {econ_ban}"
            )
            return
        shop_ban = await async_is_shop_banned(interaction.user.id)
        if shop_ban:
            await send_smuggler_notification(
                f"🚫 <@{interaction.user.id}> محظور من المتجر! السبب: {shop_ban}"
            )
            return

        price_key, col_name = SMUGGLER_ITEM_MAP[item_key]
        base_price = await get_price(price_key)
        daily_price = await smuggler_offer_price(item_key)
        if daily_price is None:
            await send_smuggler_notification(
                f"🤨 <@{interaction.user.id}>، هذا الأيتم مش ضمن عرض اليوم. شوف العرض الجديد في القناة. 😏"
            )
            return
        limit_key = f"smuggler_{item_key}"
        can_buy, purchased = await async_check_daily_purchase_limit(
            interaction.user.id, limit_key, 1
        )
        if not can_buy:
            await send_smuggler_notification(
                f"📉 <@{interaction.user.id}>، وصلت للحد اليومي لـ **{item_key}** ({purchased}). بكره لك عرض جديد. 😉"
            )
            return
        buy_price = daily_price

        async with db_lock:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
                )
                bal = row['balance'] if row else 1000
                if bal < buy_price:
                    await send_smuggler_notification(
                        f"💸 <@{interaction.user.id}>، تحتاج {buy_price} {COIN_EMOJI} والمحفظة مش مكسوفة بس ناقصة. 😅"
                    )
                    return
                await conn.execute(
                    f"UPDATE users SET balance = balance - $1, {col_name} = {col_name} + 1 WHERE user_id = $2",
                    buy_price, interaction.user.id,
                )
        await async_record_daily_purchase(interaction.user.id, limit_key, 1)
        await async_log_action(
            interaction.user.id, "SMUGGLER_PANEL_BUY",
            f"Bought {item_key} for {buy_price} BLZ via Buy Panel (base={base_price}, daily offer)"
        )
        await send_smuggler_notification(
            f"🕵️‍♂️ تمام! <@{interaction.user.id}> اشترى **{item_key}** بـ {buy_price} {COIN_EMOJI} "
            f"(السعر الأساسي {base_price}). صفقة اليوم معتبرة. 😏"
        )
        try:
            await interaction.followup.send(
                f"✅ تم الشراء بنجاح! {item_key} – {buy_price} {COIN_EMOJI}",
                ephemeral=True,
            )
        except Exception:
            pass
        await update_daily_task_progress(interaction.user.id, "shop", 1)


class SmugglerBuyPanelView(discord.ui.View):
    def __init__(self, offers=None, prices=None):
        super().__init__(timeout=None)
        self.add_item(SmugglerBuyPanelSelect(offers, prices))


class SmugglerSellPanelSelect(discord.ui.Select):
    def __init__(self, custom_id="smuggler_sell_select"):
        options = []
        for item_key in SMUGGLER_ITEM_MAP.keys():
            label = SMUGGLER_PANEL_LABELS.get(item_key, item_key)
            options.append(discord.SelectOption(label=label[:100], value=item_key))
        super().__init__(
            custom_id=custom_id,
            placeholder="💰 اختر أيتم للبيع (المهرب يدفع 50%) / Select an item to sell (Smuggler pays 50%)...",
            options=options[:25],
            min_values=1, max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        item_key = self.values[0]
        if item_key not in SMUGGLER_ITEM_MAP:
            await send_smuggler_notification(
                f"🤨 <@{interaction.user.id}>، هذا موب من بضايعي. 😂"
            )
            return

        if interaction.channel_id != SMUGGLER_CHANNEL_ID:
            try:
                await interaction.followup.send(
                    "❌ يجب استخدام هذا الزر في روم The Smuggler فقط.\n"
                    "❌ This control panel only works in The Smuggler room.",
                    ephemeral=True,
                )
            except Exception:
                pass
            return

        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await send_smuggler_notification(
                f"🚫 <@{interaction.user.id}> محظور اقتصادياً: {econ_ban}"
            )
            return
        shop_ban = await async_is_shop_banned(interaction.user.id)
        if shop_ban:
            await send_smuggler_notification(
                f"🚫 <@{interaction.user.id}> محظور من المتجر! السبب: {shop_ban}"
            )
            return

        price_key, col_name = SMUGGLER_ITEM_MAP[item_key]
        base_price = await get_price(price_key)
        sell_price = int(base_price * 0.50)

        async with db_lock:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"SELECT {col_name} FROM users WHERE user_id = $1", interaction.user.id
                )
                if not row or row[col_name] <= 0:
                    await send_smuggler_notification(
                        f"📦 <@{interaction.user.id}>، انت ما عندك {item_key}! كيف تبيع شيء ما تملكه؟ 😐"
                    )
                    return
                await conn.execute(
                    f"UPDATE users SET {col_name} = {col_name} - 1, balance = balance + $1 WHERE user_id = $2",
                    sell_price, interaction.user.id,
                )
        await async_log_action(
            interaction.user.id, "SMUGGLER_PANEL_SELL",
            f"Sold {item_key} for {sell_price} BLZ via Sell Panel (base={base_price}, 50%)"
        )
        await send_smuggler_notification(
            f"🕵️‍♂️ تمام! <@{interaction.user.id}> باع **{item_key}** بـ {sell_price} {COIN_EMOJI}. صفقة نظيفة. 😏"
        )
        try:
            await interaction.followup.send(
                f"✅ تم البيع بنجاح! {item_key} – {sell_price} {COIN_EMOJI}",
                ephemeral=True,
            )
        except Exception:
            pass


class SmugglerSellPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(SmugglerSellPanelSelect())


def _build_smuggler_buy_embed(offers=None, prices=None):
    prices = prices or {}
    if offers:
        stock_lines = "\n".join(
            f"• {SMUGGLER_PANEL_LABELS.get(k, k)} — **{prices.get(k, '?')} {COIN_EMOJI}**"
            for k in offers
        )
    else:
        stock_lines = "—"
    embed = discord.Embed(
        title="🕵️ The Smuggler — عرض اليوم المتجدد / Daily Rotating Stock",
        description=(
            "**أهلاً بك في مخبأ المهرب! 🕵️‍♂️**\n\n"
            "**عروض اليوم / Today's offers:**\n"
            f"{stock_lines}\n\n"
            "• 3 عناصر عشوائية يومياً بأسعار متذبذبة (85%–115%).\n"
            "• 2–3 وحدات لكل لاعب لكل أيتم يومياً.\n"
            "• الرتب غير متوفرة في هذا المخبأ.\n\n"
            "*3 random items daily, prices fluctuate 85%–115% of base.*\n"
            "• Select an item from the dropdown to buy 1 unit.\n"
            "• Daily per-player limit: 2–3 units per item.\n"
            "• Roles are NOT sold here."
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_image(url="attachment://buy-image.png")
    embed.set_footer(text="The Smuggler · Daily Stock · refreshes 00:00 UTC")
    return embed


def _build_smuggler_sell_embed():
    embed = discord.Embed(
        title="🕵️ The Smuggler — بيع الأيتمات (50%) / Sell Store Items (50%)",
        description=(
            "**المهرب يشتري منك! 💰**\n\n"
            "يشتري المهرب أي أيتم من مخزونك بنسبة **50% من سعر المتجر العادي**.\n"
            "• اختر أيتم من القائمة لبيع نسخة واحدة.\n"
            "• يجب أن تملك الأيتم في مخزونك.\n"
            "• الرتب غير قابلة للبيع.\n\n"
            "*The Smuggler pays **50% of the normal store price** for eligible items.*\n"
            "• Select an item from the dropdown to sell 1 unit.\n"
            "• You must own the item.\n"
            "• Roles cannot be sold."
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.set_image(url="attachment://sell-image.png")
    embed.set_footer(text="The Smuggler · Sell Panel · 50%")
    return embed


async def _publish_smuggler_panels(channel: discord.TextChannel):
    for key in (SMUGGLER_BUY_PANEL_KEY, SMUGGLER_SELL_PANEL_KEY):
        old_id = await get_config_int(key)
        if old_id:
            try:
                old_msg = await channel.fetch_message(int(old_id))
                await old_msg.delete()
            except Exception:
                pass

    offers, prices = await get_smuggler_daily_offers()
    buy_file = None
    buy_embed = _build_smuggler_buy_embed(offers, prices)
    buy_image_path = os.path.join(BASE_DIR, "assets", "buy-image.png")
    if os.path.exists(buy_image_path):
        buy_file = discord.File(buy_image_path, filename="buy-image.png")
        buy_msg = await channel.send(
            embed=buy_embed, view=SmugglerBuyPanelView(offers, prices), file=buy_file
        )
    else:
        buy_msg = await channel.send(
            embed=buy_embed, view=SmugglerBuyPanelView(offers, prices)
        )
    await set_smuggler_buy_panel_id(buy_msg.id)

    sell_file = None
    sell_embed = _build_smuggler_sell_embed()
    sell_image_path = os.path.join(BASE_DIR, "assets", "sell-image.png")
    if os.path.exists(sell_image_path):
        sell_file = discord.File(sell_image_path, filename="sell-image.png")
        sell_msg = await channel.send(embed=sell_embed, view=SmugglerSellPanelView(), file=sell_file)
    else:
        sell_msg = await channel.send(embed=sell_embed, view=SmugglerSellPanelView())
    await set_smuggler_sell_panel_id(sell_msg.id)
    await set_config_str('smuggler_panel_date', _smuggler_today())

    return buy_msg, sell_msg


@BOT.command(name="setup-smuggler")
@commands.has_permissions(administrator=True)
async def setup_smuggler(ctx):
    if ctx.channel.id != SMUGGLER_CHANNEL_ID:
        await ctx.send(
            f"❌ يجب استخدام هذا الأمر في روم The Smuggler فقط (<#{SMUGGLER_CHANNEL_ID}>).\n"
            f"❌ This command can only be used in The Smuggler channel (<#{SMUGGLER_CHANNEL_ID}>).",
            delete_after=15,
        )
        return
    try:
        buy_msg, sell_msg = await _publish_smuggler_panels(ctx.channel)
    except Exception as e:
        try:
            await ctx.send(f"❌ فشل إنشاء اللوحات: {e}\n❌ Failed to publish panels: {e}", delete_after=15)
        except Exception:
            pass
        print(f"[SmugglerSetup] Failed: {e}")
        return
    await async_log_action(
        ctx.author.id, "SMUGGLER_SETUP",
        f"Published Buy panel msg={buy_msg.id} and Sell panel msg={sell_msg.id} in channel={ctx.channel.id}"
    )
    try:
        await ctx.message.delete()
    except Exception:
        pass


# ==========================================
# Today's Smuggler Stock (single persistent message)
# ==========================================

_smuggler_message_lock = asyncio.Lock()


class SmugglerDailyView(discord.ui.View):
    """Persistent Buy/Sell selects attached to the single daily stock message."""

    def __init__(self, items=None, prices=None):
        super().__init__(timeout=None)
        self.add_item(SmugglerBuyPanelSelect(items, prices, custom_id="smuggler_daily_buy"))
        self.add_item(SmugglerSellPanelSelect(custom_id="smuggler_daily_sell"))

# ==========================================
# Shop quantity modal / dropdown / purchase
# ==========================================

class ShopQuantityModal(discord.ui.Modal):
    def __init__(self, item_key, unit_price):
        super().__init__(title="كمية الشراء / Purchase Quantity")
        self.item_key = item_key
        self.unit_price = unit_price
        placeholder = f"{item_key} – {unit_price} BLZ لكل وحدة"
        self.qty_input = discord.ui.TextInput(
            label="الكمية (1-50)",
            placeholder=placeholder,
            default="1",
            max_length=2,
            required=True,
        )
        self.add_item(self.qty_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        try:
            quantity = int(self.qty_input.value.strip())
            if quantity < 1 or quantity > 50:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "❌ الكمية غير صحيحة (1-50).\n❌ Invalid quantity (1-50).", ephemeral=True
            )
            return
        can_purchase, _purchased = await async_check_daily_purchase_limit(
            interaction.user.id, self.item_key, quantity
        )
        if not can_purchase:
            limit = await async_get_daily_limit(self.item_key)
            await interaction.response.send_message(
                f"❌ لقد تجاوزت الحد اليومي لـ {self.item_key}! (الحد: {limit})\n"
                f"❌ You exceeded daily limit for {self.item_key}! (limit: {limit})",
                ephemeral=True,
            )
            return
        total_price = self.unit_price * quantity
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
            )
            balance = row['balance'] if row else 1000
        embed = discord.Embed(
            title="🛒 تأكيد الشراء / Confirm Purchase",
            description=(
                f"**الأيتم / Item:** {self.item_key}\n"
                f"**الكمية / Quantity:** {quantity}\n"
                f"**السعر الإجمالي / Total:** {total_price} {COIN_EMOJI}\n"
                f"**رصيدك بعد الشراء / Your balance after purchase:** {balance - total_price} {COIN_EMOJI}"
            ),
            color=discord.Color(WHITE_ACCENT),
        )
        view = ConfirmPurchaseView(interaction.user.id, self.item_key, quantity, total_price)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        try:
            confirm_msg = await interaction.original_response()
            asyncio.create_task(schedule_delete(confirm_msg, PURCHASE_CONFIRM_TTL_SECONDS))
        except Exception as e:
            print(f"[PurchaseConfirm] Failed to schedule auto-delete: {e}")


class ShopDropdown(discord.ui.Select):
    ITEM_EMOJIS = {
        "flashbang": "💥",
        "shield": "🛡️",
        "espresso_basic": "☕",
        "espresso_pro": "☕",
        "ticket": "🎰",
        "ghost": "👻",
        "lucky_arrow": "🎯",
        "time_freeze": "⏳",
        "advanced_shield": "🛡️",
        "arrow_reflect": "🪞",
        "smuggle_role": "🕵️",
        "kamikaze_role": "💣",
        "joker_role": "🦹",
        "bladz_miner": "⛏️",
        "protection_bundle": "🎁",
    }
    ITEM_NAMES = {
        "flashbang": "Flashbang",
        "shield": "Shield",
        "espresso_basic": "Espresso Basic",
        "espresso_pro": "Espresso Pro",
        "ticket": "Lucky Ticket",
        "ghost": "Ghost",
        "lucky_arrow": "Lucky Arrow",
        "time_freeze": "Time Freeze",
        "advanced_shield": "Advanced Shield",
        "arrow_reflect": "Arrow Reflect",
        "smuggle_role": "Smuggler Role [45m]",
        "kamikaze_role": "Kamikaze Role (Permanent)",
        "joker_role": "Joker Role (Permanent)",
        "bladz_miner": "BLADZ Miner",
        "protection_bundle": "Protection Bundle (Adv Shield + Freeze + Ghost)",
    }

    def __init__(self, price_cache, discounted_prices):
        self.price_cache = price_cache or {}
        self.discounted_prices = discounted_prices or {}
        options = []
        for item_key in SHOP_ITEMS_LIST:
            item_name = self.ITEM_NAMES.get(item_key, item_key)
            item_emoji = self.ITEM_EMOJIS.get(item_key, "🪙")
            base_price = self.price_cache.get(item_key, 1000)
            discounted, discount_percent = self.discounted_prices.get(item_key, (base_price, 0))
            if discount_percent > 0:
                label = (
                    f"{item_emoji} {item_name} - {discounted} "
                    f"({discount_percent}% OFF 🔥)"
                )
                option_emoji = DISCOUNT_PARTIAL
            else:
                label = f"{item_emoji} {item_name} - {base_price}"
                option_emoji = COIN_PARTIAL
            if len(label) > 100:
                label = label[:97] + "..."
            options.append(
                discord.SelectOption(label=label, value=item_key, emoji=option_emoji)
            )
        super().__init__(
            placeholder="اختر أيتم أو رتبة للشراء... / Select an item or role to buy...",
            options=options[:25],
        )

    async def callback(self, interaction: discord.Interaction):
        if not await ensure_user_registered(interaction):
            return
        ban_reason = await async_is_shop_banned(interaction.user.id)
        if ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {ban_reason}",
                ephemeral=True,
            )
            return
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.response.send_message(
                f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
            )
            return

        item = self.values[0]
        discounted_price, discount_percent = self.discounted_prices.get(
            item, (self.price_cache.get(item, 1000), 0)
        )
        base_price = self.price_cache.get(item, 1000)

        if item == "protection_bundle":
            await interaction.response.defer(ephemeral=True)
            view = ConfirmPurchaseView(
                interaction.user.id, item, 1, discounted_price, is_bundle=True
            )
            price_display = (
                f"{strike_text(str(base_price))} {COIN_EMOJI} → {discounted_price} {COIN_EMOJI} "
                f"({discount_percent}% OFF) {DISCOUNT_EMOJI}"
                if discount_percent > 0 else f"{base_price} {COIN_EMOJI}"
            )
            embed = discord.Embed(
                title="🎁 تأكيد الحزمة / Confirm Bundle",
                description=(
                    "**Advanced Shield + Time Freeze + Ghost**\n"
                    f"**السعر / Price:** {price_display}\n"
                    "خصم واحد، ثلاثة أيتمات / One charge, three items."
                ),
                color=discord.Color(WHITE_ACCENT),
            )
            confirm_msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            try:
                asyncio.create_task(schedule_delete(confirm_msg, PURCHASE_CONFIRM_TTL_SECONDS))
            except Exception as e:
                print(f"[BundleConfirm] Failed to schedule auto-delete: {e}")
            return

        if item in ROLE_SHOP_ITEMS:
            await interaction.response.defer(ephemeral=True)
            view = ConfirmPurchaseView(interaction.user.id, item, 1, discounted_price)
            if discount_percent > 0:
                price_display = (
                    f"{strike_text(str(base_price))} {COIN_EMOJI} → "
                    f"{discounted_price} {COIN_EMOJI} "
                    f"**({discount_percent}% OFF)** {DISCOUNT_EMOJI}"
                )
            else:
                price_display = f"{base_price} {COIN_EMOJI}"
            embed = discord.Embed(
                title="🛒 تأكيد الشراء / Confirm Purchase",
                description=f"**الرتبة / Role:** {item}\n**السعر / Price:** {price_display}",
                color=discord.Color(WHITE_ACCENT),
            )
            confirm_msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            try:
                asyncio.create_task(schedule_delete(confirm_msg, PURCHASE_CONFIRM_TTL_SECONDS))
            except Exception as e:
                print(f"[PurchaseConfirm] Failed to schedule auto-delete: {e}")
        else:
            await interaction.response.send_modal(ShopQuantityModal(item, discounted_price))


class ConfirmPurchaseView(discord.ui.View):
    def __init__(self, user_id, item, quantity, total_price, is_bundle: bool = False):
        super().__init__(timeout=60)
        self.user_id = user_id
        self.item = item
        self.quantity = quantity
        self.total_price = total_price
        self.is_bundle = is_bundle
        self.confirmed = False

    @discord.ui.button(label="✅ تأكيد / Confirm", style=discord.ButtonStyle.success)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا ليس لك!\n❌ This is not for you!", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.followup.send(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        self.confirmed = True
        self.stop()
        try:
            if interaction.message:
                await safe_delete_message(interaction.message)
        except Exception as e:
            print(f"[PurchaseConfirm] Failed to delete confirmation on confirm: {e}")
        if self.is_bundle:
            await process_bundle_purchase_execute(interaction, self.total_price)
        else:
            await process_shop_purchase_execute(interaction, self.item, self.quantity, self.total_price)

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا ليس لك!\n❌ This is not for you!", ephemeral=True
            )
            return
        self.stop()
        try:
            await interaction.response.defer()
        except Exception:
            pass
        try:
            if interaction.message:
                await safe_delete_message(interaction.message)
        except Exception as e:
            print(f"[CancelPurchase] Failed to delete confirmation message: {e}")


def get_item_column(item_name: str) -> str:
    raw = item_name.lower().strip().replace("-", "_").replace(" ", "_")
    col = resolve_trade_column(item_name)
    if col:
        return col
    normalized = normalize_price_key(item_name)
    col = TRADE_ITEM_ALIASES.get(normalized)
    if col:
        return col
    raise ValueError(f"Unknown item: {item_name}")


async def send_item_balance_dm(user: discord.User, action: str, item: str = None,
                               quantity: int = None, amount: int = None,
                               executor: discord.User = None):
    try:
        embed = discord.Embed(title="🔔 تحديث حسابك / Account Update", color=discord.Color(WHITE_ACCENT))
        embed.add_field(name="📌 الإجراء / Action", value=action, inline=False)
        if item:
            embed.add_field(name="📦 العنصر / Item",
                            value=f"{item} x{quantity}" if quantity else item, inline=False)
        if amount is not None:
            embed.add_field(name="💰 العملات / BLZ", value=f"{amount} {COIN_EMOJI}", inline=False)
        if executor:
            embed.add_field(name="👤 من قبل / By", value=executor.mention, inline=False)
        embed.set_footer(text=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'))
        await user.send(embed=embed)
    except discord.Forbidden:
        pass
    except Exception as e:
        print(f"[DM] Failed to send DM to {user.id}: {e}")


async def get_daily_limit(item_type):
    return await get_config_int(f'daily_limit_{item_type}')


async def check_daily_purchase_limit(user_id, item_type, quantity):
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    limit = await get_daily_limit(item_type)
    if limit is None or limit == 0:
        return True, 0
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT purchased_today, last_purchase_date FROM user_daily_limits "
            "WHERE user_id = $1 AND item_type = $2",
            user_id, item_type,
        )
        if row:
            if row['last_purchase_date'] != today:
                purchased = 0
            else:
                purchased = row['purchased_today']
        else:
            purchased = 0
        if purchased + quantity > limit:
            return False, purchased
        return True, purchased


async def record_daily_purchase(user_id, item_type, quantity):
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (user_id, item_type) DO UPDATE SET
                purchased_today = user_daily_limits.purchased_today + EXCLUDED.purchased_today,
                last_purchase_date = EXCLUDED.last_purchase_date
            """,
            user_id, item_type, quantity, today,
        )


async def process_shop_purchase_execute(interaction, item, quantity, total_price):
    limit = await get_daily_limit(item)
    async with db_lock:
        async with _db_pool.acquire() as conn:
            if limit is not None and limit > 0:
                today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
                row = await conn.fetchrow(
                    "SELECT purchased_today, last_purchase_date FROM user_daily_limits "
                    "WHERE user_id = $1 AND item_type = $2 FOR UPDATE",
                    interaction.user.id, item,
                )
                if row and row['last_purchase_date'] == today:
                    purchased = row['purchased_today']
                else:
                    purchased = 0
                if purchased + quantity > limit:
                    await interaction.followup.send(
                        f"❌ لقد تجاوزت الحد اليومي لـ {item}! (الحد: {limit})\n"
                        f"❌ You exceeded daily limit for {item}! (limit: {limit})",
                        ephemeral=True,
                    )
                    return

            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", interaction.user.id
            )
            bal = row['balance'] if row else 1000
            if bal < total_price:
                await interaction.followup.send(
                    f"❌ رصيدك غير كافٍ! تحتاج {total_price} {COIN_EMOJI}.\n"
                    f"❌ Insufficient balance! Need {total_price} {COIN_EMOJI}.",
                    ephemeral=True,
                )
                return
            if item == "bladz_miner":
                existing = await conn.fetchval(
                    "SELECT 1 FROM miners WHERE owner_id=$1", interaction.user.id
                )
                if existing:
                    await interaction.followup.send(
                        "❌ تملك ماكينة تعدين بالفعل — لا يمكن شراء أخرى.\n"
                        "❌ You already own a BLADZ Miner — cannot buy another.",
                        ephemeral=True,
                    )
                    return
            await conn.execute(
                "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                total_price, interaction.user.id,
            )
            await conn.execute(
                "UPDATE users SET total_spent = total_spent + $1 WHERE user_id = $2",
                total_price, interaction.user.id,
            )
            if limit is not None and limit > 0:
                today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
                await conn.execute(
                    """
                    INSERT INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (user_id, item_type) DO UPDATE SET
                        purchased_today = user_daily_limits.purchased_today + EXCLUDED.purchased_today,
                        last_purchase_date = EXCLUDED.last_purchase_date
                    """,
                    interaction.user.id, item, quantity, today,
                )

            msg = None
            if item == "smuggle_role":
                expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=45)
                await conn.execute(
                    """
                    INSERT INTO active_effects (user_id, guild_id, effect_type, expire_time)
                    VALUES ($1, $2, 'smuggler', $3)
                    ON CONFLICT (user_id, effect_type) DO UPDATE SET expire_time = EXCLUDED.expire_time
                    """,
                    interaction.user.id, interaction.guild.id, expire_dt,
                )
                try:
                    r = interaction.guild.get_role(ROLE_SMUGGLER_ID)
                    if r:
                        await interaction.user.add_roles(r)
                except Exception:
                    pass
                asyncio.create_task(
                    schedule_smuggler_role_removal(interaction.user, interaction.guild.id, expire_dt)
                )
                await register_managed_role(
                    interaction.user.id, interaction.guild.id, ROLE_SMUGGLER_ID,
                    expire_dt, source="shop:smuggle_role",
                )
                msg = (
                    f"🕵️ تم شراء رتبة المهرب لمدة 45 دقيقة!\n"
                    f"توجه إلى روم <#{SMUGGLER_CHANNEL_ID}> للاستفادة من الرتبة.\n\n"
                    f"🕵️ Smuggler role bought for 45 minutes!\n"
                    f"Head to <#{SMUGGLER_CHANNEL_ID}> to use it."
                )
            elif item == "kamikaze_role":
                await conn.execute(
                    "UPDATE users SET kamikaze_uses = kamikaze_uses + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                try:
                    r = interaction.guild.get_role(ROLE_KAMIKAZE_ID)
                    if r and r not in interaction.user.roles:
                        await interaction.user.add_roles(r)
                except Exception:
                    pass
                msg = "💣 تم شراء رتبة المفجّر (دائمة)!\n💣 Kamikaze role bought (permanent)!"
            elif item == "joker_role":
                await conn.execute(
                    "UPDATE users SET joker_trolls = 1 WHERE user_id = $1", interaction.user.id
                )
                try:
                    r = interaction.guild.get_role(ROLE_JOKER_ID)
                    if r and r not in interaction.user.roles:
                        await interaction.user.add_roles(r)
                except Exception:
                    pass
                msg = "🦹 تم شراء رتبة الجوكر (دائمة، محاولة واحدة)!\n🦹 Joker role bought (permanent, 1 attempt)!"
            elif item == "bladz_miner":
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                next_at = now + timedelta(seconds=MINER_CYCLE_SECONDS)
                await conn.execute(
                    "INSERT INTO miners (owner_id, purchased_at, status, next_eligible_at) "
                    "VALUES ($1, $2, 'working', $3) ON CONFLICT (owner_id) DO NOTHING",
                    interaction.user.id, now, next_at,
                )
                msg = (
                    f"<:iconovenwashingmachineclock1:1563915274527445142> تم شراء BLADZ Miner بنجاح! أول إنتاج بعد 24 ساعة.\n"
                    f"<:iconovenwashingmachineclock1:1563915274527445142> BLADZ Miner purchased! First cycle in 24h."
                )
            elif item == "lucky_arrow":
                await conn.execute(
                    "UPDATE users SET lucky_arrow_count = lucky_arrow_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x {EMOJI_TARGET} Lucky Arrow بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x {EMOJI_TARGET} Lucky Arrow! Deducted {total_price} {COIN_EMOJI}."
                )
            elif item == "time_freeze":
                await conn.execute(
                    "UPDATE users SET time_freeze_count = time_freeze_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x {EMOJI_CLOCK} Time Freeze بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x {EMOJI_CLOCK} Time Freeze! Deducted {total_price} {COIN_EMOJI}."
                )
            elif item == "advanced_shield":
                await conn.execute(
                    "UPDATE users SET advanced_shield_count = advanced_shield_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x 🛡️ Advanced Shield بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x 🛡️ Advanced Shield! Deducted {total_price} {COIN_EMOJI}."
                )
            elif item == "arrow_reflect":
                await conn.execute(
                    "UPDATE users SET arrow_reflect_count = arrow_reflect_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x 🪞 Arrow Reflect بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x 🪞 Arrow Reflect! Deducted {total_price} {COIN_EMOJI}."
                )
            elif item == "espresso_basic":
                await conn.execute(
                    "UPDATE users SET espresso_count = espresso_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x ☕ Espresso Basic بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x ☕ Espresso Basic! Deducted {total_price} {COIN_EMOJI}."
                )
            elif item == "espresso_pro":
                await conn.execute(
                    "UPDATE users SET espresso_pro_count = espresso_pro_count + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x ☕ Espresso Pro بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x ☕ Espresso Pro! Deducted {total_price} {COIN_EMOJI}."
                )
            else:
                col_name = f"{item}_count"
                await conn.execute(
                    f"UPDATE users SET {col_name} = {col_name} + $1 WHERE user_id = $2",
                    quantity, interaction.user.id,
                )
                msg = (
                    f"✅ تم شراء {quantity}x {item} بنجاح! تم خصم {total_price} {COIN_EMOJI}.\n"
                    f"✅ Successfully bought {quantity}x {item}! Deducted {total_price} {COIN_EMOJI}."
                )

    await async_log_action(interaction.user.id, "BUY_SHOP", f"اشترى {quantity}x {item} بمبلغ {total_price}")
    await check_and_update_buyer_role(interaction.user)
    await update_daily_task_progress(interaction.user.id, "shop", 1)

    if msg:
        result_msg = await interaction.followup.send(msg, ephemeral=True)

        async def delete_result():
            await asyncio.sleep(5)
            await safe_delete_message(result_msg)

        asyncio.create_task(delete_result())


async def process_bundle_purchase_execute(interaction, total_price):
    """Atomically charge once and grant all three protection-bundle items."""
    limit = await get_daily_limit("protection_bundle")
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                if limit is not None and limit > 0:
                    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
                    row = await conn.fetchrow(
                        "SELECT purchased_today, last_purchase_date FROM user_daily_limits "
                        "WHERE user_id = $1 AND item_type = $2 FOR UPDATE",
                        interaction.user.id, "protection_bundle",
                    )
                    purchased = row['purchased_today'] if row and row['last_purchase_date'] == today else 0
                    if purchased + 1 > limit:
                        await interaction.followup.send(
                            f"❌ لقد تجاوزت الحد اليومي للحزمة! (الحد: {limit})\n"
                            f"❌ You exceeded the daily limit for the bundle! (limit: {limit})",
                            ephemeral=True,
                        )
                        return
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", interaction.user.id
                )
                bal = row['balance'] if row else 1000
                if bal < total_price:
                    await interaction.followup.send(
                        f"❌ رصيدك غير كافٍ! تحتاج {total_price} {COIN_EMOJI}.\n"
                        f"❌ Insufficient balance! Need {total_price} {COIN_EMOJI}.",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                    total_price, interaction.user.id,
                )
                await conn.execute(
                    "UPDATE users SET total_spent = total_spent + $1 WHERE user_id = $2",
                    total_price, interaction.user.id,
                )
                for col in PROTECTION_BUNDLE_COLUMNS:
                    await conn.execute(
                        f"UPDATE users SET {col} = {col} + 1 WHERE user_id = $1",
                        interaction.user.id,
                    )
                if limit is not None and limit > 0:
                    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
                    await conn.execute(
                        """
                        INSERT INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date)
                        VALUES ($1, $2, $3, $4)
                        ON CONFLICT (user_id, item_type) DO UPDATE SET
                            purchased_today = user_daily_limits.purchased_today + EXCLUDED.purchased_today,
                            last_purchase_date = EXCLUDED.last_purchase_date
                        """,
                        interaction.user.id, "protection_bundle", 1, today,
                    )

    await async_log_action(
        interaction.user.id, "BUY_SHOP",
        f"اشترى 1x Protection Bundle (Advanced Shield + Time Freeze + Ghost) بمبلغ {total_price}",
    )
    await check_and_update_buyer_role(interaction.user)
    await update_daily_task_progress(interaction.user.id, "shop", 1)
    result_msg = await interaction.followup.send(
        f"🎁 تم شراء حزمة الحماية! حصلت على: Advanced Shield + Time Freeze + Ghost.\n"
        f"🎁 Protection Bundle purchased! You received: Advanced Shield + Time Freeze + Ghost.\n"
        f"💰 الخصم مرة واحدة / Single charge: {total_price} {COIN_EMOJI}",
        ephemeral=True,
    )

    async def delete_result():
        await asyncio.sleep(5)
        await safe_delete_message(result_msg)

    asyncio.create_task(delete_result())


# ==========================================
# Edit Panel Modals
# ==========================================

class EditPanelModal(discord.ui.Modal):
    def __init__(self, initial_ar, initial_en):
        super().__init__(title="Edit Hub Info")
        self.ar = discord.ui.TextInput(
            label="Info Arabic", style=discord.TextStyle.long,
            required=False, default=initial_ar, max_length=4000,
        )
        self.en = discord.ui.TextInput(
            label="Info English", style=discord.TextStyle.long,
            required=False, default=initial_en, max_length=4000,
        )
        self.add_item(self.ar)
        self.add_item(self.en)

    async def on_submit(self, interaction: discord.Interaction):
        if not await ensure_user_registered(interaction):
            return
        await async_set_config_str('info_text_ar', self.ar.value)
        await async_set_config_str('info_text_en', self.en.value)
        await interaction.response.send_message(
            "✅ تم حفظ النص!\n✅ Text saved!", ephemeral=True
        )


class SingleLangInfoModal(discord.ui.Modal):
    def __init__(self, lang, initial):
        title = "Edit Info (AR)" if lang == 'ar' else "Edit Info (EN)"
        super().__init__(title=title)
        self.lang = lang
        self.input = discord.ui.TextInput(
            label=f"Info ({'عربي' if lang == 'ar' else 'English'})",
            style=discord.TextStyle.long,
            required=False, default=initial, max_length=4000,
        )
        self.add_item(self.input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await ensure_user_registered(interaction):
            return
        if self.lang == 'ar':
            await async_set_config_str('info_text_ar', self.input.value)
        else:
            await async_set_config_str('info_text_en', self.input.value)
        await interaction.response.send_message(
            "✅ تم حفظ التعديل!\n✅ Edit saved!", ephemeral=True
        )


class ControlPanelInfoModal(discord.ui.Modal):
    def __init__(self, initial_ar, initial_en):
        super().__init__(title="نص لوحة التحكم / CP Text")
        self.ar = discord.ui.TextInput(
            label="Arabic / النص العربي",
            style=discord.TextStyle.long,
            required=False, default=initial_ar, max_length=4000,
        )
        self.en = discord.ui.TextInput(
            label="English / النص الإنجليزي",
            style=discord.TextStyle.long,
            required=False, default=initial_en, max_length=4000,
        )
        self.add_item(self.ar)
        self.add_item(self.en)

    async def on_submit(self, interaction: discord.Interaction):
        if not await ensure_user_registered(interaction):
            return
        await async_set_config_str('cp_info_text_ar', self.ar.value)
        await async_set_config_str('cp_info_text_en', self.en.value)
        await interaction.response.send_message(
            "✅ تم حفظ نص لوحة التحكم!\n✅ Control Panel text saved!", ephemeral=True
        )


# ==========================================
# Balance Card rendering
# ==========================================

def create_balance_card(username, balance, discord_id, date_str):
    BASE_DIR_LOCAL = os.path.dirname(os.path.abspath(__file__))
    TEMPLATE_PATH = os.path.join(BASE_DIR_LOCAL, "balance_template.png")
    FONT_REGULAR = os.path.join(BASE_DIR_LOCAL, "fonts", "Poppins-Regular.ttf")
    FONT_MEDIUM = os.path.join(BASE_DIR_LOCAL, "fonts", "Poppins-Medium.ttf")
    img = Image.open(TEMPLATE_PATH)
    draw = ImageDraw.Draw(img)

    try:
        font_username = ImageFont.truetype(FONT_REGULAR, 30)
    except Exception:
        font_username = ImageFont.load_default()
    try:
        font_balance = ImageFont.truetype(FONT_MEDIUM, 28)
    except Exception:
        font_balance = ImageFont.load_default()
    try:
        font_id = ImageFont.truetype(FONT_REGULAR, 49)
    except Exception:
        font_id = ImageFont.load_default()
    try:
        font_date = ImageFont.truetype(FONT_REGULAR, 27)
    except Exception:
        font_date = ImageFont.load_default()

    draw.text((684, 180), str(username), font=font_username, fill="#FFFFFF")
    draw.text((706, 284), str(balance), font=font_balance, fill="#FFFFFF")

    discord_id_str = str(discord_id)
    current_font_id = font_id
    bbox = draw.textbbox((0, 0), discord_id_str, font=current_font_id)
    text_width = bbox[2] - bbox[0]
    if text_width > 544:
        for size in range(48, 45, -1):
            try:
                current_font_id = ImageFont.truetype(FONT_REGULAR, size)
            except Exception:
                current_font_id = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), discord_id_str, font=current_font_id)
            text_width = bbox[2] - bbox[0]
            if text_width <= 544:
                break

    draw.text((57, 415), discord_id_str, font=current_font_id, fill="#FFFFFF")
    draw.text((78, 485), str(date_str), font=font_date, fill="#FFFFFF")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


# ==========================================
# Feedback Modal + Button
# ==========================================

class FeedbackModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="📝 Feedback / Suggestions / Complaints")
        self.feedback_input = discord.ui.TextInput(
            label="Your message / رسالتك",
            style=discord.TextStyle.long,
            required=True,
            max_length=1800,
            placeholder="اكتب رأيك، اقتراحك، أو شكواك هنا... / Write your feedback here...",
        )
        self.add_item(self.feedback_input)

    async def on_submit(self, interaction: discord.Interaction):
        text = self.feedback_input.value.strip()
        if not text:
            await interaction.response.send_message(
                "❌ لا يمكن إرسال رسالة فارغة.\n❌ Cannot send an empty message.",
                ephemeral=True,
            )
            return

        channel = BOT.get_channel(FEEDBACK_CHANNEL_ID)
        if channel is None:
            try:
                channel = await BOT.fetch_channel(FEEDBACK_CHANNEL_ID)
            except Exception as e:
                print(f"[Feedback] Failed to fetch channel {FEEDBACK_CHANNEL_ID}: {e}")
                channel = None

        if channel is None:
            await interaction.response.send_message(
                "❌ تعذّر إرسال الملاحظة حالياً (قناة الاستقبال غير متاحة).\n"
                "❌ Could not send your feedback right now (target channel unavailable).",
                ephemeral=True,
            )
            return

        avatar_url = interaction.user.display_avatar.url
        message_body = text[:1024] if len(text) <= 1024 else text[:1021] + "..."

        embed = discord.Embed(
            title="📝 ملاحظة / اقتراح / شكوى — Feedback",
            color=discord.Color.from_rgb(255, 255, 255),
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_author(
            name=str(interaction.user),
            icon_url=str(avatar_url),
        )
        embed.set_thumbnail(url=str(avatar_url))
        embed.add_field(
            name="👤 العضو / User",
            value=f"{interaction.user.mention}\n`{interaction.user.id}`",
            inline=False,
        )
        embed.add_field(
            name="💬 الرسالة / Message",
            value=message_body if message_body else "—",
            inline=False,
        )
        embed.set_footer(text="Blade X — Feedback System")

        try:
            await channel.send(embed=embed)
        except Exception as e:
            print(f"[Feedback] Failed to send feedback to {FEEDBACK_CHANNEL_ID}: {e}")
            await interaction.response.send_message(
                "❌ حدث خطأ أثناء إرسال الملاحظة، حاول مرة أخرى لاحقاً.\n"
                "❌ An error occurred while sending your feedback, please try again later.",
                ephemeral=True,
            )
            return

        await async_log_action(
            interaction.user.id, "FEEDBACK_SUBMIT",
            f"Feedback submitted: {text[:200]}",
        )
        await interaction.response.send_message(
            "✅ تم إرسال ملاحظتك بنجاح!\n✅ Your feedback has been sent successfully!",
            ephemeral=True,
        )


# ==========================================
# Warrior Break card + Break view
# ==========================================

async def _show_warrior_break_card(interaction, user_id):
    """Show the Warrior Break card (with break.png image) — for a break day."""
    embed = discord.Embed(
        title=render_emoji("🏖️ استراحة محارب! / Warrior Break!"),
        description=render_emoji(
            "🎉 حصلت على **استراحة محارب** اليوم!\n"
            "• يمكنك الحصول على **1000** عملة.\n"
            "• أنت معفى من مهام اليوم.\n"
            "• ستستأنف مهامك اليومية غدًا.\n"
            "• اضغط الزر أدناه للحصول على المكافأة.\n\n"
            "*🎉 You got **Warrior Break** today!*\n"
            "• You can claim **1000** coins.\n"
            "• You're exempt from today's tasks.\n"
            "• Daily tasks resume tomorrow.\n"
            "• Click the button below to claim your reward."
        ),
        color=discord.Color(WHITE_ACCENT),
    )

    file = None
    for candidate in (
        os.path.join(BASE_DIR, "break.png"),
        os.path.join(BASE_DIR, "assets", "break.png"),
    ):
        if os.path.exists(candidate):
            try:
                file = discord.File(candidate, filename="break.png")
                embed.set_image(url="attachment://break.png")
                break
            except Exception as exc:
                print(f"[WarriorBreak] Failed to load {candidate}: {exc}")
                file = None

    view = WarriorBreakView(user_id)
    if file is not None:
        await interaction.followup.send(embed=embed, file=file, view=view, ephemeral=True)
    else:
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


class WarriorBreakView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=180)
        self.user_id = user_id

    @discord.ui.button(label="🏖️ استراحة محارب! / Warrior Break!", style=discord.ButtonStyle.success)
    async def break_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        await _consume_warrior_break(interaction, self.user_id)


async def _consume_warrior_break(interaction: discord.Interaction, user_id: int):
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    granted = False
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT task_id, assigned_date, break_available, break_used, completed, rewarded "
                    "FROM daily_tasks WHERE user_id = $1 FOR UPDATE",
                    user_id,
                )
                if not row or row['assigned_date'] != today:
                    await interaction.followup.send(
                        "❌ لا توجد استراحة نشطة اليوم.\n❌ No active Warrior Break today.",
                        ephemeral=True,
                    )
                    return
                if not row['break_available']:
                    await interaction.followup.send(
                        "❌ استراحة المحارب غير متاحة لك اليوم.\n❌ Warrior Break is not available for you today.",
                        ephemeral=True,
                    )
                    return
                if row['break_used']:
                    await interaction.followup.send(
                        "❌ استخدمت استراحة المحارب مسبقاً اليوم.\n❌ You already used Warrior Break today.",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE daily_tasks SET break_used = TRUE, completed = TRUE, rewarded = TRUE "
                    "WHERE user_id = $1 AND assigned_date = $2",
                    user_id, today,
                )
                granted = True

    if not granted:
        return

    async with db_lock:
        await async_update_balance(user_id, 1000, "Warrior Break reward")

    await async_log_action(
        user_id, "DAILY_TASK_BREAK_USED",
        "Warrior Break claimed — 1000 coins granted."
    )

    embed = discord.Embed(
        title=render_emoji("🏖️ استراحة محارب! / Warrior Break!"),
        description=render_emoji(
            "✅ تم استلام استراحة المحارب!\n"
            "• حصلت على **1000** عملة.\n"
            "• أنت معفى من مهمة اليوم.\n"
            "• ستستأنف مهامك اليومية غدًا.\n\n"
            "*✅ Warrior Break claimed!*\n"
            "• You received **1000** coins.\n"
            "• You are exempt from today's task.\n"
            "• Daily tasks resume tomorrow.*"
        ),
        color=discord.Color(WHITE_ACCENT),
    )

    break_image_path = None
    for candidate in (
        os.path.join(BASE_DIR, "break.png"),
        os.path.join(BASE_DIR, "assets", "break.png"),
    ):
        if os.path.exists(candidate):
            break_image_path = candidate
            break

    if break_image_path:
        try:
            file = discord.File(break_image_path, filename="break.png")
            embed.set_image(url="attachment://break.png")
            await interaction.followup.send(embed=embed, file=file, ephemeral=True)
            return
        except Exception as exc:
            print(f"[WarriorBreak] asset load failed: {exc}")

    await interaction.followup.send(embed=embed, ephemeral=True)

    # ==========================================
# Control Panel View
# ==========================================

class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(emoji=EMOJI_ITEMS_MENU, style=discord.ButtonStyle.secondary,
                       custom_id="cp_items_menu", row=0)
    async def items_menu_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        view = ItemsSubMenuView(interaction.user.id, interaction.guild_id)
        embed = discord.Embed(
            title="🎯 استخدام الأيتمات / Use Items",
            description="اختر الأيتم الذي تريد استخدامه:\nSelect the item you want to use:",
            color=discord.Color(WHITE_ACCENT),
        )
        local_image = os.path.join(BASE_DIR, "use-items-image.png")
        if os.path.exists(local_image):
            file = discord.File(local_image, filename="use-items-image.png")
            embed.set_image(url="attachment://use-items-image.png")
            msg = await interaction.followup.send(embed=embed, view=view, file=file, ephemeral=True)
        else:
            image_url = await async_get_config_str('use_items_image')
            if image_url and image_url.startswith(('http://', 'https://')):
                embed.set_image(url=image_url)
            msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)

        async def delete_use_items():
            await asyncio.sleep(30)
            await safe_delete_message(msg)

        asyncio.create_task(delete_use_items())

    @discord.ui.button(emoji=EMOJI_SHOP, style=discord.ButtonStyle.secondary,
                       custom_id="cp_shop", row=0)
    async def shop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        t0 = time.perf_counter()
        prices = await get_all_prices()
        discounts, _expiry = await get_discount_cycle()
        price_cache = {k: (prices.get(k) if prices.get(k) is not None else await async_get_price(k))
                       for k in SHOP_ITEMS_LIST}
        discounted_prices = {}
        for k in SHOP_ITEMS_LIST:
            pct = discounts.get(k, 0)
            base = price_cache[k]
            discounted_prices[k] = (int(base * (1 - pct / 100)) if pct else base, pct)
        print(f"[Shop] prepared in {(time.perf_counter() - t0) * 1000:.1f} ms")

        view = discord.ui.View()
        view.add_item(ShopDropdown(price_cache, discounted_prices))
        msg = await send_panel(
            interaction,
            content=(
                "🛒 **المتجر / Shop**\n"
                "اختر عنصرًا أو رتبة للشراء من القائمة أدناه.\n"
                "Select an item or role below to purchase."
            ),
            view=view,
            ephemeral=True,
        )
        asyncio.create_task(schedule_delete(msg, 120))

    @discord.ui.button(emoji=EMOJI_INV, style=discord.ButtonStyle.secondary,
                       custom_id="cp_inv", row=0)
    async def inv_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        embed = await async_build_advanced_inventory(interaction.user.id, interaction.guild_id)
        view = InventoryActionView(interaction.user.id, interaction.guild_id, "ar")
        msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)

        async def delete_inv():
            await asyncio.sleep(180)
            await safe_delete_message(msg)

        asyncio.create_task(delete_inv())

    @discord.ui.button(emoji=EMOJI_BAL, style=discord.ButtonStyle.secondary,
                       custom_id="cp_bal", row=0)
    async def bal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        if not await ensure_user_registered(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
            )
            bal = row['balance'] if row else 1000
        try:
            date_str = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            buffer = create_balance_card(
                username=interaction.user.name,
                balance=bal,
                discord_id=interaction.user.id,
                date_str=date_str,
            )
            file = discord.File(buffer, filename="balance_card.png")
            msg = await interaction.followup.send(file=file, ephemeral=True)

            async def delete_bal():
                await asyncio.sleep(30)
                await safe_delete_message(msg)

            asyncio.create_task(delete_bal())
            return
        except Exception as e:
            print(f"[Balance Card] Failed: {e}")

        progress, user_bal, max_bal = await async_get_balance_progress(interaction.user.id)
        goal = await async_get_next_goal(interaction.user.id)
        history = await async_get_balance_log(interaction.user.id)
        embed = discord.Embed(title="💰 رصيدك / Your Balance", color=discord.Color(WHITE_ACCENT))
        embed.add_field(name="📊 الرصيد / Balance", value=f"**{bal} {COIN_EMOJI}**", inline=False)
        embed.add_field(
            name="📈 التقدم / Progress",
            value=f"{progress}\nمن أعلى رصيد: {max_bal} {COIN_EMOJI}\nFrom max balance: {max_bal} {COIN_EMOJI}",
            inline=False,
        )
        embed.add_field(name="🎯 الهدف القادم / Next Goal", value=goal or "🚀 لا توجد أهداف! / No goals!", inline=False)
        embed.add_field(name="📜 آخر الحركات / Recent Activity", value=history, inline=False)
        embed.set_footer(text=f"🏆 المركز: #{await async_get_user_rank(interaction.user.id)}")
        msg = await interaction.followup.send(embed=embed, ephemeral=True)

        async def delete_bal():
            await asyncio.sleep(30)
            await safe_delete_message(msg)

        asyncio.create_task(delete_bal())

    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.secondary,
                       custom_id="cp_use_ticket", row=1)
    async def use_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        await use_ticket_logic(interaction)

    @discord.ui.button(emoji=EMOJI_TRADE, style=discord.ButtonStyle.secondary,
                       custom_id="cp_trade", row=1)
    async def trade_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(TradeModal())

    @discord.ui.button(emoji=EMOJI_SEND, style=discord.ButtonStyle.secondary,
                       custom_id="cp_transfer", row=1)
    async def transfer_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(TransferCoinsModal())

    @discord.ui.button(emoji=EMOJI_LB, style=discord.ButtonStyle.secondary,
                       custom_id="cp_lb", row=1)
    async def lb_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10"
            )
        embed = discord.Embed(
            title=f"🏆 أفضل 10 محافظ {COIN_EMOJI} / TOP 10 WALLETS",
            color=discord.Color.gold(),
        )
        for idx, row in enumerate(rows, 1):
            embed.add_field(
                name=f"#{idx}",
                value=f"<@{row['user_id']}> - **{row['balance']} {COIN_EMOJI}**",
                inline=False,
            )
        msg = await interaction.followup.send(embed=embed, ephemeral=True)

        async def delete_leaderboard():
            await asyncio.sleep(30)
            await safe_delete_message(msg)

        asyncio.create_task(delete_leaderboard())

    @discord.ui.button(emoji=EMOJI_GIFT, style=discord.ButtonStyle.secondary,
                       custom_id="cp_bday", row=2)
    async def bday_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(BirthdayGiftModal())

    @discord.ui.button(emoji=EMOJI_CALENDAR, style=discord.ButtonStyle.secondary,
                       custom_id="cp_daily_tasks", row=2)
    async def daily_tasks_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT task_id, progress, required, reward_type, reward_value, assigned_date, "
                "completed, rewarded, break_available, break_used "
                "FROM daily_tasks WHERE user_id = $1",
                interaction.user.id,
            )

        stale_removed = row and row['task_id'] in (11, 12, 13)
        break_used_today = bool(row and row['assigned_date'] == today and row['break_used'])
        needs_new = (not row) or (row['assigned_date'] != today) or stale_removed
        if break_used_today:
            needs_new = False

        if needs_new:
            # Roll EXCLUSIVELY: either Warrior Break day OR a real task day — never both
            break_rate = await get_config_int(TASK_BREAK_RATE_KEY)
            if break_rate is None:
                break_rate = DEFAULT_TASK_BREAK_RATE
            is_break_day = (random.random() * 100) < break_rate

            if is_break_day:
                task_id = 0
                required = 0
                reward_type = "warrior_break"
                reward_value = 1000
                break_available = True
                progress = 0
                completed = False
                break_used = False
            else:
                task_id = random.choice([1, 2, 3, 6, 7, 8, 9, 10, 14, 15, 16, 17, 18, 19, 20])
                required, reward_type, reward_value = generate_task_requirements(task_id)
                break_available = False
                progress = 0
                completed = False
                break_used = False

            async with _db_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO daily_tasks (user_id, task_id, progress, required, reward_type,
                                             reward_value, assigned_date, completed, rewarded,
                                             break_available, break_used)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, FALSE, FALSE, $8, FALSE)
                    ON CONFLICT (user_id) DO UPDATE SET
                        task_id = EXCLUDED.task_id,
                        progress = EXCLUDED.progress,
                        required = EXCLUDED.required,
                        reward_type = EXCLUDED.reward_type,
                        reward_value = EXCLUDED.reward_value,
                        assigned_date = EXCLUDED.assigned_date,
                        completed = FALSE,
                        rewarded = FALSE,
                        break_available = EXCLUDED.break_available,
                        break_used = FALSE
                    """,
                    interaction.user.id, task_id, progress, required, reward_type,
                    reward_value, today, break_available,
                )
        else:
            task_id = row['task_id']
            progress = row['progress']
            required = row['required']
            reward_type = row['reward_type']
            reward_value = row['reward_value']
            completed = row['completed']
            break_available = bool(row['break_available'])
            break_used = bool(row['break_used'])

        # CASE A: Break day, not yet claimed → show Warrior Break card ONLY
        if break_available and not break_used:
            await _show_warrior_break_card(interaction, interaction.user.id)
            return

        # CASE B: Break day, already claimed → short info
        if break_available and break_used:
            embed = discord.Embed(
                title=render_emoji("🏖️ استراحة محارب! / Warrior Break!"),
                description=render_emoji(
                    "لقد استخدمت استراحة المحارب اليوم. عد غدًا!\n"
                    "You've already used your Warrior Break today. Come back tomorrow!"
                ),
                color=discord.Color(WHITE_ACCENT),
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        # CASE C: Normal daily task — show the full task embed
        task_desc = get_task_description(task_id)
        task_name = get_task_name(task_id)

        embed = discord.Embed(
            title=render_emoji("🎯 المهام اليومية / Daily Tasks"),
            color=discord.Color(WHITE_ACCENT),
        )
        embed.add_field(
            name=render_emoji("📌 " + task_name),
            value=render_emoji(task_desc + "\n" + get_task_description_en(task_id)),
            inline=False,
        )
        if completed:
            status = render_emoji("✅ تم إكمال المهمة! / Task completed!")
        else:
            status = f"{progress}/{required}"
        embed.add_field(
            name=render_emoji("📊 التقدم / Progress"),
            value=status,
            inline=False,
        )

        if reward_type == "blz":
            embed.add_field(
                name=render_emoji("💰 المكافأة / Reward"),
                value=f"{reward_value} {COIN_EMOJI}",
                inline=False,
            )
        else:
            embed.add_field(
                name=render_emoji("🎁 المكافأة / Reward"),
                value=f"{reward_value}x {reward_type}",
                inline=False,
            )

        now = datetime.now(timezone.utc)
        next_day = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        time_left = next_day - now
        hours, remainder = divmod(time_left.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        embed.add_field(
            name=render_emoji("⏳ الوقت المتبقي / Time left"),
            value=f"{hours}h {minutes}m {seconds}s",
            inline=False,
        )

        image_path = os.path.join(BASE_DIR, "Daily task.png")
        if os.path.exists(image_path):
            file = discord.File(image_path, filename="Daily task.png")
            embed.set_image(url="attachment://Daily task.png")
            msg = await interaction.followup.send(embed=embed, file=file, ephemeral=True)
        else:
            msg = await interaction.followup.send(embed=embed, ephemeral=True)

        async def delete_daily_task_msg():
            await asyncio.sleep(30)
            await safe_delete_message(msg)

        asyncio.create_task(delete_daily_task_msg())

    @discord.ui.button(
        emoji=discord.PartialEmoji(name=FEEDBACK_EMOJI_NAME, id=FEEDBACK_EMOJI_ID),
        style=discord.ButtonStyle.secondary,
        custom_id="cp_feedback", row=2,
    )
    async def feedback_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await interaction.response.send_modal(FeedbackModal())
        except Exception as e:
            print(f"[Feedback] Failed to open modal: {e}")
            try:
                await interaction.response.send_message(
                    "❌ تعذّر فتح نموذج الملاحظات، حاول لاحقاً.\n"
                    "❌ Could not open the feedback form, try again later.",
                    ephemeral=True,
                )
            except Exception:
                pass

    @discord.ui.button(emoji=EMOJI_INFO, style=discord.ButtonStyle.secondary,
                       custom_id="cp_info_manual", row=2)
    async def info_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await ensure_user_registered(interaction):
            return
        view = InfoExplanationView()
        await interaction.response.send_message(view=view, ephemeral=True)
        msg = await interaction.original_response()

        async def delete_info():
            await asyncio.sleep(180)
            await safe_delete_message(msg)

        asyncio.create_task(delete_info())


# ==========================================
# Daily Tasks helpers
# ==========================================

def get_task_name(task_id):
    tasks = {
        1: "📝 أرسل 5 رسائل / Send 5 messages",
        2: "📝 أرسل 10 رسائل / Send 10 messages",
        3: "📝 أرسل 15 رسالة / Send 15 messages",
        6: "🖼️ أرسل 3 صور / Send 3 images",
        7: "🖼️ أرسل 5 صور / Send 5 images",
        8: "🖼️ أرسل 8 صور / Send 8 images",
        9: "🎬 أرسل 2 فيديوهات / Send 2 videos",
        10: "🎬 أرسل 4 فيديوهات / Send 4 videos",
        14: "🎤 اقضِ 10 دقائق في الصوت / Spend 10 min in voice",
        15: "🎤 اقضِ 20 دقيقة في الصوت / Spend 20 min in voice",
        16: "🎤 اقضِ 30 دقيقة في الصوت / Spend 30 min in voice",
        17: "💥 استخدم أيتم / Use an item",
        18: "🛒 اشترِ من المتجر / Buy from shop",
        19: "🤝 نفذ مقايضة / Perform a trade",
        20: "📦 افتح صندوق الحظ / Open a Lucky Box",
    }
    return tasks.get(task_id, "مهمة / Task")


def get_task_description(task_id):
    descriptions = {
        1: "أرسل 5 رسائل في أي قناة.",
        2: "أرسل 10 رسائل في أي قناة.",
        3: "أرسل 15 رسالة في أي قناة.",
        6: "أرسل 3 صور أو ملفات.",
        7: "أرسل 5 صور أو ملفات.",
        8: "أرسل 8 صور أو ملفات.",
        9: "أرسل 2 فيديوهات.",
        10: "أرسل 4 فيديوهات.",
        14: "اقضِ 10 دقائق في غرفة صوتية مع آخرين.",
        15: "اقضِ 20 دقيقة في غرفة صوتية مع آخرين.",
        16: "اقضِ 30 دقيقة في غرفة صوتية مع آخرين.",
        17: "استخدم أي أيتم من مخزونك (فلاش، درع، إسبريسو، تذكرة، شبح، سهم حظ، تجميد، انعكاس).",
        18: "قم بشراء أي أيتم من المتجر.",
        19: "نفذ عملية مقايضة ناجحة مع عضو آخر.",
        20: "افتح صندوق الحظ (Lucky Box) من لوحة التحكم.",
    }
    return descriptions.get(task_id, "أكمل المهمة.")


def get_task_description_en(task_id):
    descriptions = {
        1: "Send 5 messages in any channel.",
        2: "Send 10 messages in any channel.",
        3: "Send 15 messages in any channel.",
        6: "Send 3 images or files.",
        7: "Send 5 images or files.",
        8: "Send 8 images or files.",
        9: "Send 2 videos.",
        10: "Send 4 videos.",
        14: "Spend 10 minutes in a voice channel with others.",
        15: "Spend 20 minutes in a voice channel with others.",
        16: "Spend 30 minutes in a voice channel with others.",
        17: "Use any item from your inventory (Flash, Shield, Espresso, Ticket, Ghost, Lucky Arrow, Freeze, Reflect).",
        18: "Buy any item from the shop.",
        19: "Complete a successful trade with another member.",
        20: "Open a Lucky Box from the control panel.",
    }
    return descriptions.get(task_id, "Complete the task.")


def generate_task_requirements(task_id):
    if task_id in (4, 5, 11, 12, 13):
        task_id = random.choice([1, 2, 3, 6, 7, 9, 14, 15, 17, 18, 19, 20])

    if random.random() < 0.90:
        reward_type = "blz"
        if task_id in [1, 6, 9, 17, 18, 19, 20]:
            reward_value = 100
        elif task_id in [2, 7, 10, 14]:
            reward_value = 200
        elif task_id in [3, 8, 15]:
            reward_value = 300
        else:
            reward_value = 400
    else:
        qty = random.choice([1, 2, 3])
        if qty == 1:
            reward_type = "ticket"
        elif qty == 2:
            reward_type = "ticket_x2"
        else:
            reward_type = "ticket_x3"
        reward_value = qty

    required_map = {
        1: 5, 2: 10, 3: 15,
        6: 3, 7: 5, 8: 8,
        9: 2, 10: 4,
        14: 10, 15: 20, 16: 30,
        17: 1, 18: 1, 19: 1, 20: 1,
    }
    required = required_map.get(task_id, 10)
    return required, reward_type, reward_value


async def update_daily_task_progress(user_id, task_type, increment=1):
    try:
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT task_id, progress, required, completed, rewarded, break_used "
                    "FROM daily_tasks WHERE user_id = $1 AND assigned_date = $2 FOR UPDATE",
                    user_id, today,
                )
                if not row or row['completed'] or row['rewarded'] or row['break_used']:
                    return False
                task_id = row['task_id']
                task_type_map = {
                    "message": [1, 2, 3],
                    "media": [6, 7, 8],
                    "video": [9, 10],
                    "voice": [14, 15, 16],
                    "item": [17],
                    "shop": [18],
                    "trade": [19],
                    "luckybox": [20],
                }
                if task_id not in task_type_map.get(task_type, []):
                    return False
                await conn.execute(
                    "UPDATE daily_tasks SET progress = LEAST(progress + $1, required) "
                    "WHERE user_id = $2 AND assigned_date = $3 AND completed = FALSE AND rewarded = FALSE",
                    increment, user_id, today,
                )
                row2 = await conn.fetchrow(
                    "SELECT progress, required FROM daily_tasks "
                    "WHERE user_id = $1 AND assigned_date = $2 AND completed = FALSE AND rewarded = FALSE",
                    user_id, today,
                )
                if row2 and row2['progress'] >= row2['required']:
                    await conn.execute(
                        "UPDATE daily_tasks SET completed = TRUE WHERE user_id = $1 AND assigned_date = $2",
                        user_id, today,
                    )
                    task_completed = True
                else:
                    task_completed = False
        if task_completed:
            await complete_daily_task(user_id)
            return True
        return False
    except Exception as e:
        print(f"[Daily Tasks] Update error: {e}")
        return False


async def complete_daily_task(user_id):
    try:
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                result = await conn.execute(
                    """
                    UPDATE daily_tasks
                    SET rewarded = TRUE
                    WHERE user_id = $1 AND assigned_date = $2
                      AND completed = TRUE AND rewarded = FALSE AND break_used = FALSE
                    """,
                    user_id, today,
                )
                if result == "UPDATE 0":
                    return
                row = await conn.fetchrow(
                    "SELECT task_id, reward_type, reward_value, required, progress "
                    "FROM daily_tasks WHERE user_id = $1 AND assigned_date = $2",
                    user_id, today,
                )
                if not row:
                    return
                task_id, reward_type, reward_value, required, progress = row

        if await is_time_frozen_async(user_id):
            await async_log_action(
                user_id, "DAILY_TASK_SKIPPED_FROZEN",
                f"Task {task_id} reward skipped (Time Freeze active)"
            )
            return

        # Bonus reward rolls are permanently disabled — only the base task reward is granted.
        if reward_type == "blz":
            async with db_lock:
                await async_update_balance(user_id, reward_value, "Daily Task Reward")
        else:
            item_map = {
                "ticket": ("ticket_count", 1),
                "ticket_x2": ("ticket_count", 2),
                "ticket_x3": ("ticket_count", 3),
            }
            col, qty = item_map.get(reward_type, ("ticket_count", 1))
            async with db_lock:
                async with _db_pool.acquire() as conn:
                    await conn.execute(
                        f"UPDATE users SET {col} = {col} + $1 WHERE user_id = $2", qty, user_id
                    )

        await record_member_activity(user_id, "task")

        try:
            user_obj = await BOT.fetch_user(user_id)
            uname = f"{user_obj.name}#{user_obj.discriminator}" if user_obj else f"user_{user_id}"
        except Exception:
            uname = f"user_{user_id}"

        base_reward_display = (
            f"{reward_value} coins" if reward_type == "blz"
            else f"{reward_type} x{reward_value}"
        )
        log_details = (
            f"Member: {uname} ({user_id})\n"
            f"Task ID: {task_id}\n"
            f"Task Name: {get_task_name(task_id)}\n"
            f"Description: {get_task_description(task_id)}\n"
            f"Requirement: {required}\n"
            f"Progress: {progress}/{required}\n"
            f"Base Reward: {base_reward_display}\n"
            f"Bonus Rewards: none (disabled)\n"
            f"Break Used: No\n"
            f"Timestamp: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        await async_log_action(user_id, "DAILY_TASK_COMPLETE", log_details)

        try:
            user = await BOT.fetch_user(user_id)
        except Exception:
            user = None
        if user is None:
            return

        task_name = get_task_name(task_id)
        if reward_type == "blz":
            reward_display = f"{reward_value} {COIN_EMOJI}"
        else:
            qty = 1 if reward_type == "ticket" else (2 if reward_type == "ticket_x2" else 3)
            reward_display = f"{qty}x {reward_type}"

        embed = discord.Embed(
            title="🎉 **أكملت مهمتك اليومية!** / **Daily Task Completed!**",
            description=(
                f"🎉 **أكملت مهمتك اليومية!**\n\nالمهمة: {task_name}\nالمكافأة: {reward_display}\n"
                f"🎉 **Daily Task Completed!**\n\nTask: {task_name}\nReward: {reward_display}"
            ),
            color=discord.Color.green(),
        )
        try:
            await user.send(embed=embed)
        except Exception:
            pass
    except Exception as e:
        print(f"[Daily Tasks] Completion error: {e}")


# _grant_bonus_reward() was intentionally removed together with the daily-task
# bonus rolls. No caller remains; base rewards are granted in complete_daily_task().


# ==========================================
# /task-break-rate slash command
# ==========================================

@BOT.tree.command(name="task-break-rate",
                  description="ضبط نسبة ظهور استراحة محارب في المهام اليومية (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(percent="النسبة المئوية (0-100) / Percentage (0-100)")
async def slash_task_break_rate(interaction: discord.Interaction,
                                percent: app_commands.Range[int, 0, 100]):
    if not await is_admin_interaction(interaction):
        return
    await async_set_config_int(TASK_BREAK_RATE_KEY, int(percent))
    await interaction.response.send_message(
        f"✅ تم ضبط نسبة استراحة محارب إلى **{percent}%**.\n"
        f"✅ Warrior Break rate set to **{percent}%**.",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "TASK_BREAK_RATE_SET",
        f"Task break rate set to {percent}%"
    )


# ==========================================
# Items Sub-Menu View (with Round 11 Miner button)
# ==========================================

class ItemsSubMenuView(discord.ui.View):
    def __init__(self, user_id, guild_id):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.guild_id = guild_id
        # Apply dynamic emoji from registry cache to Miner button
        miner_emoji = _EMOJI_SUBS_CACHE.get("miner") or "<:iconovenwashingmachineclock1:1563915274527445142>"
        for child in self.children:
            if getattr(child, "custom_id", None) == "items_miner_btn":
                try:
                    if isinstance(miner_emoji, str) and miner_emoji.startswith("<"):
                        child.emoji = discord.PartialEmoji.from_str(miner_emoji)
                    else:
                        child.emoji = miner_emoji
                except Exception as exc:
                    print(f"[Emoji] Failed to set miner emoji: {exc}")
                break

    async def _shop_banned_guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return True
        if not await ensure_user_registered(interaction):
            return True
        shop_ban_reason = await async_is_shop_banned(interaction.user.id)
        if shop_ban_reason:
            await interaction.response.send_message(
                f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
                f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}",
                ephemeral=True,
            )
            return True
        return False

    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, label="Ghost", row=0)
    async def ghost_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT ghost_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['ghost_count'] <= 0:
                await interaction.response.send_message(
                    "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!\n"
                    "❌ You don't own this item in your inventory!",
                    ephemeral=True,
                )
                return
        await interaction.response.send_modal(GhostModal())

    @discord.ui.button(emoji=EMOJI_FLASH, style=discord.ButtonStyle.secondary, label="Flash", row=0)
    async def flash_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT flashbang_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['flashbang_count'] <= 0:
                await interaction.response.send_message(
                    "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!\n"
                    "❌ You don't own this item in your inventory!",
                    ephemeral=True,
                )
                return
        await interaction.response.send_modal(FlashbangModal())

    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.secondary, label="Espresso", row=0)
    async def espresso_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        await handle_espresso_use(interaction, self.user_id, self.guild_id)

    @discord.ui.button(emoji=EMOJI_LUCKY_ARROW, style=discord.ButtonStyle.secondary, label="Lucky Arrow", row=1)
    async def lucky_arrow_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT lucky_arrow_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['lucky_arrow_count'] <= 0:
                await interaction.response.send_message(
                    "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!\n"
                    "❌ You don't own this item in your inventory!",
                    ephemeral=True,
                )
                return
        await interaction.response.send_modal(LuckyArrowTargetModal(self.user_id, self.guild_id))
        await update_daily_task_progress(self.user_id, "item", 1)

    @discord.ui.button(emoji=EMOJI_TIME_FREEZE, style=discord.ButtonStyle.secondary, label="Time Freeze", row=1)
    async def time_freeze_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT time_freeze_count FROM users WHERE user_id = $1", self.user_id
            )
            if not row or row['time_freeze_count'] <= 0:
                await interaction.response.send_message(
                    "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!\n"
                    "❌ You don't own this item in your inventory!",
                    ephemeral=True,
                )
                return
        await interaction.response.send_modal(TimeFreezeTargetModal(self.user_id, self.guild_id))
        await update_daily_task_progress(self.user_id, "item", 1)

    @discord.ui.button(emoji=EMOJI_CASE, style=discord.ButtonStyle.secondary, label="Lucky Box", row=1)
    async def lucky_box_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        # Central, admin-configurable cooldown — checked before any balance change.
        if not await check_item_cooldown(interaction, interaction.user.id, "lucky_box"):
            return
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(
                f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
            )
            return

        price = await async_get_price("case")
        async with db_lock:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
                )
                bal = row['balance'] if row else 1000
                if bal < price:
                    await interaction.followup.send(
                        f"❌ رصيدك غير كافٍ! تحتاج {price} {COIN_EMOJI}.\n"
                        f"❌ Insufficient balance! Need {price} {COIN_EMOJI}.",
                        ephemeral=True,
                    )
                    return
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                    price, interaction.user.id,
                )
        # Recorded only after the box was paid for successfully.
        await consume_item_cooldown(interaction.user.id, "lucky_box")
        await update_daily_task_progress(interaction.user.id, "luckybox", 1)

        opening_msg = await interaction.followup.send(
            "🎲 جاري فتح الصندوق... / Opening the box...", ephemeral=True
        )
        await asyncio.sleep(1.5)
        await safe_delete_message(opening_msg)

        rand = random.randint(1, 100)
        c1 = await async_get_config_int("lucky_common")
        c2 = c1 + await async_get_config_int("lucky_rare")
        c3 = c2 + await async_get_config_int("lucky_uncle")

        msg = None
        angry_p = await async_get_config_int('uncle_angry_percent') or 20
        normal_p = await async_get_config_int('uncle_normal_percent') or 45
        happy_p = await async_get_config_int('uncle_happy_percent') or 35
        total_p = angry_p + normal_p + happy_p
        if total_p != 100:
            angry_p = int(angry_p / total_p * 100)
            normal_p = int(normal_p / total_p * 100)
            happy_p = 100 - angry_p - normal_p
            if happy_p < 0:
                happy_p = 0
            diff = 100 - (angry_p + normal_p + happy_p)
            happy_p += diff

        if rand <= c1:
            cash_back = random.randint(600, 2000)
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                    cash_back, interaction.user.id,
                )
            msg = (
                f"📦 فتحت صندوقاً وربحت حزمة عملات شائعة بقيمة {cash_back} {COIN_EMOJI}!\n"
                f"📦 You opened a case and found a common cash pack containing {cash_back} {COIN_EMOJI}!"
            )
            await async_log_action(
                interaction.user.id, "LUCKY_BOX_WIN_COMMON", f"ربح {cash_back} BLZ"
            )
        elif rand <= c2:
            won_item = random.choice(
                ["flashbang_count", "shield_count", "espresso_count", "ticket_count",
                 "ghost_count", "arrow_reflect_count"]
            )
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id = $1",
                    interaction.user.id,
                )
            msg = (
                f"📦 أسطوري/نادر! فتحت صندوقاً ووجدت بداخله: **{won_item.replace('_count', '')}**!\n"
                f"📦 Rare/Epic! You opened a case and found: **{won_item.replace('_count', '')}**!"
            )
            await async_log_action(
                interaction.user.id, "LUCKY_BOX_WIN_RARE",
                f"ربح {won_item.replace('_count', '')}",
            )
        elif rand <= c3:
            mood_roll = random.random() * 100
            if mood_roll < angry_p:
                mood = "angry"
            elif mood_roll < angry_p + normal_p:
                mood = "normal"
            else:
                mood = "happy"
            choice_pair = random.choice(UNCLE_SHAMSHON_QUESTIONS)
            question_ar = choice_pair["ar"]
            question_en = choice_pair["en"]

            if mood == "angry":
                image_file = "Samson/Mad.png"
                title = "😡 العم شمشون غاضب! / Uncle Samson is angry!"
                description = (
                    f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n"
                    "⚠️ العم شمشون في حالة عصبية!\n⚠️ Uncle Samson is in a bad mood!"
                )
                color = discord.Color.red()
            elif mood == "normal":
                image_file = "Samson/Normal.png"
                title = "😐 العم شمشون في مزاج عادي / Uncle Samson is in a normal mood"
                description = (
                    f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n"
                    "🤔 العم شمشون بمزاج معكر.\n🤔 Uncle Samson is in a mixed mood."
                )
                color = discord.Color.orange()
            else:
                image_file = "Samson/Happy.png"
                title = "😊 العم شمشون سعيد! / Uncle Samson is happy!"
                description = (
                    f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n"
                    "🎉 العم شمشون في حالة سعيدة!\n🎉 Uncle Samson is in a great mood!"
                )
                color = discord.Color.green()

            embed = discord.Embed(title=title, description=description, color=color)
            try:
                file = discord.File(image_file, filename=os.path.basename(image_file))
                embed.set_image(url=f"attachment://{os.path.basename(image_file)}")
                view = UncleShamshonAnswerView(interaction.user.id, mood, question_ar, question_en, None)
                msg_obj = await interaction.followup.send(embed=embed, view=view, file=file, ephemeral=True)
                view.initial_msg = msg_obj
            except Exception as e:
                print(f"[ERROR] Samson image load failed: {e}")
                view = UncleShamshonAnswerView(interaction.user.id, mood, question_ar, question_en, None)
                msg_obj = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                view.initial_msg = msg_obj
            msg = None
            await async_log_action(
                interaction.user.id, "LUCKY_BOX_UNCLE_SHAMSHON",
                f"Mood: {mood} | Question (AR): {question_ar} | Question (EN): {question_en}"
            )
        else:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT id, game_name, key_code FROM steam_keys WHERE used=0 LIMIT 1"
                )
                if row:
                    key_id, g_name, code = row
                    await conn.execute("UPDATE steam_keys SET used=1 WHERE id = $1", key_id)
                else:
                    await conn.execute(
                        "UPDATE users SET balance = balance + 5000 WHERE user_id = $1",
                        interaction.user.id,
                    )
            if row:
                key_id, g_name, code = row
                msg = (
                    f"🎉 الجائزة الكبرى الأسطورية! لقد ربحت مفتاح لعبة Steam حقيقي للعبة {g_name}! تم إرساله لخاصك 🔑\n"
                    f"🎉 JACKPOT! You won a real Steam Game Key for {g_name}! Check your DMs 🔑"
                )
                embed_key = discord.Embed(
                    title="🔑 جائزة ستيم / Steam Prize",
                    description=f"اللعبة / Game: **{g_name}**\nالمفتاح / Key: `{code}`",
                    color=discord.Color.gold(),
                )
                await send_temporary_dm(interaction.user, embed=embed_key, duration=60)
                await alert_steam_key_jackpot(interaction.user, g_name)
                await async_log_action(
                    interaction.user.id, "LUCKY_BOX_WIN_STEAM", f"ربح لعبة ستيم: {g_name}"
                )
            else:
                msg = (
                    f"📦 لقد ربحت الجائزة الكبرى ولكن نفذت مفاتيح Steam من المخزن! تم تعويضك بـ 5000 {COIN_EMOJI}.\n"
                    f"📦 You won the jackpot but Steam keys are out of stock! Compensated with 5000 {COIN_EMOJI}."
                )
                await async_log_action(
                    interaction.user.id, "LUCKY_BOX_WIN_CASHBACK",
                    "ربح 5000 BLZ بدلاً من لعبة ستيم",
                )

        if msg:
            result_msg = await interaction.followup.send(msg, ephemeral=True)

            async def delete_result():
                await asyncio.sleep(5)
                await safe_delete_message(result_msg)

            asyncio.create_task(delete_result())

    @discord.ui.button(label="Miner", style=discord.ButtonStyle.secondary, custom_id="items_miner_btn", row=2)
    async def miner_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._shop_banned_guard(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        await show_miner(interaction)


# ==========================================
# Target Modals for Lucky Arrow and Time Freeze
# ==========================================

class LuckyArrowTargetModal(discord.ui.Modal):
    def __init__(self, user_id, guild_id):
        super().__init__(title="🎯 Target Lucky Arrow")
        self.user_id = user_id
        self.guild_id = guild_id
        self.target_input = discord.ui.TextInput(
            label="Target username / اسم المستخدم",
            required=True, placeholder="اكتب اسم المستخدم / Enter username",
        )
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        target_name = self.target_input.value.strip()
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_name.lower() or m.display_name.lower() == target_name.lower(),
            interaction.guild.members,
        )
        if not target_member:
            await interaction.followup.send(
                "❌ لم يتم العثور على المستخدم!\n❌ User not found!", ephemeral=True
            )
            return
        await use_lucky_arrow(interaction, target_member)


class TimeFreezeTargetModal(discord.ui.Modal):
    def __init__(self, user_id, guild_id):
        super().__init__(title="⏳ Time Freeze Target")
        self.user_id = user_id
        self.guild_id = guild_id
        self.target_input = discord.ui.TextInput(
            label="Target username / اسم المستخدم",
            required=True, placeholder="اكتب اسم المستخدم / Enter username",
        )
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not await ensure_user_registered(interaction):
            return
        target_name = self.target_input.value.strip()
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_name.lower() or m.display_name.lower() == target_name.lower(),
            interaction.guild.members,
        )
        if not target_member:
            await interaction.followup.send(
                "❌ لم يتم العثور على المستخدم!\n❌ User not found!", ephemeral=True
            )
            return
        await apply_time_freeze(interaction, target_member)


# ==========================================
# Invite Tracking
# ==========================================

invite_cache = {}


async def update_invite_cache(guild: discord.Guild):
    try:
        invites = await guild.invites()
        invite_cache[guild.id] = {inv.code: inv.uses for inv in invites}
    except discord.Forbidden:
        invite_cache[guild.id] = {}
    except Exception as e:
        print(f"[Invite] Failed to update cache for guild {guild.id}: {e}")


# ==========================================
# Economy / Voice engines
# ==========================================

async def get_user_rank(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT COUNT(*) FROM users WHERE balance > (SELECT balance FROM users WHERE user_id = $1)",
                user_id,
            )
            count = row['count'] if row else 0
            return count + 1
    except Exception:
        return 0


COOLDOWNS = {}
PERSISTENT_COOLDOWN_ACTIONS = {
    'lucky_arrow', 'lottery', 'gift_shield', 'case', 'flashbang_use', 'ghost_use',
}


async def check_cooldown(user_id, action, seconds):
    now = time.time()
    if action in PERSISTENT_COOLDOWN_ACTIONS:
        try:
            async with _db_pool.acquire() as conn:
                async with conn.transaction():
                    row = await conn.fetchrow(
                        "SELECT expire_time FROM cooldowns WHERE user_id = $1 AND action = $2",
                        user_id, action,
                    )
                    if row and row['expire_time'] > now:
                        return False
                    expire = now + seconds
                    await conn.execute(
                        """
                        INSERT INTO cooldowns (user_id, action, expire_time)
                        VALUES ($1, $2, $3)
                        ON CONFLICT (user_id, action) DO UPDATE SET expire_time = EXCLUDED.expire_time
                        """,
                        user_id, action, expire,
                    )
                    return True
        except Exception:
            return check_in_memory_cooldown(user_id, action, seconds)
    return check_in_memory_cooldown(user_id, action, seconds)


async def check_cooldown_db(conn, user_id, action, seconds):
    now = time.time()
    if action in PERSISTENT_COOLDOWN_ACTIONS:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT expire_time FROM cooldowns WHERE user_id = $1 AND action = $2",
                user_id, action,
            )
            if row and row['expire_time'] > now:
                return False
            expire = now + seconds
            await conn.execute(
                """
                INSERT INTO cooldowns (user_id, action, expire_time)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id, action) DO UPDATE SET expire_time = EXCLUDED.expire_time
                """,
                user_id, action, expire,
            )
            return True
    return check_in_memory_cooldown(user_id, action, seconds)


def check_in_memory_cooldown(user_id, action, seconds):
    now = datetime.now(timezone.utc)
    key = f"{user_id}_{action}"
    if key in COOLDOWNS and (now - COOLDOWNS[key]).total_seconds() < seconds:
        return False
    COOLDOWNS[key] = now
    return True


# ==========================================
# Central item cooldowns (admin-configurable)
# ==========================================
# Defaults are used only when no `cooldown_<action>` row exists in `config`.
# The admin command /cooldowns writes `cooldown_<action>`; value 0 disables it.

ITEM_COOLDOWN_DEFAULTS = {
    "bomber_power": 86400,        # /explode — once per 24h
    "name_change_power": 86400,   # /troll — once per 24h
    "flashbang_use": 60,
    "ghost_use": 30,
    "espresso_use": 300,
    "lucky_arrow": 300,
    "time_freeze": 300,
    "shield_use": 600,          # preserves the former gift-shield 10-minute cooldown
    "lucky_ticket": 60,
    "lucky_box": 2,
}

ITEM_COOLDOWN_LABELS = {
    "bomber_power": "💣 تفجير الغرفة / Bomber Explosion",
    "name_change_power": "🦹 تغيير الأسماء / Name Change",
    "flashbang_use": "💥 Flashbang",
    "ghost_use": "👻 Ghost",
    "espresso_use": "☕ Espresso",
    "lucky_arrow": "🎯 Lucky Arrow",
    "time_freeze": "⏳ Time Freeze",
    "shield_use": "🛡️ Shield / Gift Shield",
    "lucky_ticket": "🎰 Lucky Ticket",
    "lucky_box": "🎁 Lucky Box",
}

ITEM_COOLDOWN_ORDER = [
    "bomber_power",
    "name_change_power",
    "flashbang_use",
    "ghost_use",
    "espresso_use",
    "lucky_arrow",
    "time_freeze",
    "shield_use",
    "lucky_ticket",
    "lucky_box",
]


def _format_cooldown_remaining(seconds: int) -> str:
    seconds = int(max(0, seconds))
    if seconds >= 3600:
        hours, rem = divmod(seconds, 3600)
        minutes = rem // 60
        return f"{hours} س {minutes} د / {hours}h {minutes}m"
    if seconds >= 60:
        minutes, secs = divmod(seconds, 60)
        return f"{minutes} د {secs} ث / {minutes}m {secs}s"
    return f"{seconds} ث / {seconds}s"


async def get_config_int_optional(key_name: str):
    """Return config value_int or None when the key does not exist."""
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT value_int FROM config WHERE key = $1", key_name
        )
        return row['value_int'] if row else None


async def get_item_cooldown_seconds(action: str) -> int:
    configured = await get_config_int_optional(f"cooldown_{action}")
    if configured is None:
        return int(ITEM_COOLDOWN_DEFAULTS.get(action, 0))
    try:
        return max(0, int(configured))
    except (TypeError, ValueError):
        return int(ITEM_COOLDOWN_DEFAULTS.get(action, 0))


async def get_item_cooldown_remaining(user_id: int, action: str) -> int:
    if await get_item_cooldown_seconds(action) <= 0:
        return 0
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT expire_time FROM cooldowns WHERE user_id = $1 AND action = $2",
                user_id, action,
            )
        if not row or row['expire_time'] is None:
            return 0
        return max(0, int(row['expire_time'] - time.time()))
    except Exception as exc:
        print(f"[Cooldown] Read failed for {action}/{user_id}: {exc}")
        return 0


async def _notify_cooldown(target, text: str):
    """Works with discord.Interaction or with a plain send callable (ctx.send)."""
    if hasattr(target, "response") and hasattr(target, "followup"):
        try:
            if target.response.is_done():
                await target.followup.send(text, ephemeral=True)
            else:
                await target.response.send_message(text, ephemeral=True)
            return
        except Exception:
            pass
    try:
        await target(text)
    except TypeError:
        await target.send(text)


async def check_item_cooldown(target, user_id: int, action: str) -> bool:
    """Return True when the user may use the item now. Sends a clear message otherwise."""
    remaining = await get_item_cooldown_remaining(user_id, action)
    if remaining <= 0:
        return True
    label = ITEM_COOLDOWN_LABELS.get(action, action)
    human = _format_cooldown_remaining(remaining)
    await _notify_cooldown(
        target,
        f"⏳ {label}: متبقٍ **{human}** قبل الاستخدام التالي.\n"
        f"⏳ {label}: **{human}** remaining before the next use.",
    )
    return False


async def consume_item_cooldown(user_id: int, action: str):
    """Record the cooldown only after the item was actually used successfully."""
    seconds = await get_item_cooldown_seconds(action)
    if seconds <= 0:
        return
    expire = time.time() + seconds
    try:
        async with _db_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO cooldowns (user_id, action, expire_time)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id, action) DO UPDATE SET expire_time = EXCLUDED.expire_time
                """,
                user_id, action, expire,
            )
    except Exception as exc:
        print(f"[Cooldown] Store failed for {action}/{user_id}: {exc}")


async def has_espresso_multiplier(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT expire_time FROM active_effects WHERE user_id = $1 "
                "AND effect_type IN ('espresso', 'espresso_pro')",
                user_id,
            )
            if row:
                if datetime.now(timezone.utc).replace(tzinfo=None) < row['expire_time']:
                    return True
        return False
    except Exception:
        return False


async def get_espresso_multiplier(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT effect_type FROM active_effects WHERE user_id = $1 "
                "AND effect_type IN ('espresso', 'espresso_pro') AND expire_time > $2",
                user_id, datetime.now(timezone.utc).replace(tzinfo=None),
            )
            if row:
                if row['effect_type'] == 'espresso_pro':
                    return 3
                return 2
        return 1
    except Exception:
        return 1


async def is_channel_blacklisted(channel_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT channel_id FROM blacklisted_channels WHERE channel_id = $1", channel_id
            )
            return row is not None
    except Exception:
        return False


async def is_flashbanged(user_id):
    try:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT expire_time FROM active_effects WHERE user_id = $1 AND effect_type = 'flashbang'",
                user_id,
            )
            if row:
                if datetime.now(timezone.utc).replace(tzinfo=None) < row['expire_time']:
                    return True
        return False
    except Exception:
        return False


# ==========================================
# Member activity statistics · 30-day wipe · DM reports
# ==========================================

MEMBER_WIPE_INTERVAL_DAYS = 30
MEMBER_REPORT_MAX_ATTEMPTS = 5
MEMBER_REPORT_BATCH = 10
MEMBER_REPORT_STUCK_MINUTES = 15
MEMBER_VOICE_SEGMENT_CAP_SECONDS = 6 * 3600
MEMBER_SCORE_WEIGHTS_KEY = "member_score_weights"

# Central, tunable scoring model (0-100). Each entry: cap = value that yields full
# points, points = contribution to the final score. Overridable at runtime with a
# JSON config value under `member_score_weights`, e.g.
#   {"coins": {"cap": 100000, "points": 40}}
MEMBER_SCORE_WEIGHTS = {
    "coins":    {"cap": 50_000,  "points": 35},
    "messages": {"cap": 2_000,   "points": 20},
    "media":    {"cap": 200,     "points": 10},
    "voice":    {"cap": 360_000, "points": 15},  # 100 hours
    "actions":  {"cap": 100,     "points": 10},
    "tasks":    {"cap": 30,      "points": 10},
}
MEMBER_SCORE_TIERS = [
    ("Elite", 75),
    ("Dedicated", 50),
    ("Active", 25),
    ("Beginner", 0),
]
MEMBER_SCORE_TIER_AR = {
    "Beginner": "مبتدئ",
    "Active": "نشط",
    "Dedicated": "مجتهد",
    "Elite": "نخبة",
}
MEMBER_SCORE_TIER_COMMENT = {
    "Beginner": "بداية جيدة — شارك أكثر لتصل إلى Active. / Good start — stay active to reach Active.",
    "Active": "نشاط جيد ومستمر. / Solid, consistent activity.",
    "Dedicated": "من الأعضاء المجتهدين. / One of the dedicated members.",
    "Elite": "من نخبة السيرفر هذا الشهر. / Among this month's elite.",
}

_ACTIVITY_FIELDS = {
    "coins": "coins_earned",
    "action": "actions_count",
    "task": "tasks_completed",
    "message": "messages_count",
    "image": "images_count",
    "video": "videos_count",
    "voice": "voice_seconds",
}


async def record_member_activity(user_id: int, kind: str, amount: int = 1):
    """Increment a period counter. Never raises: stats must not break rewards."""
    col = _ACTIVITY_FIELDS.get(kind)
    if not col or amount <= 0:
        return
    try:
        async with _db_pool.acquire() as conn:
            await conn.execute(
                f"""
                INSERT INTO member_activity_stats (user_id, period_id, {col})
                SELECT $1, period_id, $2 FROM member_stats_period
                ON CONFLICT (user_id, period_id) DO UPDATE SET
                    {col} = member_activity_stats.{col} + EXCLUDED.{col},
                    updated_at = NOW()
                """,
                user_id, amount,
            )
    except Exception as exc:
        print(f"[MemberStats] record failed ({kind}/{user_id}): {exc}")


async def get_member_stats_period():
    try:
        async with _db_pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT period_id, started_at, next_wipe_at, last_wipe_at "
                "FROM member_stats_period WHERE id = TRUE"
            )
    except Exception as exc:
        print(f"[MemberStats] period read failed: {exc}")
        return None


def format_wipe_countdown(next_wipe_at) -> str:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    seconds = max(0, int((next_wipe_at - now).total_seconds()))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    return f"{days} Days, {hours} Hours, {minutes} Minutes"


async def get_member_score_weights() -> dict:
    weights = {k: dict(v) for k, v in MEMBER_SCORE_WEIGHTS.items()}
    try:
        raw = await get_config_str(MEMBER_SCORE_WEIGHTS_KEY)
        if raw:
            override = json.loads(raw)
            if isinstance(override, dict):
                for key, val in override.items():
                    if key in weights and isinstance(val, dict):
                        for field in ("cap", "points"):
                            if field in val:
                                weights[key][field] = max(0.0, float(val[field]))
    except Exception as exc:
        print(f"[MemberStats] Invalid score weights override: {exc}")
    return weights


def compute_member_score(payload: dict, weights: dict) -> int:
    total = 0.0
    for key, cfg in weights.items():
        value = float(payload.get(key, 0) or 0)
        cap = float(cfg.get("cap") or 0)
        points = float(cfg.get("points") or 0)
        if cap <= 0 or points <= 0:
            continue
        total += min(value / cap, 1.0) * points
    return max(0, min(100, int(round(total))))


def member_score_tier(score: int) -> str:
    for name, threshold in MEMBER_SCORE_TIERS:
        if score >= threshold:
            return name
    return "Beginner"


def _payload_dict(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except Exception:
        return {}


def _build_wipe_report_embed(payload: dict, score: int, tier: str) -> discord.Embed:
    voice_hours = float(payload.get("voice_seconds", 0) or 0) / 3600.0
    embed = discord.Embed(
        title="📊 تقرير نشاطك الشهري / Your 30-day activity report",
        description=(
            f"**التقييم / Score:** {score}/100 · **{tier}** "
            f"({MEMBER_SCORE_TIER_AR.get(tier, tier)})\n"
            f"الفترة / Period: {payload.get('period_start', '?')} → {payload.get('period_end', '?')}"
        ),
        color=discord.Color.gold() if tier == "Elite" else discord.Color(WHITE_ACCENT),
    )
    embed.add_field(name="💰 العملات المكتسبة / Coins earned",
                    value=f"{int(payload.get('coins', 0) or 0):,}", inline=True)
    embed.add_field(name="⚔️ الأكشنات / Actions",
                    value=str(int(payload.get('actions', 0) or 0)), inline=True)
    embed.add_field(name="📋 المهام / Tasks",
                    value=str(int(payload.get('tasks', 0) or 0)), inline=True)
    embed.add_field(name="💬 الرسائل / Messages",
                    value=str(int(payload.get('messages', 0) or 0)), inline=True)
    embed.add_field(name="🖼️ الصور / Images",
                    value=str(int(payload.get('images', 0) or 0)), inline=True)
    embed.add_field(name="🎬 الفيديوهات / Videos",
                    value=str(int(payload.get('videos', 0) or 0)), inline=True)
    embed.add_field(name="🎙️ الصوت / Voice", value=f"{voice_hours:.1f} h", inline=True)
    embed.add_field(
        name="🧭 التقييم النهائي / Overall",
        value=MEMBER_SCORE_TIER_COMMENT.get(tier, "-"),
        inline=False,
    )
    embed.set_footer(text="Blade X · Activity report · Stats are reset after this report is saved")
    return embed


async def _mark_report(report_id: int, attempts: int, error: str):
    status = "failed" if attempts >= MEMBER_REPORT_MAX_ATTEMPTS else "pending"
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE member_wipe_reports SET status = $1, last_error = $2, claimed_at = NULL "
            "WHERE id = $3",
            status, error[:300], report_id,
        )


async def deliver_member_wipe_reports():
    """Send pending reports. One failure never stops the others, and each row is
    claimed atomically so retries/restarts do not double-send in normal operation."""
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE member_wipe_reports SET status = "
            "CASE WHEN attempts >= $2 THEN 'failed' ELSE 'pending' END, claimed_at = NULL "
            "WHERE status = 'sending' AND claimed_at < NOW() - ($1 || ' minutes')::interval",
            str(MEMBER_REPORT_STUCK_MINUTES), MEMBER_REPORT_MAX_ATTEMPTS,
        )
        rows = await conn.fetch(
            """
            UPDATE member_wipe_reports
            SET status = 'sending', attempts = attempts + 1, claimed_at = NOW()
            WHERE id IN (
                SELECT id FROM member_wipe_reports
                WHERE status = 'pending' AND attempts < $1
                ORDER BY id
                LIMIT $2
                FOR UPDATE SKIP LOCKED
            )
            RETURNING id, user_id, payload, score, tier, attempts
            """,
            MEMBER_REPORT_MAX_ATTEMPTS, MEMBER_REPORT_BATCH,
        )
    for row in rows:
        try:
            user = BOT.get_user(row['user_id'])
            if user is None:
                user = await BOT.fetch_user(row['user_id'])
            embed = _build_wipe_report_embed(
                _payload_dict(row['payload']), int(row['score']), row['tier'])
            await user.send(embed=embed)
        except discord.Forbidden:
            await _mark_report(row['id'], row['attempts'], "DM closed (Forbidden)")
        except discord.NotFound:
            await _mark_report(row['id'], row['attempts'], "User not found")
        except Exception as exc:
            await _mark_report(row['id'], row['attempts'], f"{type(exc).__name__}: {exc}")
        else:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE member_wipe_reports SET status = 'sent', sent_at = NOW(), "
                    "last_error = NULL WHERE id = $1",
                    row['id'],
                )


MEMBER_WIPE_BATCH_SIZE = 100


def wipe_unix_timestamp(next_wipe_at) -> int:
    """Convert the stored naive-UTC wipe date to a Discord <t:...:R> timestamp."""
    dt = next_wipe_at
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


async def wipe_countdown_markup() -> str:
    period = await get_member_stats_period()
    if not period or not period['next_wipe_at']:
        return "غير معروف / unknown"
    return f"<t:{wipe_unix_timestamp(period['next_wipe_at'])}:R>"


async def get_running_wipe():
    async with _db_pool.acquire() as conn:
        return await conn.fetchrow(
            "SELECT period_id, mode, created_by FROM member_wipe_runs "
            "WHERE status = 'running' ORDER BY started_at DESC LIMIT 1"
        )


async def start_member_wipe(mode: str, created_by: int = None, resume: bool = False):
    """Claim (or resume) one wipe. Returns its wipe_id, or None when another is busy.

    `wipe_id` is `member_wipe_runs.period_id`: the stats period id for automatic
    wipes, and a unique negative id for manual wipes (so both share the same
    reports/retry engine without collisions)."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        async with conn.transaction():
            period = await conn.fetchrow(
                "SELECT period_id, started_at FROM member_stats_period "
                "WHERE id = TRUE FOR UPDATE"
            )
            if not period:
                return None
            running = await conn.fetchrow(
                "SELECT period_id FROM member_wipe_runs WHERE status = 'running' "
                "ORDER BY started_at DESC LIMIT 1"
            )
            if running:
                if not resume:
                    return None
                return running['period_id']
            wipe_id = period['period_id'] if mode == 'auto' else -int(now.timestamp() * 1000)
            await conn.execute(
                """
                INSERT INTO member_wipe_runs
                    (period_id, started_at, mode, status, created_by,
                     source_period_id, period_start, period_end, claimed_at)
                VALUES ($1, $2, $3, 'running', $4, $5, $6, $2, $2)
                ON CONFLICT (period_id) DO NOTHING
                """,
                wipe_id, now, mode, created_by, period['period_id'], period['started_at'],
            )
            row = await conn.fetchrow(
                "SELECT status FROM member_wipe_runs WHERE period_id = $1", wipe_id
            )
            if not row or row['status'] != 'running':
                return None
            print(f"[MemberWipe] Started {mode} wipe {wipe_id}.")
            return wipe_id


async def process_member_wipe(wipe_id: int) -> int:
    """Create every member report first, then reset that member's period stats.
    Each batch is one transaction, so a crash never loses or double-resets a user."""
    weights = await get_member_score_weights()
    processed = 0
    while True:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                run = await conn.fetchrow(
                    "SELECT source_period_id, period_start, period_end "
                    "FROM member_wipe_runs WHERE period_id = $1 AND status = 'running' "
                    "FOR UPDATE",
                    wipe_id,
                )
                if not run:
                    break
                source_period = run['source_period_id']
                rows = await conn.fetch(
                    """
                    WITH targets AS (
                        SELECT user_id FROM users
                        UNION
                        SELECT user_id FROM member_activity_stats WHERE period_id = $2
                    )
                    SELECT t.user_id,
                           COALESCE(s.coins_earned, 0) AS coins_earned,
                           COALESCE(s.actions_count, 0) AS actions_count,
                           COALESCE(s.tasks_completed, 0) AS tasks_completed,
                           COALESCE(s.messages_count, 0) AS messages_count,
                           COALESCE(s.images_count, 0) AS images_count,
                           COALESCE(s.videos_count, 0) AS videos_count,
                           COALESCE(s.voice_seconds, 0) AS voice_seconds
                    FROM targets t
                    LEFT JOIN member_activity_stats s
                      ON s.user_id = t.user_id AND s.period_id = $2
                    WHERE NOT EXISTS (
                        SELECT 1 FROM member_wipe_reports r
                        WHERE r.period_id = $1 AND r.user_id = t.user_id
                    )
                    ORDER BY t.user_id
                    LIMIT $3
                    """,
                    wipe_id, source_period, MEMBER_WIPE_BATCH_SIZE,
                )
                if not rows:
                    break
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                period_start = (run['period_start'] or now).strftime('%Y-%m-%d')
                period_end = (run['period_end'] or now).strftime('%Y-%m-%d')
                ids = []
                for row in rows:
                    payload = {
                        "coins": row['coins_earned'],
                        "actions": row['actions_count'],
                        "tasks": row['tasks_completed'],
                        "messages": row['messages_count'],
                        "images": row['images_count'],
                        "videos": row['videos_count'],
                        "media": row['images_count'] + row['videos_count'],
                        "voice": row['voice_seconds'],
                        "voice_seconds": row['voice_seconds'],
                        "period_start": period_start,
                        "period_end": period_end,
                    }
                    score = compute_member_score(payload, weights)
                    tier = member_score_tier(score)
                    await conn.execute(
                        "INSERT INTO member_wipe_reports "
                        "(period_id, user_id, payload, score, tier) "
                        "VALUES ($1, $2, $3::jsonb, $4, $5) "
                        "ON CONFLICT (period_id, user_id) DO NOTHING",
                        wipe_id, row['user_id'], json.dumps(payload, ensure_ascii=False),
                        score, tier,
                    )
                    ids.append(row['user_id'])
                await conn.execute(
                    "DELETE FROM member_activity_stats "
                    "WHERE period_id = $1 AND user_id = ANY($2::bigint[])",
                    source_period, ids,
                )
                processed += len(ids)
        if len(rows) < MEMBER_WIPE_BATCH_SIZE:
            break
    return processed


async def finalize_member_wipe(wipe_id: int) -> bool:
    """Close a wipe when no stored user is left without a saved report."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        async with conn.transaction():
            run = await conn.fetchrow(
                "SELECT mode, source_period_id FROM member_wipe_runs "
                "WHERE period_id = $1 AND status = 'running' FOR UPDATE",
                wipe_id,
            )
            if not run:
                return False
            remaining = await conn.fetchval(
                """
                SELECT COUNT(*) FROM (
                    SELECT user_id FROM users
                    UNION
                    SELECT user_id FROM member_activity_stats WHERE period_id = $2
                ) t
                WHERE NOT EXISTS (
                    SELECT 1 FROM member_wipe_reports r
                    WHERE r.period_id = $1 AND r.user_id = t.user_id
                )
                """,
                wipe_id, run['source_period_id'],
            )
            if remaining:
                return False
            await conn.execute(
                "UPDATE member_wipe_runs SET status = 'completed', finished_at = NOW(), "
                "reports_total = (SELECT COUNT(*) FROM member_wipe_reports WHERE period_id = $1) "
                "WHERE period_id = $1",
                wipe_id,
            )
            if run['mode'] == 'auto':
                await conn.execute(
                    "UPDATE member_stats_period SET period_id = $1, started_at = $2, "
                    "next_wipe_at = $3, last_wipe_at = $2 WHERE id = TRUE",
                    int(now.timestamp()), now,
                    now + timedelta(days=MEMBER_WIPE_INTERVAL_DAYS),
                )
            else:
                # Manual wipe: the report window restarts, the auto timer does not.
                await conn.execute(
                    "UPDATE member_stats_period SET started_at = $1 WHERE id = TRUE", now
                )
            print(f"[MemberWipe] Wipe {wipe_id} completed.")
            return True


async def get_member_wipe_summary(wipe_id: int) -> dict:
    async with _db_pool.acquire() as conn:
        total_users = await conn.fetchval("SELECT COUNT(*) FROM users") or 0
        run = await conn.fetchrow(
            "SELECT status, mode, period_start, period_end FROM member_wipe_runs "
            "WHERE period_id = $1",
            wipe_id,
        )
        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE status = 'sent') AS sent,
                   COUNT(*) FILTER (WHERE status IN ('pending', 'sending')) AS pending,
                   COUNT(*) FILTER (WHERE status = 'failed') AS failed
            FROM member_wipe_reports WHERE period_id = $1
            """,
            wipe_id,
        )
    return {
        "wipe_id": wipe_id,
        "total_users": int(total_users),
        "reports_saved": int(counts['total'] or 0),
        "reports_sent": int(counts['sent'] or 0),
        "reports_pending": int(counts['pending'] or 0),
        "reports_failed": int(counts['failed'] or 0),
        "status": run['status'] if run else 'missing',
        "mode": run['mode'] if run else '?',
    }


def _build_wipe_summary_embed(summary: dict, manual: bool) -> discord.Embed:
    completed = summary['status'] == 'completed'
    embed = discord.Embed(
        title=("📊 ملخص المسح اليدوي / Manual wipe summary" if manual
               else "📊 ملخص المسح التلقائي / Automatic wipe summary"),
        color=discord.Color.green() if completed else discord.Color.orange(),
    )
    embed.add_field(name="👥 إجمالي المستخدمين في DB / Users in DB",
                    value=f"{summary['total_users']:,}", inline=True)
    embed.add_field(name="📝 تقارير محفوظة / Reports saved",
                    value=f"{summary['reports_saved']:,}", inline=True)
    embed.add_field(name="📩 أُرسلت / Sent",
                    value=f"{summary['reports_sent']:,}", inline=True)
    embed.add_field(name="🔁 بانتظار إعادة المحاولة / Pending retry",
                    value=f"{summary['reports_pending']:,}", inline=True)
    embed.add_field(name="♻️ أُعيد ضبط إحصائها / Users reset",
                    value=f"{summary['reports_saved']:,}", inline=True)
    embed.add_field(name="⚠️ فشل / Failed",
                    value=f"{summary['reports_failed']:,}", inline=True)
    embed.add_field(
        name="🧭 الحالة / Status",
        value=("✅ مكتملة / completed" if completed
               else "⏳ غير مكتملة — ستُستكمل تلقائيًا / incomplete — will resume"),
        inline=False,
    )
    embed.set_footer(text=f"Wipe ID: {summary['wipe_id']} · {summary['mode']}")
    return embed


class MemberWipeConfirmView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=180)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ هذا التأكيد ليس لك.\n❌ This confirmation is not yours.", ephemeral=True
            )
            return False
        return await is_admin_interaction(interaction)

    @discord.ui.button(label="✅ تأكيد المسح / Confirm wipe", style=discord.ButtonStyle.danger)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        self.stop()
        wipe_id = await start_member_wipe('manual', created_by=interaction.user.id)
        if wipe_id is None:
            await interaction.followup.send(
                "⏳ هناك عملية مسح قيد التنفيذ بالفعل. انتظر انتهاءها ثم أعد المحاولة.\n"
                "⏳ Another wipe is already running. Wait for it to finish and retry.",
                ephemeral=True,
            )
            return
        await process_member_wipe(wipe_id)
        done = await finalize_member_wipe(wipe_id)
        if not done:
            await process_member_wipe(wipe_id)
            done = await finalize_member_wipe(wipe_id)
        await deliver_member_wipe_reports()
        summary = await get_member_wipe_summary(wipe_id)
        await interaction.followup.send(
            embed=_build_wipe_summary_embed(summary, manual=True), ephemeral=True
        )

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(
            content="❌ تم إلغاء المسح اليدوي.\n❌ Manual wipe cancelled.",
            embed=None, view=None,
        )


@BOT.tree.command(
    name="member-wipe",
    description="تنفيذ مسح يدوي لإحصائيات الأعضاء (Admin only) / Run a manual member stats wipe",
)
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_member_wipe(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    running = await get_running_wipe()
    if running:
        await interaction.response.send_message(
            f"⏳ هناك عملية مسح قيد التنفيذ بالفعل (Wipe ID: `{running['period_id']}`). "
            "انتظر انتهاءها ثم أعد المحاولة.\n"
            "⏳ Another wipe is already running. Wait for it to finish and retry.",
            ephemeral=True,
        )
        return
    async with _db_pool.acquire() as conn:
        total_users = await conn.fetchval("SELECT COUNT(*) FROM users") or 0
    period = await get_member_stats_period()
    period_start = (
        period['started_at'].strftime('%Y-%m-%d %H:%M') if period else '?'
    )
    embed = discord.Embed(
        title="⚠️ تأكيد المسح اليدوي / Confirm manual wipe",
        description=(
            f"سيتم إنشاء تقرير لكل مستخدم محفوظ في قاعدة البيانات، ثم إعادة ضبط "
            f"إحصائيات النشاط المؤقتة فقط.\n\n"
            f"• المستخدمون المستهدفون: **{total_users:,}**\n"
            f"• بداية الفترة: **{period_start} UTC**\n"
            f"• الأرصدة والمخزون والمشتريات: **لن تتغير**\n"
            f"• موعد المسح التلقائي: **لن يتغير**\n\n"
            f"*A report is saved for every stored user before any stats are reset.*"
        ),
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(
        embed=embed,
        view=MemberWipeConfirmView(interaction.user.id),
        ephemeral=True,
    )


async def run_member_wipe_if_due() -> bool:
    """Auto wipe (or resume an interrupted one), shared with /member-wipe."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    period = await get_member_stats_period()
    if not period:
        return False
    running = await get_running_wipe()
    if running is None and period['next_wipe_at'] > now:
        return False
    wipe_id = await start_member_wipe('auto', resume=True)
    if wipe_id is None:
        return False
    await process_member_wipe(wipe_id)
    done = await finalize_member_wipe(wipe_id)
    if done:
        await sync_hub_wipe_countdown(force=True)
    return done


_last_wipe_countdown_text = None


async def sync_hub_wipe_countdown(force: bool = False):
    """Edit the existing hub message; never send a new one."""
    global _last_wipe_countdown_text
    text = await wipe_countdown_markup()
    if not force and text == _last_wipe_countdown_text:
        return
    channel_id = await get_hub_channel_id()
    message_id = await get_hub_message_id()
    if not channel_id or not message_id:
        return
    channel = BOT.get_channel(channel_id)
    if channel is None:
        return
    try:
        msg = await channel.fetch_message(message_id)
    except discord.NotFound:
        return
    except Exception as exc:
        print(f"[MemberWipe] Hub fetch failed: {exc}")
        return
    if not msg.embeds:
        return
    embed = msg.embeds[0].copy()
    field_name = "Next Member Wipe"
    for index, field in enumerate(embed.fields):
        if field.name.startswith(field_name):
            embed.set_field_at(index, name=field_name, value=text, inline=False)
            break
    else:
        embed.add_field(name=field_name, value=text, inline=False)
    try:
        await msg.edit(embed=embed)
        _last_wipe_countdown_text = text
    except Exception as exc:
        print(f"[MemberWipe] Hub countdown edit failed: {exc}")


@tasks.loop(minutes=5)
async def member_wipe_loop():
    await BOT.wait_until_ready()
    try:
        await run_member_wipe_if_due()
        await deliver_member_wipe_reports()
    except Exception as exc:
        print(f"[MemberWipe] Loop error: {exc}")


_persistent_views_registered = False


async def register_persistent_views():
    global _persistent_views_registered
    if _persistent_views_registered:
        return
    items, prices = await get_smuggler_daily_offers()
    BOT.add_view(ControlPanelView())
    BOT.add_view(SmugglerBuyPanelView())
    BOT.add_view(SmugglerSellPanelView())
    BOT.add_view(SmugglerDailyView(items, prices))
    _persistent_views_registered = True
    print("[Setup] Persistent views registered (hub, smuggler panels, daily stock).")


# ==========================================
# Events
# ==========================================

@BOT.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    if message.attachments:
        _has_image = any(
            att.content_type and att.content_type.startswith('image/')
            for att in message.attachments
        )
        _has_video = any(
            att.content_type and att.content_type.startswith('video/')
            for att in message.attachments
        )
        if _has_image:
            await record_member_activity(message.author.id, "image")
        elif _has_video:
            await record_member_activity(message.author.id, "video")
    else:
        await record_member_activity(message.author.id, "message")
    if await is_channel_blacklisted(message.channel.id):
        await BOT.process_commands(message)
        return
    if await async_is_economy_banned(message.author.id):
        await BOT.process_commands(message)
        return
    if await async_is_shop_banned(message.author.id):
        await BOT.process_commands(message)
        return
    if await is_time_frozen_async(message.author.id):
        await BOT.process_commands(message)
        return
    if await is_no_blz_channel(message.channel.id):
        await BOT.process_commands(message)
        return
    if await is_flashbanged(message.author.id):
        if await is_protected_hub_message(message.channel.id, message.id):
            return
        try:
            await safe_delete_message(message)
            print(f"[FLASHBANG] Deleted message from flashbanged user {message.author.id}")
        except Exception:
            pass
        return

    multiplier = await get_espresso_multiplier(message.author.id)

    if message.attachments:
        if not await check_cooldown(message.author.id, 'attachment_reward', 5):
            is_image = False
            is_video = False
            for att in message.attachments:
                if att.content_type:
                    if att.content_type.startswith('image/'):
                        is_image = True
                    elif att.content_type.startswith('video/'):
                        is_video = True
            if is_image:
                await update_daily_task_progress(message.author.id, "media", 1)
            elif is_video:
                await update_daily_task_progress(message.author.id, "video", 1)
            await BOT.process_commands(message)
            return

        is_image = False
        is_video = False
        for att in message.attachments:
            if att.content_type:
                if att.content_type.startswith('image/'):
                    is_image = True
                elif att.content_type.startswith('video/'):
                    is_video = True

        if is_image:
            global_rate = await async_get_config_int('image_reward') or 50
            reward = (await resolve_reward(message.channel.id, "image", global_rate)) * multiplier
            await async_update_balance(message.author.id, reward, "image attachment")
        elif is_video:
            global_rate = await async_get_config_int('video_reward') or 80
            reward = (await resolve_reward(message.channel.id, "video", global_rate)) * multiplier
            await async_update_balance(message.author.id, reward, "video attachment")
        else:
            global_rate = await async_get_config_int('media_reward') or 50
            reward = (await resolve_reward(message.channel.id, "media", global_rate)) * multiplier
            await async_update_balance(message.author.id, reward, "media attachment")

        if is_image:
            await update_daily_task_progress(message.author.id, "media", 1)
        elif is_video:
            await update_daily_task_progress(message.author.id, "video", 1)
    elif await check_cooldown(message.author.id, "chat", 5):
        global_rate = await async_get_config_int('message_reward') or 30
        reward = (await resolve_reward(message.channel.id, "message", global_rate)) * multiplier
        await async_update_balance(message.author.id, reward, "message reward")
        await update_daily_task_progress(message.author.id, "message", 1)

    await BOT.process_commands(message)


@BOT.event
async def on_reaction_add(reaction, user):
    if user.bot or not reaction.message.guild:
        return
    if await is_channel_blacklisted(reaction.message.channel.id):
        return
    if await async_is_economy_banned(user.id):
        return
    if await async_is_shop_banned(user.id):
        return
    if await is_time_frozen_async(user.id):
        return
    if await is_no_blz_channel(reaction.message.channel.id):
        return

    emoji_str = str(reaction.emoji)

    try:
        async with _db_pool.acquire() as conn:
            inserted = await conn.fetchval(
                """
                INSERT INTO reaction_rewards (user_id, message_id, emoji)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id, message_id, emoji) DO NOTHING
                RETURNING 1
                """,
                user.id, reaction.message.id, emoji_str,
            )
        if inserted is None:
            return
    except Exception as e:
        print(f"[ReactionReward] dedup error: {e}")
        return

    if await check_cooldown(user.id, "reaction", 3):
        global_rate = await async_get_config_int('interaction_reward') or 10
        reward = await resolve_reward(reaction.message.channel.id, "interaction", global_rate)
        multiplier = await get_espresso_multiplier(user.id)
        reward = reward * multiplier
        await async_update_balance(user.id, reward, "reaction reward")


@BOT.event
async def on_member_join(member):
    guild = member.guild
    inviter = None
    used_invite = None

    await update_invite_cache(guild)

    try:
        current_invites = await guild.invites()
        current_invites_dict = {inv.code: inv.uses for inv in current_invites}
        old_invites = invite_cache.get(guild.id, {})
        for code, uses in current_invites_dict.items():
            old_uses = old_invites.get(code, 0)
            if uses > old_uses:
                used_invite = code
                for inv in current_invites:
                    if inv.code == code:
                        inviter = inv.inviter
                        break
                break
    except Exception as e:
        print(f"[Invite] Error tracking invite for member {member.id}: {e}")

    await update_invite_cache(guild)

    if inviter and used_invite:
        await async_update_balance(member.id, 1200, "invite reward")
        await async_update_balance(inviter.id, 1000, "inviter reward")
        await async_log_action(member.id, "JOIN_INVITE", f"Joined via invite from {inviter.name}")
        await async_log_action(inviter.id, "INVITER_REWARD", f"Rewarded for inviting {member.name}")
    else:
        await async_update_balance(member.id, 0, "welcome bonus")


@BOT.event
async def on_voice_state_update(member, before, after):
    if member.bot:
        return

    try:
        if before.channel and not after.channel:
            await flashbang_pause(member.id)
        elif after.channel and not before.channel:
            await flashbang_resume(member.id)
    except Exception as e:
        print(f"[Flashbang] pause/resume error: {e}")

    prev_join = None
    async with _db_pool.acquire() as conn:
        if after.channel and not before.channel:
            now_ts = datetime.now(timezone.utc).timestamp()
            await conn.execute(
                """
                INSERT INTO voice_tracking (user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp, voice_start_timestamp)
                VALUES ($1, $2, $3, $4, $4, $4)
                ON CONFLICT (user_id) DO UPDATE SET
                    guild_id = EXCLUDED.guild_id,
                    channel_id = EXCLUDED.channel_id,
                    join_timestamp = EXCLUDED.join_timestamp,
                    last_reward_timestamp = EXCLUDED.last_reward_timestamp,
                    voice_start_timestamp = EXCLUDED.voice_start_timestamp
                """,
                member.id, member.guild.id, after.channel.id, now_ts,
            )
        elif before.channel and (not after.channel or after.channel != before.channel):
            prev = await conn.fetchrow(
                "SELECT join_timestamp FROM voice_tracking WHERE user_id = $1", member.id
            )
            if prev:
                prev_join = prev['join_timestamp']
            await conn.execute("DELETE FROM voice_tracking WHERE user_id = $1", member.id)
            if after.channel:
                now_ts = datetime.now(timezone.utc).timestamp()
                await conn.execute(
                    """
                    INSERT INTO voice_tracking (user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp, voice_start_timestamp)
                    VALUES ($1, $2, $3, $4, $4, $4)
                    ON CONFLICT (user_id) DO UPDATE SET
                        guild_id = EXCLUDED.guild_id,
                        channel_id = EXCLUDED.channel_id,
                        join_timestamp = EXCLUDED.join_timestamp,
                        last_reward_timestamp = EXCLUDED.last_reward_timestamp,
                        voice_start_timestamp = EXCLUDED.voice_start_timestamp
                    """,
                    member.id, member.guild.id, after.channel.id, now_ts,
                )
    if prev_join:
        elapsed = int(min(
            max(0.0, datetime.now(timezone.utc).timestamp() - float(prev_join)),
            MEMBER_VOICE_SEGMENT_CAP_SECONDS,
        ))
        if elapsed > 0:
            await record_member_activity(member.id, "voice", elapsed)


@BOT.event
async def on_member_update(before, after):
    try:
        _bot_id = BOT.user.id if BOT.user else 0
    except Exception:
        _bot_id = 0
    if before.bot and before.id != _bot_id:
        return
    if before.timed_out_until is None and after.timed_out_until is not None:
        await async_update_balance(after.id, -100, "timeout penalty")
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT trolled_name, expire_time FROM joker_targets WHERE user_id = $1", after.id
        )
        if row:
            t_name, exp = row
            if datetime.now(timezone.utc).replace(tzinfo=None) < exp:
                if after.display_name != t_name:
                    try:
                        await after.edit(nick=t_name, reason="Joker Target Lock Active")
                    except Exception:
                        pass

# ==========================================
# Events System — Paid Ticket Events
# ==========================================

def _event_can_use_v2() -> bool:
    """Check if the installed discord.py supports Components V2 with media + actions."""
    if not _V2_SUPPORTED:
        return False
    if not hasattr(discord.ui, "MediaGallery"):
        return False
    return hasattr(discord.ui, "ActionRow") or hasattr(discord.ui, "Section")


def _safe_format_template(template: str, **kwargs) -> str:
    """Safely substitute {key} placeholders without code execution."""
    if not isinstance(template, str):
        return ""
    result = template
    for key, value in kwargs.items():
        result = result.replace(f"{{{key}}}", str(value))
    result = result.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")
    return result


def _validate_https_url(url: str) -> bool:
    """Basic HTTPS URL check."""
    if not url or not isinstance(url, str):
        return False
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _make_event_buy_callback(event_id: int):
    """Factory for persistent event-purchase button callbacks."""
    async def callback(interaction: discord.Interaction):
        await handle_event_purchase(interaction, event_id)
    return callback


async def handle_event_purchase(interaction: discord.Interaction, event_id: int):
    """Ticket purchase — transaction-safe, refund-safe, one ticket per member."""
    await interaction.response.defer(ephemeral=True)

    if interaction.guild is None:
        await interaction.followup.send(
            "❌ This action can only be used in a server.",
            ephemeral=True,
        )
        return

    guild = interaction.guild
    user = interaction.user
    ticket_id = None
    event_row = None
    had_role_before = False

    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                event_row = await conn.fetchrow(
                    "SELECT * FROM events WHERE id = $1 FOR UPDATE",
                    event_id,
                )
                if not event_row:
                    await interaction.followup.send("❌ Event not found.", ephemeral=True)
                    return
                if event_row['status'] != 'active':
                    await interaction.followup.send(
                        "❌ This event has already ended.",
                        ephemeral=True,
                    )
                    return
                now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
                if now_utc >= event_row['end_time']:
                    await interaction.followup.send(
                        "❌ This event has already ended.",
                        ephemeral=True,
                    )
                    return
                existing = await conn.fetchrow(
                    "SELECT id FROM event_tickets WHERE event_id = $1 AND user_id = $2",
                    event_id, user.id,
                )
                if existing:
                    await interaction.followup.send(
                        "❌ You already bought a ticket for this event!",
                        ephemeral=True,
                    )
                    return
                urow = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE",
                    user.id,
                )
                bal = urow['balance'] if urow else 0
                if bal < event_row['ticket_price']:
                    await interaction.followup.send(
                        f"❌ Insufficient balance! You need **{event_row['ticket_price']}** {COIN_EMOJI}, "
                        f"you have **{bal}**.",
                        ephemeral=True,
                    )
                    return
                role = guild.get_role(event_row['role_id'])
                if role is None:
                    await interaction.followup.send(
                        "❌ The event role no longer exists. Please contact an admin.",
                        ephemeral=True,
                    )
                    return
                had_role_before = role in user.roles
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                    event_row['ticket_price'], user.id,
                )
                ticket_id = await conn.fetchval(
                    """
                    INSERT INTO event_tickets
                        (event_id, user_id, amount_paid, role_granted, had_role_before)
                    VALUES ($1, $2, $3, FALSE, $4)
                    ON CONFLICT (event_id, user_id) DO NOTHING
                    RETURNING id
                    """,
                    event_id, user.id, event_row['ticket_price'], had_role_before,
                )
                if ticket_id is None:
                    await conn.execute(
                        "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                        event_row['ticket_price'], user.id,
                    )
                    await interaction.followup.send(
                        "❌ You already bought a ticket for this event!",
                        ephemeral=True,
                    )
                    return

    # Grant role outside transaction
    role_granted = False
    try:
        role = guild.get_role(event_row['role_id'])
        if role and role not in user.roles:
            await user.add_roles(role, reason=f"Event ticket #{event_id}")
            role_granted = True
        elif role:
            role_granted = True
    except Exception as e:
        print(f"[Event] add_roles failed: {e}")

    if not role_granted:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                    event_row['ticket_price'], user.id,
                )
                await conn.execute(
                    "DELETE FROM event_tickets WHERE id = $1",
                    ticket_id,
                )
        await interaction.followup.send(
            "❌ Failed to grant the role. Your payment has been fully refunded.\n"
            "❌ تعذّر منح الرتبة. تم استرداد المبلغ كاملًا.",
            ephemeral=True,
        )
        return

    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE event_tickets SET role_granted = TRUE WHERE id = $1",
            ticket_id,
        )

    await async_log_action(
        user.id, "EVENT_TICKET_BUY",
        f"Bought ticket for event #{event_id} '{event_row['name']}' for {event_row['ticket_price']} BLZ",
    )

    end_ts = int(event_row['end_time'].replace(tzinfo=timezone.utc).timestamp())
    role_mention = role.mention if role else "N/A"
    success_template = event_row['success_message'] or (
        "🎟️ Ticket purchased for **{event}**!\n"
        "💰 Paid: **{price}**\n"
        "🎭 Role: {role}\n"
        "⏱️ Event ends: {end_time}"
    )
    success_text = _safe_format_template(
        success_template,
        user=user.mention,
        event=event_row['name'],
        price=f"{event_row['ticket_price']} {COIN_EMOJI}",
        role=role_mention,
        end_time=f"<t:{end_ts}:R>",
    )
    await interaction.followup.send(success_text, ephemeral=True)


class EventBuyView(discord.ui.View):
    """Classic view fallback for event purchase button."""
    def __init__(self, event_id, button_text=None, disabled=False):
        super().__init__(timeout=None)
        btn = discord.ui.Button(
            label=(button_text or "Buy Ticket")[:80],
            style=discord.ButtonStyle.success,
            custom_id=f"event_buy_{event_id}",
            emoji="🎟️",
            disabled=disabled,
        )
        btn.callback = _make_event_buy_callback(event_id)
        self.add_item(btn)


def _build_event_embed(event_row, disabled=False):
    """Embed fallback panel."""
    end_ts = int(event_row['end_time'].replace(tzinfo=timezone.utc).timestamp())
    status_label = "🟢 Active" if event_row['status'] == 'active' else "🔴 Ended"
    embed = discord.Embed(
        title=f"🎉 {event_row['name']}",
        description=(event_row['description'] or "")[:4000],
        color=discord.Color(WHITE_ACCENT),
    )
    if event_row['image_url'] and _validate_https_url(event_row['image_url']):
        embed.set_image(url=event_row['image_url'])
    embed.add_field(name="💰 Ticket Price", value=f"**{event_row['ticket_price']}** {COIN_EMOJI}", inline=True)
    embed.add_field(name="🎭 Reward Role", value=f"<@&{event_row['role_id']}>", inline=True)
    embed.add_field(name="⏱️ Duration", value=f"{event_row['duration_minutes']} min", inline=True)
    embed.add_field(name="🕐 Ends", value=f"<t:{end_ts}:R>", inline=True)
    embed.add_field(name="📊 Status", value=status_label, inline=True)
    embed.set_footer(text=f"Event ID: {event_row['id']}")
    return embed


def _build_event_layout(event_row, disabled=False):
    """Components V2 layout panel."""
    layout = discord.ui.LayoutView(timeout=None)
    container = discord.ui.Container(accent_color=discord.Color(WHITE_ACCENT))

    container.add_item(discord.ui.TextDisplay(f"## 🎉 {event_row['name']}"))

    if event_row['image_url'] and _validate_https_url(event_row['image_url']):
        image_added = False
        img_url = event_row['image_url']

        # Try 1: Constructor with a positional MediaGalleryItem
        if not image_added:
            try:
                gallery = discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=img_url)
                )
                container.add_item(gallery)
                image_added = True
            except Exception as exc1:
                print(f"[Event] MediaGallery ctor positional failed: {exc1}")

        # Try 2: Constructor with keyword items list
        if not image_added:
            try:
                gallery = discord.ui.MediaGallery(
                    items=[discord.MediaGalleryItem(media=img_url)]
                )
                container.add_item(gallery)
                image_added = True
            except Exception as exc2:
                print(f"[Event] MediaGallery ctor items kw failed: {exc2}")

        # Try 3: add_item with media keyword
        if not image_added:
            try:
                gallery = discord.ui.MediaGallery()
                gallery.add_item(media=img_url)
                container.add_item(gallery)
                image_added = True
            except Exception as exc3:
                print(f"[Event] MediaGallery add_item media kw failed: {exc3}")

        # Try 4: add_item with item keyword
        if not image_added:
            try:
                gallery = discord.ui.MediaGallery()
                gallery.add_item(item=discord.MediaGalleryItem(media=img_url))
                container.add_item(gallery)
                image_added = True
            except Exception as exc4:
                print(f"[Event] MediaGallery add_item item kw failed: {exc4}")

        # Try 5: Thumbnail component (alternative)
        if not image_added:
            try:
                thumb = discord.ui.Thumbnail(media=img_url)
                container.add_item(thumb)
                image_added = True
            except Exception as exc5:
                print(f"[Event] Thumbnail failed: {exc5}")

        if not image_added:
            print("[Event] ⚠️ All image display methods failed — panel will show text only")

    if event_row['description']:
        container.add_item(discord.ui.TextDisplay(event_row['description'][:4000]))

    container.add_item(discord.ui.Separator())

    end_ts = int(event_row['end_time'].replace(tzinfo=timezone.utc).timestamp())
    status_label = "🟢 Active" if event_row['status'] == 'active' else "🔴 Ended"
    stats = (
        f"**💰 Ticket Price:** {event_row['ticket_price']} {COIN_EMOJI}\n"
        f"**🎭 Reward Role:** <@&{event_row['role_id']}>\n"
        f"**⏱️ Duration:** {event_row['duration_minutes']} minutes\n"
        f"**🕐 Ends:** <t:{end_ts}:R>\n"
        f"**📊 Status:** {status_label}"
    )
    container.add_item(discord.ui.TextDisplay(stats))

    layout.add_item(container)

    btn = discord.ui.Button(
        label=(event_row['button_text'] or "Buy Ticket")[:80],
        style=discord.ButtonStyle.success,
        custom_id=f"event_buy_{event_row['id']}",
        emoji="🎟️",
        disabled=disabled,
    )
    btn.callback = _make_event_buy_callback(event_row['id'])

    try:
        row = discord.ui.ActionRow()
        row.add_item(btn)
        layout.add_item(row)
    except Exception:
        try:
            section = discord.ui.Section(
                discord.ui.TextDisplay("**🎟️ Purchase your ticket below:**"),
                accessory=btn,
            )
            layout.add_item(section)
        except Exception as exc:
            print(f"[Event] Button placement failed: {exc}")

    return layout


async def publish_event_panel(channel, event_row):
    """Send the event panel — V2 if supported, embed fallback otherwise."""
    if _event_can_use_v2():
        try:
            layout = _build_event_layout(event_row, disabled=False)
            return await channel.send(view=layout)
        except Exception as exc:
            print(f"[Event] V2 panel failed, falling back to embed: {exc}")

    view = EventBuyView(event_row['id'], event_row['button_text'], disabled=False)
    embed = _build_event_embed(event_row, disabled=False)
    return await channel.send(embed=embed, view=view)


async def _should_remove_role(conn, user_id: int, role_id: int, excluding_event_id: int) -> bool:
    """True if the user does NOT need the role from another active event."""
    row = await conn.fetchrow(
        """
        SELECT 1 FROM event_tickets t
        JOIN events e ON t.event_id = e.id
        WHERE t.user_id = $1
          AND e.role_id = $2
          AND e.status = 'active'
          AND e.id <> $3
          AND t.role_granted = TRUE
        LIMIT 1
        """,
        user_id, role_id, excluding_event_id,
    )
    return row is None


async def _remove_event_roles(guild, event_row):
    """Remove event roles from users who got them via tickets (not pre-existing)."""
    async with _db_pool.acquire() as conn:
        tickets = await conn.fetch(
            """
            SELECT id, user_id, had_role_before
            FROM event_tickets
            WHERE event_id = $1 AND role_removed = FALSE AND role_granted = TRUE
            """,
            event_row['id'],
        )

    role = guild.get_role(event_row['role_id'])
    if role is None:
        async with _db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE event_tickets SET role_removed = TRUE WHERE event_id = $1",
                event_row['id'],
            )
        return

    for ticket in tickets:
        if ticket['had_role_before']:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE event_tickets SET role_removed = TRUE WHERE id = $1",
                    ticket['id'],
                )
            continue

        async with _db_pool.acquire() as conn:
            still_needed = not await _should_remove_role(
                conn, ticket['user_id'], event_row['role_id'], event_row['id'],
            )
        if still_needed:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE event_tickets SET role_removed = TRUE WHERE id = $1",
                    ticket['id'],
                )
            continue

        member = guild.get_member(ticket['user_id'])
        if member is None:
            try:
                member = await guild.fetch_member(ticket['user_id'])
            except Exception:
                continue

        if role not in member.roles:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE event_tickets SET role_removed = TRUE WHERE id = $1",
                    ticket['id'],
                )
            continue

        try:
            await member.remove_roles(role, reason=f"Event ended: {event_row['name']}")
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE event_tickets SET role_removed = TRUE WHERE id = $1",
                    ticket['id'],
                )
        except Exception as e:
            print(f"[Event] Role removal failed for {member.id}: {e}")
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    """UPDATE event_tickets
                       SET role_removal_attempts = role_removal_attempts + 1,
                           role_removal_last_error = $2
                       WHERE id = $1""",
                    ticket['id'], str(e)[:500],
                )


async def _finalize_event(event_row, reason: str):
    """Mark event ended, update panel, remove roles."""
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """UPDATE events
               SET status = 'ended', ended_at = $2, ended_reason = $3
               WHERE id = $1 AND status = 'active'""",
            event_row['id'], now_utc, reason,
        )

    guild = BOT.get_guild(event_row['guild_id'])
    if not guild:
        return

    channel = BOT.get_channel(event_row['channel_id'])
    if channel and event_row['message_id']:
        try:
            msg = await channel.fetch_message(event_row['message_id'])
            ended_row = dict(event_row)
            ended_row['status'] = 'ended'
            if _event_can_use_v2():
                try:
                    new_layout = _build_event_layout(ended_row, disabled=True)
                    await msg.edit(view=new_layout)
                except Exception:
                    new_view = EventBuyView(event_row['id'], event_row['button_text'], disabled=True)
                    await msg.edit(view=new_view)
            else:
                new_view = EventBuyView(event_row['id'], event_row['button_text'], disabled=True)
                new_embed = _build_event_embed(ended_row, disabled=True)
                await msg.edit(embed=new_embed, view=new_view)
        except Exception as e:
            print(f"[Event] Panel edit failed: {e}")

    await _remove_event_roles(guild, event_row)
    await async_log_action(
        event_row['created_by'], "EVENT_ENDED",
        f"Event #{event_row['id']} '{event_row['name']}' ended ({reason})",
    )


@tasks.loop(seconds=30)
async def events_auto_expire_loop():
    await BOT.wait_until_ready()
    try:
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        async with _db_pool.acquire() as conn:
            due = await conn.fetch(
                """SELECT * FROM events
                   WHERE status = 'active' AND end_time <= $1
                   LIMIT 20""",
                now_utc,
            )
        for row in due:
            try:
                await _finalize_event(row, reason="auto-expired")
            except Exception as e:
                print(f"[Event] Auto-expire failed for #{row['id']}: {e}")
    except Exception as e:
        print(f"[events_auto_expire_loop] Error: {e}")


async def _restore_event_views():
    """Re-register persistent views for all active events on startup."""
    try:
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM events WHERE status = 'active'")
        for row in rows:
            try:
                if _event_can_use_v2():
                    layout = _build_event_layout(row, disabled=False)
                    BOT.add_view(layout)
                else:
                    view = EventBuyView(row['id'], row['button_text'], disabled=False)
                    BOT.add_view(view)
            except Exception as e:
                print(f"[Event] View restore failed for #{row['id']}: {e}")
    except Exception as e:
        print(f"[Event] Restore error: {e}")


async def _event_id_autocomplete(interaction: discord.Interaction, current: str):
    try:
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, name FROM events WHERE status = 'active' AND guild_id = $1 ORDER BY end_time LIMIT 25",
                interaction.guild_id,
            )
        choices = []
        for r in rows:
            label = f"#{r['id']} · {r['name']}"[:100]
            if current.lower() in label.lower():
                choices.append(app_commands.Choice(name=label, value=str(r['id'])))
        return choices[:25]
    except Exception:
        return []


@BOT.tree.command(name="event-setup", description="إنشاء فعالية جديدة مع لوحة شراء تذاكر / Create a new paid-ticket event")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(
    event_name="اسم الفعالية / Event name",
    ticket_price="سعر التذكرة بالعملات / Ticket price",
    event_role="الرتبة التي يحصل عليها المشتري / Role granted to buyers",
    duration_minutes="المدة بالدقائق (1–10080) / Duration in minutes",
    image_url="رابط الصورة (HTTPS) / Image URL (HTTPS)",
    description="وصف الفعالية / Event description",
    button_text="نص زر الشراء / Buy button label",
    success_message="رسالة النجاح — يدعم {user} {event} {price} {role} {end_time}",
)
async def slash_event_setup(
    interaction: discord.Interaction,
    event_name: str,
    ticket_price: app_commands.Range[int, 1, 10_000_000],
    event_role: discord.Role,
    duration_minutes: app_commands.Range[int, 1, 10080],
    image_url: str = "",
    description: str = "",
    button_text: str = "Buy Ticket",
    success_message: str = "",
):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)

    if image_url and not _validate_https_url(image_url):
        await interaction.followup.send(
            "❌ رابط الصورة غير صالح — استخدم رابطًا يبدأ بـ http:// أو https://\n"
            "❌ Invalid image URL — must start with http:// or https://",
            ephemeral=True,
        )
        return

    me = interaction.guild.me
    if event_role.is_default():
        await interaction.followup.send("❌ لا يمكن استخدام @everyone كرتبة فعالية.", ephemeral=True)
        return
    if event_role >= me.top_role:
        await interaction.followup.send(
            "❌ ترتيب هذه الرتبة أعلى من ترتيب البوت — لن يستطيع منحها أو إزالتها.\n"
            "❌ This role is above the bot's highest role — cannot be managed.",
            ephemeral=True,
        )
        return
    if not me.guild_permissions.manage_roles:
        await interaction.followup.send(
            "❌ البوت يفتقد صلاحية Manage Roles.\n"
            "❌ Bot lacks the Manage Roles permission.",
            ephemeral=True,
        )
        return

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    end_time = now_utc + timedelta(minutes=duration_minutes)

    async with _db_pool.acquire() as conn:
        event_id = await conn.fetchval(
            """
            INSERT INTO events
                (guild_id, name, description, image_url, ticket_price, role_id,
                 duration_minutes, start_time, end_time, channel_id,
                 button_text, success_message, created_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            RETURNING id
            """,
            interaction.guild_id,
            event_name[:200],
            description or None,
            image_url or None,
            ticket_price,
            event_role.id,
            duration_minutes,
            now_utc,
            end_time,
            interaction.channel_id,
            button_text[:80] if button_text else "Buy Ticket",
            success_message or None,
            interaction.user.id,
        )
        event_row = await conn.fetchrow("SELECT * FROM events WHERE id = $1", event_id)

    try:
        panel_msg = await publish_event_panel(interaction.channel, event_row)
    except Exception as e:
        print(f"[Event] Panel publish failed: {e}")
        async with _db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE events SET status='ended', ended_at=$2, ended_reason='panel-publish-failed' WHERE id=$1",
                event_id, now_utc,
            )
        await interaction.followup.send(
            "❌ فشل نشر لوحة الفعالية. لم تُسجَّل الفعالية. تحقق من صلاحيات البوت في القناة.\n"
            "❌ Failed to publish the event panel. Event was not activated.",
            ephemeral=True,
        )
        return

    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE events SET message_id = $1 WHERE id = $2",
            panel_msg.id, event_id,
        )

    end_ts = int(end_time.replace(tzinfo=timezone.utc).timestamp())
    await async_log_action(
        interaction.user.id, "EVENT_CREATED",
        f"Created event #{event_id} '{event_name}' price={ticket_price} role={event_role.id} duration={duration_minutes}m",
    )
    await interaction.followup.send(
        f"✅ تم إنشاء الفعالية **{event_name}** بنجاح! (ID: `{event_id}`)\n"
        f"⏱️ تنتهي: <t:{end_ts}:R>\n"
        f"💰 السعر: **{ticket_price}** {COIN_EMOJI} | 🎭 الرتبة: {event_role.mention}\n\n"
        f"✅ Event **{event_name}** created! (ID: `{event_id}`)",
        ephemeral=True,
    )


@BOT.tree.command(name="event-end", description="إنهاء فعالية نشطة يدويًا / Manually end an active event")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(event_id="اختر الفعالية من القائمة / Select the event")
@app_commands.autocomplete(event_id=_event_id_autocomplete)
async def slash_event_end(interaction: discord.Interaction, event_id: str):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)

    try:
        ev_id = int(event_id)
    except (TypeError, ValueError):
        await interaction.followup.send("❌ معرّف فعالية غير صالح.", ephemeral=True)
        return

    async with _db_pool.acquire() as conn:
        event_row = await conn.fetchrow(
            "SELECT * FROM events WHERE id = $1 AND guild_id = $2",
            ev_id, interaction.guild_id,
        )
    if not event_row:
        await interaction.followup.send(
            "❌ لا توجد فعالية بهذا المعرّف.\n❌ No event with that ID.",
            ephemeral=True,
        )
        return
    if event_row['status'] != 'active':
        await interaction.followup.send(
            f"⚠️ الفعالية **{event_row['name']}** منتهية مسبقًا.\n"
            f"⚠️ Event **{event_row['name']}** is already ended.",
            ephemeral=True,
        )
        return

    await _finalize_event(event_row, reason="manual-end")

    async with _db_pool.acquire() as conn:
        cnt = await conn.fetchval(
            "SELECT COUNT(*) FROM event_tickets WHERE event_id = $1",
            ev_id,
        )

    await interaction.followup.send(
        f"✅ تم إنهاء الفعالية **{event_row['name']}** (ID: `{ev_id}`)\n"
        f"👥 إجمالي التذاكر: **{cnt}**\n"
        f"🎭 ستُزال الرتبة من المشترين (باستثناء من كان يملكها مسبقًا أو يحتاجها لفعالية نشطة أخرى)\n\n"
        f"✅ Event **{event_row['name']}** ended. **{cnt}** tickets processed.",
        ephemeral=True,
    )

# ==========================================
# Background Tasks
# ==========================================

@tasks.loop(seconds=10)
async def check_expired_effects():
    await BOT.wait_until_ready()
    try:
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, guild_id, effect_type, extra_data FROM active_effects WHERE expire_time <= $1",
                now_dt,
            )
        for user_id, guild_id, effect_type, extra_data in rows:
            if effect_type == "flashbang" and extra_data:
                try:
                    data = json.loads(extra_data)
                    if data.get("paused"):
                        continue
                except Exception:
                    pass

            guild = BOT.get_guild(guild_id)
            if guild:
                try:
                    member = await guild.fetch_member(user_id)
                    if effect_type == "flashbang":
                        try:
                            await member.edit(mute=False)
                            print(f"[FLASHBANG] Unmuted user {user_id}")
                        except Exception:
                            if member.voice and member.voice.channel:
                                try:
                                    original_channel = member.voice.channel
                                    await member.move_to(None, reason="Flashbang unmute fallback")
                                    await asyncio.sleep(0.5)
                                    await member.move_to(original_channel, reason="Flashbang unmute fallback")
                                except Exception:
                                    pass
                        try:
                            dm_embed = discord.Embed(
                                title="💥 انتهى مفعول الفلاش / Flash Effect Ended",
                                description=(
                                    "انتهى مفعول الفلاش، ويمكنك الآن الكلام والتفاعل من جديد.\n\n"
                                    "The Flash effect has ended. You can now speak and interact again."
                                ),
                                color=discord.Color.green(),
                            )
                            await member.send(embed=dm_embed)
                        except Exception:
                            pass
                        if extra_data:
                            try:
                                data = json.loads(extra_data)
                                msg_id = data.get("message_id")
                                channel_id = data.get("channel_id")
                                if msg_id and channel_id:
                                    channel = BOT.get_channel(channel_id)
                                    if channel:
                                        try:
                                            msg = await channel.fetch_message(msg_id)
                                            await safe_delete_message(msg)
                                        except Exception:
                                            pass
                            except Exception:
                                pass
                    elif effect_type in ("espresso", "espresso_pro"):
                        role = discord.utils.get(guild.roles, name="Active Barista")
                        if role:
                            await member.remove_roles(role)
                    elif effect_type in ("smuggler", "smugpler"):
                        r = guild.get_role(ROLE_SMUGGLER_ID)
                        if r:
                            await member.remove_roles(r)
                    elif effect_type == "frozen":
                        _time_freeze_cache[user_id] = False
                        _time_freeze_cache_time[user_id] = time.time()
                        try:
                            await member.send(
                                "⏳ انتهت صلاحية تجميد الوقت! يمكنك كسب العملات مجدداً.\n"
                                "⏳ Time freeze expired! You can earn coins again."
                            )
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[ERROR] Expired effect for {user_id}: {e}")
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "DELETE FROM active_effects WHERE user_id = $1 AND effect_type = $2",
                    user_id, effect_type,
                )

        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, guild_id, original_name FROM joker_targets WHERE expire_time <= $1",
                now_dt,
            )
        for u_id, g_id, original_name in rows:
            g = BOT.get_guild(g_id)
            if g:
                try:
                    m = await g.fetch_member(u_id)
                    try:
                        await m.edit(
                            nick=original_name if original_name else None,
                            reason="Joker Troll Expired (restoring original name)",
                        )
                    except Exception as exc:
                        print(f"[JokerExpiry] Nickname restore failed for {u_id}: {exc}")
                except Exception:
                    pass
            async with _db_pool.acquire() as conn:
                await conn.execute("DELETE FROM joker_targets WHERE user_id = $1", u_id)
    except Exception as e:
        print(f"[check_expired_effects] Error: {e}")


@tasks.loop(minutes=1)
async def voice_rewards_engine():
    await BOT.wait_until_ready()
    try:
        async with _db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp, voice_start_timestamp FROM voice_tracking"
            )
        now = datetime.now(timezone.utc).timestamp()
        updates = []
        for row in rows:
            user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp, voice_start_timestamp = row
            guild = BOT.get_guild(guild_id)
            if not guild:
                continue
            member = guild.get_member(user_id)
            if not member or member.bot:
                updates.append(('delete', user_id, join_timestamp))
                continue
            if not member.voice or not member.voice.channel:
                updates.append(('delete', user_id, join_timestamp))
                continue
            if await is_time_frozen_async(user_id):
                continue
            if await async_is_economy_banned(user_id):
                continue
            if await async_is_shop_banned(user_id):
                continue
            voice_channel = member.voice.channel
            if await is_no_blz_channel(voice_channel.id):
                continue
            active_members = [
                m for m in voice_channel.members
                if not m.bot and not m.voice.self_mute and not m.voice.self_deaf
            ]
            if len(active_members) < 2:
                continue
            time_since_last_reward = now - last_reward_timestamp
            global_voice = await async_get_config_int('voice_reward') or 3
            voice_reward = await resolve_reward(voice_channel.id, "voice", global_voice)
            if time_since_last_reward >= 60:
                base_reward = voice_reward * await get_espresso_multiplier(user_id)
                updates.append(('reward', user_id, base_reward, now))
                await update_daily_task_progress(user_id, "voice", 1)

        voice_segments = []
        if updates:
            async with _db_pool.acquire() as conn:
                async with conn.transaction():
                    for update in updates:
                        if update[0] == 'delete':
                            await conn.execute(
                                "DELETE FROM voice_tracking WHERE user_id = $1", update[1]
                            )
                            if update[2]:
                                voice_segments.append((update[1], update[2]))
                        elif update[0] == 'reward':
                            user_id, amount, ts = update[1], update[2], update[3]
                            await conn.execute(
                                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                                user_id,
                            )
                            await conn.execute(
                                "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                                amount, user_id,
                            )
                            await conn.execute(
                                "UPDATE voice_tracking SET last_reward_timestamp = $1 WHERE user_id = $2",
                                ts, user_id,
                            )
        for seg_user_id, seg_join in voice_segments:
            elapsed = int(min(
                max(0.0, now - float(seg_join)),
                MEMBER_VOICE_SEGMENT_CAP_SECONDS,
            ))
            if elapsed > 0:
                await record_member_activity(seg_user_id, "voice", elapsed)
    except Exception as e:
        print(f"[voice_rewards_engine] Error: {e}")


# ==========================================
# Role command logic (joker & kamikaze)
# ==========================================

@BOT.command(name="explode")
async def explode_cmd(ctx):
    if not await user_exists(ctx.author.id):
        await ctx.send(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    econ_ban = await async_is_economy_banned(ctx.author.id)
    if econ_ban:
        await ctx.send(f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}")
        return
    await explode_logic(ctx.author, ctx.guild, ctx.send)


@BOT.tree.command(name="explode", description="تفجير الغرفة الصوتية (حصري لرتبة Bomber) / Explode the voice channel (Bomber role required)")
async def slash_explode(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    if not await ensure_user_registered(interaction):
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.followup.send(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    await explode_logic(interaction.user, interaction.guild, interaction.followup.send)


async def explode_logic(user, guild, send_func):
    shop_ban_reason = await async_is_shop_banned(user.id)
    if shop_ban_reason:
        await send_func(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        return
    role = guild.get_role(ROLE_KAMIKAZE_ID)
    if not role or role not in user.roles:
        await send_func("❌ هذا الأمر حصري لرتبة المفجّر!\n❌ This command is exclusive to the Kamikaze role!")
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT kamikaze_uses FROM users WHERE user_id = $1", user.id
        )
        uses = row['kamikaze_uses'] if row else 0
        if uses <= 0:
            await send_func("❌ نفذت صلاحية التفجير!\n❌ No explosion uses left!")
            if role and role in user.roles:
                try:
                    await user.remove_roles(role, reason="Kamikaze uses exhausted")
                    await send_func(
                        "🔄 تم إزالة رتبة المفجّر لانتهاء الاستخدامات.\n"
                        "🔄 Kamikaze role removed because uses are exhausted."
                    )
                except Exception:
                    pass
            return
        if not user.voice or not user.voice.channel:
            await send_func("❌ يجب أن تكون في غرفة صوتية!\n❌ You must be in a voice channel!")
            return
        if not await check_item_cooldown(send_func, user.id, "bomber_power"):
            return
        voice_channel = user.voice.channel
        members_to_kick = list(voice_channel.members)
        await conn.execute(
            "UPDATE users SET kamikaze_uses = GREATEST(0, kamikaze_uses - 1) WHERE user_id = $1",
            user.id,
        )
    await send_func("⚠️ سيتم التفجير خلال 5 ثواني...\n⚠️ Explosion in 5 seconds...")
    await asyncio.sleep(5)
    await send_func(
        f"💥 **انفجار في الغرفة الصوتية {voice_channel.name}!**\n"
        f"💥 **Explosion in {voice_channel.name}!**"
    )
    for member in members_to_kick:
        try:
            await member.move_to(None, reason="Kamikaze Explosion!")
        except Exception:
            pass
    await async_log_action(user.id, "KAMIKAZE_EXPLODE", f"فجر الغرفة {voice_channel.name}")
    await record_member_activity(user.id, "action")
    # 24h central cooldown recorded only after the explosion was executed.
    await consume_item_cooldown(user.id, "bomber_power")
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT kamikaze_uses FROM users WHERE user_id = $1", user.id
        )
        if row and row['kamikaze_uses'] == 0:
            if role and role in user.roles:
                try:
                    await user.remove_roles(role, reason="Kamikaze uses exhausted after explosion")
                    await send_func(
                        "🔄 تم إزالة رتبة المفجّر لانتهاء الاستخدامات.\n"
                        "🔄 Kamikaze role removed because uses are exhausted."
                    )
                except Exception:
                    pass


def set_item_price(item_name: str, new_price: int):
    async def _set():
        normalized = normalize_price_key(item_name)
        key = f"price_{normalized}"
        await set_config_int(key, new_price)
        return normalized
    return asyncio.run(_set())


async def set_item_price_async(item_name: str, new_price: int):
    normalized = normalize_price_key(item_name)
    key = f"price_{normalized}"
    await set_config_int(key, new_price)
    return normalized


async def perform_joker_troll(actor, member, new_funny_name: str, reply, channel):
    shop_ban_reason = await async_is_shop_banned(actor.id)
    if shop_ban_reason:
        await reply(
            f"❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {shop_ban_reason}\n"
            f"❌ You are temporarily banned from using the shop! Reason: {shop_ban_reason}"
        )
        return
    role = actor.guild.get_role(ROLE_JOKER_ID)
    if not role or role not in actor.roles:
        await reply("❌ هذا الأمر حصري لرتبة الجوكر!\n❌ This command is exclusive to the Joker role!")
        return
    if not await user_exists(actor.id):
        await reply(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    econ_ban = await async_is_economy_banned(actor.id)
    if econ_ban:
        await reply(f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}")
        return

    if not await check_item_cooldown(reply, actor.id, "name_change_power"):
        return

    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT joker_trolls FROM users WHERE user_id = $1", actor.id
        )
        trolls_left = row['joker_trolls'] if row else 0
        if trolls_left <= 0:
            await reply("❌ لقد استهلكت جميع المحاولات!\n❌ You've used all your attempts!")
            if role and role in actor.roles:
                try:
                    await actor.remove_roles(role, reason="Joker attempts exhausted")
                    await reply(
                        "🔄 تم إزالة رتبة الجوكر لانتهاء المحاولات.\n"
                        "🔄 Joker role removed because attempts are exhausted."
                    )
                except Exception:
                    pass
            return

        blocked_joker = await try_block_joker_with_advanced_shield(conn, member.id)
        if blocked_joker:
            await async_log_action(
                actor.id, "JOKER_BLOCKED_ADV", f"Advanced Shield blocked Joker on {member.name}"
            )
            await reply(
                f"🛡️ {member.mention}'s Advanced Shield blocked the Joker rename.\n"
                f"🛡️ {member.mention} محمي بدرع متطور (تم استهلاك شحنة الجوكر)."
            )
            return

        troll_nick = new_funny_name[:32]
        original_nick = member.nick
        expire_dt = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=4)
        try:
            await member.edit(nick=troll_nick, reason="Trolled by The Joker!")
        except discord.Forbidden:
            await reply(
                "❌ فشل تغيير الاسم! رتبة البوت أقل من رتبة العضو المستهدف.\n"
                "❌ Failed to change nickname! The bot's role is lower than the target's."
            )
            return
        except Exception as e:
            await reply("❌ فشل تغيير الاسم!\n❌ Failed to change nickname!")
            print(f"[ERROR] Nickname edit failed: {e}")
            return

        try:
            await conn.execute(
                """
                INSERT INTO joker_targets (user_id, guild_id, trolled_name, expire_time, original_name)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (user_id) DO UPDATE SET
                    guild_id = EXCLUDED.guild_id,
                    trolled_name = EXCLUDED.trolled_name,
                    expire_time = EXCLUDED.expire_time,
                    original_name = EXCLUDED.original_name
                """,
                member.id, actor.guild.id, troll_nick, expire_dt, original_nick,
            )
            await conn.execute(
                "UPDATE users SET joker_trolls = joker_trolls - 1 WHERE user_id = $1", actor.id
            )
            trolls_left -= 1
            await consume_item_cooldown(actor.id, "name_change_power")
            await send_panel(
                channel,
                content=(
                    "🤡 **تم تغيير الاسم / Name Changed**\n\n"
                    f"👤 العضو / Member: {member.mention}\n"
                    f"📛 الاسم الجديد / New name: **{troll_nick}**\n"
                    f"🔢 المحاولات المتبقية / Remaining attempts: **{trolls_left}**\n\n"
                    f"🤡 تم تغيير اسم {member.mention} إلى **{troll_nick}**! متبقي: {trolls_left} محاولات.\n"
                    f"🤡 Changed {member.mention}'s name to **{troll_nick}**! Remaining: {trolls_left} attempts."
                ),
            )
            if trolls_left == 0 and role and role in actor.roles:
                removed = False
                try:
                    await actor.remove_roles(role, reason="Joker attempts exhausted")
                    removed = True
                except Exception as exc:
                    print(f"[Joker] role removal failed: {exc}")
                await send_panel(
                    channel,
                    content=(
                        "🔄 **تمت إزالة رتبة الجوكر لانتهاء المحاولات.**\n"
                        "🔄 **Joker role removed because attempts are exhausted.**"
                        if removed else
                        "⚠️ **فشل إزالة رتبة الجوكر — راجع السجلات.**\n"
                        "⚠️ **Failed to remove Joker role — check logs.**"
                    ),
                )
            await async_log_action(
                actor.id, "JOKER_TROLL", f"تغيير اسم {member.name} إلى {troll_nick}"
            )
            await record_member_activity(actor.id, "action")
            try:
                timestamp = int(expire_dt.timestamp())
                dm_embed = discord.Embed(
                    title="🃏 تم استخدام Joker عليك! / Joker used on you!",
                    color=discord.Color.purple(),
                )
                dm_embed.set_author(name=actor.name, icon_url=actor.display_avatar.url)
                dm_embed.add_field(name="👤 الفاعل / User", value=actor.mention, inline=True)
                dm_embed.add_field(name="👤 اسمك الجديد / Your new name", value=troll_nick, inline=True)
                dm_embed.add_field(name="⏳ ينتهي في / Expires", value=f"<t:{timestamp}:R>", inline=True)
                dm_embed.set_footer(text=f"تم استخدام Joker بواسطة {actor.name} / Joker used by {actor.name}")
                await member.send(embed=dm_embed)
            except Exception:
                pass
        except Exception as e:
            await reply("❌ فشل تغيير الاسم!\n❌ Failed to change nickname!")
            print(f"[ERROR] Nickname edit failed: {e}")


@BOT.command(name="troll")
@commands.guild_only()
async def troll_cmd(ctx, member: discord.Member, *, new_funny_name: str):
    await perform_joker_troll(ctx.author, member, new_funny_name.strip(), ctx.send, ctx.channel)


@BOT.tree.command(name="troll", description="تغيير اسم عضو (حصري لرتبة Joker) / Change a member's nickname (Joker role required)")
async def slash_troll_cmd(interaction: discord.Interaction, member: discord.Member, new_funny_name: str):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await perform_joker_troll(interaction.user, member, new_funny_name.strip(), interaction.followup.send, interaction.channel)


@BOT.command(name="inventory")
@commands.guild_only()
async def inventory_cmd(ctx):
    if not await user_exists(ctx.author.id):
        await ctx.send(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered."
        )
        return
    embed = await async_build_advanced_inventory(ctx.author.id, ctx.guild.id)
    view = InventoryActionView(ctx.author.id, ctx.guild.id, "ar")
    await ctx.send(embed=embed, view=view)


@BOT.command(name="trade")
@commands.guild_only()
async def trade_cmd(ctx, member: discord.Member, item_name: str, amount: int = 1):
    await ctx.send(
        "❌ استخدم زر التداول في لوحة التحكم لإرسال طلب تداول متقدم.\n"
        "❌ Use the trade button in the control panel to send an advanced trade request.",
        delete_after=10,
    )


# ==========================================
# The Smuggler — slash /buy /sell
# ==========================================

async def _smuggler_preflight(interaction: discord.Interaction) -> bool:
    if interaction.channel_id != SMUGGLER_CHANNEL_ID:
        await interaction.response.send_message(
            "❌ هذا الأمر متاح فقط في روم The Smuggler!\n"
            "❌ This command is only available in The Smuggler room!",
            ephemeral=True,
        )
        return False
    role = interaction.guild.get_role(ROLE_SMUGGLER_ID) if interaction.guild else None
    if not role or role not in interaction.user.roles:
        await interaction.response.send_message(
            "❌ هذا الأمر حصري لرتبة المهرب!\n"
            "❌ This command is exclusive to the Smuggler role!",
            ephemeral=True,
        )
        return False
    if not await user_exists(interaction.user.id):
        await interaction.response.send_message(
            "⚠️ يجب عليك التفاعل مع البوت أولًا حتى يتم تسجيل حسابك قبل استخدام هذه الميزة.\n"
            "⚠️ You must interact with the bot first for your account to be registered.",
            ephemeral=True,
        )
        return False
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await send_smuggler_notification(
            f"🚫 <@{interaction.user.id}> محظور اقتصادياً: {econ_ban}\n"
            f"🚫 محظور — يا صاحبي، الباب مسدود في وجهك حالياً. ارجع لاحقاً. 😈"
        )
        return False
    shop_ban = await async_is_shop_banned(interaction.user.id)
    if shop_ban:
        await send_smuggler_notification(
            f"🚫 <@{interaction.user.id}> محظور من المتجر! السبب: {shop_ban}\n"
            f"🚫 المهرب ما يخدمك اليوم. تعال بعدين وأنا أفكر. 😏"
        )
        return False
    return True


@BOT.tree.command(name="buy", description="Buy an item from The Smuggler / اشترِ من المهرب")
@app_commands.describe(item="The item you want to buy / الأيتم المراد شراءه")
@app_commands.choices(item=SMUGGLER_ITEM_CHOICES)
async def slash_smuggler_buy(interaction: discord.Interaction, item: app_commands.Choice[str]):
    await interaction.response.defer(ephemeral=True)
    if not await _smuggler_preflight(interaction):
        return

    item_key = item.value.strip().lower()
    if item_key not in SMUGGLER_ITEM_MAP:
        await send_smuggler_notification(
            f"🤨 <@{interaction.user.id}>، هذا الأيتم موب في مخزني أصلاً. جرّب شيء ثاني. 😂"
        )
        return

    price_key, col_name = SMUGGLER_ITEM_MAP[item_key]
    base_price = await get_price(price_key)
    discounted_price = await smuggler_offer_price(item_key)
    if discounted_price is None:
        await send_smuggler_notification(
            f"🤨 <@{interaction.user.id}>، هذا الأيتم مش ضمن عرض اليوم. شوف العرض الجديد في القناة. 😏"
        )
        return
    limit_key = f"smuggler_{item_key}"
    can_buy, purchased = await async_check_daily_purchase_limit(
        interaction.user.id, limit_key, 1
    )
    if not can_buy:
        await send_smuggler_notification(
            f"📉 <@{interaction.user.id}>، وصلت للحد اليومي لـ **{item_key}** ({purchased}). بكره لك عرض جديد. 😉"
        )
        return

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
            )
            bal = row['balance'] if row else 1000
            if bal < discounted_price:
                await send_smuggler_notification(
                    f"💸 <@{interaction.user.id}>، تحتاج {discounted_price} {COIN_EMOJI} والمحفظة مش مكسوفة. 😅"
                )
                return
            await conn.execute(
                f"UPDATE users SET balance = balance - $1, {col_name} = {col_name} + 1 WHERE user_id = $2",
                discounted_price, interaction.user.id,
            )
    await async_record_daily_purchase(interaction.user.id, limit_key, 1)
    await async_log_action(
        interaction.user.id, "SMUGGLE_BUY",
        f"اشترى {item_key} بـ {discounted_price} (عرض اليوم، أساس {base_price})"
    )
    await send_smuggler_notification(
        f"🕵️‍♂️ عجب! <@{interaction.user.id}> اشترى **{item_key}** بـ {discounted_price} {COIN_EMOJI}. رفعت رصيدك يا كبير. 😏"
    )
    try:
        await interaction.followup.send("✅ تمت عملية الشراء بنجاح!\n✅ Purchase complete!", ephemeral=True)
    except Exception:
        pass
    await update_daily_task_progress(interaction.user.id, "shop", 1)


@BOT.tree.command(name="sell", description="Sell an item to The Smuggler / بع أيتم للمهرب")
@app_commands.describe(item="The item you want to sell / الأيتم المراد بيعه")
@app_commands.choices(item=SMUGGLER_ITEM_CHOICES)
async def slash_smuggler_sell(interaction: discord.Interaction, item: app_commands.Choice[str]):
    await interaction.response.defer(ephemeral=True)
    if not await _smuggler_preflight(interaction):
        return

    item_key = item.value.strip().lower()
    if item_key not in SMUGGLER_ITEM_MAP:
        await send_smuggler_notification(
            f"🤨 <@{interaction.user.id}>، هذا موب من بضايعي. روح بعه على السوق السودا الثانية. 😂"
        )
        return

    price_key, col_name = SMUGGLER_ITEM_MAP[item_key]
    base_price = await get_price(price_key)
    sell_cash = int(base_price * 0.50)

    async with db_lock:
        async with _db_pool.acquire() as conn:
            row = await conn.fetchrow(
                f"SELECT {col_name} FROM users WHERE user_id = $1", interaction.user.id
            )
            if not row or row[col_name] <= 0:
                await send_smuggler_notification(
                    f"📦 <@{interaction.user.id}>، انت ما عندك {item_key} أصلاً! تجي تبيع شيء انت ما تملكه؟ 😐"
                )
                return
            await conn.execute(
                f"UPDATE users SET {col_name} = {col_name} - 1, balance = balance + $1 WHERE user_id = $2",
                sell_cash, interaction.user.id,
            )
    await async_log_action(interaction.user.id, "SMUGGLE_SELL", f"باع {item_key} بـ {sell_cash}")
    await send_smuggler_notification(
        f"🕵️‍♂️ تمام! <@{interaction.user.id}> باع **{item_key}** بـ {sell_cash} {COIN_EMOJI}. صفقة مرتبة... للطرفين. 😏"
    )
    try:
        await interaction.followup.send("✅ تمت عملية البيع بنجاح!\n✅ Sale complete!", ephemeral=True)
    except Exception:
        pass


# ==========================================
# Admin helpers
# ==========================================

async def is_admin_interaction(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        try:
            await interaction.response.send_message(
                "❌ This command can only be used in a server.\n"
                "❌ هذا الأمر متاح فقط داخل السيرفر.",
                ephemeral=True,
            )
        except Exception:
            pass
        return False
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            "❌ هذا الأمر يتطلب صلاحيات Administrator.\n"
            "❌ This command requires Administrator permissions.",
            ephemeral=True,
        )
        return False
    return True


async def _build_cooldowns_embed() -> discord.Embed:
    overrides = {}
    counts = {}
    try:
        async with _db_pool.acquire() as conn:
            cfg_rows = await conn.fetch(
                "SELECT key, value_int FROM config WHERE key LIKE 'cooldown_%'"
            )
            cnt_rows = await conn.fetch(
                "SELECT action, COUNT(*) AS c FROM cooldowns WHERE expire_time > $1 GROUP BY action",
                time.time(),
            )
        for row in cfg_rows:
            overrides[row['key'][len('cooldown_'):]] = row['value_int']
        for row in cnt_rows:
            counts[row['action']] = row['c']
    except Exception as exc:
        print(f"[Cooldowns] Failed to build admin embed: {exc}")

    lines = []
    for action in ITEM_COOLDOWN_ORDER:
        label = ITEM_COOLDOWN_LABELS.get(action, action)
        if action in overrides:
            seconds = int(overrides[action] or 0)
            source = "مخصص / custom"
        else:
            seconds = int(ITEM_COOLDOWN_DEFAULTS.get(action, 0))
            source = "افتراضي / default"
        if seconds <= 0:
            value = "معطّل / disabled"
        else:
            value = _format_cooldown_remaining(seconds)
        active = counts.get(action, 0)
        lines.append(f"• {label} — **{value}** ({source}) · مستخدمون نشطون: **{active}**")

    embed = discord.Embed(
        title="⏱️ إدارة كولداونات الأيتمات / Item Cooldown Manager",
        description=(
            "اختر أيتمًا من القائمة ثم استخدم الأزرار.\n"
            "• **تعديل**: تحديد الثواني (0 = تعطيل).\n"
            "• **تعطيل**: إيقاف الكولداون فورًا.\n"
            "• **تصفير الكل**: مسح المؤقتات النشطة لهذا الأيتم.\n"
            "• **تصفير مستخدم**: مسح مؤقت مستخدم محدد لهذا الأيتم.\n\n"
            "*Select an item, then use the buttons. 0 = disabled.*"
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    embed.add_field(name="الإعدادات الحالية / Current settings", value="\n".join(lines), inline=False)
    embed.set_footer(text="Blade X · Cooldowns · Admin only")
    return embed


class CooldownSecondsModal(discord.ui.Modal):
    def __init__(self, action: str, current_seconds: int, panel: "CooldownAdminView"):
        super().__init__(title="⏱️ Set cooldown seconds")
        self.action = action
        self.panel = panel
        self.seconds_input = discord.ui.TextInput(
            label="Seconds (0 = disabled)",
            default=str(int(current_seconds)),
            max_length=9,
            required=True,
        )
        self.add_item(self.seconds_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await is_admin_interaction(interaction):
            return
        try:
            seconds = int(self.seconds_input.value.strip())
            if seconds < 0 or seconds > 30 * 24 * 3600:
                raise ValueError
        except (TypeError, ValueError):
            await interaction.response.send_message(
                "❌ قيمة غير صحيحة. استخدم رقمًا بين 0 و2592000 ثانية.\n"
                "❌ Invalid value. Use 0–2592000 seconds.",
                ephemeral=True,
            )
            return
        await async_set_config_int(f"cooldown_{self.action}", seconds)
        await async_log_action(
            interaction.user.id, "COOLDOWN_CONFIG_SET",
            f"{self.action} = {seconds}s",
        )
        try:
            await interaction.response.edit_message(embed=await _build_cooldowns_embed(), view=self.panel)
        except Exception:
            await interaction.response.send_message(
                f"✅ تم ضبط {ITEM_COOLDOWN_LABELS.get(self.action, self.action)} على {seconds} ثانية.\n"
                f"✅ {self.action} cooldown set to {seconds}s.",
                ephemeral=True,
            )


class CooldownResetUserModal(discord.ui.Modal):
    def __init__(self, action: str, panel: "CooldownAdminView"):
        super().__init__(title="♻️ Reset cooldown for one user")
        self.action = action
        self.panel = panel
        self.user_input = discord.ui.TextInput(
            label="User ID / آيدي المستخدم", max_length=25, required=True
        )
        self.add_item(self.user_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await is_admin_interaction(interaction):
            return
        try:
            user_id = int(self.user_input.value.strip())
        except (TypeError, ValueError):
            await interaction.response.send_message(
                "❌ آيدي غير صحيح.\n❌ Invalid user ID.", ephemeral=True
            )
            return
        try:
            async with _db_pool.acquire() as conn:
                result = await conn.execute(
                    "DELETE FROM cooldowns WHERE user_id = $1 AND action = $2",
                    user_id, self.action,
                )
        except Exception as exc:
            await interaction.response.send_message(
                f"❌ فشل التصفير: {exc}\n❌ Reset failed: {exc}", ephemeral=True
            )
            return
        await async_log_action(
            interaction.user.id, "COOLDOWN_RESET_USER",
            f"{self.action} for user {user_id} ({result})",
        )
        try:
            await interaction.response.edit_message(embed=await _build_cooldowns_embed(), view=self.panel)
        except Exception:
            await interaction.response.send_message(
                f"✅ تم تصفير كولداون {self.action} للمستخدم {user_id}.\n"
                f"✅ Reset {self.action} for {user_id}.",
                ephemeral=True,
            )


class CooldownAdminView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.selected = ITEM_COOLDOWN_ORDER[0]
        options = [
            discord.SelectOption(
                label=ITEM_COOLDOWN_LABELS.get(action, action)[:100],
                value=action,
                default=(action == self.selected),
            )
            for action in ITEM_COOLDOWN_ORDER
        ]
        self.action_select = discord.ui.Select(
            placeholder="⏱️ اختر أيتمًا / Select an item",
            options=options,
            min_values=1,
            max_values=1,
        )
        self.action_select.callback = self._on_select
        self.add_item(self.action_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ هذه اللوحة ليست لك.\n❌ This panel is not yours.", ephemeral=True
            )
            return False
        return await is_admin_interaction(interaction)

    async def _on_select(self, interaction: discord.Interaction):
        self.selected = self.action_select.values[0]
        for option in self.action_select.options:
            option.default = (option.value == self.selected)
        await interaction.response.edit_message(embed=await _build_cooldowns_embed(), view=self)

    @discord.ui.button(label="✏️ تعديل / Set", style=discord.ButtonStyle.primary)
    async def set_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = await get_item_cooldown_seconds(self.selected)
        await interaction.response.send_modal(
            CooldownSecondsModal(self.selected, current, self)
        )

    @discord.ui.button(label="🚫 تعطيل / Disable", style=discord.ButtonStyle.danger)
    async def disable_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await async_set_config_int(f"cooldown_{self.selected}", 0)
        await async_log_action(
            interaction.user.id, "COOLDOWN_CONFIG_DISABLE", self.selected
        )
        await interaction.response.edit_message(embed=await _build_cooldowns_embed(), view=self)

    @discord.ui.button(label="♻️ تصفير الكل / Reset all", style=discord.ButtonStyle.secondary)
    async def reset_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            async with _db_pool.acquire() as conn:
                result = await conn.execute(
                    "DELETE FROM cooldowns WHERE action = $1", self.selected
                )
        except Exception as exc:
            await interaction.response.send_message(
                f"❌ فشل التصفير: {exc}\n❌ Reset failed: {exc}", ephemeral=True
            )
            return
        await async_log_action(
            interaction.user.id, "COOLDOWN_RESET_ALL", f"{self.selected} ({result})"
        )
        await interaction.response.edit_message(embed=await _build_cooldowns_embed(), view=self)

    @discord.ui.button(label="👤 تصفير مستخدم / Reset user", style=discord.ButtonStyle.secondary)
    async def reset_user_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(
            CooldownResetUserModal(self.selected, self)
        )


@BOT.tree.command(
    name="cooldowns",
    description="إدارة كولداونات الأيتمات (Admin only) / Manage item cooldowns",
)
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_cooldowns(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    view = CooldownAdminView(interaction.user.id)
    await interaction.response.send_message(
        embed=await _build_cooldowns_embed(), view=view, ephemeral=True
    )


async def clear_stale_guild_commands() -> list:
    results = []
    for guild in BOT.guilds:
        try:
            await BOT.http.bulk_upsert_guild_commands(
                BOT.application_id, guild.id, []
            )
            BOT.tree.clear_commands(guild=guild)
            results.append(f"{guild.name} ({guild.id}): cleared guild-scoped commands")
        except Exception as e:
            results.append(f"{guild.name} ({guild.id}): FAILED - {e}")
    return results


async def _wipe_user_data(user_id: int) -> bool:
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT user_id FROM users WHERE user_id = $1", user_id)
        if not row:
            return False
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """UPDATE users SET balance = 0, flashbang_count = 0, shield_count = 0,
                                      espresso_count = 0, ticket_count = 0, ghost_count = 0, kamikaze_uses = 0,
                                      joker_trolls = 0, lucky_arrow_count = 0, time_freeze_count = 0,
                                      advanced_shield_count = 0, espresso_pro_count = 0,
                                      arrow_reflect_count = 0
                                      WHERE user_id = $1""",
                    user_id,
                )
                await conn.execute(
                    "DELETE FROM miners WHERE owner_id = $1", user_id
                )
    try:
        user = await BOT.fetch_user(user_id)
        if user:
            await user.send(
                "🔒 تم مسح جميع بياناتك الاقتصادية بواسطة المدير.\n"
                "🔒 Your economic data has been wiped by an admin."
            )
    except Exception:
        pass
    return True


# ==========================================
# /emoji command group (Round 11)
# ==========================================

emoji_group = app_commands.Group(
    name="emoji",
    description="Manage the bot emoji/icon registry (Admin only)",
    default_permissions=discord.Permissions(administrator=True),
    guild_only=True,
)


@emoji_group.command(name="list", description="List registered emoji mappings")
async def emoji_list(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    registry = await get_emoji_registry()
    if not registry:
        await interaction.response.send_message(
            "📭 Registry is empty.\n📭 السجل فارغ.", ephemeral=True
        )
        return
    lines = [f"`{k}` → {v}" for k, v in sorted(registry.items())]
    body = "\n".join(lines[:60])
    await interaction.response.send_message(f"**Emoji Registry**\n{body}", ephemeral=True)


@emoji_group.command(
    name="set",
    description="Replace an emoji shown in the bot's UI with a new custom emoji",
)
@app_commands.describe(
    current="The current emoji (e.g. 🎯) or key (e.g. shop_miner) to replace",
    new_emoji="The new custom emoji markup, e.g. <:name:id> or <a:name:id>",
)
async def emoji_set(interaction: discord.Interaction, current: str, new_emoji: str):
    if not await is_admin_interaction(interaction):
        return
    current = (current or "").strip()
    new_emoji = (new_emoji or "").strip()

    if not current:
        await interaction.response.send_message(
            "❌ `current` cannot be empty.",
            ephemeral=True,
        )
        return

    if not validate_emoji_reference(new_emoji):
        await interaction.response.send_message(
            "❌ Invalid new emoji. Use `<:name:id>`, `<a:name:id>`, or a unicode emoji.",
            ephemeral=True,
        )
        return

    is_key = bool(_re.match(r"^[a-z0-9_]{2,64}$", current))
    if not is_key and not _is_emoji_char(current):
        await interaction.response.send_message(
            "❌ `current` must be either a valid key (lowercase a-z, 0-9, _) "
            "or a single emoji character (e.g. 🎯) or a custom emoji markup.",
            ephemeral=True,
        )
        return

    registry = await get_emoji_registry()
    registry[current] = new_emoji
    await save_emoji_registry(registry)
    await refresh_emoji_subs_cache()
    await async_log_action(
        interaction.user.id, "EMOJI_REGISTRY_SET",
        f"{current} = {new_emoji} (mode={'key' if is_key else 'sub'})",
    )
    mode_label = "key" if is_key else "emoji substitution"
    await interaction.response.send_message(
        f"✅ Replaced `{current}` → {new_emoji}  ({mode_label})\n"
        f"✅ تم استبدال `{current}` → {new_emoji}  ({mode_label})",
        ephemeral=True,
    )


@emoji_group.command(name="remove", description="Remove an emoji mapping")
@app_commands.describe(key="Functional key to remove")
async def emoji_remove(interaction: discord.Interaction, key: str):
    if not await is_admin_interaction(interaction):
        return
    key = key.strip().lower()
    registry = await get_emoji_registry()
    if key not in registry:
        await interaction.response.send_message(
            f"⚠️ `{key}` is not registered.", ephemeral=True
        )
        return
    registry.pop(key, None)
    await save_emoji_registry(registry)
    await refresh_emoji_subs_cache()
    await async_log_action(interaction.user.id, "EMOJI_REGISTRY_REMOVE", key)
    await interaction.response.send_message(f"✅ Removed `{key}`.", ephemeral=True)


@emoji_group.command(name="validate", description="Validate an emoji reference")
@app_commands.describe(value="Emoji reference to validate")
async def emoji_validate(interaction: discord.Interaction, value: str):
    ok = validate_emoji_reference(value.strip())
    await interaction.response.send_message(
        f"{'✅ Valid' if ok else '❌ Invalid'}: `{value}`", ephemeral=True
    )


@emoji_group.command(name="audit", description="Audit hard-coded custom emoji in this module")
async def emoji_audit(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    try:
        with open(__file__, "r", encoding="utf-8") as fh:
            source = fh.read()
    except Exception as exc:
        await interaction.response.send_message(
            f"❌ Could not read source: {exc}", ephemeral=True
        )
        return
    matches = _EMOJI_MARKUP_RE.findall(source)
    unique = sorted({f"<{a}:{n}:{i}>" for a, n, i in matches})
    body = "\n".join(unique[:50]) if unique else "None found."
    await interaction.response.send_message(
        f"**Emoji audit** ({len(unique)} unique custom refs)\n{body}",
        ephemeral=True,
    )


BOT.tree.add_command(emoji_group)


@BOT.command(name="admin-wipe-user")
@commands.has_permissions(administrator=True)
async def prefix_wipe_user(ctx, user_id: int):
    wiped = await _wipe_user_data(user_id)
    if not wiped:
        await ctx.send(
            f"❌ المستخدم ذو المعرف `{user_id}` غير موجود في قاعدة البيانات.\n"
            f"❌ User with ID `{user_id}` not found in database."
        )
        return
    await ctx.send(
        f"✅ تم مسح بيانات المستخدم ذو المعرف `{user_id}`!\n"
        f"✅ Wiped data for user ID `{user_id}`!"
    )
    await async_log_action(ctx.author.id, "ADMIN_WIPE_USER", f"مسح بيانات المستخدم {user_id}")


@BOT.tree.command(name="commands-channel", description="تعيين القناة المخصصة لأوامر السلاكش (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(channel="القناة المخصصة للأوامر / The commands channel")
async def slash_commands_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await is_admin_interaction(interaction):
        return
    await set_config_int('commands_channel', channel.id)
    await interaction.response.send_message(
        f"✅ تم تعيين قناة الأوامر إلى {channel.mention}!\n"
        f"✅ Commands channel set to {channel.mention}!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "COMMANDS_CHANNEL_SET", f"Set commands channel to {channel.id}")


@BOT.tree.command(name="trade", description="طلب تداول مع عضو آخر / Request a trade with another member")
@app_commands.describe(
    target="العضو المستهدف / Target member",
    requested_item="الأيتم المطلوب / Requested item",
    quantity="الكمية المطلوبة / Requested quantity",
    offer="ما تعرضه / What you offer",
    offer_quantity="الكمية أو مبلغ BLZ / Quantity or BLZ amount",
)
@app_commands.choices(
    requested_item=[
        app_commands.Choice(name="Flashbang", value="flashbang"),
        app_commands.Choice(name="Shield", value="shield"),
        app_commands.Choice(name="Espresso", value="espresso"),
        app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
        app_commands.Choice(name="Ticket", value="ticket"),
        app_commands.Choice(name="Ghost", value="ghost"),
        app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
        app_commands.Choice(name="Time Freeze", value="time_freeze"),
        app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
        app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
    ],
    offer=[
        app_commands.Choice(name="Flashbang", value="flashbang"),
        app_commands.Choice(name="Shield", value="shield"),
        app_commands.Choice(name="Espresso", value="espresso"),
        app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
        app_commands.Choice(name="Ticket", value="ticket"),
        app_commands.Choice(name="Ghost", value="ghost"),
        app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
        app_commands.Choice(name="Time Freeze", value="time_freeze"),
        app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
        app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
        app_commands.Choice(name="BLZ", value="BLZ"),
    ],
)
async def slash_trade(
    interaction: discord.Interaction,
    target: discord.Member = None,
    requested_item: app_commands.Choice[str] = None,
    quantity: int = None,
    offer: app_commands.Choice[str] = None,
    offer_quantity: int = 1,
):
    if not await ensure_user_registered(interaction):
        return
    # No arguments → modern ephemeral builder. With arguments → legacy flow unchanged.
    if target is None or requested_item is None or quantity is None or offer is None:
        view = TradePanelView(
            interaction.user.id,
            interaction.guild.id if interaction.guild else None,
        )
        await interaction.response.send_message(
            embed=_trade_panel_build_embed(view), view=view, ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)

    if offer.value == "BLZ":
        if offer_quantity is None or offer_quantity <= 0:
            await interaction.followup.send(
                "❌ يجب تحديد مبلغ BLZ أكبر من 0 عند عرض BLZ.\n"
                "❌ You must specify a BLZ amount greater than 0 when offering BLZ.",
                ephemeral=True,
            )
            return
        offer_str = f"{offer_quantity} BLZ"
    else:
        if offer_quantity is None or offer_quantity < 1:
            await interaction.followup.send(
                "❌ الكمية يجب أن تكون 1 على الأقل.\n❌ Quantity must be at least 1.",
                ephemeral=True,
            )
            return
        offer_str = f"{offer_quantity} {offer.value}"

    if quantity is None or quantity < 1:
        await interaction.followup.send(
            "❌ الكمية المطلوبة يجب أن تكون 1 على الأقل.\n❌ Requested quantity must be at least 1.",
            ephemeral=True,
        )
        return

    await initiate_trade(interaction, target, requested_item.value, quantity, offer_str)


@BOT.tree.command(name="flash", description="استخدام فلاش على عضو / Use Flash on a member")
@app_commands.describe(target="العضو المستهدف / Target member")
async def slash_flash(interaction: discord.Interaction, target: discord.Member):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await apply_flash(interaction, target)


@BOT.tree.command(name="ghost", description="إرسال رسالة مجهولة (شبح) / Send an anonymous message (Ghost)")
@app_commands.describe(
    message="الرسالة المجهولة / Anonymous message",
    channel="القناة (اختياري) / Channel (optional)",
    media="رابط صورة أو فيديو (اختياري) / Media link (optional)",
)
async def slash_ghost(interaction: discord.Interaction, message: str,
                     channel: discord.TextChannel = None, media: str = None):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await send_ghost_message(interaction, message, channel, media)


@BOT.tree.command(name="espresso", description="استخدام إسبريسو / Use Espresso")
@app_commands.choices(type=[
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
])
@app_commands.describe(type="اختر النوع / Choose type")
async def slash_espresso(interaction: discord.Interaction, type: app_commands.Choice[str] = None):
    if not await ensure_user_registered(interaction):
        return
    econ_ban = await async_is_economy_banned(interaction.user.id)
    if econ_ban:
        await interaction.response.send_message(
            f"❌ محظور اقتصادياً: {econ_ban}\n❌ Economy banned: {econ_ban}", ephemeral=True
        )
        return
    if type:
        await interaction.response.defer(ephemeral=True)
        await use_espresso_logic(interaction, interaction.user.id, interaction.guild_id, type.value)
    else:
        await interaction.response.defer(ephemeral=True)
        await handle_espresso_use(interaction, interaction.user.id, interaction.guild_id)


@BOT.tree.command(name="blz-transfer", description="تحويل عملات BLZ / Transfer BLZ")
@app_commands.describe(
    target="العضو المستلم / Recipient",
    amount="المبلغ / Amount",
    reason="سبب التحويل / Reason",
)
async def slash_blz_transfer(interaction: discord.Interaction, target: discord.Member, amount: int, reason: str):
    if not await ensure_user_registered(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await transfer_coins(interaction, target, amount, reason)


@BOT.tree.command(name="edit-info-ar", description="تعديل النص العربي لقسم INFO (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_info_ar(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    current = await async_get_config_str('info_text_ar')
    modal = SingleLangInfoModal('ar', current)
    await interaction.response.send_modal(modal)


@BOT.tree.command(name="edit-info-en", description="تعديل النص الإنجليزي لقسم INFO (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_info_en(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    current = await async_get_config_str('info_text_en')
    modal = SingleLangInfoModal('en', current)
    await interaction.response.send_modal(modal)


@BOT.tree.command(name="edit-info-cp-ar", description="تحرير نص لوحة التحكم (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_info_cp_ar(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    current_ar = await async_get_config_str('cp_info_text_ar')
    current_en = await async_get_config_str('cp_info_text_en')
    modal = ControlPanelInfoModal(current_ar, current_en)
    await interaction.response.send_modal(modal)


@BOT.tree.command(name="sync-commands", description="إعادة مزامنة الأوامر (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def sync_commands(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        guild_sync_results = await clear_stale_guild_commands()
        synced_global = await BOT.tree.sync()
        msg = (
            f"✅ تمت المزامنة بنجاح!\nالعالمي: {len(synced_global)} أمراً.\n"
            "تنظيف الأوامر القديمة في السيرفرات:\n" + "\n".join(guild_sync_results)
        )
        await interaction.followup.send(msg, ephemeral=True)
        await async_log_action(
            interaction.user.id, "SYNC_COMMANDS",
            f"Synced global {len(synced_global)} commands; cleared stale guild commands",
        )
    except Exception as e:
        await interaction.followup.send(
            f"❌ فشلت المزامنة: {e}\n❌ Sync failed: {e}", ephemeral=True
        )


@BOT.tree.command(name="complete-task", description="إكمال المهمة اليومية لعضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو المستهدف / Target member")
async def slash_complete_task(interaction: discord.Interaction, member: discord.Member):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT task_id, assigned_date, completed, rewarded, break_used, break_available "
            "FROM daily_tasks WHERE user_id = $1",
            member.id,
        )
        if not row or row['assigned_date'] != today:
            task_id = random.choice([1, 2, 3, 6, 7, 8, 9, 10, 14, 15, 16, 17, 18, 19, 20])
            req, reward_type, reward_value = generate_task_requirements(task_id)
            await conn.execute(
                """
                INSERT INTO daily_tasks (user_id, task_id, progress, required, reward_type, reward_value,
                                         assigned_date, completed, rewarded, break_available, break_used)
                VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE, FALSE, FALSE, FALSE)
                ON CONFLICT (user_id) DO UPDATE SET
                    task_id = EXCLUDED.task_id,
                    progress = EXCLUDED.progress,
                    required = EXCLUDED.required,
                    reward_type = EXCLUDED.reward_type,
                    reward_value = EXCLUDED.reward_value,
                    assigned_date = EXCLUDED.assigned_date,
                    completed = TRUE,
                    rewarded = FALSE,
                    break_available = FALSE,
                    break_used = FALSE
                """,
                member.id, task_id, req, req, reward_type, reward_value, today,
            )
        else:
            break_used_today = bool(row['break_used'])
            if break_used_today:
                await interaction.followup.send(
                    f"⚠️ {member.mention} used Warrior's Rest today; no task can be completed.\n"
                    f"⚠️ {member.mention} استخدم استراحة محارب اليوم؛ لا يمكن إكمال مهمة.",
                    ephemeral=True,
                )
                return
            if row['break_available']:
                await interaction.followup.send(
                    f"⚠️ {member.mention} has Warrior Break today — not a daily task.\n"
                    f"⚠️ {member.mention} لديه استراحة محارب اليوم — لا توجد مهمة يومية.",
                    ephemeral=True,
                )
                return
            if row['rewarded']:
                await interaction.followup.send(
                    f"⚠️ تم إكمال مهمة اليوم بالفعل لـ {member.mention} وصُرفت مكافأتها.\n"
                    f"⚠️ Today's task for {member.mention} was already completed and rewarded.",
                    ephemeral=True,
                )
                return
            await conn.execute(
                "UPDATE daily_tasks SET progress = required, completed = TRUE "
                "WHERE user_id = $1 AND assigned_date = $2",
                member.id, today,
            )
    await complete_daily_task(member.id)
    await async_log_action(
        interaction.user.id, "ADMIN_COMPLETE_TASK",
        f"أكمل المهمة اليومية لـ {member.name} ({member.id})",
    )
    await interaction.followup.send(
        f"✅ تم إكمال المهمة اليومية لـ {member.mention} وصُرفت المكافأة.\n"
        f"✅ Daily task completed for {member.mention}; reward granted.",
        ephemeral=True,
    )


@BOT.tree.command(name="lucky-box-price", description="تعديل سعر صندوق الحظ (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(price="السعر الجديد / New price")
async def lucky_box_price(interaction: discord.Interaction, price: int):
    if not await is_admin_interaction(interaction):
        return
    if price <= 0:
        await interaction.response.send_message(
            "❌ السعر يجب أن يكون أكبر من صفر!\n❌ Price must be greater than zero!", ephemeral=True
        )
        return
    await async_set_config_int('price_case', price)
    await interaction.response.send_message(
        f"✅ تم تعيين سعر صندوق الحظ إلى {price} {COIN_EMOJI}!\n"
        f"✅ Lucky Box price set to {price} {COIN_EMOJI}!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "LUCKY_BOX_PRICE", f"Set price to {price}")


@BOT.tree.command(name="uncle-samson", description="إدارة إعدادات العم شمشون (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def uncle_samson(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    angry_p = await async_get_config_int('uncle_angry_percent') or 20
    normal_p = await async_get_config_int('uncle_normal_percent') or 45
    happy_p = await async_get_config_int('uncle_happy_percent') or 35
    penalty = await async_get_config_int('uncle_angry_penalty') or 200
    penalty_chance = await async_get_config_int('uncle_angry_penalty_chance') or 60
    like_chance = await async_get_config_int('uncle_normal_like_chance') or 50
    normal_rewards = await async_get_config_str('uncle_normal_rewards') or '400,500,600,700,800'
    happy_rewards = await async_get_config_str('uncle_happy_rewards') or '1000,1500,Flashbang,Shield,X4 Ticket'

    view = UncleSamsonSettingsView(
        angry_p, normal_p, happy_p, penalty, penalty_chance,
        like_chance, normal_rewards, happy_rewards,
    )
    embed = discord.Embed(
        title="⚙️ Uncle Samson Settings",
        description=(
            "اختر القسم الذي تريد تعديله:\n"
            "Choose which section to edit:\n\n"
            "**🧠 Moods & Penalties** — نسب المزاج والعقوبات\n"
            "**🎁 Rewards** — نسب الإعجاب وجداول المكافآت"
        ),
        color=discord.Color(WHITE_ACCENT),
    )
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class UncleSamsonSettingsView(discord.ui.View):
    def __init__(self, angry_p, normal_p, happy_p, penalty, penalty_chance,
                 like_chance, normal_rewards, happy_rewards):
        super().__init__(timeout=180)
        self.values = {
            'angry_p': angry_p, 'normal_p': normal_p, 'happy_p': happy_p,
            'penalty': penalty, 'penalty_chance': penalty_chance,
            'like_chance': like_chance,
            'normal_rewards': normal_rewards, 'happy_rewards': happy_rewards,
        }

    @discord.ui.button(label="🧠 Moods & Penalties", style=discord.ButtonStyle.primary)
    async def mood_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(UncleSamsonMoodModal(self.values))

    @discord.ui.button(label="🎁 Rewards", style=discord.ButtonStyle.secondary)
    async def rewards_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(UncleSamsonRewardsModal(self.values))


class UncleSamsonMoodModal(discord.ui.Modal):
    def __init__(self, values):
        super().__init__(title="🧠 Uncle Samson — Moods & Penalties")
        self.values = values
        self.angry_prob = discord.ui.TextInput(label="Angry %", default=str(values['angry_p']), required=True)
        self.normal_prob = discord.ui.TextInput(label="Normal %", default=str(values['normal_p']), required=True)
        self.happy_prob = discord.ui.TextInput(label="Happy %", default=str(values['happy_p']), required=True)
        self.angry_penalty = discord.ui.TextInput(label="Angry penalty (BLZ)", default=str(values['penalty']), required=True)
        self.angry_penalty_chance = discord.ui.TextInput(label="Penalty chance %", default=str(values['penalty_chance']), required=True)
        self.add_item(self.angry_prob)
        self.add_item(self.normal_prob)
        self.add_item(self.happy_prob)
        self.add_item(self.angry_penalty)
        self.add_item(self.angry_penalty_chance)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            angry_p = int(self.angry_prob.value)
            normal_p = int(self.normal_prob.value)
            happy_p = int(self.happy_prob.value)
            if angry_p + normal_p + happy_p != 100:
                await interaction.response.send_message(
                    "❌ مجموع نسب المزاج يجب أن يساوي 100%!\n"
                    "❌ Mood probabilities must sum to 100%!",
                    ephemeral=True,
                )
                return
            penalty = int(self.angry_penalty.value)
            penalty_chance = int(self.angry_penalty_chance.value)
            if penalty < 0 or penalty_chance < 0 or penalty_chance > 100:
                await interaction.response.send_message(
                    "❌ تأكد من صحة القيم (penalty ≥ 0، chance بين 0 و100).\n"
                    "❌ Check values (penalty ≥ 0, chance between 0 and 100).",
                    ephemeral=True,
                )
                return
            await async_set_config_int('uncle_angry_percent', angry_p)
            await async_set_config_int('uncle_normal_percent', normal_p)
            await async_set_config_int('uncle_happy_percent', happy_p)
            await async_set_config_int('uncle_angry_penalty', penalty)
            await async_set_config_int('uncle_angry_penalty_chance', penalty_chance)
            # Maintain consistency with the unused-but-stored forgiveness value
            await async_set_config_int('uncle_angry_forgive_chance', 100 - penalty_chance)
            await interaction.response.send_message(
                "✅ تم حفظ نسب المزاج والعقوبات!\n"
                "✅ Moods & penalties saved!",
                ephemeral=True,
            )
            await async_log_action(interaction.user.id, "UNCLE_SAMSON_SETTINGS", "Updated moods/penalties")
        except ValueError:
            await interaction.response.send_message(
                "❌ تأكد من إدخال أرقام صحيحة.\n❌ Please enter valid numbers.",
                ephemeral=True,
            )


class UncleSamsonRewardsModal(discord.ui.Modal):
    def __init__(self, values):
        super().__init__(title="🎁 Uncle Samson — Rewards")
        self.values = values
        self.normal_like = discord.ui.TextInput(
            label="Normal like %",
            default=str(values['like_chance']),
            required=True,
        )
        self.normal_rewards = discord.ui.TextInput(
            label="Normal rewards (CSV)",
            default=values['normal_rewards'],
            style=discord.TextStyle.short,
            required=True,
            max_length=200,
        )
        self.happy_rewards = discord.ui.TextInput(
            label="Happy rewards (CSV)",
            default=values['happy_rewards'],
            style=discord.TextStyle.short,
            required=True,
            max_length=200,
        )
        self.add_item(self.normal_like)
        self.add_item(self.normal_rewards)
        self.add_item(self.happy_rewards)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            like_chance = int(self.normal_like.value)
            if like_chance < 0 or like_chance > 100:
                await interaction.response.send_message(
                    "❌ نسبة الإعجاب يجب أن تكون بين 0 و100.\n"
                    "❌ Like chance must be between 0 and 100.",
                    ephemeral=True,
                )
                return
            normal_r = self.normal_rewards.value.strip()
            happy_r = self.happy_rewards.value.strip()
            if not normal_r or not happy_r:
                await interaction.response.send_message(
                    "❌ جداول المكافآت لا يمكن أن تكون فارغة.\n"
                    "❌ Reward tables cannot be empty.",
                    ephemeral=True,
                )
                return
            await async_set_config_int('uncle_normal_like_chance', like_chance)
            await async_set_config_int('uncle_normal_reject_chance', 100 - like_chance)
            await async_set_config_str('uncle_normal_rewards', normal_r)
            await async_set_config_str('uncle_happy_rewards', happy_r)
            await interaction.response.send_message(
                "✅ تم حفظ جدول المكافآت!\n"
                "✅ Reward tables saved!",
                ephemeral=True,
            )
            await async_log_action(interaction.user.id, "UNCLE_SAMSON_SETTINGS", "Updated reward tables")
        except ValueError:
            await interaction.response.send_message(
                "❌ تأكد من إدخال أرقام صحيحة.\n❌ Please enter valid numbers.",
                ephemeral=True,
            )


@BOT.tree.command(name="edit-bday-image", description="تغيير صورة هدية عيد الميلاد (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_bday_image(interaction: discord.Interaction, image_url: str):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_str('bday_gift_image', image_url)
    await interaction.followup.send("✅ تم تحديث الصورة!\n✅ Image updated!", ephemeral=True)


@BOT.tree.command(name="edit-bday-message", description="تعديل نص رسالة B-day gift (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_bday_message(interaction: discord.Interaction, new_text: str):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_str('bday_gift_message', new_text)
    await interaction.followup.send("✅ تم تحديث الرسالة!\n✅ Message updated!", ephemeral=True)


@BOT.tree.command(name="edit-lucky-box", description="تعديل نسب Lucky Box (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_lucky_box(interaction: discord.Interaction, common_percent: int,
                        rare_percent: int, uncle_percent: int, legendary_percent: int):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    if common_percent + rare_percent + uncle_percent + legendary_percent != 100:
        await interaction.followup.send(
            "❌ المجموع يجب أن يكون 100%!\n❌ Sum must be 100%!", ephemeral=True
        )
        return
    await async_set_config_int('lucky_common', common_percent)
    await async_set_config_int('lucky_rare', rare_percent)
    await async_set_config_int('lucky_uncle', uncle_percent)
    await async_set_config_int('lucky_legendary', legendary_percent)
    await interaction.followup.send(
        "✅ تم تحديث النسب!\n✅ Odds updated!", ephemeral=True
    )


@BOT.tree.command(name="admin-lottery-odds", description="تعديل نسب اليانصيب (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(win_percent="نسبة الفوز 0-100 / Win percentage 0-100")
async def admin_lottery_odds(interaction: discord.Interaction,
                            win_percent: app_commands.Range[int, 0, 100]):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('lottery_win_percent', int(win_percent))
    await interaction.followup.send(
        f"✅ تم ضبط نسبة الفوز إلى {win_percent}%!\n"
        f"✅ Win percentage set to {win_percent}%!",
        ephemeral=True,
    )


@BOT.tree.command(name="edit-earning-rates", description="تعديل مكسب الأعضاء (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def edit_earning_rates(interaction: discord.Interaction, message_reward: int,
                            voice_reward: int, interaction_reward: int,
                            image_reward: int, video_reward: int):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('message_reward', message_reward)
    await async_set_config_int('voice_reward', voice_reward)
    await async_set_config_int('interaction_reward', interaction_reward)
    await async_set_config_int('image_reward', image_reward)
    await async_set_config_int('video_reward', video_reward)
    await interaction.followup.send("✅ تم تحديث المكاسب!\n✅ Rates updated!", ephemeral=True)


@BOT.tree.command(name="set-earning-rates-channels",
                  description="تعيين معدلات كسب مخصصة لقناة (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(
    channel="القناة / Channel",
    message_reward="مكافأة الرسائل / Message reward",
    voice_reward="مكافأة الصوت / Voice reward",
    interaction_reward="مكافأة التفاعلات / Interaction reward",
    image_reward="مكافأة الصور / Image reward",
    video_reward="مكافأة الفيديو / Video reward",
)
async def set_earning_rates_channels(
    interaction: discord.Interaction,
    channel: discord.abc.GuildChannel,
    message_reward: app_commands.Range[int, 0, 100000] = None,
    voice_reward: app_commands.Range[int, 0, 100000] = None,
    interaction_reward: app_commands.Range[int, 0, 100000] = None,
    image_reward: app_commands.Range[int, 0, 100000] = None,
    video_reward: app_commands.Range[int, 0, 100000] = None,
):
    if not await is_admin_interaction(interaction):
        return
    if not isinstance(channel, (discord.TextChannel, discord.VoiceChannel,
                                discord.Thread, discord.ForumChannel)):
        await interaction.response.send_message(
            "❌ نوع القناة غير مدعوم.\n❌ Unsupported channel type.", ephemeral=True
        )
        return
    if all(v is None for v in (message_reward, voice_reward, interaction_reward,
                               image_reward, video_reward)):
        await interaction.response.send_message(
            "❌ يجب تحديد قيمة واحدة على الأقل.\n❌ Provide at least one rate value.",
            ephemeral=True,
        )
        return
    async with _db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO channel_earning_rates
                (channel_id, guild_id, message_reward, voice_reward, interaction_reward,
                 image_reward, video_reward)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (channel_id) DO UPDATE SET
                guild_id = EXCLUDED.guild_id,
                message_reward = COALESCE(EXCLUDED.message_reward, channel_earning_rates.message_reward),
                voice_reward = COALESCE(EXCLUDED.voice_reward, channel_earning_rates.voice_reward),
                interaction_reward = COALESCE(EXCLUDED.interaction_reward, channel_earning_rates.interaction_reward),
                image_reward = COALESCE(EXCLUDED.image_reward, channel_earning_rates.image_reward),
                video_reward = COALESCE(EXCLUDED.video_reward, channel_earning_rates.video_reward)
            """,
            channel.id, interaction.guild.id, message_reward, voice_reward,
            interaction_reward, image_reward, video_reward,
        )
    await interaction.response.send_message(
        f"✅ تم تعيين المعدلات المخصصة للقناة {channel.mention}.\n"
        f"✅ Custom rates set for {channel.mention}.",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "CHANNEL_RATES_SET",
        f"channel={channel.id} msg={message_reward} voice={voice_reward} "
        f"inter={interaction_reward} img={image_reward} vid={video_reward}",
    )


@BOT.tree.command(name="rm-earning-rates-channels",
                  description="حذف المعدلات المخصصة لقناة (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(channel="القناة / Channel")
async def rm_earning_rates_channels(
    interaction: discord.Interaction, channel: discord.abc.GuildChannel
):
    if not await is_admin_interaction(interaction):
        return
    async with _db_pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM channel_earning_rates WHERE channel_id = $1", channel.id
        )
    if result == "DELETE 0":
        await interaction.response.send_message(
            f"⚠️ لا توجد معدلات مخصصة للقناة {channel.mention}.\n"
            f"⚠️ No custom rates for {channel.mention}.",
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        f"✅ تم حذف المعدلات المخصصة للقناة {channel.mention}.\n"
        f"✅ Custom rates removed for {channel.mention}.",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "CHANNEL_RATES_REMOVE", f"channel={channel.id}"
    )


@BOT.tree.command(name="earning-rates-channels",
                  description="عرض معدلات الكسب المخصصة (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def earning_rates_channels(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT channel_id, message_reward, voice_reward, interaction_reward, "
            "image_reward, video_reward FROM channel_earning_rates WHERE guild_id = $1",
            interaction.guild.id,
        )
    embed = discord.Embed(
        title="📊 معدلات الكسب المخصصة / Channel-Specific Earning Rates",
        color=discord.Color(WHITE_ACCENT),
    )
    if not rows:
        embed.description = "لا توجد قنوات مخصصة.\nNo custom channel rates configured."
    else:
        for r in rows[:25]:
            ch = interaction.guild.get_channel(r['channel_id'])
            name = ch.mention if ch else f"`{r['channel_id']}`"
            embed.add_field(
                name=name,
                value=(
                    f"msg={r['message_reward']} | voice={r['voice_reward']} | "
                    f"inter={r['interaction_reward']} | img={r['image_reward']} | "
                    f"vid={r['video_reward']}"
                ),
                inline=False,
            )
    await interaction.followup.send(embed=embed, ephemeral=True)


@BOT.tree.command(name="take-blz", description="سحب BLZ من عضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو / Member", amount="المبلغ / Amount")
async def slash_take_blz(interaction: discord.Interaction, member: discord.Member, amount: int):
    if not await is_admin_interaction(interaction):
        return
    if amount <= 0:
        await interaction.response.send_message(
            "❌ المبلغ يجب أن يكون أكبر من صفر!\n❌ Amount must be greater than zero!",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    taken = 0
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", member.id
                )
                if not row or row['balance'] <= 0:
                    await interaction.followup.send(
                        f"❌ {member.mention} لا يملك أي رصيد.\n❌ {member.mention} has no balance.",
                        ephemeral=True,
                    )
                    return
                taken = min(amount, row['balance'])
                await conn.execute(
                    "UPDATE users SET balance = GREATEST(0, balance - $1) WHERE user_id = $2",
                    taken, member.id,
                )
                now_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
                await conn.execute(
                    "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) "
                    "VALUES ($1, $2, $3, $4)",
                    member.id, -taken, f"admin take by {interaction.user.id}", now_utc,
                )
    await async_log_action(
        interaction.user.id, "ADMIN_TAKE_BLZ",
        f"swept {taken} BLZ from {member.name} ({member.id})",
    )
    try:
        dm = discord.Embed(
            title="⚠️ تم خصم عملات بواسطة الإدارة / BLZ Removed by Admin",
            color=discord.Color.red(),
        )
        dm.add_field(name="💰 المبلغ المسحوب / Amount Removed", value=f"**{taken}** {COIN_EMOJI}", inline=False)
        dm.add_field(name="🛡️ بواسطة / By", value=interaction.user.mention, inline=False)
        await member.send(embed=dm)
    except Exception as e:
        print(f"[take-blz] DM failed: {e}")
    await interaction.followup.send(
        f"✅ تم سحب {taken} {COIN_EMOJI} من {member.mention}.\n"
        f"✅ Removed {taken} {COIN_EMOJI} from {member.mention}.",
        ephemeral=True,
    )


@BOT.tree.command(name="take-item", description="سحب أيتم من عضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو / Member", item="الأيتم / Item", quantity="الكمية / Quantity")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
])
async def slash_take_item(
    interaction: discord.Interaction, member: discord.Member,
    item: app_commands.Choice[str], quantity: int,
):
    if not await is_admin_interaction(interaction):
        return
    if quantity <= 0:
        await interaction.response.send_message(
            "❌ الكمية يجب أن تكون أكبر من صفر!\n❌ Quantity must be greater than zero!",
            ephemeral=True,
        )
        return
    try:
        col = get_item_column(item.value)
    except ValueError:
        await interaction.response.send_message(
            f"❌ العنصر `{item.value}` غير معروف.\n❌ Item `{item.value}` unknown.",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    removed = 0
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    f"SELECT {col} FROM users WHERE user_id = $1 FOR UPDATE", member.id
                )
                if not row or (row[col] or 0) <= 0:
                    await interaction.followup.send(
                        f"❌ {member.mention} لا يملك أي `{item.value}`.\n"
                        f"❌ {member.mention} owns no `{item.value}`.",
                        ephemeral=True,
                    )
                    return
                removed = min(quantity, row[col])
                await conn.execute(
                    f"UPDATE users SET {col} = GREATEST(0, {col} - $1) WHERE user_id = $2",
                    removed, member.id,
                )
    await async_log_action(
        interaction.user.id, "ADMIN_TAKE_ITEM",
        f"removed {removed}x {item.value} from {member.name} ({member.id})",
    )
    try:
        dm = discord.Embed(
            title="⚠️ تم سحب عناصر بواسطة الإدارة / Items Removed by Admin",
            color=discord.Color.red(),
        )
        dm.add_field(name="📦 العنصر / Item", value=item.value, inline=True)
        dm.add_field(name="🔢 الكمية / Quantity", value=str(removed), inline=True)
        dm.add_field(name="🛡️ بواسطة / By", value=interaction.user.mention, inline=False)
        await member.send(embed=dm)
    except Exception as e:
        print(f"[take-item] DM failed: {e}")
    await interaction.followup.send(
        f"✅ تم سحب {removed}x {item.value} من {member.mention}.\n"
        f"✅ Removed {removed}x {item.value} from {member.mention}.",
        ephemeral=True,
    )


@BOT.tree.command(name="admin-set-daily-offer", description="تعيين عرض اليوم (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(item="اسم الأيتم / Item name", discount="نسبة الخصم / Discount percentage")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
    app_commands.Choice(name="Espresso Basic", value="espresso_basic"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
])
async def admin_set_daily_offer(interaction: discord.Interaction,
                               item: app_commands.Choice[str],
                               discount: app_commands.Range[int, 0, 50]):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_str('daily_offer_item', item.value)
    await async_set_config_int('daily_offer_discount', discount)
    expiry = datetime.now(timezone.utc).replace(hour=23, minute=59, second=59).strftime('%Y-%m-%d')
    await async_set_config_str('daily_offer_expiry', expiry)
    await interaction.followup.send(
        f"✅ تم تعيين عرض اليوم: {item.value} بخصم {discount}%!\n"
        f"✅ Daily offer set: {item.value} @ {discount}% off!",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "ADMIN_SET_DAILY_OFFER",
        f"عرض اليوم: {item.value} @ {discount}%",
    )


@BOT.tree.command(name="admin-set-daily-limit", description="تعيين حد الشراء اليومي (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(item="اسم الأيتم / Item name", limit="الحد (1-20) / Limit (1-20)")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
    app_commands.Choice(name="Espresso Basic", value="espresso_basic"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
    app_commands.Choice(name="Smuggler", value="smuggle_role"),
    app_commands.Choice(name="Kamikaze", value="kamikaze_role"),
    app_commands.Choice(name="Joker", value="joker_role"),
    app_commands.Choice(name="BLADZ Miner", value="bladz_miner"),
])
async def admin_set_daily_limit(interaction: discord.Interaction,
                               item: app_commands.Choice[str],
                               limit: app_commands.Range[int, 1, 20]):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int(f'daily_limit_{item.value}', limit)
    await interaction.followup.send(
        f"✅ تم تعيين حد الشراء اليومي لـ {item.value} إلى {limit}!\n"
        f"✅ Daily limit for {item.value} set to {limit}!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "ADMIN_SET_DAILY_LIMIT", f"حد {item.value}: {limit}")


@BOT.tree.command(name="admin-toggle-joker-avatar", description="تفعيل/تعطيل تغيير صورة البروفايل للجوكر (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(enabled="True/False")
async def admin_toggle_joker_avatar(interaction: discord.Interaction, enabled: bool):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('joker_avatar_enabled', 1 if enabled else 0)
    await interaction.followup.send(
        f"✅ تم {'تفعيل' if enabled else 'تعطيل'} تغيير صورة البروفايل للجوكر!\n"
        f"✅ Joker avatar change {'enabled' if enabled else 'disabled'}!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "ADMIN_TOGGLE_JOKER_AVATAR", f"تفعيل: {enabled}")


@BOT.tree.command(name="admin-set-joker-names", description="تعيين قائمة الأسماء الجاهزة للجوكر (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(names="قائمة الأسماء بصيغة JSON / List of names in JSON format")
async def admin_set_joker_names(interaction: discord.Interaction, names: str):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        parsed = json.loads(names)
        if not isinstance(parsed, list) or len(parsed) < 2:
            await interaction.followup.send(
                "❌ يجب أن تكون قائمة مكونة من نصين على الأقل!\n"
                "❌ Must be a list of at least 2 names!",
                ephemeral=True,
            )
            return
        await async_set_config_str('joker_preset_names', json.dumps(parsed))
        await interaction.followup.send(
            f"✅ تم تعيين {len(parsed)} اسم جاهز!\n✅ Set {len(parsed)} preset names!",
            ephemeral=True,
        )
        await async_log_action(
            interaction.user.id, "ADMIN_SET_JOKER_NAMES", f"تعيين {len(parsed)} اسماً"
        )
    except json.JSONDecodeError:
        await interaction.followup.send(
            "❌ صيغة JSON غير صحيحة!\n❌ Invalid JSON format!", ephemeral=True
        )


@BOT.tree.command(name="use-items-image", description="عرض صورة قسم استخدام الأيتمات (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def use_items_image(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=False)
    local_image = os.path.join(BASE_DIR, "use-items-image.png")
    if os.path.exists(local_image):
        file = discord.File(local_image, filename="use-items-image.png")
        embed = discord.Embed(
            title="🎯 استخدام الأيتمات / Use Items",
            description="صورة القائمة الحالية:\nCurrent image:",
            color=discord.Color(WHITE_ACCENT),
        )
        embed.set_image(url="attachment://use-items-image.png")
        await interaction.followup.send(embed=embed, file=file)
    else:
        await interaction.followup.send(
            "❌ الملف `use-items-image.png` غير موجود في مجلد المشروع!\n"
            "❌ File `use-items-image.png` not found in project folder!",
            ephemeral=True,
        )


# ---- Admin text/prefix commands ----

@BOT.command(name="setup-hub")
@commands.has_permissions(administrator=True)
async def setup_hub(ctx):
    embed_url = await get_config_str("dashboard_embed_img")
    cp_ar = await get_config_str('cp_info_text_ar')
    cp_en = await get_config_str('cp_info_text_en')
    description = ''
    if cp_ar:
        description += cp_ar + "\n\n"
    if cp_en:
        description += cp_en + "\n\n"
    if not description:
        description = (
            "# 🛒 **متجر العملات | Coins Shop**\n"
            "*استخدم الأزرار أدناه للتفاعل:\n"
            "*Use the buttons below to interact:"
        )
    embed = discord.Embed(description=description, color=discord.Color.from_str("#595959"))
    if embed_url:
        embed.set_image(url=embed_url)
    embed.add_field(
        name="Next Member Wipe", value=await wipe_countdown_markup(), inline=False
    )
    view = ControlPanelView()
    sent = await ctx.send(embed=embed, view=view)
    if sent is not None:
        try:
            await set_hub_message_id(sent.id)
            await set_hub_channel_id(ctx.channel.id)
        except Exception as exc:
            print(f"[Hub Protection] Failed to store hub message id: {exc}")


@BOT.command(name="cp.image.change")
@commands.has_permissions(administrator=True)
async def cp_image_change(ctx, url: str):
    await set_config_str('dashboard_embed_img', url)
    await ctx.send("✅ تم تحديث صورة لوحة التحكم!\n✅ Control panel image updated!")


@BOT.command(name="user-profile")
@commands.has_permissions(administrator=True)
async def user_profile(ctx, member: discord.Member = None):
    member = member or ctx.author
    if not await user_exists(member.id):
        await ctx.send(
            "⚠️ هذا المستخدم غير مسجل. يجب أن يتفاعل مع البوت أولاً.\n"
            "⚠️ This user is not registered. They must interact with the bot first."
        )
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT balance, total_spent FROM users WHERE user_id = $1", member.id
        )
        balance = row['balance'] if row else 1000
        total_spent = row['total_spent'] if row else 0
        rows = await conn.fetch(
            "SELECT action_type, details, timestamp FROM logs_history "
            "WHERE user_id = $1 ORDER BY id DESC LIMIT 5",
            member.id,
        )
    rank = await async_get_user_rank(member.id)
    embed = discord.Embed(
        title=f"👤 ملف {member.name} / {member.name}'s Profile",
        color=discord.Color.orange(),
    )
    try:
        embed.set_author(
            name=f"طلب بواسطة {ctx.author.display_name} / Requested by {ctx.author.display_name}",
            icon_url=str(ctx.author.display_avatar.url),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
    except Exception:
        pass
    embed.add_field(name="🆔 User ID", value=f"`{member.id}`", inline=True)
    embed.add_field(name="🏆 Rank", value=f"#{rank}", inline=True)
    embed.add_field(name="💰 الرصيد / Balance", value=f"**{balance}** {COIN_EMOJI}", inline=True)
    embed.add_field(name="💸 الإنفاق / Total Spent", value=f"**{total_spent}** {COIN_EMOJI}", inline=True)
    history_text = ""
    for r in rows:
        history_text += f"• `[{r['timestamp']}]` ({r['action_type']}): {r['details'][:80]}\n"
    embed.add_field(
        name="📜 آخر العمليات / Recent Activity",
        value=history_text if history_text else "لا يوجد سجل.\nNo records.",
        inline=False,
    )
    await ctx.send(embed=embed)


async def _show_profile_helper(interaction: discord.Interaction, member: discord.Member = None):
    member = member or interaction.user
    if not await user_exists(member.id):
        await interaction.response.send_message(
            "⚠️ هذا المستخدم غير مسجل. يجب أن يتفاعل مع البوت أولاً.\n"
            "⚠️ This user is not registered. They must interact with the bot first.",
            ephemeral=True,
        )
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT balance, total_spent FROM users WHERE user_id = $1", member.id
        )
        balance = row['balance'] if row else 1000
        total_spent = row['total_spent'] if row else 0
        rows = await conn.fetch(
            "SELECT action_type, details, timestamp FROM logs_history "
            "WHERE user_id = $1 ORDER BY id DESC LIMIT 5",
            member.id,
        )
    rank = await async_get_user_rank(member.id)
    embed = discord.Embed(
        title=f"👤 ملف {member.name} / {member.name}'s Profile",
        color=discord.Color.orange(),
    )
    try:
        embed.set_author(
            name=f"طلب بواسطة {interaction.user.display_name} / Requested by {interaction.user.display_name}",
            icon_url=str(interaction.user.display_avatar.url),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
    except Exception:
        pass
    embed.add_field(name="🆔 User ID", value=f"`{member.id}`", inline=True)
    embed.add_field(name="🏆 Rank", value=f"#{rank}", inline=True)
    embed.add_field(name="💰 الرصيد / Balance", value=f"**{balance}** {COIN_EMOJI}", inline=True)
    embed.add_field(name="💸 الإنفاق / Total Spent", value=f"**{total_spent}** {COIN_EMOJI}", inline=True)
    history_text = ""
    for r in rows:
        history_text += f"• `[{r['timestamp']}]` ({r['action_type']}): {r['details'][:80]}\n"
    embed.add_field(
        name="📜 آخر العمليات / Recent Activity",
        value=history_text if history_text else "لا يوجد سجل.\nNo records.",
        inline=False,
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@BOT.tree.command(name="user-profile", description="عرض الملف الاقتصادي / View economic profile")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_user_profile(interaction: discord.Interaction, member: discord.Member = None):
    await _show_profile_helper(interaction, member)


@BOT.command(name="give-item")
@commands.has_permissions(administrator=True)
async def give_item(ctx, member: discord.Member, item_name: str, quantity: int):
    try:
        col = get_item_column(item_name)
    except ValueError:
        await ctx.send(
            f"❌ العنصر `{item_name}` غير معروف. استخدم: flashbang, shield, espresso, espresso_pro, "
            "ticket, ghost, lucky_arrow, time_freeze, advanced_shield, arrow_reflect."
        )
        return
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING", member.id
        )
        await conn.execute(
            f"UPDATE users SET {col} = {col} + $1 WHERE user_id = $2", quantity, member.id
        )
    await async_log_action(ctx.author.id, "GIVE_ITEM", f"أعطى {member.name} {quantity}x {item_name}")
    await send_item_balance_dm(
        member,
        f"تم إضافة {quantity}x {item_name} إلى حسابك.\nAdded {quantity}x {item_name} to your account.",
        item=item_name, quantity=quantity, executor=ctx.author,
    )
    await ctx.send(
        f"✅ تم منح {member.mention} {quantity} من {item_name}!\n"
        f"✅ Granted {member.mention} {quantity} of {item_name}!"
    )


@BOT.command(name="take-item")
@commands.has_permissions(administrator=True)
async def take_item_prefix(ctx, member: discord.Member, item_name: str, quantity: int):
    try:
        col = get_item_column(item_name)
    except ValueError:
        await ctx.send(f"❌ العنصر `{item_name}` غير معروف.\n❌ Item `{item_name}` unknown.")
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(f"SELECT {col} FROM users WHERE user_id = $1", member.id)
        if row:
            current = row[col] or 0
            if current < quantity:
                await ctx.send(
                    f"❌ {member.mention} لديه فقط {current} من {item_name}.\n"
                    f"❌ {member.mention} only has {current} of {item_name}."
                )
                return
            await conn.execute(
                f"UPDATE users SET {col} = GREATEST(0, {col} - $1) WHERE user_id = $2",
                quantity, member.id,
            )
    await async_log_action(ctx.author.id, "TAKE_ITEM", f"سحب {member.name} {quantity}x {item_name}")
    await send_item_balance_dm(
        member,
        f"تم سحب {quantity}x {item_name} من حسابك.\nRemoved {quantity}x {item_name} from your account.",
        item=item_name, quantity=quantity, executor=ctx.author,
    )
    await ctx.send(
        f"✅ تم سحب {quantity} من {item_name} من {member.mention}!\n"
        f"✅ Removed {quantity} of {item_name} from {member.mention}!"
    )


@BOT.tree.command(name="blz-add-all", description="إضافة عملات لجميع الأعضاء (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(amount="الكمية / Amount")
async def blz_add_all(interaction: discord.Interaction, amount: int):
    if not await is_admin_interaction(interaction):
        return
    if amount <= 0:
        await interaction.response.send_message(
            "❌ المبلغ يجب أن يكون أكبر من صفر!\n❌ Amount must be greater than zero!",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    members = guild.members
    success = 0
    failed = 0
    for member in members:
        if member.bot:
            continue
        try:
            await async_update_balance(member.id, amount, f"admin add all: {amount} BLZ")
            await send_item_balance_dm(
                member,
                f"تم إضافة {amount} {COIN_EMOJI} إلى رصيدك.\nAdded {amount} {COIN_EMOJI} to your balance.",
                amount=amount, executor=interaction.user,
            )
            success += 1
        except Exception as e:
            failed += 1
            print(f"[blz-add-all] Failed for {member.id}: {e}")
    await async_log_action(
        interaction.user.id, "BLZ_ADD_ALL",
        f"أضاف {amount} BLZ لـ {success} عضو (فشل: {failed})",
    )
    await interaction.followup.send(
        f"✅ تم إضافة {amount} {COIN_EMOJI} لـ {success} عضو بنجاح. فشل: {failed}\n"
        f"✅ Added {amount} {COIN_EMOJI} to {success} members. Failed: {failed}",
        ephemeral=True,
    )


@BOT.tree.command(name="blz-take-all", description="سحب عملات من جميع الأعضاء (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(amount="الكمية / Amount")
async def blz_take_all(interaction: discord.Interaction, amount: int):
    if not await is_admin_interaction(interaction):
        return
    if amount <= 0:
        await interaction.response.send_message(
            "❌ المبلغ يجب أن يكون أكبر من صفر!\n❌ Amount must be greater than zero!",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    members = guild.members
    success = 0
    failed = 0
    for member in members:
        if member.bot:
            continue
        try:
            await async_update_balance(member.id, -amount, f"admin take all: {amount} BLZ")
            await send_item_balance_dm(
                member,
                f"تم سحب {amount} {COIN_EMOJI} من رصيدك.\nRemoved {amount} {COIN_EMOJI} from your balance.",
                amount=-amount, executor=interaction.user,
            )
            success += 1
        except Exception as e:
            failed += 1
            print(f"[blz-take-all] Failed for {member.id}: {e}")
    await async_log_action(
        interaction.user.id, "BLZ_TAKE_ALL",
        f"سحب {amount} BLZ من {success} عضو (فشل: {failed})",
    )
    await interaction.followup.send(
        f"✅ تم سحب {amount} {COIN_EMOJI} من {success} عضو بنجاح. فشل: {failed}\n"
        f"✅ Removed {amount} {COIN_EMOJI} from {success} members. Failed: {failed}",
        ephemeral=True,
    )


@BOT.tree.command(name="item-give-all", description="إعطاء أيتم لجميع الأعضاء (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(item="الأيتم / Item", quantity="الكمية / Quantity")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
])
async def item_give_all(interaction: discord.Interaction,
                       item: app_commands.Choice[str], quantity: int):
    if not await is_admin_interaction(interaction):
        return
    if quantity <= 0:
        await interaction.response.send_message(
            "❌ الكمية يجب أن تكون أكبر من صفر!\n❌ Quantity must be greater than zero!",
            ephemeral=True,
        )
        return
    try:
        col = get_item_column(item.value)
    except ValueError:
        await interaction.response.send_message(
            f"❌ العنصر `{item.value}` غير معروف.\n❌ Item `{item.value}` unknown.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    members = guild.members
    success = 0
    failed = 0
    for member in members:
        if member.bot:
            continue
        try:
            async with _db_pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
                    member.id,
                )
                await conn.execute(
                    f"UPDATE users SET {col} = {col} + $1 WHERE user_id = $2", quantity, member.id
                )
            await send_item_balance_dm(
                member,
                f"تم إضافة {quantity}x {item.value} إلى مخزونك.\nAdded {quantity}x {item.value} to your inventory.",
                item=item.value, quantity=quantity, executor=interaction.user,
            )
            success += 1
        except Exception as e:
            failed += 1
            print(f"[item-give-all] Failed for {member.id}: {e}")
    await async_log_action(
        interaction.user.id, "ITEM_GIVE_ALL",
        f"أعطى {quantity}x {item.value} لـ {success} عضو (فشل: {failed})",
    )
    await interaction.followup.send(
        f"✅ تم إعطاء {quantity}x {item.value} لـ {success} عضو بنجاح. فشل: {failed}\n"
        f"✅ Given {quantity}x {item.value} to {success} members. Failed: {failed}",
        ephemeral=True,
    )


@BOT.tree.command(name="item-take-all", description="سحب أيتم من جميع الأعضاء (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(item="الأيتم / Item", quantity="الكمية / Quantity")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
])
async def item_take_all(interaction: discord.Interaction,
                       item: app_commands.Choice[str], quantity: int):
    if not await is_admin_interaction(interaction):
        return
    if quantity <= 0:
        await interaction.response.send_message(
            "❌ الكمية يجب أن تكون أكبر من صفر!\n❌ Quantity must be greater than zero!",
            ephemeral=True,
        )
        return
    try:
        col = get_item_column(item.value)
    except ValueError:
        await interaction.response.send_message(
            f"❌ العنصر `{item.value}` غير معروف.\n❌ Item `{item.value}` unknown.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    members = guild.members
    success = 0
    failed = 0
    for member in members:
        if member.bot:
            continue
        try:
            async with _db_pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"SELECT {col} FROM users WHERE user_id = $1", member.id
                )
                if row and row[col] > 0:
                    await conn.execute(
                        f"UPDATE users SET {col} = GREATEST(0, {col} - $1) WHERE user_id = $2",
                        quantity, member.id,
                    )
                    await send_item_balance_dm(
                        member,
                        f"تم سحب {quantity}x {item.value} من مخزونك.\nRemoved {quantity}x {item.value} from your inventory.",
                        item=item.value, quantity=-quantity, executor=interaction.user,
                    )
                    success += 1
        except Exception as e:
            failed += 1
            print(f"[item-take-all] Failed for {member.id}: {e}")
    await async_log_action(
        interaction.user.id, "ITEM_TAKE_ALL",
        f"سحب {quantity}x {item.value} من {success} عضو (فشل: {failed})",
    )
    await interaction.followup.send(
        f"✅ تم سحب {quantity}x {item.value} من {success} عضو بنجاح. فشل: {failed}\n"
        f"✅ Removed {quantity}x {item.value} from {success} members. Failed: {failed}",
        ephemeral=True,
    )


@BOT.command(name="clear-effects")
@commands.has_permissions(administrator=True)
async def clear_effects(ctx, member: discord.Member):
    async with _db_pool.acquire() as conn:
        await conn.execute("DELETE FROM active_effects WHERE user_id = $1", member.id)
        await conn.execute("DELETE FROM advanced_shield_state WHERE user_id = $1", member.id)
        row = await conn.fetchrow(
            "SELECT original_name FROM joker_targets WHERE user_id = $1", member.id
        )
        await conn.execute("DELETE FROM joker_targets WHERE user_id = $1", member.id)
    try:
        if member.voice:
            await member.edit(mute=False)
        await member.timeout(None)
        if row and row['original_name'] is not None:
            await member.edit(nick=row['original_name'])
        else:
            await member.edit(nick=None)
    except Exception:
        pass
    await ctx.send(
        f"✅ تم تطهير جميع التأثيرات من {member.mention}!\n"
        f"✅ All effects cleared from {member.mention}!"
    )


# ==========================================
# !remove-data — Danger-zone
# ==========================================

_REMOVE_DATA_TABLES = [
    "cooldowns",
    "daily_tasks",
    "user_balance_history",
    "user_daily_limits",
    "logs_history",
    "voice_tracking",
    "joker_targets",
    "active_effects",
    "no_blz_channels",
    "no_blz_voice_channels",
    "blacklisted_channels",
    "channel_earning_rates",
    "reaction_rewards",
    "advanced_shield_state",
    "managed_temp_roles",
    "miner_production_log",
    "miners",
    "users",
    "steam_keys",
]


class RemoveDataConfirmView(discord.ui.View):
    def __init__(self, user_id: int):
        super().__init__(timeout=60)
        self.user_id = user_id

    @discord.ui.button(
        label="✅ تأكيد الحذف / Confirm",
        style=discord.ButtonStyle.danger,
    )
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ تحتاج صلاحيات Administrator.\n❌ Administrator permissions required.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            async with _db_pool.acquire() as conn:
                async with conn.transaction():
                    for table in _REMOVE_DATA_TABLES:
                        try:
                            await conn.execute(f"DELETE FROM {table}")
                        except Exception as inner_e:
                            print(f"[RemoveData] Skipping {table}: {inner_e}")
            await interaction.followup.send(
                "✅ تم حذف جميع البيانات بنجاح.\n"
                "✅ All data wiped successfully.",
                ephemeral=True,
            )
            await async_log_action(
                interaction.user.id, "REMOVE_ALL_DATA",
                f"Wiped all data rows from: {', '.join(_REMOVE_DATA_TABLES)}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ فشل الحذف: {e}\n❌ Deletion failed: {e}", ephemeral=True
            )
        self.stop()

    @discord.ui.button(
        label="❌ إلغاء / Cancel",
        style=discord.ButtonStyle.secondary,
    )
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ هذا الزر ليس لك!\n❌ This button is not for you!", ephemeral=True
            )
            return
        await interaction.response.send_message(
            "❌ تم إلغاء العملية.\n❌ Operation cancelled.", ephemeral=True
        )
        self.stop()


@BOT.command(name="remove-data")
@commands.has_permissions(administrator=True)
async def remove_data_cmd(ctx):
    embed = discord.Embed(
        title="⚠️ تحذير خطير — حذف جميع البيانات / DANGER — Wipe All Data",
        description=(
            "⚠️ **تحذير!**\n"
            "هذا الأمر سيقوم بحذف **جميع البيانات** المحفوظة في PostgreSQL:\n"
            "• بيانات جميع أعضاء السيرفر\n"
            "• بيانات البوت (مخزون مفاتيح Steam...)\n"
            "**الجداول والـSchema ستبقى سليمة، لكن البيانات ستفقد نهائيًا.**\n"
            "**لا يمكن التراجع عن هذا الإجراء!**\n\n"
            "⚠️ **WARNING!** This will delete **ALL data** — irreversible."
        ),
        color=discord.Color.dark_red(),
    )
    view = RemoveDataConfirmView(ctx.author.id)
    await ctx.send(embed=embed, view=view)


@BOT.command(name="add-key")
@commands.has_permissions(administrator=True)
async def add_key(ctx, game_name: str, steam_key: str):
    async with _db_pool.acquire() as conn:
        try:
            await conn.execute(
                "INSERT INTO steam_keys (game_name, key_code) VALUES ($1, $2)",
                game_name, steam_key,
            )
            await ctx.send(f"🔑 تم إضافة مفتاح {game_name}!\n🔑 Added key for {game_name}!")
        except asyncpg.UniqueViolationError:
            await ctx.send("❌ هذا المفتاح مكرر!\n❌ This key is duplicated!")


@BOT.command(name="stock-keys")
@commands.has_permissions(administrator=True)
async def stock_keys(ctx):
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT game_name, COUNT(*) FROM steam_keys WHERE used=0 GROUP BY game_name"
        )
    embed = discord.Embed(title="🔑 مخزن المفاتيح / Key Stock", color=discord.Color(WHITE_ACCENT))
    if not rows:
        embed.description = "❌ المخزن فارغ!\n❌ Stock is empty!"
    else:
        for row in rows:
            embed.add_field(
                name=f"🎮 {row['game_name']}",
                value=f"{row['count']} مفتاح / keys",
                inline=False,
            )
    await ctx.send(embed=embed)


@BOT.command(name="set-dashboard-channel")
@commands.has_permissions(administrator=True)
async def set_dashboard_channel(ctx, channel: discord.TextChannel):
    await set_config_int('dashboard_channel', channel.id)
    await ctx.send(
        f"✅ تم تعيين قناة لوحة التحكم: {channel.mention}!\n"
        f"✅ Dashboard channel set to {channel.mention}!"
    )


@BOT.command(name="set-language")
@commands.has_permissions(administrator=True)
async def set_language(ctx, lang_code: str):
    await ctx.send(
        "⚠️ تم إلغاء نظام اللغة المنفردة. البوت الآن ثنائي اللغة تلقائيًا.\n"
        "⚠️ Single-language system removed. Bot is now automatically bilingual."
    )


@BOT.command(name="get-language")
async def get_language(ctx):
    await ctx.send(
        "✅ البوت الآن ثنائي اللغة تلقائيًا (عربي + إنجليزي).\n"
        "✅ Bot is now automatically bilingual (Arabic + English)."
    )


@BOT.command(name="ban-economy")
@commands.has_permissions(administrator=True)
async def ban_economy(ctx, member: discord.Member, duration_hours: int, *, reason: str = "Restricted"):
    if duration_hours <= 0:
        await ctx.send("❌ المدة يجب أن تكون أكبر من صفر!\n❌ Duration must be greater than zero!")
        return
    ban_until = (datetime.now(timezone.utc) + timedelta(hours=duration_hours)).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING", member.id
        )
        await conn.execute(
            "UPDATE users SET economy_banned_until = $1, economy_ban_reason = $2 WHERE user_id = $3",
            ban_until, reason, member.id,
        )
    await ctx.send(
        f"⛔ تم حظر {member.mention} اقتصادياً لمدة {duration_hours} ساعة.\n"
        f"⛔ {member.mention} economy banned for {duration_hours} hours."
    )


@BOT.command(name="unban-economy")
@commands.has_permissions(administrator=True)
async def unban_economy(ctx, member: discord.Member):
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET economy_banned_until = NULL, economy_ban_reason = NULL WHERE user_id = $1",
            member.id,
        )
    await ctx.send(f"✅ تم رفع الحظر عن {member.mention}.\n✅ Unbanned {member.mention}.")


@BOT.tree.command(name="admin-ban-shop", description="منع عضو من المتجر (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_ban_shop(interaction: discord.Interaction, member: discord.Member,
                        duration_hours: int, reason: str):
    if not await is_admin_interaction(interaction):
        return
    if duration_hours <= 0:
        await interaction.response.send_message(
            "❌ المدة يجب أن تكون أكبر من صفر!\n❌ Duration must be greater than zero!",
            ephemeral=True,
        )
        return
    ban_until = (datetime.now(timezone.utc) + timedelta(hours=duration_hours)).replace(tzinfo=None)
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING", member.id
        )
        await conn.execute(
            "UPDATE users SET shop_banned_until = $1, shop_ban_reason = $2 WHERE user_id = $3",
            ban_until, reason, member.id,
        )
    await interaction.response.send_message(
        f"✅ تم منع {member.mention} من المتجر لمدة {duration_hours} ساعة!\n"
        f"✅ Banned {member.mention} from shop for {duration_hours} hours!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "ADMIN_SHOP_BAN", f"منع {member.name} من المتجر")
    try:
        embed = discord.Embed(
            title="⚠️ منع من المتجر / Shop Ban",
            description=(
                f"المدة: {duration_hours} ساعة\nالسبب: {reason}\n"
                f"Duration: {duration_hours} hours\nReason: {reason}"
            ),
            color=discord.Color.red(),
        )
        await member.send(embed=embed)
    except Exception:
        pass


@BOT.tree.command(name="admin-unban-shop", description="إلغاء منع عضو من المتجر (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_unban_shop(interaction: discord.Interaction, member: discord.Member):
    if not await is_admin_interaction(interaction):
        return
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET shop_banned_until = NULL, shop_ban_reason = NULL WHERE user_id = $1",
            member.id,
        )
    await interaction.response.send_message(
        f"✅ تم إلغاء منع {member.mention} من المتجر!\n"
        f"✅ Unbanned {member.mention} from shop!",
        ephemeral=True,
    )
    try:
        embed = discord.Embed(
            title="✅ فك حظر يدوي / Manually Unbanned",
            description=(
                "تم فك حظرك من المتجر يدويًا بواسطة الإدارة. يمكنك استخدام المتجر الآن.\n\n"
                "Your shop ban has been manually removed by an administrator."
            ),
            color=discord.Color.green(),
        )
        await member.send(embed=embed)
    except Exception:
        pass


@BOT.tree.command(name="no-blz", description="منع كسب العملات من قناة (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(channel="القناة / Channel")
async def slash_no_blz(interaction: discord.Interaction, channel: discord.abc.GuildChannel):
    if not await is_admin_interaction(interaction):
        return
    if not isinstance(channel, (discord.TextChannel, discord.VoiceChannel,
                                discord.Thread, discord.ForumChannel)):
        await interaction.response.send_message(
            "❌ هذا النوع من القنوات غير مدعوم.\n❌ This channel type is not supported.",
            ephemeral=True,
        )
        return
    async with _db_pool.acquire() as conn:
        try:
            await conn.execute(
                "INSERT INTO no_blz_channels (channel_id) VALUES ($1)",
                channel.id,
            )
        except asyncpg.UniqueViolationError:
            await interaction.response.send_message(
                f"⚠️ القناة {channel.mention} ممنوعة بالفعل.\n"
                f"⚠️ {channel.mention} is already excluded.",
                ephemeral=True,
            )
            return
    await interaction.response.send_message(
        f"✅ تم تعطيل كسب العملات في القناة {channel.mention}!\n"
        f"✅ BLZ rewards disabled in {channel.mention}!",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "NO_BLZ_ADD",
        f"منع كسب العملات من القناة {channel.id}",
    )


@BOT.tree.command(name="no-blz-remove", description="إزالة قيد منع العملات (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(channel="القناة / Channel")
async def slash_no_blz_remove(interaction: discord.Interaction, channel: discord.abc.GuildChannel):
    if not await is_admin_interaction(interaction):
        return
    async with _db_pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM no_blz_channels WHERE channel_id = $1", channel.id
        )
        await conn.execute(
            "DELETE FROM no_blz_voice_channels WHERE channel_id = $1", channel.id
        )
    if result == "DELETE 0":
        await interaction.response.send_message(
            f"⚠️ القناة {channel.mention} غير ممنوعة.\n"
            f"⚠️ {channel.mention} is not currently excluded.",
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        f"✅ تم إزالة قيد منع العملات من القناة {channel.mention}!\n"
        f"✅ BLZ rewards re-enabled in {channel.mention}!",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "NO_BLZ_REMOVE",
        f"إزالة منع كسب العملات من القناة {channel.id}",
    )


@BOT.tree.command(name="add-blz", description="إضافة عملات BLZ لعضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو / Member", amount="المبلغ / Amount")
async def slash_add_blz(interaction: discord.Interaction, member: discord.Member, amount: int):
    if not await is_admin_interaction(interaction):
        return
    if amount <= 0:
        await interaction.response.send_message(
            "❌ المبلغ يجب أن يكون أكبر من صفر!\n❌ Amount must be greater than zero!",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    await async_update_balance(member.id, amount, f"admin add: {amount} BLZ")
    try:
        await send_item_balance_dm(
            member,
            f"تم إضافة {amount} {COIN_EMOJI} إلى رصيدك بواسطة الإدارة.\nAdded {amount} {COIN_EMOJI} to your balance by an admin.",
            amount=amount, executor=interaction.user,
        )
    except Exception as e:
        print(f"[add-blz] DM failed for {member.id}: {e}")
    await async_log_action(
        interaction.user.id, "ADMIN_ADD_BLZ",
        f"أضاف {amount} BLZ لـ {member.name} ({member.id})",
    )
    await interaction.followup.send(
        f"✅ تم إضافة {amount} {COIN_EMOJI} إلى {member.mention}!\n"
        f"✅ Added {amount} {COIN_EMOJI} to {member.mention}!",
        ephemeral=True,
    )


@BOT.tree.command(name="offers-manage", description="عرض وإدارة العروض الحالية (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_offers_manage(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)

    discounts, expiry = await get_discount_cycle()
    now_utc = datetime.now(timezone.utc)
    remaining_seconds = max(0, int((expiry - now_utc).total_seconds())) if expiry else 0
    hours = remaining_seconds // 3600
    minutes = (remaining_seconds % 3600) // 60

    embed = discord.Embed(
        title="🎁 إدارة العروض / Offers Manager",
        color=discord.Color(WHITE_ACCENT),
    )
    if not discounts:
        embed.description = "لا توجد عروض نشطة حالياً.\nNo active offers right now."
    else:
        for item_key, percent in discounts.items():
            base = await get_price(item_key)
            discounted = int(base * (1 - percent / 100))
            embed.add_field(
                name=f"• {item_key}",
                value=(
                    f"خصم {percent}% | "
                    f"{strike_text(str(base))} {COIN_EMOJI} → {discounted} {COIN_EMOJI} "
                    f"**({percent}% OFF)** {DISCOUNT_EMOJI}"
                ),
                inline=False,
            )
    if expiry:
        try:
            expiry_str = expiry.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
        except Exception:
            expiry_str = str(expiry)
        embed.set_footer(
            text=f"ينتهي: {expiry_str} | متبقي: {hours}h {minutes}m / Expires: {expiry_str}"
        )

    view = OffersManageView()
    await interaction.followup.send(embed=embed, view=view, ephemeral=True)


class OffersManageView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="🎲 تجديد العروض / Roll New Offers", style=discord.ButtonStyle.primary)
    async def roll_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ تحتاج صلاحيات Administrator.\n❌ Administrator permissions required.",
                ephemeral=True,
            )
            return
        try:
            new_discounts = await generate_discount_cycle()
            now_utc = datetime.now(timezone.utc)
            new_expiry = now_utc + timedelta(hours=24)
            await set_config_str('discount_items', json.dumps(new_discounts))
            await set_config_str('discount_cycle_expiry', new_expiry.isoformat())
            await async_log_action(
                interaction.user.id, "OFFERS_MANAGE_ROLL",
                f"New discount cycle: {new_discounts}",
            )
            await interaction.response.send_message(
                "✅ تم توليد عروض جديدة لمدة 24 ساعة!\n✅ New offers rolled for 24 hours!",
                ephemeral=True,
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ فشل التجديد: {e}\n❌ Roll failed: {e}", ephemeral=True
            )

    @discord.ui.button(label="🗑️ إلغاء العروض / Clear Offers", style=discord.ButtonStyle.danger)
    async def clear_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ تحتاج صلاحيات Administrator.\n❌ Administrator permissions required.",
                ephemeral=True,
            )
            return
        try:
            await set_config_str('discount_items', json.dumps({}))
            await set_config_str('discount_cycle_expiry', "")
            await set_config_str('daily_offer_item', "")
            await async_set_config_int('daily_offer_discount', 0)
            await set_config_str('daily_offer_expiry', "")
            await async_log_action(
                interaction.user.id, "OFFERS_MANAGE_CLEAR", "Cleared active discounts",
            )
            await interaction.response.send_message(
                "✅ تم إلغاء جميع العروض النشطة.\n✅ All active offers cleared.",
                ephemeral=True,
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ فشل الإلغاء: {e}\n❌ Clear failed: {e}", ephemeral=True
            )


@BOT.tree.command(name="joker-name-remove", description="إعادة اسم عضو إلى أصله قبل Joker (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو / Member")
async def slash_joker_name_remove(interaction: discord.Interaction, member: discord.Member):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT original_name, trolled_name, guild_id FROM joker_targets WHERE user_id = $1",
            member.id,
        )
        if not row:
            await interaction.followup.send(
                f"⚠️ {member.mention} ليس لديه تأثير Joker نشط.\n"
                f"⚠️ {member.mention} has no active Joker effect.",
                ephemeral=True,
            )
            return
        original_name = row['original_name']
        trolled_name = row['trolled_name']
        await conn.execute(
            "DELETE FROM joker_targets WHERE user_id = $1", member.id
        )

    try:
        await member.edit(
            nick=original_name if original_name else None,
            reason=f"Joker name reset by {interaction.user}",
        )
    except Exception as e:
        await interaction.followup.send(
            f"❌ فشل إعادة الاسم: {e}\n❌ Failed to restore name: {e}", ephemeral=True
        )
        return

    await async_log_action(
        interaction.user.id, "JOKER_NAME_REMOVE",
        f"أعاد اسم {member.name} من '{trolled_name}' إلى '{original_name}'",
    )
    await interaction.followup.send(
        f"✅ تم إعادة اسم {member.mention} إلى الاسم الأصلي.\n"
        f"✅ {member.mention}'s nickname restored to the original.",
        ephemeral=True,
    )


@BOT.tree.command(name="admin-set-price", description="تعديل أسعار الأيتمات (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_set_price(interaction: discord.Interaction, item_name: str, new_price: int):
    if not await is_admin_interaction(interaction):
        return
    normalized = await set_item_price_async(item_name, new_price)
    await interaction.response.send_message(
        f"⚙️ تم تعديل سعر {normalized} إلى {new_price} {COIN_EMOJI}!\n"
        f"⚙️ Price of {normalized} set to {new_price} {COIN_EMOJI}!",
        ephemeral=True,
    )


@BOT.tree.command(name="admin-give-item", description="منح أيتمات لعضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(member="العضو / Member", item="الأيتم / Item", quantity="الكمية / Quantity")
@app_commands.choices(item=[
    app_commands.Choice(name="Flashbang", value="flashbang"),
    app_commands.Choice(name="Shield", value="shield"),
    app_commands.Choice(name="Espresso", value="espresso"),
    app_commands.Choice(name="Espresso Pro", value="espresso_pro"),
    app_commands.Choice(name="Ticket", value="ticket"),
    app_commands.Choice(name="Ghost", value="ghost"),
    app_commands.Choice(name="Lucky Arrow", value="lucky_arrow"),
    app_commands.Choice(name="Time Freeze", value="time_freeze"),
    app_commands.Choice(name="Advanced Shield", value="advanced_shield"),
    app_commands.Choice(name="Arrow Reflect", value="arrow_reflect"),
])
async def slash_give_item(interaction: discord.Interaction, member: discord.Member,
                         item: app_commands.Choice[str], quantity: int):
    if not await is_admin_interaction(interaction):
        return
    try:
        col = get_item_column(item.value)
    except ValueError:
        await interaction.response.send_message(
            f"❌ العنصر `{item.value}` غير معروف.\n❌ Item `{item.value}` unknown.", ephemeral=True
        )
        return
    async with _db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING", member.id
        )
        await conn.execute(
            f"UPDATE users SET {col} = {col} + $1 WHERE user_id = $2", quantity, member.id
        )
    await async_log_action(
        interaction.user.id, "GIVE_ITEM", f"أعطى {member.name} {quantity}x {item.value}"
    )
    await send_item_balance_dm(
        member,
        f"تم إضافة {quantity}x {item.value} إلى حسابك.\nAdded {quantity}x {item.value} to your account.",
        item=item.value, quantity=quantity, executor=interaction.user,
    )
    await interaction.response.send_message(
        f"✅ تم منح {member.mention} {quantity} من {item.value}!\n"
        f"✅ Granted {member.mention} {quantity} of {item.value}!",
        ephemeral=True,
    )


@BOT.tree.command(name="admin-add-steam-key", description="إضافة مفتاح ستيم (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_add_key(interaction: discord.Interaction, game_name: str, steam_key: str):
    if not await is_admin_interaction(interaction):
        return
    async with _db_pool.acquire() as conn:
        try:
            await conn.execute(
                "INSERT INTO steam_keys (game_name, key_code) VALUES ($1, $2)",
                game_name, steam_key,
            )
            await interaction.response.send_message(
                f"🔑 تم إضافة مفتاح {game_name}!\n🔑 Added key for {game_name}!", ephemeral=True
            )
        except asyncpg.UniqueViolationError:
            await interaction.response.send_message(
                "❌ المفتاح مكرر!\n❌ This key is duplicated!", ephemeral=True
            )


@BOT.tree.command(name="admin-control-panel-image", description="تغيير صورة لوحة التحكم (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_cp_image_change(interaction: discord.Interaction, image_url: str):
    if not await is_admin_interaction(interaction):
        return
    await set_config_str('dashboard_embed_img', image_url)
    await interaction.response.send_message(
        "✅ تم تحديث الصورة!\n✅ Image updated!", ephemeral=True
    )


@BOT.tree.command(name="admin-wipe-user", description="مسح جميع بيانات عضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@app_commands.describe(user_id="معرف المستخدم / User ID")
async def slash_wipe_user(interaction: discord.Interaction, user_id: int):
    if not await is_admin_interaction(interaction):
        return
    wiped = await _wipe_user_data(user_id)
    if not wiped:
        await interaction.response.send_message(
            f"❌ المستخدم ذو المعرف `{user_id}` غير موجود.\n"
            f"❌ User with ID `{user_id}` not found.",
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        f"✅ تم مسح بيانات المستخدم ذو المعرف `{user_id}`!\n"
        f"✅ Wiped data for user ID `{user_id}`!",
        ephemeral=True,
    )
    await async_log_action(interaction.user.id, "ADMIN_WIPE_USER", f"مسح بيانات المستخدم {user_id}")


@BOT.tree.command(name="admin-transfer-coins", description="تحويل عملات بين عضوين (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_transfer_coins(interaction: discord.Interaction, from_member: discord.Member,
                              to_member: discord.Member, amount: int):
    if not await is_admin_interaction(interaction):
        return
    if amount <= 0:
        await interaction.response.send_message(
            "❌ المبلغ يجب أن يكون موجباً!\n❌ Amount must be positive!", ephemeral=True
        )
        return
    async with _db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT balance FROM users WHERE user_id = $1", from_member.id
        )
        from_bal = row['balance'] if row else 0
        if from_bal < amount:
            await interaction.response.send_message(
                f"❌ رصيد {from_member.mention} غير كافٍ!\n"
                f"❌ {from_member.mention} has insufficient balance!",
                ephemeral=True,
            )
            return
        await conn.execute(
            "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
            amount, from_member.id,
        )
        await conn.execute(
            "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
            amount, to_member.id,
        )
    await interaction.response.send_message(
        f"✅ تم تحويل {amount} {COIN_EMOJI}!\n✅ Transferred {amount} {COIN_EMOJI}!",
        ephemeral=True,
    )
    await async_log_action(
        interaction.user.id, "ADMIN_TRANSFER",
        f"حول {amount} BLZ من {from_member.name} إلى {to_member.name}",
    )
    try:
        sender_embed = discord.Embed(
            title="💸 خصم بواسطة الإدارة / Admin Deduction",
            color=discord.Color.red(),
        )
        sender_embed.add_field(name="💰 المبلغ / Amount", value=f"**{amount}** {COIN_EMOJI}", inline=True)
        sender_embed.add_field(name="👤 المستلم / Recipient", value=to_member.mention, inline=True)
        sender_embed.add_field(name="🛡️ بواسطة / By", value=interaction.user.mention, inline=False)
        await from_member.send(embed=sender_embed)
    except Exception as e:
        print(f"[AdminTransfer] Sender DM failed: {e}")
    try:
        receiver_embed = discord.Embed(
            title="💸 إضافة بواسطة الإدارة / Admin Credit",
            color=discord.Color.green(),
        )
        receiver_embed.add_field(name="💰 المبلغ / Amount", value=f"**{amount}** {COIN_EMOJI}", inline=True)
        receiver_embed.add_field(name="👤 المُرسل / From", value=from_member.mention, inline=True)
        receiver_embed.add_field(name="🛡️ بواسطة / By", value=interaction.user.mention, inline=False)
        await to_member.send(embed=receiver_embed)
    except Exception as e:
        print(f"[AdminTransfer] Receiver DM failed: {e}")


@BOT.tree.command(name="admin-set-log-channel", description="تعيين قناة السجلات (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_set_log_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await is_admin_interaction(interaction):
        return
    await set_config_int('log_channel', channel.id)
    await interaction.response.send_message(
        f"📝 تم تعيين قناة السجلات: {channel.mention}!\n"
        f"📝 Log channel set to {channel.mention}!",
        ephemeral=True,
    )


@BOT.tree.command(name="auto-role-enable", description="تفعيل نظام الرتب التلقائية (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_auto_role_enable(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await async_set_config_int('auto_role_enabled', 1)
    await interaction.response.send_message(
        "✅ تم تفعيل نظام الرتب التلقائية!\n✅ Auto-role system enabled!", ephemeral=True
    )


@BOT.tree.command(name="auto-role-disable", description="تعطيل نظام الرتب التلقائية (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_auto_role_disable(interaction: discord.Interaction):
    if not await is_admin_interaction(interaction):
        return
    await async_set_config_int('auto_role_enabled', 0)
    await interaction.response.send_message(
        "❌ تم تعطيل نظام الرتب التلقائية!\n❌ Auto-role system disabled!", ephemeral=True
    )


@BOT.tree.command(name="auto-role-thresholds", description="تعيين حدود الإنفاق للرتب التلقائية (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_auto_role_thresholds(interaction: discord.Interaction, trusted: int = 5000,
                                    pro: int = 15000, master: int = 50000):
    if not await is_admin_interaction(interaction):
        return
    await async_set_config_int('trusted_threshold', trusted)
    await async_set_config_int('pro_threshold', pro)
    await async_set_config_int('master_threshold', master)
    await interaction.response.send_message(
        f"✅ تم تحديث الحدود:\nTrusted: {trusted}\nPro: {pro}\nMaster: {master}",
        ephemeral=True,
    )


@BOT.tree.command(name="auto-role-check", description="التحقق يدوياً من رتبة عضو (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def slash_auto_role_check(interaction: discord.Interaction, member: discord.Member):
    if not await is_admin_interaction(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        total_spending = await async_get_user_total_spending(member.id)
        await check_and_update_buyer_role(member)
        await interaction.followup.send(
            f"✅ تم التحقق من {member.mention}\nالإنفاق الكلي: {total_spending} {COIN_EMOJI}\n"
            f"✅ Checked {member.mention}\nTotal spending: {total_spending} {COIN_EMOJI}",
            ephemeral=True,
        )
    except Exception as e:
        await interaction.followup.send(
            f"❌ خطأ: {e}\n❌ Error: {e}", ephemeral=True
        )

        # ==========================================
# Hub Recovery & Startup
# ==========================================

@tasks.loop(seconds=3)
async def check_hub_recovery():
    await BOT.wait_until_ready()
    try:
        channel_id = await get_hub_channel_id()
        message_id = await get_hub_message_id()
        if not channel_id or not message_id:
            return
        channel = BOT.get_channel(channel_id)
        if not channel:
            return
        try:
            await channel.fetch_message(message_id)
            return
        except discord.NotFound:
            print("[Hub Recovery] Hub message not found. Recreating...")
            await recreate_hub(channel)
        except Exception as e:
            print(f"[Hub Recovery] Error checking hub: {e}")
    except Exception as e:
        print(f"[Hub Recovery] Unexpected error: {e}")


async def recreate_hub(channel):
    embed_url = await get_config_str("dashboard_embed_img")
    cp_ar = await get_config_str('cp_info_text_ar')
    cp_en = await get_config_str('cp_info_text_en')
    description = ''
    if cp_ar:
        description += cp_ar + "\n\n"
    if cp_en:
        description += cp_en + "\n\n"
    if not description:
        description = (
            "# 🛒 **متجر العملات | Coins Shop**\n"
            "*استخدم الأزرار أدناه للتفاعل:\n"
            "*Use the buttons below to interact:"
        )
    embed = discord.Embed(description=description, color=discord.Color.from_str("#595959"))
    if embed_url:
        embed.set_image(url=embed_url)
    embed.add_field(
        name="Next Member Wipe", value=await wipe_countdown_markup(), inline=False
    )
    view = ControlPanelView()
    sent = await channel.send(embed=embed, view=view)
    if sent is not None:
        try:
            await set_hub_message_id(sent.id)
            await set_hub_channel_id(channel.id)
        except Exception as exc:
            print(f"[Hub Recovery] Failed to store new hub message id: {exc}")


_initial_ready_sync_done = False


@BOT.event
async def on_ready():
    global _initial_ready_sync_done
    print(f"Logged in as: {BOT.user.name} (ID: {BOT.user.id})")
    print(f"[Database] Using PostgreSQL with pool")

    try:
        await refresh_emoji_subs_cache()
        print(f"[Emoji] Substitution cache loaded: {len(_EMOJI_SUBS_CACHE)} entries")
    except Exception as exc:
        print(f"[Emoji] Cache load failed: {exc}")

    if os.getenv("THE_SMUGGLER_WEBHOOK_URL"):
        print("[Smuggler] Webhook configured via THE_SMUGGLER_WEBHOOK_URL.")
    else:
        print("[Smuggler] THE_SMUGGLER_WEBHOOK_URL not set — falling back to channel messages.")

    for guild in BOT.guilds:
        role = guild.get_role(ROLE_KAMIKAZE_ID)
        if role:
            perms = role.permissions
            if perms.move_members:
                new_perms = discord.Permissions(perms.value)
                new_perms.move_members = False
                if hasattr(discord.Permissions, 'disconnect_members'):
                    new_perms.disconnect_members = False
                try:
                    await role.edit(
                        permissions=new_perms,
                        reason="Remove move/disconnect permissions from Kamikaze role",
                    )
                    print(f"[Security] Removed move/disconnect from Kamikaze role in {guild.name}")
                except Exception as e:
                    print(f"[Security] Failed to edit Kamikaze role permissions: {e}")

        try:
            await update_invite_cache(guild)
        except Exception as e:
            print(f"[Startup] Invite cache update failed for guild {guild.id}: {e}")

        channel_id = await get_hub_channel_id()
        message_id = await get_hub_message_id()
        if channel_id and message_id:
            channel = BOT.get_channel(channel_id)
            if channel:
                try:
                    await channel.fetch_message(message_id)
                except discord.NotFound:
                    print(f"[Hub Recovery] Hub message missing in guild {guild.id}, recreating...")
                    await recreate_hub(channel)
                except Exception as e:
                    print(f"[Hub Recovery] Startup hub check failed for guild {guild.id}: {e}")

    if not voice_rewards_engine.is_running():
        voice_rewards_engine.start()
    if not check_expired_effects.is_running():
        check_expired_effects.start()
    if not check_hub_recovery.is_running():
        check_hub_recovery.start()
    if not managed_role_expiry_loop.is_running():
        managed_role_expiry_loop.start()
    if not miner_production_loop.is_running():
        miner_production_loop.start()
    if not events_auto_expire_loop.is_running():
        events_auto_expire_loop.start()
    if not smuggler_daily_loop.is_running():
        smuggler_daily_loop.start()
    if not member_wipe_loop.is_running():
        member_wipe_loop.start()
    try:
        await _restore_event_views()
    except Exception as e:
        print(f"[Event] View restore on startup failed: {e}")
    try:
        await register_persistent_views()
    except Exception as e:
        print(f"[Setup] Persistent view registration failed: {e}")
    try:
        _items, _prices = await get_smuggler_daily_offers()
        await publish_smuggler_daily_announcement(_items, _prices, force=True)
    except Exception as e:
        print(f"[Smuggler] Startup stock sync failed: {e}")
    try:
        await sync_hub_wipe_countdown(force=True)
    except Exception as e:
        print(f"[MemberWipe] Startup countdown sync failed: {e}")
        

    async def init_daily_offer():
        try:
            await get_discount_cycle()
            print("[Startup] Discount cycle initialized.")
        except Exception as e:
            print(f"[Startup] Failed to init discount cycle: {e}")

    asyncio.create_task(init_daily_offer())

    guild_results = await clear_stale_guild_commands()
    for line in guild_results:
        print(f"  {line}")

    if not _initial_ready_sync_done:
        max_retries = 5
        retry_delay = 5
        for attempt in range(1, max_retries + 1):
            try:
                synced_global = await BOT.tree.sync()
                print(
                    f"📡 Successfully Synced {len(synced_global)} global Slash Commands "
                    f"after guild cleanup (attempt {attempt})."
                )
                _initial_ready_sync_done = True
                break
            except Exception as e:
                print(f"❌ Failed to sync global commands after guild cleanup (attempt {attempt}): {e}")
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay * attempt)

    print(
        "------ System Engines Active v11.0 (PostgreSQL, Async, Bilingual UI, "
        "Persistent Hub, Discount Engine, Guild-Only Admin Slash Commands, "
        "No-BLZ Text+Voice Zones, Shop-Ban Scope, Time Freeze = Coins-Only, "
        "Feedback Button + Avatar, Joker Original-Name Restore, "
        "Purchase Confirmation Auto-Delete, Trade BLZ Amount Validation, "
        "Channel Earning Overrides, Take-BLZ/Take-Item, Flashbang Pause, "
        "Arrow Reflect Persistent Announcement + Dual DM, Reaction Exploit Fix, "
        "Uncle Samson Fix, Admin/Bot-Targetable Gameplay (hierarchy-agnostic), "
        "Smuggler Slash /buy /sell + Webhook (env) + 600s auto-delete, "
        "Smuggler Buy/Sell Panels (30%/50%), Warrior Break Feature (15% default) "
        "+ /task-break-rate, Balanced Daily Tasks (base rewards only) + Detailed Logs, "
        "Components V2 Compatibility Layer, White Accent Default, "
        "/emoji Registry Command, Exact Shield Rules (1 Flash / 2 Flash+1 Joker), "
        "Durable Managed Role Expiry, Warrior's Rest Exclusivity, "
        "BLADZ Miner (20000 BLZ / 500 per 24h / 10% break / 2000 repair), "
        "Auto-Delete Removed From Public Action Results) ------\n"
    )


# ==========================================
# END OF FILE
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise ValueError("DISCORD_TOKEN environment variable is not set")

BOT.run(TOKEN, reconnect=True)
