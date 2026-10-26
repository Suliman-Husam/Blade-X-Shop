#!/usr/bin/env python3
"""
transform_bot3.py (v2 — corrected lucky-arrow patches)
Applies all approved changes to bot3.py and writes bot3_updated.py.
Fails loudly if any expected block is not found. Never silently skips.
Usage:  python transform_bot3.py
        python -m py_compile bot3_updated.py
"""
import sys
from pathlib import Path

SRC = Path("bot3.py")
DST = Path("bot3_updated.py")
if not SRC.exists():
    print("FATAL: bot3.py not found in current directory."); sys.exit(1)

src = SRC.read_text(encoding="utf-8")
original_len = len(src)
applied = []

def replace(old, new, *, expected=1, name):
    global src
    n = src.count(old)
    if n != expected:
        print(f"\n[FAIL] '{name}': expected {expected} occurrence(s), found {n}.")
        print("       Stop — nothing written. Fix or adjust the patch.")
        sys.exit(1)
    src = src.replace(old, new)
    applied.append(name)
    print(f"[OK] {name}  ({n} occurrence(s))")

# ---------------------------------------------------------------------------
# 1) Dashboard wiring in start_flask()
# ---------------------------------------------------------------------------
replace(
    name="flask-blueprint",
    old="""def start_flask():
    app = Flask(__name__)

    @app.route('/')
    def home():
        return "OK"

    port = int(os.getenv("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)""",
    new="""def start_flask():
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
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)""",
)

# ---------------------------------------------------------------------------
# 2) New indexes for shop / limit performance
# ---------------------------------------------------------------------------
replace(
    name="db-indexes",
    old='        await conn.execute("CREATE INDEX IF NOT EXISTS idx_user_balance_history_user_id ON user_balance_history(user_id)")',
    new='''        await conn.execute("CREATE INDEX IF NOT EXISTS idx_user_balance_history_user_id ON user_balance_history(user_id)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_total_spent ON users(total_spent)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_udl_user_date ON user_daily_limits(user_id, item_type, last_purchase_date)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_action_ts ON logs_history(action_type, timestamp)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_miner_log_owner ON miner_production_log(owner_id, cycle_epoch)")''',
)

# ---------------------------------------------------------------------------
# 3) Batch price / limit helpers
# ---------------------------------------------------------------------------
replace(
    name="batch-price-helpers",
    old="""async def async_get_user_total_spending(user_id):
    return await get_user_total_spending(user_id)""",
    new="""async def async_get_user_total_spending(user_id):
    return await get_user_total_spending(user_id)


async def get_all_prices() -> dict:
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch("SELECT key, value_int FROM config WHERE key LIKE 'price_%'")
    return {r["key"][len("price_"):]: r["value_int"] for r in rows}


async def get_all_daily_limits() -> dict:
    async with _db_pool.acquire() as conn:
        rows = await conn.fetch("SELECT key, value_int FROM config WHERE key LIKE 'daily_limit_%'")
    return {r["key"][len("daily_limit_"):]: r["value_int"] for r in rows}""",
)

# ---------------------------------------------------------------------------
# 4) Shop button: fast, single-message
# ---------------------------------------------------------------------------
replace(
    name="shop-open-fast",
    old="""        await interaction.response.defer(ephemeral=True)
        items = SHOP_ITEMS_LIST
        price_cache = {}
        discounted_prices = {}
        for item in items:
            price_cache[item] = await async_get_price(item)
            discounted, percent = await get_discounted_price(item)
            discounted_prices[item] = (discounted, percent)
        msg = await interaction.followup.send("🛒 **المتجر / Shop**", ephemeral=True)
        dropdown = ShopDropdown(price_cache, discounted_prices)
        view = discord.ui.View()
        view.add_item(dropdown)
        await msg.edit(view=view)
        asyncio.create_task(schedule_delete(msg, 120))""",
    new="""        await interaction.response.defer(ephemeral=True)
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
                "🛒 **المتجر / Shop**\\n"
                "اختر عنصرًا أو رتبة للشراء من القائمة أدناه.\\n"
                "Select an item or role below to purchase."
            ),
            view=view,
            ephemeral=True,
        )
        asyncio.create_task(schedule_delete(msg, 120))""",
)

# ---------------------------------------------------------------------------
# 5) ShopDropdown: no per-click re-query
# ---------------------------------------------------------------------------
replace(
    name="shop-dropdown-no-requery",
    old="""        item = self.values[0]
        discounted_price, discount_percent = self.discounted_prices.get(
            item, (await get_price(item), 0)
        )
        base_price = self.price_cache.get(item, 1000)""",
    new="""        item = self.values[0]
        discounted_price, discount_percent = self.discounted_prices.get(
            item, (self.price_cache.get(item, 1000), 0)
        )
        base_price = self.price_cache.get(item, 1000)""",
)

