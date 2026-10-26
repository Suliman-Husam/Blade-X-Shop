(() => {
  let CSRF = "";
  let LANG = "en";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  const I18N = {
    en: { overview:"Overview", shop:"Shop & Items", users:"Users", miners:"BLADZ Miners",
          emoji:"Emoji Registry", messages:"Messages & Text", logs:"Recent Activity",
          shopHint:"Edit item prices and daily purchase limits. Miner ownership can never be granted here." },
    ar: { overview:"نظرة عامة", shop:"المتجر والعناصر", users:"المستخدمون", miners:"ماكينات التعدين",
          emoji:"سجل الإيموجي", messages:"الرسائل والنصوص", logs:"النشاط الأخير",
          shopHint:"عدّل أسعار العناصر وحدود الشراء اليومية. لا يمكن منح ملكية الماكينة من هنا." },
  };

  function applyLang(lang) {
    LANG = lang;
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    $$("[data-i18n]").forEach(el => {
      const k = el.getAttribute("data-i18n");
      if (I18N[lang][k]) el.textContent = I18N[lang][k];
    });
  }

  function toast(msg, err = false) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.toggle("err", err);
    t.classList.remove("hidden");
    setTimeout(() => t.classList.add("hidden"), 2600);
  }

  async function api(path, opts = {}) {
    opts.headers = Object.assign(
      { "Content-Type": "application/json", "X-CSRF-Token": CSRF }, opts.headers || {}
    );
    const r = await fetch(`/dash${path}`, opts);
    if (r.status === 401) { location.href = "/dash/login"; throw new Error("unauth"); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || r.statusText);
    return data;
  }

  // ---------- tabs ----------
  $$(".nav-item").forEach(btn => btn.addEventListener("click", () => {
    $$(".nav-item").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    $$(".tab-panel").forEach(p => p.classList.remove("active"));
    $(`#panel-${btn.dataset.tab}`).classList.add("active");
    loaders[btn.dataset.tab] && loaders[btn.dataset.tab]();
  }));

  // ---------- loaders ----------
  const loaders = {
    async overview() {
      const d = await api("/api/overview");
      const cards = [
        ["Registered users", d.users], ["Total BLZ", d.total_balance],
        ["Miners", d.miners_total], ["Working", d.miners_working],
        ["Broken", d.miners_broken], ["Total mined", d.miners_mined],
        ["Repair spend", d.miners_repair_spend], ["Purchases today", d.purchases_today],
        ["Roles due", d.roles_due],
      ];
      $("#statsGrid").innerHTML = cards.map(([l, v]) =>
        `<div class="card"><div class="label">${l}</div><div class="value">${v ?? 0}</div></div>`
      ).join("");
    },
    async shop() {
      const d = await api("/api/shop/items");
      const items = Object.keys(d.prices).map(k => k.replace("price_", ""));
      const tbody = $("#shopTable tbody");
      tbody.innerHTML = items.map(k => {
        const price = d.prices[`price_${k}`] ?? 0;
        const limit = d.limits[`daily_limit_${k}`] ?? 0;
        return `<tr data-key="${k}">
          <td>${k}</td>
          <td><input type="number" class="priceInp" value="${price}" min="1"/></td>
          <td><input type="number" class="limitInp" value="${limit}" min="0"/></td>
          <td><button class="primary saveItem">Save</button></td>
        </tr>`;
      }).join("");
      tbody.querySelectorAll(".saveItem").forEach(b => b.addEventListener("click", async e => {
        const tr = e.target.closest("tr");
        const key = tr.dataset.key;
        const price = parseInt($(".priceInp", tr).value, 10);
        const limit = parseInt($(".limitInp", tr).value, 10);
        try {
          await api(`/api/shop/items/${key}`, { method: "POST",
            body: JSON.stringify({ price, limit }) });
          toast(`Saved ${key}`);
        } catch (err) { toast(err.message, true); }
      }));
    },
    async users() {
      const d = await api("/api/users");
      $("#usersTable tbody").innerHTML = d.map(u =>
        `<tr><td>${u.user_id}</td><td>${u.balance}</td><td>${u.total_spent}</td>
         <td><button class="primary" data-uid="${u.user_id}">Inspect</button></td></tr>`
      ).join("");
      $$("#usersTable [data-uid]").forEach(b => b.addEventListener("click", async e => {
        const uid = e.target.dataset.uid;
        const detail = await api(`/api/users/${uid}`);
        $("#userDetail").classList.remove("hidden");
        $("#userDetail").innerHTML = `
          <h3>User ${detail.user.user_id}</h3>
          <p>Balance: <b>${detail.user.balance}</b> — Total spent: <b>${detail.user.total_spent}</b></p>
          <h4>Inventory</h4>
          <pre>${JSON.stringify(detail.inventory, null, 2)}</pre>
          <h4>Recent balance history</h4>
          <ul>${detail.history.map(h =>
            `<li>${h.timestamp} — ${h.change_amount} (${h.reason})</li>`).join("") || "<li>none</li>"}</ul>`;
      }));
    },
    async miners() {
      const d = await api("/api/miners");
      $("#minersTable tbody").innerHTML = d.map(m => {
        const ts = m.next_eligible_at ? Math.floor(new Date(m.next_eligible_at).getTime()/1000) : 0;
        return `<tr>
          <td>${m.owner_id}</td>
          <td>${m.status === "working" ? "🟢 Working" : "🔴 Broken"}</td>
          <td>${m.total_mined}</td><td>${m.breakdowns}</td>
          <td>${m.repairs}</td><td>${m.total_repair_cost}</td>
          <td>${ts ? `<t:${ts}:R>` : "—"}</td>
        </tr>`;
      }).join("") || `<tr><td colspan="7">No miners yet</td></tr>`;
    },
    async emoji() {
      const d = await api("/api/emoji");
      $("#emojiTable tbody").innerHTML = Object.entries(d).map(([k, v]) =>
        `<tr><td>${k}</td><td>${v}</td>
         <td><button class="danger" data-del="${k}">Delete</button></td></tr>`
      ).join("") || `<tr><td colspan="3">Registry empty</td></tr>`;
      $$("#emojiTable [data-del]").forEach(b => b.addEventListener("click", async e => {
        await api(`/api/emoji/${encodeURIComponent(e.target.dataset.del)}`, { method: "DELETE" });
        loaders.emoji();
      }));
    },
    async messages() {
      const d = await api("/api/messages");
      $("#messagesForm").innerHTML = Object.entries(d).map(([k, v]) =>
        `<div><label>${k}</label><textarea data-key="${k}">${v || ""}</textarea></div>`
      ).join("");
    },
    async logs() {
      const d = await api("/api/logs");
      $("#logsTable tbody").innerHTML = d.map(l =>
        `<tr><td>${l.timestamp}</td><td>${l.user_id}</td>
         <td>${l.action_type}</td><td>${(l.details||"").slice(0,120)}</td></tr>`
      ).join("") || `<tr><td colspan="4">No logs</td></tr>`;
    },
  };

  // ---------- actions ----------
  $("#userSearchBtn")?.addEventListener("click", async () => {
    const q = $("#userSearch").value.trim();
    const d = await api(`/api/users?q=${encodeURIComponent(q)}`);
    $("#usersTable tbody").innerHTML = d.map(u =>
      `<tr><td>${u.user_id}</td><td>${u.balance}</td><td>${u.total_spent}</td>
       <td><button class="primary" data-uid="${u.user_id}">Inspect</button></td></tr>`
    ).join("");
  });

  $("#emojiAdd")?.addEventListener("click", async () => {
    const key = $("#emojiKey").value.trim();
    const value = $("#emojiVal").value.trim();
    if (!key || !value) return toast("key and value required", true);
    try {
      await api("/api/emoji", { method: "POST", body: JSON.stringify({ key, value }) });
      toast("Saved"); $("#emojiKey").value = ""; $("#emojiVal").value = "";
      loaders.emoji();
    } catch (e) { toast(e.message, true); }
  });

  $("#messagesSave")?.addEventListener("click", async () => {
    const body = {};
    $$("#messagesForm textarea").forEach(t => body[t.dataset.key] = t.value);
    try { await api("/api/messages", { method: "POST", body: JSON.stringify(body) }); toast("Saved"); }
    catch (e) { toast(e.message, true); }
  });

  $("#langToggle")?.addEventListener("click", () => applyLang(LANG === "en" ? "ar" : "en"));

  // ---------- boot ----------
  (async () => {
    const me = await api("/api/me");
    CSRF = me.csrf;
    applyLang("en");
    loaders.overview();
  })().catch(e => console.error(e));
})();