# ---------------------------------------------------------------------------
# 6) Purchase: FOR UPDATE + single-miner guard
# ---------------------------------------------------------------------------
replace(
    name="purchase-lock-and-miner-guard",
    old="""            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1", interaction.user.id
            )
            bal = row['balance'] if row else 1000
            if bal < total_price:
                await interaction.followup.send(
                    f"❌ رصيدك غير كافٍ! تحتاج {total_price} {COIN_EMOJI}.\\n"
                    f"❌ Insufficient balance! Need {total_price} {COIN_EMOJI}.",
                    ephemeral=True,
                )
                return""",
    new="""            row = await conn.fetchrow(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", interaction.user.id
            )
            bal = row['balance'] if row else 1000
            if bal < total_price:
                await interaction.followup.send(
                    f"❌ رصيدك غير كافٍ! تحتاج {total_price} {COIN_EMOJI}.\\n"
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
                        "❌ تملك ماكينة تعدين بالفعل — لا يمكن شراء أخرى.\\n"
                        "❌ You already own a BLADZ Miner — cannot buy another.",
                        ephemeral=True,
                    )
                    return""",
)

# ---------------------------------------------------------------------------
# 7) Neutralize direct purchase_miner()
# ---------------------------------------------------------------------------
replace(
    name="neutralize-purchase-miner",
    old="""async def purchase_miner(interaction: discord.Interaction):
    price = await miner_price()
    async with db_lock:
        async with _db_pool.acquire() as conn:
            async with conn.transaction():
                if await conn.fetchrow("SELECT 1 FROM miners WHERE owner_id=$1", interaction.user.id):
                    await interaction.followup.send(
                        "❌ You already own a BLADZ Miner.\\n❌ تملك ماكينة تعدين بالفعل.",
                        ephemeral=True,
                    )
                    return
                row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id=$1 FOR UPDATE", interaction.user.id
                )
                bal = row["balance"] if row else 0
                if bal < price:
                    await interaction.followup.send(
                        f"❌ Need {price} {COIN_EMOJI}; you have {bal}.\\n"
                        f"❌ تحتاج {price} {COIN_EMOJI}؛ رصيدك {bal}.",
                        ephemeral=True,
                    )
                    return
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                next_at = now + timedelta(seconds=MINER_CYCLE_SECONDS)
                await conn.execute(
                    "UPDATE users SET balance = balance - $1 WHERE user_id=$2",
                    price, interaction.user.id,
                )
                await conn.execute(
                    "INSERT INTO miners (owner_id, purchased_at, status, next_eligible_at) "
                    "VALUES ($1, $2, 'working', $3)",
                    interaction.user.id, now, next_at,
                )
    await async_log_action(interaction.user.id, "MINER_PURCHASE", f"bought for {price}")
    await interaction.followup.send(
        f"⛏️ BLADZ Miner purchased for {price} {COIN_EMOJI}!\\n"
        f"First cycle eligible at <t:{int(next_at.replace(tzinfo=timezone.utc).timestamp())}:R>.",
        ephemeral=True,
    )""",
    new="""async def purchase_miner(interaction: discord.Interaction):
    \"\"\"Deprecated: BLADZ Miner is purchasable ONLY through the shop workflow.\"\"\"
    msg = (
        "🛒 شراء BLADZ Miner متاح الآن من المتجر فقط.\\n"
        "🛒 BLADZ Miner can only be purchased from the shop."
    )
    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)""",
)

# ---------------------------------------------------------------------------
# 8) MinerView + show_miner rewrite
# ---------------------------------------------------------------------------
replace(
    name="miner-view-and-show",
    old="""class MinerView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=180)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ This is not your Miner.\\n❌ هذه ليست ماكينتك.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Buy Miner / شراء", style=discord.ButtonStyle.success, custom_id="miner_buy")
    async def buy(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await purchase_miner(interaction)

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
            f"⛏️ **BLADZ Miner**\\n"
            f"Price: **{price}** {COIN_EMOJI}\\n"
            f"Produces **{MINER_REWARD}** {COIN_EMOJI} every 24h.\\n"
            f"10% breakdown chance per cycle. Repair costs {MINER_REPAIR_COST} {COIN_EMOJI}."
        )
        view = MinerView(interaction.user.id)
        await send_panel(interaction, content=content, view=view, ephemeral=True)
        return
    status_emoji = broken_emoji if m["status"] == "broken" else working_emoji
    ts = int(m["next_eligible_at"].replace(tzinfo=timezone.utc).timestamp())
    content = (
        f"{status_emoji} **BLADZ Miner** — {m['status'].upper()}\\n"
        f"Owner: <@{m['owner_id']}>\\n"
        f"Total mined: **{m['total_mined']}** {COIN_EMOJI}\\n"
        f"Breakdowns: {m['breakdowns']} | Repairs: {m['repairs']} | "
        f"Repair spend: {m['total_repair_cost']} {COIN_EMOJI}\\n"
        f"Next eligible: <t:{ts}:R>"
    )
    if m["status"] == "broken":
        content += f"\\nRepair cost: **{MINER_REPAIR_COST}** {COIN_EMOJI}"
    file = _miner_asset(m["status"])
    view = MinerView(interaction.user.id)
    await send_panel(interaction, content=content, view=view, file=file, ephemeral=True)""",
    new="""def _miner_status_label(status: str) -> str:
    return "🟢 تعمل / Working" if status == "working" else "🔴 معطلة / Broken"


class MinerView(discord.ui.View):
    \"\"\"Repair + refresh only. Purchasing is exclusively via the shop.\"\"\"

    def __init__(self, owner_id: int, has_miner: bool):
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.has_miner = has_miner
        if has_miner:
            self.add_item(self.repair)
        self.add_item(self.refresh)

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
            "⛏️ **BLADZ Miner — ماكينة التعدين**\\n\\n"
            f"💵 السعر / Price: **{price}** {COIN_EMOJI}\\n"
            f"⚙️ الإنتاج لكل دورة / Production per cycle: **{MINER_REWARD}** {COIN_EMOJI}\\n"
            "⏱️ الدورة / Cycle: كل 24 ساعة / every 24h\\n"
            "💥 احتمال العطل / Breakdown chance: 10%\\n"
            f"🔧 تكلفة الإصلاح / Repair cost: **{MINER_REPAIR_COST}** {COIN_EMOJI}\\n\\n"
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
            "⏸️ الإنتاج متوقف — يلزم إصلاح / Production paused — repair required\\n"
            f"🔧 تكلفة الإصلاح / Repair cost: **{MINER_REPAIR_COST}** {COIN_EMOJI}"
        )
    else:
        next_line = f"⏭️ الإنتاج القادم / Next production: <t:{ts}:R>"

    content = (
        f"{status_emoji} **BLADZ Miner — حالة ماكينة التعدين / Machine Status**\\n\\n"
        f"📌 الحالة / Status: **{status_label}**\\n"
        f"👤 المالك / Owner: <@{m['owner_id']}>\\n"
        "──────────────────\\n"
        f"💰 إجمالي المعدن / Total mined: **{m['total_mined']}** {COIN_EMOJI}\\n"
        f"⚙️ الإنتاج لكل دورة / Per cycle: **{MINER_REWARD}** {COIN_EMOJI}\\n"
        "──────────────────\\n"
        f"💥 الأعطال / Breakdowns: {m['breakdowns']}\\n"
        f"🔧 الإصلاحات / Repairs: {m['repairs']}\\n"
        f"💸 إجمالي تكاليف الإصلاح / Repair spend: **{m['total_repair_cost']}** {COIN_EMOJI}\\n"
        "──────────────────\\n"
        f"{next_line}"
    )
    file = _miner_asset(m["status"])
    await send_panel(
        interaction, content=content,
        view=MinerView(interaction.user.id, has_miner=True),
        file=file, ephemeral=True,
    )""",
)

# ---------------------------------------------------------------------------
# 9) Lucky Arrow — helper + all steal amounts [500, min(1000, balance)]
# ---------------------------------------------------------------------------
replace(
    name="lucky-arrow-helper",
    old="async def use_lucky_arrow(interaction: discord.Interaction, target: discord.Member):",
    new="""def _lucky_arrow_amount(target_balance: int) -> int:
    \"\"\"Return a steal amount in [500, 1000] capped at balance, or 0 if balance < 500.\"\"\"
    if target_balance < 500:
        return 0
    return random.randint(500, min(1000, target_balance))


async def use_lucky_arrow(interaction: discord.Interaction, target: discord.Member):""",
)

# 9a) Bal-guard inside use_lucky_arrow (assigns to `msg`)
replace(
    name="lucky-arrow-bal-guard-slash",
    old="""            target_bal = row['balance'] if row else 0
            if target_bal < 100:
                msg = (
                    f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} {COIN_EMOJI})! لا يمكن استهدافه.\\n"
                    f"❌ {target.mention} has very low balance ({target_bal} {COIN_EMOJI})! Cannot target."
                )""",
    new="""            target_bal = row['balance'] if row else 0
            if target_bal < 500:
                msg = (
                    f"❌ {target.mention} لديه رصيد أقل من 500 {COIN_EMOJI} ({target_bal})! لا يمكن استهدافه.\\n"
                    f"❌ {target.mention} has less than 500 {COIN_EMOJI} ({target_bal})! Cannot target."
                )""",
    expected=1,
)

# 9b) Bal-guard inside text_arrow (calls ctx.send directly)
replace(
    name="lucky-arrow-bal-guard-text",
    old="""            target_bal = row['balance'] if row else 0
            if target_bal < 100:
                await ctx.send(
                    f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} {COIN_EMOJI})! لا يمكن استهدافه.\\n"
                    f"❌ {target.mention} has very low balance ({target_bal} {COIN_EMOJI})! Cannot target."
                )""",
    new="""            target_bal = row['balance'] if row else 0
            if target_bal < 500:
                await ctx.send(
                    f"❌ {target.mention} لديه رصيد أقل من 500 {COIN_EMOJI} ({target_bal})! لا يمكن استهدافه.\\n"
                    f"❌ {target.mention} has less than 500 {COIN_EMOJI} ({target_bal})! Cannot target."
                )""",
    expected=1,
)

# 9c) Reflect-branch steal (16-space indent, identical in both callbacks)
replace(
    name="lucky-arrow-reflect-steal",
    old="""                steal_amount = random.randint(100, 500)
                atk_row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1", user.id
                )
                atk_bal = atk_row['balance'] if atk_row else 0
                if steal_amount > atk_bal:
                    steal_amount = max(50, atk_bal // 2) if atk_bal > 0 else 0""",
    new="""                atk_row = await conn.fetchrow(
                    "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user.id
                )
                atk_bal = atk_row['balance'] if atk_row else 0
                steal_amount = _lucky_arrow_amount(atk_bal)""",
    expected=2,
)

# 9d) Normal steal (12-space indent, identical in both callbacks)
replace(
    name="lucky-arrow-normal-steal",
    old="""            steal_amount = random.randint(100, 500)
            if steal_amount > target_bal:
                steal_amount = max(50, target_bal // 2)""",
    new="""            steal_amount = _lucky_arrow_amount(target_bal)""",
    expected=2,
)

# ---------------------------------------------------------------------------
# 10) Joker — public V2/embed messages, real removal result
# ---------------------------------------------------------------------------
replace(
    name="joker-signature",
    old="async def perform_joker_troll(actor, member, new_funny_name: str, reply):",
    new="async def perform_joker_troll(actor, member, new_funny_name: str, reply, channel):",
)

replace(
    name="joker-public-message",
    old="""            trolls_left -= 1
            public_msg = await reply(
                f"🤡 تم تغيير اسم {member.mention} إلى **{troll_nick}**! متبقي: {trolls_left} محاولات.\\n"
                f"🤡 Changed {member.mention}'s name to **{troll_nick}**! Remaining: {trolls_left} attempts."
            )
            # Round 11: public Joker result kept in chat (no auto-delete)
            if trolls_left == 0:
                if role and role in actor.roles:
                    try:
                        await actor.remove_roles(role, reason="Joker attempts exhausted")
                        await reply(
                            "🔄 تم إزالة رتبة الجوكر لانتهاء المحاولات.\\n"
                            "🔄 Joker role removed because attempts are exhausted."
                        )
                    except Exception:
                        pass""",
    new="""            trolls_left -= 1
            await send_panel(
                channel,
                content=(
                    "🤡 **تم تغيير الاسم / Name Changed**\\n\\n"
                    f"👤 العضو / Member: {member.mention}\\n"
                    f"📛 الاسم الجديد / New name: **{troll_nick}**\\n"
                    f"🔢 المحاولات المتبقية / Remaining attempts: **{trolls_left}**\\n\\n"
                    f"🤡 تم تغيير اسم {member.mention} إلى **{troll_nick}**! متبقي: {trolls_left} محاولات.\\n"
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
                        "🔄 **تمت إزالة رتبة الجوكر لانتهاء المحاولات.**\\n"
                        "🔄 **Joker role removed because attempts are exhausted.**"
                        if removed else
                        "⚠️ **فشل إزالة رتبة الجوكر — راجع السجلات.**\\n"
                        "⚠️ **Failed to remove Joker role — check logs.**"
                    ),
                )""",
)

replace(
    name="joker-caller-prefix",
    old='    await perform_joker_troll(ctx.author, member, new_funny_name.strip(), ctx.send)',
    new='    await perform_joker_troll(ctx.author, member, new_funny_name.strip(), ctx.send, ctx.channel)',
)

replace(
    name="joker-caller-slash",
    old='    await perform_joker_troll(interaction.user, member, new_funny_name.strip(), interaction.followup.send)',
    new='    await perform_joker_troll(interaction.user, member, new_funny_name.strip(), interaction.followup.send, interaction.channel)',
)

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
DST.write_text(src, encoding="utf-8")
print(f"\n[DONE] Wrote {DST.name} ({len(src)} chars; original {original_len}).")
print(f"[DONE] Applied {len(applied)} patches.")
print("\nNext:  python -m py_compile bot3_updated.py")