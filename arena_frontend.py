# ============================================================
#  arena_frontend.py — BLZ ARENA v8.3
#  - Coin.png money helper (no more "N BLZ" text)
#  - Bet-selection SFX isolated from button click
#  - Music Manager: single init + playlist probe (no 404 spam)
#  - Match polling stops on terminal state
#  - /api/me no longer polled blindly
#  - Mines Duel removed from online
#  - Slot result uses innerHTML (money helper renders correctly)
# ============================================================

HTML = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
<meta name="theme-color" content="#0e0f12"/>
<title>BLZ Arena</title>
<link rel="icon" href="/static/assets/Logo.png"/>
<script src="https://unpkg.com/lucide@latest/dist/umd/lucide.js"></script>
<style>
:root{
  --bg:#0e0f12; --bg-2:#14161a; --surface:#181a1f; --surface-2:#1e2026;
  --surface-3:#262a31; --line:#2a2e36; --line-2:#353a44;
  --txt:#e9ebef; --txt-2:#9aa1ad; --txt-3:#666d78;
  --accent:#4d7fff; --accent-2:#6b95ff; --accent-soft:rgba(77,127,255,.13);
  --green:#3ecf8e; --green-soft:rgba(62,207,142,.13);
  --red:#ff5a6c; --red-soft:rgba(255,90,108,.13);
  --gold:#e0b050; --gold-soft:rgba(224,176,80,.13);
  --r:12px; --r-md:16px; --r-lg:22px;
  --shadow:0 1px 2px rgba(0,0,0,.4), 0 16px 40px rgba(0,0,0,.35);
}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%}
body{
  background:var(--bg);color:var(--txt);
  font-family:'Inter','Segoe UI',system-ui,-apple-system,Roboto,Tahoma,sans-serif;
  font-size:17px;line-height:1.6;min-height:100vh;overflow-x:hidden;
  -webkit-font-smoothing:antialiased;-webkit-tap-highlight-color:transparent;
}
[dir="rtl"] body{font-family:'Segoe UI',Tahoma,system-ui,sans-serif}
a{color:var(--accent-2);text-decoration:none}
button{font-family:inherit;color:inherit;cursor:pointer;border:none;background:none}

#bgGrad{position:fixed;inset:0;z-index:-2;background:
  radial-gradient(1200px 800px at 15% -10%, #1c2438 0%, transparent 55%),
  radial-gradient(1000px 700px at 90% 100%, #172a22 0%, transparent 55%)}

.wrap{position:relative;z-index:1;max-width:1500px;margin:0 auto;padding:0 30px 40px}

header.top{
  position:sticky;top:0;z-index:50;
  display:flex;justify-content:space-between;align-items:center;gap:18px;
  padding:16px 24px;background:rgba(20,22,26,.92);backdrop-filter:blur(20px);
  border-bottom:1px solid var(--line);
  margin:0 -30px 30px;flex-wrap:wrap;
  transition:box-shadow .2s;
}
header.top.scrolled{box-shadow:0 8px 24px rgba(0,0,0,.35)}
.brand{display:flex;align-items:center;gap:16px;font-weight:700;font-size:20px;cursor:pointer;user-select:none}
.brand img{height:50px;width:auto;border-radius:12px;transition:transform .15s}
.brand:hover img{transform:scale(1.04)}
.brand-text{display:flex;flex-direction:column;line-height:1.15}
.brand-text b{font-size:20px}
.brand-text span{font-size:11px;color:var(--txt-3);letter-spacing:1.8px;text-transform:uppercase;font-weight:700}
.user-chip{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.balance-chip{
  display:flex;align-items:center;gap:9px;padding:12px 18px;
  background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r);
  font-weight:800;font-size:19px;
  transition:transform .22s cubic-bezier(.34,1.56,.64,1), background .22s;
}
.balance-chip.bump-up{background:var(--green-soft);border-color:rgba(62,207,142,.4);transform:scale(1.06)}
.balance-chip.bump-dn{background:var(--red-soft);border-color:rgba(255,90,108,.4);transform:scale(1.06)}
.balance-chip img{width:26px;height:26px;object-fit:contain}
.avatar-btn{width:52px;height:52px;border-radius:50%;background:#1e2024 center/cover no-repeat;
  border:2px solid var(--line);flex-shrink:0}
.icon-btn{width:52px;height:52px;border-radius:var(--r);background:var(--surface-2);border:1px solid var(--line);
  display:grid;place-items:center;color:var(--txt-2);transition:.15s;position:relative}
.icon-btn:hover{background:var(--surface-3);color:var(--txt)}
.icon-btn.active{background:var(--accent-soft);color:var(--accent);border-color:rgba(77,127,255,.4)}
.icon-btn svg{width:22px;height:22px}

.blz-amount{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;
  font-variant-numeric:tabular-nums;font-feature-settings:"tnum";font-weight:800}
.blz-amount .blz-num{font-weight:800}
.blz-coin{width:1em;height:1em;object-fit:contain;flex-shrink:0;
  vertical-align:-.12em;display:inline-block}
.blz-amount.lg{font-size:1.35em}
.blz-amount.lg .blz-coin{width:1.05em;height:1.05em}
.blz-amount.sm{font-size:.9em}

.music-btn{
  width:52px;height:52px;border-radius:50%;overflow:hidden;
  background:var(--surface-2);border:2px solid var(--line);
  position:relative;cursor:pointer;padding:0;flex-shrink:0;
  transition:transform .2s ease, border-color .2s;
}
.music-btn:hover{border-color:var(--accent)}
.music-btn img{
  width:100%;height:100%;object-fit:cover;
  transition:transform .3s ease;display:block;
}
.music-btn.playing img{animation:musicSpin 22s linear infinite}
.music-btn.muted{opacity:.55}
.music-btn.muted img{animation-play-state:paused}
@keyframes musicSpin{from{transform:rotate(0deg)} to{transform:rotate(360deg)}}

.lang-menu{
  position:fixed;top:88px;inset-inline-end:30px;z-index:80;
  width:200px;background:var(--surface);border:1px solid var(--line-2);
  border-radius:var(--r-md);padding:8px;box-shadow:var(--shadow);
  animation:slideUp .2s cubic-bezier(.34,1.4,.64,1);
}
.lang-menu button{
  display:flex;align-items:center;gap:12px;width:100%;
  padding:14px 16px;border-radius:var(--r);font-weight:700;font-size:15px;
  color:var(--txt);transition:.15s;text-align:start;
}
.lang-menu button:hover{background:var(--surface-2)}
.lang-menu button.active{background:var(--accent-soft);color:var(--accent-2)}
.lang-menu .flag{font-size:22px}

.music-panel{
  position:fixed;top:88px;inset-inline-end:30px;z-index:80;
  width:320px;background:var(--surface);border:1px solid var(--line-2);
  border-radius:var(--r-md);padding:20px;box-shadow:var(--shadow);
  animation:slideUp .2s cubic-bezier(.34,1.4,.64,1);
}
.music-panel h4{font-size:12px;color:var(--txt-3);text-transform:uppercase;
  letter-spacing:1.4px;font-weight:800;margin-bottom:12px}
.music-panel .track-row{display:flex;align-items:center;gap:14px;margin-bottom:16px}
.music-panel .track-art{
  width:56px;height:56px;border-radius:50%;object-fit:cover;
  border:2px solid var(--line-2);flex-shrink:0;
  animation:musicSpin 22s linear infinite;
  animation-play-state:paused;
}
.music-panel.playing .track-art{animation-play-state:running}
.music-panel .track-name{font-size:15px;font-weight:800;color:var(--txt);line-height:1.3}
.music-panel .track-sub{font-size:11px;color:var(--txt-3);margin-top:2px}
.music-panel .vol-row{display:flex;align-items:center;gap:12px;margin-bottom:12px}
.music-panel .vol-row svg{width:18px;height:18px;color:var(--txt-3);flex-shrink:0}
.music-panel input[type=range]{
  flex:1;-webkit-appearance:none;appearance:none;height:6px;border-radius:3px;
  background:var(--surface-3);outline:none}
.music-panel input[type=range]::-webkit-slider-thumb{
  -webkit-appearance:none;appearance:none;width:20px;height:20px;border-radius:50%;
  background:var(--accent);cursor:pointer;border:2px solid var(--surface);
  box-shadow:0 0 0 2px var(--accent)}
.music-panel .vol-val{font-family:ui-monospace,monospace;font-weight:800;
  font-size:14px;min-width:48px;text-align:end;color:var(--accent-2)}
.music-panel .mute-btn{
  display:flex;align-items:center;justify-content:center;gap:8px;width:100%;
  padding:11px;border-radius:var(--r);background:var(--surface-3);
  border:1px solid var(--line-2);font-weight:700;font-size:14px;transition:.15s}
.music-panel .mute-btn:hover{background:var(--line-2)}
.music-panel .mute-btn svg{width:16px;height:16px}
.music-panel .hint{font-size:11px;color:var(--txt-3);margin-top:10px;text-align:center}

.sec-h{display:flex;align-items:center;gap:16px;margin:44px 0 22px}
.sec-h:first-of-type{margin-top:14px}
.sec-h .badge{width:46px;height:46px;border-radius:12px;display:grid;place-items:center;
  background:var(--accent-soft);color:var(--accent)}
.sec-h .badge svg{width:24px;height:24px}
.sec-h h2{font-size:24px;font-weight:800;letter-spacing:-.3px}

.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:22px}
.grid-2{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}

.gcard{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md);
  padding:28px;display:flex;flex-direction:column;gap:18px;cursor:pointer;
  transition:border-color .18s, transform .18s, background .18s;position:relative}
.gcard:hover{border-color:var(--line-2);transform:translateY(-3px);background:var(--surface-2)}
.gcard .gicon{width:72px;height:72px;border-radius:18px;display:grid;place-items:center;
  background:var(--surface-3);color:var(--txt);flex-shrink:0}
.gcard .gicon svg{width:36px;height:36px}
.gcard .gicon.mines{background:rgba(255,90,108,.1);color:#ff93a0}
.gcard .gicon.slot{background:var(--gold-soft);color:var(--gold)}
.gcard .gicon.flipcoin{background:var(--gold-soft);color:var(--gold)}
.gcard .gicon.memory{background:var(--accent-soft);color:var(--accent)}
.gcard .gicon.snake{background:var(--green-soft);color:var(--green)}
.gcard .gicon.aimrush{background:var(--red-soft);color:var(--red)}
.gcard .gicon.xo{background:var(--accent-soft);color:var(--accent)}
.gcard h3{font-size:22px;font-weight:800;letter-spacing:-.3px;margin:0}
.gcard .gdesc{font-size:15px;color:var(--txt-2);flex:1;min-height:48px;line-height:1.55;margin:0}
.gcard .gbet{
  font-size:14px;color:var(--txt-3);
  padding-top:14px;border-top:1px solid var(--line);
  display:flex;justify-content:space-between;align-items:center;
  font-weight:700;letter-spacing:.2px;
}
.gcard .gbet .gblz{color:var(--txt-2);font-weight:800}
.gcard .gplay{
  padding:14px 0;text-align:center;font-weight:700;font-size:16px;
  background:var(--surface-3);border-radius:var(--r);color:var(--txt-2);transition:.15s;
}
.gcard:hover .gplay{background:var(--accent);color:#fff}

.btn{display:inline-flex;align-items:center;justify-content:center;gap:10px;
  padding:15px 26px;border-radius:var(--r);font-weight:700;font-size:16px;
  background:var(--surface-3);border:1px solid var(--line-2);color:var(--txt);
  transition:background .15s, border-color .15s, opacity .15s, transform .08s}
.btn:hover:not(:disabled){background:var(--line-2);border-color:#454b56}
.btn:active:not(:disabled){transform:translateY(1px)}
.btn:disabled{opacity:.4;cursor:not-allowed}
.btn svg{width:19px;height:19px}
.btn.pri{background:var(--accent);color:#fff;border-color:var(--accent)}
.btn.ok{background:var(--green);color:#08261b;border-color:var(--green)}
.btn.dg{background:var(--red);color:#fff;border-color:var(--red)}
.btn.gold{background:var(--gold);color:#2a1d00;border-color:var(--gold)}
.btn.big{padding:18px 38px;font-size:18px}

.tabs{display:flex;gap:8px;margin-bottom:30px;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-md);padding:8px}
.tab{flex:1;padding:15px 22px;border-radius:var(--r);font-size:16px;font-weight:700;
  text-align:center;color:var(--txt-2);display:flex;align-items:center;
  justify-content:center;gap:10px;transition:.15s}
.tab svg{width:19px;height:19px}
.tab:hover{color:var(--txt)}
.tab.active{background:var(--surface-3);color:var(--txt)}

.list{display:flex;flex-direction:column;gap:14px}
.row{display:flex;align-items:center;justify-content:space-between;gap:18px;
  padding:20px 24px;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-md);flex-wrap:wrap}
.row .lft{display:flex;align-items:center;gap:16px;min-width:0;flex:1}
.av-sm{width:52px;height:52px;border-radius:50%;background:#1e2024 center/cover no-repeat;flex-shrink:0}
.row .t{font-weight:700;font-size:17px}
.row .sub{font-size:13px;color:var(--txt-3);margin-top:4px}
.win{color:var(--green);font-weight:800}
.lose{color:var(--red);font-weight:800}
.dim{color:var(--txt-2)}
.dim-2{color:var(--txt-3)}

.modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.75);display:none;place-items:center;
  z-index:60;padding:20px;backdrop-filter:blur(6px);animation:fadeIn .18s ease}
.modal-bg.show{display:grid}
@keyframes fadeIn{from{opacity:0} to{opacity:1}}
.modal{max-width:600px;width:100%;background:var(--surface);border:1px solid var(--line-2);
  border-radius:var(--r-lg);padding:36px;box-shadow:var(--shadow);max-height:92vh;overflow-y:auto;
  animation:slideUp .22s cubic-bezier(.34,1.4,.64,1)}
@keyframes slideUp{from{transform:translateY(24px) scale(.96);opacity:0} to{transform:none;opacity:1}}
.modal h3{font-size:26px;font-weight:800;margin-bottom:26px;display:flex;align-items:center;gap:14px}
.modal h3 svg{width:28px;height:28px;color:var(--accent)}
.field{display:flex;flex-direction:column;gap:12px;margin-bottom:24px}
.field label{font-size:13px;color:var(--txt-3);font-weight:800;text-transform:uppercase;letter-spacing:.9px}
.chips{display:flex;flex-wrap:wrap;gap:10px}
.chip{padding:14px 22px;border-radius:var(--r);background:var(--surface-2);border:1px solid var(--line);
  font-size:17px;font-weight:700;color:var(--txt-2);transition:.15s;
  display:inline-flex;align-items:center;gap:8px}
.chip:hover{border-color:var(--line-2);color:var(--txt)}
.chip.sel{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-2)}
.modal-actions{display:flex;gap:14px;margin-top:12px}
.modal-actions .btn{flex:1}

.landing{min-height:calc(100vh - 180px);display:grid;place-items:center;text-align:center;padding:20px}
.landing-inner{max-width:720px;width:100%;animation:landIn .8s cubic-bezier(.34,1.2,.64,1)}
@keyframes landIn{from{opacity:0;transform:translateY(30px)} to{opacity:1;transform:none}}
.landing-badge{display:inline-flex;align-items:center;gap:12px;padding:10px 20px;border-radius:999px;
  background:var(--surface-2);border:1px solid var(--line);font-size:13px;font-weight:700;
  letter-spacing:1.4px;text-transform:uppercase;color:var(--accent-2);margin-bottom:36px}
.landing h1{font-size:clamp(44px, 7vw, 72px);font-weight:900;letter-spacing:-2px;
  margin-bottom:24px;line-height:1.05;
  background:linear-gradient(180deg,#fff 30%,#6b7280 100%);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.landing h1 em{font-style:normal;
  background:linear-gradient(135deg,var(--accent),var(--accent-2));
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.landing p{color:var(--txt-2);font-size:19px;margin-bottom:42px;line-height:1.65;
  max-width:560px;margin-inline:auto}
.landing .cta-row{display:flex;gap:16px;justify-content:center;flex-wrap:wrap}
.landing .cta-row .btn{padding:20px 48px;font-size:19px}

.lobby-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:52px;letter-spacing:12px;font-weight:900;color:var(--accent-2);
  text-align:center;padding:12px 0}
.lobby-players{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:22px;margin:32px 0}
.slot{padding:24px;border-radius:var(--r-md);border:1px dashed var(--line-2);
  background:var(--surface-2);display:flex;flex-direction:column;align-items:center;
  gap:12px;text-align:center;min-height:150px;justify-content:center}
.slot.filled{border-style:solid;border-color:var(--line-2);background:var(--surface)}
.slot.me{border-color:var(--accent);background:var(--accent-soft)}
.slot .av{width:72px;height:72px;border-radius:50%;background:#1e2024 center/cover no-repeat;border:2px solid var(--line)}
.slot .nm{font-weight:800;font-size:17px}
.slot .rl{font-size:11px;color:var(--txt-3);text-transform:uppercase;letter-spacing:1.6px;font-weight:800}
.slot.empty{opacity:.55}
.slot.empty .nm{color:var(--txt-3)}
.vs-tag{font-weight:900;color:var(--txt-3);font-size:16px;letter-spacing:4px}

.share-row{display:flex;gap:14px;margin-top:20px}
.share-row input{flex:1;padding:16px 20px;border-radius:var(--r);background:var(--bg-2);
  border:1px solid var(--line);color:var(--txt-2);font-family:ui-monospace,monospace;
  font-size:14px;min-width:0}
.lobby-history{margin-top:22px;padding:16px 20px;border-radius:var(--r);
  background:var(--surface-2);border:1px solid var(--line);max-height:200px;overflow-y:auto}
.hist-row{display:flex;justify-content:space-between;padding:10px 0;font-size:14px;
  border-bottom:1px solid var(--line)}
.hist-row:last-child{border-bottom:none}

.match-head{display:flex;align-items:center;justify-content:center;gap:20px;flex-wrap:wrap;margin-bottom:22px}
.pcard-mini{display:flex;align-items:center;gap:16px;padding:16px 22px;border-radius:var(--r-md);
  background:var(--surface);border:1px solid var(--line);min-width:240px}
.pcard-mini.me{border-color:var(--accent);background:var(--accent-soft)}
.pcard-mini .av{width:56px;height:56px;border-radius:50%;background:#1e2024 center/cover no-repeat;border:2px solid var(--line)}
.pcard-mini .nm{font-weight:800;font-size:17px;line-height:1.2}
.pcard-mini .sc{font-size:12px;color:var(--txt-3);margin-top:4px;font-weight:700}

.pills{display:flex;justify-content:center;gap:12px;flex-wrap:wrap;margin-bottom:22px}
.pill{padding:10px 18px;border-radius:99px;background:var(--surface-2);border:1px solid var(--line);
  font-size:14px;font-weight:700;color:var(--txt-2);display:inline-flex;align-items:center;gap:8px}
.pill svg{width:16px;height:16px}
.pill.acc{background:var(--accent-soft);color:var(--accent-2);border-color:rgba(77,127,255,.35)}
.pill.ok{background:var(--green-soft);color:var(--green);border-color:rgba(62,207,142,.35)}

.match-body{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg);
  padding:32px;min-height:560px;display:flex;flex-direction:column;justify-content:center}

.bet-ctrl{display:flex;align-items:center;gap:14px;justify-content:center;
  padding:12px;border-radius:var(--r-md);background:var(--surface-2);
  border:1px solid var(--line);max-width:520px;margin:22px auto}
.bet-ctrl button{width:56px;height:56px;border-radius:var(--r);background:var(--surface-3);
  border:1px solid var(--line-2);display:grid;place-items:center;color:var(--txt-2);transition:.15s}
.bet-ctrl button:hover:not(:disabled){background:var(--accent-soft);color:var(--accent-2);border-color:var(--accent)}
.bet-ctrl button:disabled{opacity:.35;cursor:not-allowed}
.bet-ctrl button svg{width:22px;height:22px}
.bet-ctrl .bv{flex:1;text-align:center}
.bet-ctrl .bv b{font-size:28px;font-weight:900;font-family:ui-monospace,monospace}
.bet-ctrl .bv small{display:block;font-size:11px;color:var(--txt-3);
  letter-spacing:2px;text-transform:uppercase;font-weight:800;margin-top:3px}

.slot-frame{max-width:680px;margin:24px auto;padding:32px;
  background:linear-gradient(180deg,#1a1c20,#0f1012);
  border:3px solid var(--gold);border-radius:var(--r-lg);
  box-shadow:inset 0 0 60px rgba(224,176,80,.14), 0 12px 60px rgba(0,0,0,.55)}
.slot-reels{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.reel{height:170px;border-radius:var(--r-md);background:#f6f6f6;display:grid;place-items:center;
  font-size:92px;box-shadow:inset 0 6px 16px rgba(0,0,0,.22);transition:transform .05s}
.reel.spinning{animation:rumble .08s linear infinite}
@keyframes rumble{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}
.slot-result{text-align:center;min-height:50px;font-size:30px;font-weight:900;
  margin-top:22px;transition:.3s;letter-spacing:-.5px}
.slot-result.jack{color:var(--gold);animation:pulse .45s ease infinite alternate}
.slot-result.win{color:var(--green)}
.slot-result.lose{color:var(--red)}
@keyframes pulse{from{transform:scale(1)} to{transform:scale(1.08)}}

.bj-table{background:linear-gradient(180deg,#153d2e,#0a2019);border-radius:var(--r-md);
  padding:28px;margin:16px auto;max-width:820px;border:1px solid #1e4d3a;
  box-shadow:inset 0 0 60px rgba(0,0,0,.4)}
.bj-label{font-size:13px;font-weight:800;color:#8bd4b5;text-transform:uppercase;
  letter-spacing:1.8px;text-align:center}
.bj-hand{display:flex;gap:14px;justify-content:center;min-height:170px;align-items:center;
  flex-wrap:wrap;margin:18px 0;perspective:1000px}
.bj-score{text-align:center;font-size:28px;font-weight:900;color:#fff}
.pcard{width:108px;height:152px;border-radius:12px;background:linear-gradient(180deg,#fff,#eee);
  color:#111;display:flex;flex-direction:column;padding:10px 12px;justify-content:space-between;
  box-shadow:0 8px 22px rgba(0,0,0,.5);border:1px solid rgba(0,0,0,.1);font-weight:900;
  animation:dealCard .35s cubic-bezier(.34,1.56,.64,1)}
@keyframes dealCard{from{transform:translateY(-50px) rotate(-6deg);opacity:0} to{transform:none;opacity:1}}
.pcard.red{color:#c0392b}
.pcard.back{background:repeating-linear-gradient(45deg,#1e3060,#1e3060 8px,#122048 8px,#122048 16px);
  border:2px solid var(--gold)}
.pcard .top{font-size:24px;line-height:1}
.pcard .bot{font-size:30px;text-align:end;line-height:1}

.coin-wrap{display:grid;place-items:center;padding:36px}
.coin{width:200px;height:200px;border-radius:50%;
  background:radial-gradient(circle at 35% 30%,#ffe08a,#d9962a 55%,#7a4e10);
  display:grid;place-items:center;font-size:84px;font-weight:900;color:#3a2400;
  box-shadow:0 20px 60px rgba(0,0,0,.55), inset 0 -12px 36px rgba(0,0,0,.35);
  border:6px solid var(--gold);transition:transform .1s}
.coin.flip{animation:coinFlip 1.1s cubic-bezier(.4,.1,.4,.9) forwards}
@keyframes coinFlip{0%{transform:rotateY(0) scale(1)}55%{transform:rotateY(1440deg) scale(1.12)}100%{transform:rotateY(2880deg) scale(1)}}

.mines-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:clamp(10px, 1.8vw, 18px);
  max-width:min(760px, 92vw);margin:30px auto;width:100%}
.mine-cell{aspect-ratio:1;border-radius:var(--r-md);background:linear-gradient(180deg,#2b3038,#22262d);
  border:2px solid var(--line-2);display:grid;place-items:center;
  transition:.15s;cursor:pointer;box-shadow:inset 0 2px 6px rgba(0,0,0,.35)}
.mine-cell:hover:not(:disabled){background:linear-gradient(180deg,#333944,#262a32);transform:translateY(-3px);border-color:var(--accent)}
.mine-cell.gem{background:linear-gradient(180deg,rgba(62,207,142,.22),rgba(62,207,142,.08));
  border-color:var(--green);color:var(--green);box-shadow:0 0 24px rgba(62,207,142,.2)}
.mine-cell.bomb{background:linear-gradient(180deg,rgba(255,90,108,.22),rgba(255,90,108,.08));
  border-color:var(--red);color:var(--red);box-shadow:0 0 24px rgba(255,90,108,.25)}
.mine-cell:disabled{cursor:not-allowed}
.mine-cell svg{width:clamp(26px, 4.5vw, 46px);height:clamp(26px, 4.5vw, 46px)}

.mem-grid{display:grid;gap:clamp(10px, 1.6vw, 16px);max-width:min(640px, 90vw);margin:30px auto;width:100%}
.mem-cell{aspect-ratio:1;border-radius:var(--r-md);background:linear-gradient(180deg,#2b3038,#22262d);
  border:2px solid var(--line-2);display:grid;place-items:center;transition:.18s;
  box-shadow:inset 0 2px 6px rgba(0,0,0,.35)}
.mem-cell:hover:not(.done){border-color:var(--accent);transform:translateY(-2px)}
.mem-cell.lit{background:linear-gradient(180deg,var(--accent),#3a63c4);border-color:var(--accent-2);
  box-shadow:0 0 40px rgba(77,127,255,.7);transform:scale(1.06)}
.mem-cell.pressed{background:linear-gradient(180deg,var(--green),#1a9e6b);border-color:var(--green);
  box-shadow:0 0 30px rgba(62,207,142,.5)}
.mem-cell.done{cursor:default;opacity:.55}

.xo-board{
  display:grid;
  grid-template-columns:repeat(3,1fr);
  grid-template-rows:repeat(3,1fr);
  gap:14px;
  width:min(620px, 92vw);
  aspect-ratio:1/1;
  margin:26px auto;
}
.xo-cell{
  border-radius:var(--r-md);
  background:linear-gradient(180deg,#2b3038,#22262d);
  border:2px solid var(--line-2);
  display:grid;place-items:center;
  font-size:clamp(72px, 14vw, 128px);
  font-weight:900;cursor:pointer;
  transition:background .12s, border-color .12s, transform .08s;
  box-shadow:inset 0 2px 6px rgba(0,0,0,.35);
  user-select:none;-webkit-user-select:none;touch-action:manipulation;
  min-height:0;min-width:0;
}
.xo-cell:hover:not(.taken):not(.done){
  border-color:var(--accent);
  background:linear-gradient(180deg,#333944,#262a32);
}
.xo-cell.taken{cursor:not-allowed}
.xo-cell.X{color:var(--accent-2)}
.xo-cell.O{color:var(--gold)}
.xo-cell.win{background:linear-gradient(180deg,rgba(62,207,142,.28),rgba(62,207,142,.1));
  border-color:var(--green);box-shadow:0 0 34px rgba(62,207,142,.45)}
.xo-cell.done{cursor:not-allowed}

.game-canvas-wrap{position:relative;max-width:min(980px, 96vw);margin:24px auto;
  border-radius:var(--r-md);overflow:hidden;border:2px solid var(--line-2);
  box-shadow:0 16px 50px rgba(0,0,0,.55);background:#0a0d12}
canvas.game-canvas{display:block;width:100%;height:auto;touch-action:none;user-select:none}
.game-hud{display:flex;justify-content:space-between;align-items:center;padding:16px 26px;
  background:rgba(0,0,0,.65);border-bottom:1px solid var(--line-2);font-weight:800;font-size:19px}
.game-hud .timer{color:var(--gold);font-family:ui-monospace,monospace}
.game-hud .score{color:var(--accent-2)}
.game-overlay{position:absolute;inset:0;display:grid;place-items:center;
  background:rgba(0,0,0,.82);backdrop-filter:blur(6px);text-align:center;padding:20px;
  animation:fadeIn .25s ease}
.game-overlay h2{font-size:42px;font-weight:900;letter-spacing:-1px;margin-bottom:12px}
.game-overlay .final{font-size:32px;font-weight:900;margin-bottom:26px}
.mobile-dpad{display:none;gap:12px;justify-content:center;margin:18px 0}
.mobile-dpad button{width:78px;height:78px;border-radius:var(--r-md);
  background:var(--surface-3);border:2px solid var(--line-2);
  display:grid;place-items:center;color:var(--txt-2);transition:.15s}
.mobile-dpad button:active{background:var(--accent-soft);color:var(--accent-2);border-color:var(--accent)}
.mobile-dpad button svg{width:34px;height:34px}
.mobile-dpad .row{display:flex;gap:12px;justify-content:center}

.result-card{background:var(--surface);border:1px solid var(--line-2);border-radius:var(--r-lg);
  padding:42px;max-width:520px;width:100%;text-align:center;box-shadow:var(--shadow);
  animation:slideUp .28s cubic-bezier(.34,1.4,.64,1)}
.result-card h2{font-size:40px;font-weight:900;margin:16px 0 10px;letter-spacing:-.7px}
.result-card .delta{font-size:34px;font-weight:900;margin:12px 0 28px}
.result-card.win h2{color:var(--green)}
.result-card.lose h2{color:var(--red)}

#toasts{position:fixed;bottom:30px;inset-inline-end:30px;display:flex;flex-direction:column;
  gap:12px;z-index:90;pointer-events:none;max-width:calc(100vw - 60px)}
.toast{padding:16px 24px;border-radius:var(--r);background:var(--surface-3);
  border:1px solid var(--line-2);color:var(--txt);font-size:15px;font-weight:700;
  box-shadow:var(--shadow);animation:slideIn .26s ease;pointer-events:auto;max-width:420px}
.toast.ok{background:var(--green-soft);border-color:rgba(62,207,142,.4);color:#9effd0}
.toast.err{background:var(--red-soft);border-color:rgba(255,90,108,.4);color:#ffb3ba}
@keyframes slideIn{from{transform:translateY(24px);opacity:0} to{transform:none;opacity:1}}

.center{display:grid;place-items:center;min-height:55vh;text-align:center;padding:40px}
.center h2{font-size:28px;font-weight:800;margin-bottom:14px}
.center p{color:var(--txt-2);font-size:17px;margin-bottom:26px;max-width:520px}
.spinner{width:46px;height:46px;border-radius:50%;border:4px solid var(--line-2);
  border-top-color:var(--accent);animation:spin .7s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}

footer.site{margin-top:60px;padding:26px 20px;text-align:center;
  font-size:12px;color:var(--txt-3);letter-spacing:1.5px;border-top:1px solid var(--line)}

@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.001ms!important;transition-duration:.001ms!important}
  .music-btn.playing img,.music-panel .track-art{animation:none}
}
@media (max-width:1100px){.grid{grid-template-columns:repeat(2,1fr)}}
@media (max-width:720px){
  .wrap{padding:0 16px 70px}
  header.top{padding:12px 14px;gap:12px;margin:0 -16px 22px}
  .brand img{height:40px}
  .brand-text span{display:none}
  .brand-text b{font-size:17px}
  .balance-chip{font-size:16px;padding:10px 14px}
  .grid,.grid-2{grid-template-columns:1fr}
  .lobby-players{grid-template-columns:1fr;gap:14px}
  .vs-tag{transform:rotate(90deg)}
  .tab{padding:13px 10px;font-size:14px}
  .tab span{display:none}
  .pcard{width:76px;height:106px;padding:8px 9px}
  .pcard .top{font-size:17px}
  .pcard .bot{font-size:21px}
  .bj-hand{min-height:130px;gap:8px}
  .reel{height:106px;font-size:56px}
  .slot-frame{padding:20px}
  .coin{width:150px;height:150px;font-size:64px}
  .match-body{padding:20px;min-height:440px}
  .modal{padding:26px}
  .lobby-code{font-size:34px;letter-spacing:8px}
  .landing h1{font-size:38px}
  .landing p{font-size:16px}
  .result-card{padding:30px}
  .result-card h2{font-size:28px}
  .result-card .delta{font-size:24px}
  .game-hud{padding:12px 18px;font-size:15px}
  .music-panel,.lang-menu{inset-inline-end:14px;top:80px;width:calc(100vw - 28px);max-width:340px}
  .mobile-dpad{display:block}
  .mobile-dpad .col{display:flex;flex-direction:column;gap:12px;align-items:center}
}
</style>
</head>
<body>
<div id="bgGrad"></div>

<div class="wrap">
  <header class="top" id="headerBar">
    <div class="brand" onclick="goHome()">
      <img src="/static/assets/Logo.png" alt="BLZ" onerror="this.style.display='none'"/>
      <div class="brand-text">
        <b>BLZ Arena</b>
        <span data-i18n="tagline">Mini Games</span>
      </div>
    </div>
    <div class="user-chip">
      <div class="balance-chip" id="hBal">
        <img src="/static/assets/Coin.png" alt="" onerror="this.style.display='none'"/>
        <span id="hBalNum">—</span>
      </div>
      <div class="avatar-btn" id="hAv"></div>
      <button class="icon-btn" id="sndBtn" title="SFX"></button>
      <button class="music-btn" id="musicBtn" title="Music">
        <img id="musicBtnImg" src="/static/assets/music1.png" alt="" onerror="this.style.display='none'"/>
      </button>
      <button class="icon-btn" id="langBtn" title="Language"><i data-lucide="languages"></i></button>
      <button class="icon-btn" id="logoutBtn" title="Logout"><i data-lucide="log-out"></i></button>
    </div>
  </header>
  <div id="root" class="page"></div>
  <footer class="site">Blade X - Suli</footer>
</div>

<div class="modal-bg" id="modalBg" onclick="bgClose(event)">
  <div class="modal" id="modalBox" onclick="event.stopPropagation()"></div>
</div>

<div id="panelWrap"></div>
<div id="toasts"></div>

<script>
/* ============================================================
   ASSET PATHS
   ============================================================ */
const ASSETS = {
  click:     '/static/assets/audio/bottons%20click.mp3',
  lose:      '/static/assets/audio/lose.mp3',
  win:       '/static/assets/audio/win.mp3',
  selectBet: '/static/assets/audio/select%20bet.mp3',
  bomb:      '/static/assets/audio/Mines/bomb.mp3',
  gem:       '/static/assets/audio/Mines/gem.mp3',
  card:      '/static/assets/audio/BlackJack/card.mp3',
  slotSpin:  '/static/assets/audio/Slot/slot%20spin.mp3',
  slotWin:   '/static/assets/audio/Slot/slot%20win.mp3',
  slotLose:  '/static/assets/audio/Slot/slot%20lose.mp3',
  jackpot:   '/static/assets/audio/Slot/jackbot.mp3',
};

/* ============================================================
   MONEY HELPER  — number + Coin.png icon
   ============================================================ */
const COIN_URL = '/static/assets/Coin.png';
function coinIcon(cls){
  cls = cls || '';
  return '<img class="blz-coin ' + cls + '" src="' + COIN_URL + '" alt="BLZ" onerror="this.style.display=\'none\'"/>';
}
function money(n, opts){
  opts = opts || {};
  const sign = opts.sign && n > 0 ? '+' : '';
  const size = opts.size || '';
  return '<span class="blz-amount ' + size + '"><span class="blz-num">' + sign + fmt(n) + '</span>' + coinIcon() + '</span>';
}

/* ============================================================
   SFX MANAGER — throttled, cached
   ============================================================ */
const SFX = (() => {
  let volume = parseFloat(localStorage.getItem('blz_sfx_vol') || '0.6');
  let muted = localStorage.getItem('blz_sfx_muted') === '1';
  const POOL = {};
  const PLAYING = {};

  function load(key){
    if(POOL[key]) return;
    const url = ASSETS[key];
    if(!url) return;
    POOL[key] = { url: url, last: 0 };
  }
  function init(){ Object.keys(ASSETS).forEach(load); }
  function play(key, opts){
    opts = opts || {};
    const vol = opts.vol != null ? opts.vol : 1;
    const throttle = opts.throttle != null ? opts.throttle : 60;
    if(muted || volume <= 0) return null;
    load(key);
    const p = POOL[key];
    if(!p) return null;
    const now = performance.now();
    if(throttle && now - p.last < throttle) return null;
    p.last = now;
    const a = new Audio(p.url);
    a.volume = Math.max(0, Math.min(1, volume * vol));
    a.play().catch(function(){});
    return a;
  }
  function loop(key, opts){
    opts = opts || {};
    const vol = opts.vol != null ? opts.vol : 1;
    if(muted || volume <= 0) return null;
    if(PLAYING[key]) return PLAYING[key];
    load(key);
    const p = POOL[key];
    if(!p) return null;
    const a = new Audio(p.url);
    a.loop = true;
    a.volume = Math.max(0, Math.min(1, volume * vol));
    a.play().catch(function(){});
    PLAYING[key] = a;
    return a;
  }
  function stop(key){
    const a = PLAYING[key];
    if(a){ try{ a.pause(); a.currentTime = 0; }catch(e){} delete PLAYING[key]; }
  }
  function setVolume(v){
    volume = Math.max(0, Math.min(1, v));
    localStorage.setItem('blz_sfx_vol', String(volume));
    Object.values(PLAYING).forEach(function(a){ a.volume = volume; });
  }
  function setMuted(m){
    muted = !!m;
    localStorage.setItem('blz_sfx_muted', muted ? '1' : '0');
    if(muted) Object.keys(PLAYING).forEach(stop);
  }
  return {
    init: init, play: play, loop: loop, stop: stop,
    click: function(){ return play('click', { vol: .9 }); },
    selectBet: function(){ return play('selectBet', { vol: .9 }); },
    win: function(){ return play('win', { vol: 1 }); },
    lose: function(){ return play('lose', { vol: 1 }); },
    bomb: function(){ return play('bomb', { vol: 1 }); },
    gem: function(){ return play('gem', { vol: .9 }); },
    card: function(){ return play('card', { vol: .9, throttle: 90 }); },
    slotWin: function(){ return play('slotWin', { vol: 1 }); },
    slotLose: function(){ return play('slotLose', { vol: 1 }); },
    jackpot: function(){ return play('jackpot', { vol: 1 }); },
    getVolume: function(){ return volume; },
    isMuted: function(){ return muted; },
    setVolume: setVolume, setMuted: setMuted,
  };
})();

/* ============================================================
   MUSIC MANAGER — one init per page, playlist probe, no 404 spam
   ============================================================ */
const MusicManager = (() => {
  const TRACKS = [
    { id:'music1', name:'Lo-Fi Arabian Jazz',    src:'/static/assets/audio/music/music1.mp3', art:'/static/assets/music1.png' },
    { id:'music2', name:'Lo-Fi Arabian Jazz II', src:'/static/assets/audio/music2.mp3',       art:'/static/assets/music2.png' },
  ];
  let volume = parseFloat(localStorage.getItem('blz_music_vol') || '0.05');
  let muted = localStorage.getItem('blz_music_muted') === '1';
  let currentIdx = parseInt(localStorage.getItem('blz_music_idx') || '0', 10);
  if(currentIdx < 0 || currentIdx >= TRACKS.length) currentIdx = 0;
  let audio = null, userInteracted = false, saveTimer = null, created = false;
  let validTracks = TRACKS.slice();
  let shuffleQueue = [];

  function currentTrack(){ return validTracks[currentIdx] || validTracks[0] || TRACKS[0]; }

  async function probePlaylist(){
    const results = await Promise.all(TRACKS.map(async function(tk){
      try {
        const r = await fetch(tk.src, { method:'HEAD', cache:'force-cache' });
        return r.ok ? tk : null;
      } catch(e){ return null; }
    }));
    validTracks = results.filter(Boolean);
    if(!validTracks.length) validTracks = [TRACKS[0]];
    if(currentIdx >= validTracks.length) currentIdx = 0;
    const missing = TRACKS.filter(function(t){ return !validTracks.some(function(v){ return v.id === t.id; }); });
    if(missing.length) console.warn('[Music] missing tracks:', missing.map(function(m){ return m.id; }).join(', '));
    shuffleReset();
  }

  function createAudio(){
    if(audio) return audio;
    const tk = currentTrack();
    audio = new Audio(tk.src);
    audio.preload = 'metadata';
    audio.loop = false;
    audio.volume = Math.max(0, Math.min(1, volume));
    const savedPos = parseFloat(localStorage.getItem('blz_music_pos') || '0');
    if(savedPos > 0 && isFinite(savedPos)){ try{ audio.currentTime = savedPos; }catch(e){} }
    audio.addEventListener('ended', next);
    audio.addEventListener('timeupdate', scheduleSavePosition);
    audio.addEventListener('play', function(){ updateMusicButton(); if(MUSIC_PANEL_OPEN) refreshMusicPanel(); });
    audio.addEventListener('pause', function(){ updateMusicButton(); if(MUSIC_PANEL_OPEN) refreshMusicPanel(); });
    audio.addEventListener('error', function(){
      console.warn('[Music] failed:', currentTrack().src);
      if(validTracks.length > 1){
        const bad = currentTrack().id;
        validTracks = validTracks.filter(function(t){ return t.id !== bad; });
        if(currentIdx >= validTracks.length) currentIdx = 0;
        audio = null;
        createAudio();
        tryPlay();
      }
    });
    return audio;
  }

  function scheduleSavePosition(){
    if(saveTimer) return;
    saveTimer = setTimeout(function(){
      saveTimer = null;
      if(audio) localStorage.setItem('blz_music_pos', String(audio.currentTime || 0));
    }, 3000);
  }
  function shuffleReset(){
    shuffleQueue = validTracks.map(function(_, i){ return i; }).filter(function(i){ return i !== currentIdx; });
    for(let i = shuffleQueue.length - 1; i > 0; i--){
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = shuffleQueue[i]; shuffleQueue[i] = shuffleQueue[j]; shuffleQueue[j] = tmp;
    }
  }
  function next(){
    if(shuffleQueue.length === 0) shuffleReset();
    const n = shuffleQueue.length ? shuffleQueue.shift() : currentIdx;
    switchTo(n);
  }
  function switchTo(idx, opts){
    opts = opts || {};
    if(idx < 0 || idx >= validTracks.length) idx = 0;
    const wasPlaying = (audio && !audio.paused) || opts.forcePlay;
    if(audio){
      try{ audio.pause(); audio.src = ''; audio.load(); }catch(e){}
      audio = null;
    }
    currentIdx = idx;
    localStorage.setItem('blz_music_idx', String(idx));
    localStorage.setItem('blz_music_pos', '0');
    createAudio();
    if(wasPlaying) tryPlay();
    updateMusicButton();
    if(MUSIC_PANEL_OPEN) refreshMusicPanel();
  }
  function tryPlay(){
    if(!userInteracted || muted) return;
    const a = createAudio();
    if(a.paused) a.play().catch(function(){});
  }
  function updateMusicButton(){
    const btn = document.getElementById('musicBtn');
    const img = document.getElementById('musicBtnImg');
    if(!btn) return;
    const tk = currentTrack();
    if(img && img.getAttribute('src') !== tk.art) img.src = tk.art;
    const isPlaying = audio && !audio.paused && !muted;
    btn.classList.toggle('playing', !!isPlaying);
    btn.classList.toggle('muted', muted);
  }
  function attachAutoStart(){
    const onInteract = function(){ userInteracted = true; tryPlay(); };
    ['click','keydown','touchstart','pointerdown'].forEach(function(ev){
      document.addEventListener(ev, onInteract, { once: true, capture: true, passive: true });
    });
    tryPlay();
  }
  function setVolume(v){
    volume = Math.max(0, Math.min(1, v));
    localStorage.setItem('blz_music_vol', String(volume));
    if(audio) audio.volume = volume;
    if(MUSIC_PANEL_OPEN) refreshMusicPanel();
  }
  function setMuted(m){
    muted = !!m;
    localStorage.setItem('blz_music_muted', muted ? '1' : '0');
    if(muted){ if(audio) try{ audio.pause(); }catch(e){} }
    else tryPlay();
    updateMusicButton();
    if(MUSIC_PANEL_OPEN) refreshMusicPanel();
  }
  async function init(){
    if(created) return;
    created = true;
    try { await probePlaylist(); } catch(e){ console.warn('[Music] probe failed:', e); }
    createAudio();
    shuffleReset();
    attachAutoStart();
    updateMusicButton();
  }
  return {
    init: init, next: next, switchTo: switchTo, setVolume: setVolume, setMuted: setMuted,
    getState: function(){
      return { tracks: validTracks, currentIdx: currentIdx, track: currentTrack(),
               volume: volume, muted: muted,
               playing: !!(audio && !audio.paused && !muted) };
    },
  };
})();

/* ============================================================
   Panels
   ============================================================ */
let MUSIC_PANEL_OPEN = false;
let LANG_PANEL_OPEN = false;
let SFX_PANEL_OPEN = false;

function closeAllPanels(){
  MUSIC_PANEL_OPEN = false; LANG_PANEL_OPEN = false; SFX_PANEL_OPEN = false;
  document.getElementById('panelWrap').innerHTML = '';
}

function refreshMusicPanel(){
  if(!MUSIC_PANEL_OPEN) return;
  const st = MusicManager.getState();
  const panel = document.getElementById('musicPanel');
  if(!panel){ renderMusicPanel(); return; }
  panel.classList.toggle('playing', st.playing);
  const art = panel.querySelector('.track-art'); if(art) art.src = st.track.art;
  const nm = panel.querySelector('.track-name'); if(nm) nm.textContent = st.track.name;
  const sub = panel.querySelector('.track-sub');
  if(sub) sub.textContent = st.playing ? 'Playing · Shuffle ON' : (st.muted ? 'Muted' : 'Paused');
  const slider = panel.querySelector('#musicVol');
  const val = panel.querySelector('#musicVolVal');
  if(slider) slider.value = Math.round(st.volume * 100);
  if(val) val.textContent = Math.round(st.volume * 100) + '%';
  const mb = panel.querySelector('#musicMuteBtn');
  if(mb){
    mb.innerHTML = '<i data-lucide="' + (st.muted ? 'volume-x' : 'volume-2') + '"></i><span>' + (st.muted ? 'Unmute' : 'Mute') + '</span>';
  }
  lucideRefresh();
}

function renderMusicPanel(){
  const st = MusicManager.getState();
  document.getElementById('panelWrap').innerHTML = ''
    + '<div class="music-panel ' + (st.playing?'playing':'') + '" id="musicPanel" onclick="event.stopPropagation()">'
    +   '<h4>' + t('nowPlaying') + '</h4>'
    +   '<div class="track-row">'
    +     '<img class="track-art" src="' + st.track.art + '" alt="" onerror="this.style.display=\'none\'"/>'
    +     '<div>'
    +       '<div class="track-name">' + esc(st.track.name) + '</div>'
    +       '<div class="track-sub">' + (st.playing ? 'Playing · Shuffle ON' : (st.muted ? 'Muted' : 'Paused')) + '</div>'
    +     '</div>'
    +   '</div>'
    +   '<div class="vol-row">'
    +     '<i data-lucide="volume-1"></i>'
    +     '<input type="range" id="musicVol" min="0" max="100" value="' + Math.round(st.volume*100) + '"/>'
    +     '<span class="vol-val" id="musicVolVal">' + Math.round(st.volume*100) + '%</span>'
    +   '</div>'
    +   '<button class="mute-btn" id="musicMuteBtn" onclick="onMusicMuteClick()">'
    +     '<i data-lucide="' + (st.muted ? 'volume-x' : 'volume-2') + '"></i>'
    +     '<span>' + (st.muted ? 'Unmute' : 'Mute') + '</span>'
    +   '</button>'
    +   '<button class="mute-btn" style="margin-top:8px" onclick="MusicManager.next()">'
    +     '<i data-lucide="skip-forward"></i><span>' + t('nextTrack') + '</span>'
    +   '</button>'
    +   '<div class="hint">Lo-Fi · Shuffle · Loop</div>'
    + '</div>';
  lucideRefresh();
  const slider = document.getElementById('musicVol');
  if(slider){
    slider.oninput = function(){
      const v = parseInt(slider.value, 10);
      MusicManager.setVolume(v/100);
      document.getElementById('musicVolVal').textContent = v + '%';
    };
  }
}

function onMusicMuteClick(){
  const st = MusicManager.getState();
  MusicManager.setMuted(!st.muted);
}

function toggleMusicPanel(e){
  if(e) e.stopPropagation();
  const wasOpen = MUSIC_PANEL_OPEN;
  closeAllPanels();
  if(wasOpen) return;
  MUSIC_PANEL_OPEN = true;
  renderMusicPanel();
  setTimeout(function(){ document.addEventListener('click', onDocClickClose, { once: true }); }, 10);
}

function renderSfxPanel(){
  const vol = SFX.getVolume();
  const muted = SFX.isMuted();
  document.getElementById('panelWrap').innerHTML = ''
    + '<div class="music-panel" id="sfxPanel" onclick="event.stopPropagation()">'
    +   '<h4>SFX</h4>'
    +   '<div class="vol-row">'
    +     '<i data-lucide="volume-1"></i>'
    +     '<input type="range" id="sfxVol" min="0" max="100" value="' + Math.round(vol*100) + '"/>'
    +     '<span class="vol-val" id="sfxVolVal">' + Math.round(vol*100) + '%</span>'
    +   '</div>'
    +   '<button class="mute-btn" id="sfxMuteBtn" onclick="onSfxMuteClick()">'
    +     '<i data-lucide="' + (muted ? 'volume-x' : 'volume-2') + '"></i>'
    +     '<span>' + (muted ? 'Unmute' : 'Mute') + '</span>'
    +   '</button>'
    + '</div>';
  lucideRefresh();
  const slider = document.getElementById('sfxVol');
  if(slider){
    slider.oninput = function(){
      const v = parseInt(slider.value, 10);
      SFX.setVolume(v/100);
      document.getElementById('sfxVolVal').textContent = v + '%';
    };
  }
}

function onSfxMuteClick(){
  SFX.setMuted(!SFX.isMuted());
  renderSfxPanel();
  updateSfxButton();
}

function toggleSfxPanel(e){
  if(e) e.stopPropagation();
  const wasOpen = SFX_PANEL_OPEN;
  closeAllPanels();
  if(wasOpen) return;
  SFX_PANEL_OPEN = true;
  renderSfxPanel();
  setTimeout(function(){ document.addEventListener('click', onDocClickClose, { once: true }); }, 10);
}

function renderLangPanel(){
  document.getElementById('panelWrap').innerHTML = ''
    + '<div class="lang-menu" id="langMenu" onclick="event.stopPropagation()">'
    +   '<button class="' + (LANG==='ar'?'active':'') + '" onclick="setLang(\'ar\')">'
    +     '<span class="flag">🇸🇦</span><span>العربية</span>'
    +   '</button>'
    +   '<button class="' + (LANG==='en'?'active':'') + '" onclick="setLang(\'en\')">'
    +     '<span class="flag">🇺🇸</span><span>English</span>'
    +   '</button>'
    + '</div>';
}

function setLang(l){
  LANG = l;
  localStorage.setItem('blz_lang', LANG);
  closeAllPanels();
  applyI18n();
  route();
  SFX.click();
}

function toggleLangPanel(e){
  if(e) e.stopPropagation();
  const wasOpen = LANG_PANEL_OPEN;
  closeAllPanels();
  if(wasOpen) return;
  LANG_PANEL_OPEN = true;
  renderLangPanel();
  setTimeout(function(){ document.addEventListener('click', onDocClickClose, { once: true }); }, 10);
}

function onDocClickClose(e){
  const wrap = document.getElementById('panelWrap');
  if(wrap && wrap.contains(e.target)) return;
  const btn = e.target.closest('#musicBtn, #langBtn, #sndBtn');
  if(btn) return;
  closeAllPanels();
}

function updateSfxButton(){
  const sndBtn = document.getElementById('sndBtn');
  if(!sndBtn) return;
  const icon = (SFX.isMuted() || SFX.getVolume() === 0) ? 'volume-x' : 'volume-2';
  sndBtn.innerHTML = '<i data-lucide="' + icon + '"></i>';
  sndBtn.classList.toggle('active', !SFX.isMuted() && SFX.getVolume() > 0);
  lucideRefresh();
}

/* ============================================================
   i18n
   ============================================================ */
const I18N = {
  ar: {
    tagline:"ألعاب مصغرة",
    landing_badge:"منصة ألعاب حقيقية",
    landing_h1_a:"العالم الجديد للألعاب",
    landing_h1_b:"التنافسية بـ BLZ",
    landing_sub:"ادخل الساحة، تحدَّ لاعبين حقيقيين، أو درّب مهاراتك. كل مباراة برصيد BLZ حقيقي.",
    play:"اللعب", history:"السجل", leaderboard:"المتصدرون",
    login:"الدخول بـ Discord", logout:"خروج",
    not_registered:"الحساب غير مسجل",
    register_hint:"أرسل رسالة واحدة في سيرفر ديسكورد أولًا.",
    solo:"ألعاب فردية", online:"مبارزات مباشرة", casino:"الكازينو",
    loading:"جاري التحميل…", no_history:"لا توجد سجلات بعد",
    play_now:"العب الآن", bet:"الرهان", start:"ابدأ", cancel:"إلغاء",
    create_lobby:"إنشاء غرفة", copy:"نسخ", copied:"تم النسخ!",
    share_hint:"شارك هذا الرابط مع خصمك",
    host:"المضيف", guest:"الضيف", empty:"بانتظار",
    waiting_opponent:"بانتظار انضمام خصم…",
    choose_game:"اختر اللعبة", start_match:"ابدأ المباراة",
    leave_lobby:"مغادرة", rounds:"الجولات",
    waiting_host:"بانتظار أن يبدأ المضيف…",
    lobby_not_found:"لم يتم العثور على الغرفة",
    leave_confirm:"مغادرة الغرفة؟",
    victory:"فوز", defeat:"خسارة", draw:"تعادل",
    back_home:"الرئيسية", play_again:"مرة أخرى",
    return_to_lobby:"العودة للغرفة",
    your_hand:"يدك", dealer:"الموزع",
    hit:"اسحب", stand:"توقف", double:"ضاعف",
    heads:"صورة", tails:"كتابة",
    cashout:"انسحب", current_mult:"المضاعف",
    memory_watch:"راقب النمط…", memory_repeat:"كرر النمط!",
    memory_round:"المرحلة", memory_done:"أكملت كل المراحل!",
    spinning:"تدور…", spin:"أدر!", slot_machine:"ماكينة الحظ",
    error_generic:"حدث خطأ، حاول مجددًا",
    you:"أنت", their_turn:"دور الخصم",
    waiting:"في انتظار…", refund:"تم إرجاع الرهان", prize:"الجائزة",
    snake:"تحدي الأفعى", snake_hint:"اجمع. تجنب الجدران والألغام.",
    snake_controls:"الأسهم / WASD / السحب", snake_start:"ابدأ!",
    snake_time:"الوقت", snake_score:"النقاط", snake_over:"انتهى الوقت!",
    aim:"تصويب سريع", aim_hint:"اصب الأخضر. تجنب الأحمر!",
    aim_start:"ابدأ!", aim_time:"الوقت", aim_score:"النقاط", aim_over:"انتهى الوقت!",
    xo:"إكس-أو", xo_hint:"ثلاثة متتالية = فوز",
    xo_your_turn:"دورك", xo_wait:"دور الخصم",
    xo_win:"فزت!", xo_draw:"تعادل!",
    nowPlaying:"الآن يعمل", nextTrack:"التالي",
  },
  en: {
    tagline:"Mini Games",
    landing_badge:"Real Games Platform",
    landing_h1_a:"The New World of",
    landing_h1_b:"Competitive BLZ Games",
    landing_sub:"Enter the arena, challenge real players, or sharpen your skills. Every match uses real BLZ.",
    play:"Play", history:"History", leaderboard:"Leaderboard",
    login:"Sign in with Discord", logout:"Logout",
    not_registered:"Account not registered",
    register_hint:"Send a message in the Discord server first.",
    solo:"Solo Games", online:"Online Matches", casino:"Casino",
    loading:"Loading…", no_history:"No records yet",
    play_now:"Play now", bet:"Bet", start:"Start", cancel:"Cancel",
    create_lobby:"Create Lobby", copy:"Copy", copied:"Copied!",
    share_hint:"Share this link with your opponent",
    host:"Host", guest:"Guest", empty:"Waiting",
    waiting_opponent:"Waiting for opponent…",
    choose_game:"Choose game", start_match:"Start Match",
    leave_lobby:"Leave", rounds:"Rounds",
    waiting_host:"Waiting for host…",
    lobby_not_found:"Lobby not found",
    leave_confirm:"Leave this lobby?",
    victory:"Victory", defeat:"Defeat", draw:"Draw",
    back_home:"Home", play_again:"Play Again",
    return_to_lobby:"Return to Lobby",
    your_hand:"Your hand", dealer:"Dealer",
    hit:"Hit", stand:"Stand", double:"Double",
    heads:"Heads", tails:"Tails",
    cashout:"Cash Out", current_mult:"Multiplier",
    memory_watch:"Watch the pattern…", memory_repeat:"Repeat it!",
    memory_round:"Round", memory_done:"All rounds complete!",
    spinning:"Spinning…", spin:"SPIN!", slot_machine:"Slot Machine",
    error_generic:"Something went wrong",
    you:"You", their_turn:"Their turn",
    waiting:"Waiting…", refund:"Bet refunded", prize:"Prize",
    snake:"Snake Challenge", snake_hint:"Collect. Avoid walls & bombs.",
    snake_controls:"Arrows / WASD / Swipe", snake_start:"Go!",
    snake_time:"Time", snake_score:"Score", snake_over:"Time's up!",
    aim:"Aim Rush", aim_hint:"Hit green. Avoid red!",
    aim_start:"Go!", aim_time:"Time", aim_score:"Score", aim_over:"Time's up!",
    xo:"Tic-Tac-Toe", xo_hint:"Three in a row wins",
    xo_your_turn:"Your turn", xo_wait:"Opponent's turn",
    xo_win:"You win!", xo_draw:"Draw!",
    nowPlaying:"Now Playing", nextTrack:"Next",
  }
};

let LANG = localStorage.getItem('blz_lang') || 'ar';
const t = function(k){ return (I18N[LANG] && I18N[LANG][k]) || k; };
function applyI18n(){
  document.documentElement.lang = LANG;
  document.documentElement.dir = LANG === 'ar' ? 'rtl' : 'ltr';
}

/* Utilities */
const $ = function(s){ return document.querySelector(s); };
const esc = function(s){
  if(s == null) return '';
  return String(s).replace(/[&<>"']/g, function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
  });
};
const fmt = function(n){ return (n||0).toLocaleString('en-US'); };

async function api(path, opts){
  opts = opts || {};
  const r = await fetch(path, Object.assign({credentials:'same-origin'}, opts));
  const j = await r.json().catch(function(){ return {}; });
  if(!r.ok) throw Object.assign(new Error(j.error||r.statusText), {status:r.status, data:j});
  return j;
}
function toast(msg, kind, ms){
  kind = kind || 'info'; ms = ms || 2400;
  const el = document.createElement('div');
  el.className = 'toast ' + (kind==='ok'?'ok':kind==='err'?'err':'');
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(function(){
    el.style.opacity = '0'; el.style.transition = 'opacity .2s';
    setTimeout(function(){ el.remove(); }, 220);
  }, ms);
}
function lucideRefresh(){ try { lucide.createIcons(); } catch(e){} }
function showModal(html){ $('#modalBox').innerHTML = html; $('#modalBg').classList.add('show'); lucideRefresh(); }
function hideModal(){ $('#modalBg').classList.remove('show'); $('#modalBox').innerHTML = ''; }
function bgClose(e){ if(e.target.id === 'modalBg') hideModal(); }

/* State */
let ME = null;
let CATALOG = {solo:[], online:[], casino:[], fee_percent:5, standard_bets:[100,200,300,400,500,1000]};
let VIEW = 'home';
let LOBBY_POLL = null, MATCH_POLL = null, BAL_POLL = null;
let GAME_TIMERS = [];
function clearGameTimers(){
  GAME_TIMERS.forEach(function(id){ try{ clearTimeout(id); clearInterval(id); }catch(e){} });
  GAME_TIMERS = [];
}
function pushTimer(id){ GAME_TIMERS.push(id); }

const GICON = {
  mines:'bomb', slot:'slot-machine',
  flipcoin:'circle-dollar-sign', memory:'brain',
  snake:'worm', aimrush:'target', xo:'hash',
};

const SLOT_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
  + ' stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
  + '<rect x="2.5" y="6" width="19" height="14" rx="2.5"/>'
  + '<rect x="6" y="9.5" width="4" height="7" rx="0.8"/>'
  + '<rect x="10.5" y="9.5" width="4" height="7" rx="0.8"/>'
  + '<rect x="15" y="9.5" width="3.5" height="7" rx="0.8"/>'
  + '<circle cx="12" cy="3.5" r="1.3"/>'
  + '<path d="M2.5 20l1.7-3M21.5 20l-1.7-3"/>'
  + '</svg>';

function gameIcon(id){
  if(id === 'slot') return SLOT_SVG;
  const n = GICON[id] || 'gamepad-2';
  return '<i data-lucide="' + n + '"></i>';
}

/* Boot */
async function boot(){
  applyI18n();
  lucideRefresh();
  SFX.init();
  MusicManager.init();
  updateSfxButton();

  document.getElementById('sndBtn').onclick = toggleSfxPanel;
  document.getElementById('musicBtn').onclick = toggleMusicPanel;
  document.getElementById('langBtn').onclick = toggleLangPanel;
  document.getElementById('logoutBtn').onclick = async function(){
    SFX.click();
    try { await fetch('/auth/logout', {method:'POST'}); } catch(e){}
    location.reload();
  };

  const hdr = document.getElementById('headerBar');
  const onScroll = function(){ hdr.classList.toggle('scrolled', window.scrollY > 4); };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // Global click SFX. Bet chips are classified as bet selectors and
  // must NOT also fire the generic button click sound.
  document.addEventListener('click', function(e){
    if(e.target.closest('[data-sfx="bet"], .chip')) return;
    const b = e.target.closest('button, .gcard, .tab, .cbtn');
    if(b && !b.classList.contains('no-sfx')) SFX.click();
  }, true);

  try { ME = await api('/api/me'); } catch(e){ ME = null; }
  if(!ME){ renderLanding(); return; }
  if(!ME.registered){ renderNotRegistered(); return; }

  updateHeader();
  CATALOG = await api('/api/games');
  route();

  // Lazy balance refresh: refresh only while tab is visible, once per 30s.
  // Every mutation already triggers refreshBalance() explicitly.
  if(BAL_POLL) clearInterval(BAL_POLL);
  BAL_POLL = setInterval(function(){
    if(document.visibilityState === 'visible') refreshBalance();
  }, 30000);
  document.addEventListener('visibilitychange', function(){
    if(document.visibilityState === 'visible') refreshBalance();
  });
}

async function refreshBalance(){
  try {
    const r = await api('/api/me');
    if(r.balance !== ME.balance){
      const up = r.balance > ME.balance;
      ME.balance = r.balance;
      updateHeader(up ? 'up' : 'dn');
    }
  } catch(e){}
}

function updateHeader(bump){
  if(!ME) return;
  const n = $('#hBalNum'); if(n) n.textContent = fmt(ME.balance);
  const av = $('#hAv'); if(av && ME.avatar) av.style.backgroundImage = 'url(' + ME.avatar + ')';
  const chip = $('#hBal');
  if(chip && bump){
    chip.classList.add(bump === 'up' ? 'bump-up' : 'bump-dn');
    setTimeout(function(){ chip.classList.remove('bump-up','bump-dn'); }, 700);
  }
}

function clearPolls(){
  if(LOBBY_POLL){ clearInterval(LOBBY_POLL); LOBBY_POLL = null; }
  if(MATCH_POLL){ clearInterval(MATCH_POLL); MATCH_POLL = null; }
  clearGameTimers();
}

function goHome(){
  closeAllPanels();
  history.pushState({}, '', '/');
  renderHome();
}

function route(){
  const p = location.pathname;
  if(p.startsWith('/lobby/')){
    const code = p.split('/')[2];
    if(code) return renderLobby(code.toUpperCase());
  }
  renderHome();
}

/* Landing */
function renderLanding(){
  document.getElementById('root').innerHTML = ''
    + '<div class="landing">'
    +   '<div class="landing-inner">'
    +     '<div class="landing-badge"><span style="width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 10px var(--green)"></span>' + t('landing_badge') + '</div>'
    +     '<h1>' + t('landing_h1_a') + '<br/><em>' + t('landing_h1_b') + '</em></h1>'
    +     '<p>' + t('landing_sub') + '</p>'
    +     '<div class="cta-row">'
    +       '<a class="btn pri big" href="/auth/login"><i data-lucide="log-in"></i>' + t('login') + '</a>'
    +     '</div>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}

function renderNotRegistered(){
  document.getElementById('root').innerHTML = ''
    + '<div class="center">'
    +   '<h2>' + t('not_registered') + '</h2>'
    +   '<p>' + t('register_hint') + '</p>'
    +   '<button class="btn pri" onclick="location.reload()">' + t('back_home') + '</button>'
    + '</div>';
  lucideRefresh();
}

/* HOME */
function renderHome(){
  VIEW = 'home'; clearPolls(); closeAllPanels();
  const card = function(g, kind){
    const bets = g.bets || [];
    const minB = bets.length ? Math.min.apply(null, bets) : (g.min_bet || g.min_stake || 0);
    const maxB = bets.length ? Math.max.apply(null, bets) : (g.max_bet || g.max_stake || 0);
    const rangeText = minB === maxB ? money(minB) : (money(minB) + ' – ' + money(maxB));
    return ''
      + '<div class="gcard" onclick="openGame(\'' + kind + '\',\'' + g.id + '\')">'
      +   '<div class="gicon ' + g.id + '">' + gameIcon(g.id) + '</div>'
      +   '<h3>' + esc(LANG==='ar'?g.name_ar:g.name_en) + '</h3>'
      +   '<p class="gdesc">' + esc(LANG==='ar'?g.desc_ar:g.desc_en) + '</p>'
      +   '<div class="gbet"><span class="gblz">' + rangeText + '</span></div>'
      +   '<div class="gplay">' + t('play_now') + '</div>'
      + '</div>';
  };
  document.getElementById('root').innerHTML = ''
    + '<div class="tabs">'
    +   '<button class="tab active" onclick="showTab(\'home\')"><i data-lucide="gamepad-2"></i><span>' + t('play') + '</span></button>'
    +   '<button class="tab" onclick="showTab(\'history\')"><i data-lucide="history"></i><span>' + t('history') + '</span></button>'
    +   '<button class="tab" onclick="showTab(\'lb\')"><i data-lucide="trophy"></i><span>' + t('leaderboard') + '</span></button>'
    + '</div>'
    + '<div class="sec-h"><div class="badge"><i data-lucide="user-round"></i></div><h2>' + t('solo') + '</h2></div>'
    + '<div class="grid">' + CATALOG.solo.map(function(g){ return card(g,'solo'); }).join('') + '</div>'
    + '<div class="sec-h"><div class="badge"><i data-lucide="swords"></i></div><h2>' + t('online') + '</h2></div>'
    + '<div class="grid">' + CATALOG.online.map(function(g){ return card(g,'online'); }).join('') + '</div>'
    + '<div class="sec-h"><div class="badge"><i data-lucide="dices"></i></div><h2>' + t('casino') + '</h2></div>'
    + '<div class="grid">' + CATALOG.casino.map(function(g){ return card(g,'casino'); }).join('') + '</div>';
  lucideRefresh();
}

function showTab(which){
  if(which === 'home') return renderHome();
  if(which === 'history') return renderHistory();
  if(which === 'lb') return renderLeaderboard();
}

async function renderHistory(){
  VIEW = 'history'; clearPolls(); closeAllPanels();
  const tabsHTML = ''
    + '<div class="tabs">'
    +   '<button class="tab" onclick="showTab(\'home\')"><i data-lucide="gamepad-2"></i><span>' + t('play') + '</span></button>'
    +   '<button class="tab active" onclick="showTab(\'history\')"><i data-lucide="history"></i><span>' + t('history') + '</span></button>'
    +   '<button class="tab" onclick="showTab(\'lb\')"><i data-lucide="trophy"></i><span>' + t('leaderboard') + '</span></button>'
    + '</div>';
  document.getElementById('root').innerHTML = tabsHTML + '<div class="center"><div class="spinner"></div></div>';
  lucideRefresh();
  try {
    const r = await api('/api/history');
    if(!r.history.length){
      document.getElementById('root').innerHTML = tabsHTML + '<div class="center"><p>' + t('no_history') + '</p></div>';
      lucideRefresh(); return;
    }
    const rows = r.history.map(function(h){
      const icon = gameIcon(h.game);
      if(h.type === 'online'){
        const didWin = h.winner_id === ME.user_id;
        const delta = h.status === 'settled' ? (didWin ? h.prize : -h.stake) : 0;
        const cls = h.status === 'settled' ? (didWin?'win':'lose') : 'dim';
        const status = h.status === 'settled' ? (didWin ? t('victory') : t('defeat')) : t('refund');
        return ''
          + '<div class="row">'
          +   '<div class="lft">'
          +     '<div class="av-sm" style="background-image:url(\'' + esc(h.other_avatar||'') + '\')"></div>'
          +     '<div><div class="t">' + esc(h.game) + '</div><div class="sub">' + esc(h.other_name||'') + '</div></div>'
          +   '</div>'
          +   '<div class="' + cls + '" style="font-size:15px">' + status + (delta ? (' · ' + money(delta,{sign:true})) : '') + '</div>'
          + '</div>';
      }
      const delta = (h.payout||0) - (h.bet||0);
      const cls = delta > 0 ? 'win' : delta < 0 ? 'lose' : 'dim';
      return ''
        + '<div class="row">'
        +   '<div class="lft">'
        +     '<div class="av-sm" style="background:var(--surface-3);display:grid;place-items:center;color:var(--txt-2)">' + icon + '</div>'
        +     '<div><div class="t">' + esc(h.game) + '</div><div class="sub">' + t('bet') + ' ' + money(h.bet) + '</div></div>'
        +   '</div>'
        +   '<div class="' + cls + '" style="font-size:15px">' + money(delta,{sign:true}) + '</div>'
        + '</div>';
    }).join('');
    document.getElementById('root').innerHTML = tabsHTML + '<div class="list">' + rows + '</div>';
    lucideRefresh();
  } catch(e){}
}

async function renderLeaderboard(){
  VIEW = 'lb'; clearPolls(); closeAllPanels();
  const tabsHTML = ''
    + '<div class="tabs">'
    +   '<button class="tab" onclick="showTab(\'home\')"><i data-lucide="gamepad-2"></i><span>' + t('play') + '</span></button>'
    +   '<button class="tab" onclick="showTab(\'history\')"><i data-lucide="history"></i><span>' + t('history') + '</span></button>'
    +   '<button class="tab active" onclick="showTab(\'lb\')"><i data-lucide="trophy"></i><span>' + t('leaderboard') + '</span></button>'
    + '</div>';
  document.getElementById('root').innerHTML = tabsHTML + '<div class="center"><div class="spinner"></div></div>';
  lucideRefresh();
  try {
    const r = await api('/api/leaderboard');
    if(!r.leaderboard.length){
      document.getElementById('root').innerHTML = tabsHTML + '<div class="center"><p>' + t('no_history') + '</p></div>';
      lucideRefresh(); return;
    }
    const rows = r.leaderboard.map(function(u,i){
      const color = i===0?'var(--gold)':i===1?'#c0c0c0':i===2?'#cd7f32':'var(--txt-3)';
      return ''
        + '<div class="row">'
        +   '<div class="lft">'
        +     '<div style="width:38px;height:38px;border-radius:50%;background:var(--surface-3);color:' + color + ';display:grid;place-items:center;font-weight:900;font-size:16px">' + (i+1) + '</div>'
        +     '<div class="av-sm" style="background-image:url(\'' + esc(u.avatar||'') + '\')"></div>'
        +     '<div><div class="t">' + esc(u.username||('User '+u.user_id)) + '</div><div class="sub">' + u.wins + ' W · ' + u.matches + ' M</div></div>'
        +   '</div>'
        +   '<div class="win" style="font-size:17px">' + money(u.earned) + '</div>'
        + '</div>';
    }).join('');
    document.getElementById('root').innerHTML = tabsHTML + '<div class="list">' + rows + '</div>';
    lucideRefresh();
  } catch(e){}
}

/* openGame */
function openGame(kind, gameId){
  closeAllPanels();
  let g = null;
  if(kind === 'solo')   g = CATALOG.solo.find(function(x){ return x.id===gameId; });
  if(kind === 'casino') g = CATALOG.casino.find(function(x){ return x.id===gameId; });
  if(kind === 'online') g = CATALOG.online.find(function(x){ return x.id===gameId; });
  if(!g) return;

  if(gameId === 'slot'){ startSlot(100); return; }

  if(kind === 'online'){
    const minS = g.min_stake || 100;
    const maxS = g.max_stake || 1000;
    const chips = CATALOG.standard_bets.filter(function(v){ return v >= minS && v <= maxS; });
    const startVal = chips[0] || minS;
    showModal(''
      + '<h3>' + gameIcon(gameId) + esc(LANG==='ar'?g.name_ar:g.name_en) + '</h3>'
      + '<div class="field">'
      +   '<label>' + t('bet') + ' (' + money(minS) + ' – ' + money(maxS) + ')</label>'
      +   '<input id="stakeIn" type="number" readonly value="' + startVal + '" style="display:none"/>'
      +   '<div class="chips">'
      +     chips.map(function(v){ return '<div class="chip" data-sfx="bet" onclick="setChip(this,\'stakeIn\')" data-v="' + v + '">' + fmt(v) + coinIcon() + '</div>'; }).join('')
      +   '</div>'
      + '</div>'
      + '<div class="modal-actions">'
      +   '<button class="btn pri" onclick="createLobby()"><i data-lucide="users-round"></i>' + t('create_lobby') + '</button>'
      +   '<button class="btn" onclick="hideModal()">' + t('cancel') + '</button>'
      + '</div>');
    return;
  }

  const bets = g.bets || CATALOG.standard_bets;
  const minB = bets[0], maxB = bets[bets.length-1];
  showModal(''
    + '<h3>' + gameIcon(gameId) + esc(LANG==='ar'?g.name_ar:g.name_en) + '</h3>'
    + '<div class="field">'
    +   '<label>' + t('bet') + ' (' + money(minB) + ' – ' + money(maxB) + ')</label>'
    +   '<input id="betIn" type="number" readonly value="' + minB + '" style="display:none"/>'
    +   '<div class="chips">'
    +     bets.map(function(v){ return '<div class="chip" data-sfx="bet" onclick="setChip(this,\'betIn\')" data-v="' + v + '">' + fmt(v) + coinIcon() + '</div>'; }).join('')
    +   '</div>'
    + '</div>'
    + '<div class="modal-actions">'
    +   '<button class="btn pri" onclick="startSolo(\'' + gameId + '\')"><i data-lucide="play"></i>' + t('start') + '</button>'
    +   '<button class="btn" onclick="hideModal()">' + t('cancel') + '</button>'
    + '</div>');
}

function setChip(el, inputId){
  document.querySelectorAll('.chip').forEach(function(c){ c.classList.remove('sel'); });
  el.classList.add('sel');
  document.getElementById(inputId).value = el.dataset.v;
  SFX.selectBet();
}

async function createLobby(){
  const stake = parseInt($('#stakeIn').value, 10) || 0;
  try {
    const r = await api('/api/lobby/create', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({stake: stake})
    });
    hideModal();
    history.pushState({}, '', '/lobby/'+r.code);
    renderLobby(r.code);
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}

async function startSolo(gameId){
  const bet = parseInt($('#betIn').value, 10) || 0;
  hideModal();
  if(gameId === 'blackjack') return startBJ(bet);
  if(gameId === 'flipcoin')  return startFC(bet);
  if(gameId === 'mines')     return startMines(bet);
  if(gameId === 'memory')    return startMem(bet);
  if(gameId === 'snake')     return startSnake(bet);
  if(gameId === 'aimrush')   return startAim(bet);
}

/* SOLO: Blackjack */
async function startBJ(bet){
  try {
    const r = await api('/api/solo/blackjack/start', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: bet})
    });
    VIEW = 'bj'; clearPolls();
    ME.balance -= bet; updateHeader('dn');
    paintBJ(r.id, r.state);
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}

function paintBJ(gid, st){
  const card = function(c){
    if(c.r === '?') return '<div class="pcard back"></div>';
    const red = (c.s === '♥' || c.s === '♦');
    return '<div class="pcard ' + (red?'red':'') + '"><div class="top">' + esc(c.r) + '</div><div class="bot">' + esc(c.s) + '</div></div>';
  };
  const done = st.phase === 'done';
  let resultHTML = '';
  if(done){
    let msg, cls;
    if(st.result === 'blackjack'){ msg = '🎉 Blackjack! ' + money(st.payout,{sign:true}); cls='win'; }
    else if(st.result === 'win'){ msg = '🏆 ' + t('victory') + ' ' + money(st.payout,{sign:true}); cls='win'; }
    else if(st.result === 'push'){ msg = '🤝 ' + t('refund'); cls='dim'; }
    else if(st.result === 'bust'){ msg = '💀 ' + t('defeat') + ' (Bust)'; cls='lose'; }
    else { msg = '💀 ' + t('defeat'); cls='lose'; }
    resultHTML = ''
      + '<div style="text-align:center;font-size:26px;font-weight:900;margin-top:22px" class="' + cls + '">' + msg + '</div>'
      + '<div class="modal-actions" style="justify-content:center;margin-top:22px">'
      +   '<button class="btn pri big" onclick="startBJ(' + st.bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
      +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
      + '</div>';
  }
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('blackjack') + 'Blackjack</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(st.bet) + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="bj-table">'
    +     '<div class="bj-label">' + t('dealer') + '</div>'
    +     '<div class="bj-hand">' + st.dealer.map(card).join('') + '</div>'
    +     '<div class="bj-score" style="color:#8bd4b5">' + st.dealer_score + '</div>'
    +     '<div style="height:24px"></div>'
    +     '<div class="bj-label">' + t('your_hand') + '</div>'
    +     '<div class="bj-hand">' + st.player.map(card).join('') + '</div>'
    +     '<div class="bj-score">' + st.player_score + '</div>'
    +   '</div>'
    +   (done ? resultHTML :
        ('<div class="modal-actions" style="justify-content:center;margin-top:20px;max-width:620px;margin-inline:auto">'
        + '<button class="btn pri big" onclick="bjAct(' + gid + ',\'hit\')"><i data-lucide="plus"></i>' + t('hit') + '</button>'
        + '<button class="btn big" onclick="bjAct(' + gid + ',\'stand\')"><i data-lucide="hand"></i>' + t('stand') + '</button>'
        + '<button class="btn gold big" ' + (st.can_double?'':'disabled') + ' onclick="bjAct(' + gid + ',\'double\')"><i data-lucide="x"></i>' + t('double') + '</button>'
        + '</div>'))
    + '</div>';
  lucideRefresh();
  SFX.card();
}

async function bjAct(gid, action){
  try {
    const r = await api('/api/solo/blackjack/' + gid + '/' + action, {method:'POST'});
    if(r.state.phase === 'done'){
      await refreshBalance();
      const won = r.state.result === 'win' || r.state.result === 'blackjack';
      if(won) SFX.win(); else if(r.state.result !== 'push') SFX.lose();
    } else SFX.card();
    paintBJ(r.id, r.state);
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}

/* SOLO: Flip Coin */
let FC = {bet:0, playing:false};
async function startFC(bet){
  VIEW = 'fc'; clearPolls();
  FC = {bet:bet, playing:false};
  ME.balance -= bet; updateHeader('dn');
  paintFC();
}
function paintFC(){
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('flipcoin') + 'Flip Coin</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(FC.bet) + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="coin-wrap"><div class="coin" id="coinV">?</div></div>'
    +   '<div class="modal-actions" style="justify-content:center;max-width:520px;margin-inline:auto">'
    +     '<button class="btn big" onclick="fcPlay(\'heads\')"><i data-lucide="crown"></i>' + t('heads') + '</button>'
    +     '<button class="btn big" onclick="fcPlay(\'tails\')"><i data-lucide="circle"></i>' + t('tails') + '</button>'
    +   '</div>'
    +   '<div id="fcResult" style="text-align:center;min-height:40px;margin-top:16px"></div>'
    + '</div>';
  lucideRefresh();
}
async function fcPlay(side){
  if(FC.playing) return; FC.playing = true;
  const coin = document.getElementById('coinV');
  coin.classList.add('flip');
  document.getElementById('fcResult').innerHTML = '<span class="dim">' + t('spinning') + '</span>';
  try {
    const r = await api('/api/solo/flipcoin/play', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: FC.bet, side: side})
    });
    setTimeout(async function(){
      coin.classList.remove('flip');
      coin.textContent = r.result === 'heads' ? '👑' : '⭕';
      if(typeof r.balance === 'number'){ ME.balance = r.balance; updateHeader(r.won?'up':'dn'); }
      if(r.won) SFX.win(); else SFX.lose();
      document.getElementById('fcResult').innerHTML = ''
        + '<div style="font-size:26px;font-weight:900" class="' + (r.won?'win':'lose') + '">'
        +   (r.won ? ('🏆 ' + t('victory') + ' ' + money(r.payout,{sign:true})) : ('💀 ' + t('defeat')))
        + '</div>'
        + '<div class="modal-actions" style="justify-content:center;margin-top:18px">'
        +   '<button class="btn pri" onclick="startFC(' + FC.bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
        +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
        + '</div>';
      lucideRefresh(); FC.playing = false;
    }, 1000);
  } catch(e){
    coin.classList.remove('flip');
    document.getElementById('fcResult').innerHTML = '<span class="lose">' + esc(e.message) + '</span>';
    FC.playing = false; SFX.lose();
  }
}

/* SOLO: Mines */
async function startMines(bet){
  try {
    const r = await api('/api/solo/mines/start', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: bet})
    });
    VIEW = 'mines'; clearPolls();
    ME.balance -= bet; updateHeader('dn');
    paintMines(r.id, r.state);
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}
function paintMines(gid, st){
  const rev = new Set(st.revealed || []);
  const done = st.phase === 'done';
  const cells = [];
  for(let i = 0; i < 25; i++){
    let cls = 'mine-cell', content = '';
    if(done && st.bombs_hit === i){ cls += ' bomb'; content = '<i data-lucide="bomb"></i>'; }
    else if(rev.has(i)){ cls += ' gem'; content = '<i data-lucide="gem"></i>'; }
    cells.push('<button class="' + cls + '" ' + (done?'disabled':'') + ' onclick="minesReveal(' + gid + ',' + i + ')">' + content + '</button>');
  }
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('mines') + 'Mines</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(st.bet) + '</div>'
    +   '<div class="pill ok"><i data-lucide="trending-up"></i>' + t('current_mult') + ' x' + st.multiplier.toFixed(2) + '</div>'
    +   '<div class="pill"><i data-lucide="bomb"></i>' + st.total_bombs + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="mines-grid">' + cells.join('') + '</div>'
    +   '<div style="text-align:center;margin-top:22px">'
    +     (done ?
        ('<div style="font-size:26px;font-weight:900" class="' + (st.payout>0?'win':'lose') + '">'
          + (st.payout>0 ? ('🏆 ' + t('victory') + ' ' + money(st.payout,{sign:true})) : ('💥 ' + t('defeat')))
          + '</div>'
          + '<div class="modal-actions" style="justify-content:center;margin-top:20px">'
          +   '<button class="btn pri" onclick="startMines(' + st.bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
          +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
          + '</div>')
        :
        ('<button class="btn gold big" ' + (rev.size===0?'disabled':'') + ' onclick="minesCashout(' + gid + ')">'
          + '<i data-lucide="banknote"></i>' + t('cashout') + ' (x' + st.multiplier.toFixed(2) + ')'
          + '</button>'))
    +   '</div>'
    + '</div>';
  lucideRefresh();
}
let MINES_LAST = 0;
async function minesReveal(gid, cell){
  const now = performance.now();
  if(now - MINES_LAST < 120) return;
  MINES_LAST = now;
  try {
    const r = await api('/api/solo/mines/' + gid + '/reveal', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({cell: cell})
    });
    if(r.state.bombs_hit !== undefined){ SFX.bomb(); }
    else { SFX.gem(); }
    paintMines(r.id, r.state);
    if(r.state.phase === 'done' && r.state.payout === 0){
      setTimeout(function(){ SFX.lose(); }, 400);
    }
  } catch(e){ SFX.lose(); toast(e.message, 'err'); }
}
async function minesCashout(gid){
  SFX.gem();
  try {
    const r = await api('/api/solo/mines/' + gid + '/cashout', {method:'POST'});
    SFX.win(); await refreshBalance(); paintMines(r.id, r.state);
  } catch(e){ SFX.lose(); toast(e.message, 'err'); }
}

/* SOLO: Memory */
let MEM = {gid:null, tiles:0, sequence:[], phase:'awaiting', userSeq:[], bet:0, round:1, totalRounds:5, completed:0};
async function startMem(bet){
  try {
    const r = await api('/api/solo/memory/start', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: bet})
    });
    VIEW = 'mem'; clearPolls();
    MEM = {gid:r.id, tiles:r.state.tiles, sequence:r.state.sequence,
           phase:'showing', userSeq:[], bet:r.state.bet, round:1, totalRounds:5, completed:0};
    ME.balance -= bet; updateHeader('dn');
    paintMem(); playSequence();
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}
function paintMem(){
  const cols = MEM.tiles <= 4 ? 2 : 3;
  const cells = [];
  for(let i = 0; i < MEM.tiles; i++){
    let cls = 'mem-cell';
    if(MEM.phase === 'input' && MEM.userSeq.indexOf(i) !== -1) cls += ' pressed';
    if(MEM.phase === 'done') cls += ' done';
    cells.push('<button class="' + cls + '" id="mc-' + i + '" onclick="memClick(' + i + ')"></button>');
  }
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('memory') + 'Memory</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(MEM.bet) + '</div>'
    +   '<div class="pill ok">' + t('memory_round') + ' ' + MEM.round + '/' + MEM.totalRounds + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div style="text-align:center;font-weight:800;margin-bottom:22px;font-size:19px">'
    +     (MEM.phase === 'showing' ? t('memory_watch') : MEM.phase === 'input' ? t('memory_repeat') : '')
    +   '</div>'
    +   '<div class="mem-grid" style="grid-template-columns:repeat(' + cols + ',1fr)">' + cells.join('') + '</div>'
    +   '<div id="memRes" style="text-align:center;margin-top:22px"></div>'
    +   '<div class="modal-actions" style="justify-content:center;margin-top:20px">'
    +     '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}
function playSequence(){
  let i = 0;
  const go = function(){
    if(i >= MEM.sequence.length){ setTimeout(function(){ MEM.phase = 'input'; paintMem(); }, 420); return; }
    const el = document.getElementById('mc-'+MEM.sequence[i]);
    if(el) el.classList.add('lit');
    SFX.gem();
    setTimeout(function(){ if(el) el.classList.remove('lit'); i++; setTimeout(go, 200); }, 620);
  };
  setTimeout(go, 320);
}
function memClick(i){
  if(MEM.phase !== 'input' || MEM.userSeq.indexOf(i) !== -1) return;
  MEM.userSeq.push(i);
  const el = document.getElementById('mc-'+i); if(el) el.classList.add('pressed');
  if(MEM.userSeq.length >= MEM.sequence.length) submitMem();
}
async function submitMem(){
  try {
    const r = await api('/api/solo/memory/' + MEM.gid + '/submit', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({sequence: MEM.userSeq})
    });
    if(!r.correct){
      MEM.phase = 'done'; await refreshBalance(); SFX.lose(); paintMem();
      $('#memRes').innerHTML = ''
        + '<div class="lose" style="font-size:26px;font-weight:900">💀 ' + t('defeat') + '</div>'
        + '<div class="dim" style="margin-top:6px">' + t('memory_round') + ' ' + r.completed + '/5</div>'
        + '<div class="modal-actions" style="justify-content:center;margin-top:16px">'
        +   '<button class="btn pri" onclick="startMem(' + MEM.bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
        +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
        + '</div>';
      lucideRefresh(); return;
    }
    if(r.phase === 'won'){
      MEM.phase = 'done'; await refreshBalance(); SFX.win(); paintMem();
      $('#memRes').innerHTML = ''
        + '<div class="win" style="font-size:26px;font-weight:900">🏆 ' + t('victory') + ' ' + money(r.payout,{sign:true}) + '</div>'
        + '<div class="dim" style="margin-top:6px">' + t('memory_done') + '</div>'
        + '<div class="modal-actions" style="justify-content:center;margin-top:16px">'
        +   '<button class="btn pri" onclick="startMem(' + MEM.bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
        +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
        + '</div>';
      lucideRefresh(); return;
    }
    MEM.tiles = r.tiles; MEM.sequence = r.sequence; MEM.userSeq = [];
    MEM.round = r.round; MEM.completed = r.completed; MEM.phase = 'showing';
    paintMem(); playSequence();
  } catch(e){ SFX.lose(); toast(e.message, 'err'); }
}

/* SLOT */
let SLOT = {bet:100, spinning:false};
function startSlot(bet){
  VIEW = 'slot'; clearPolls();
  SLOT = {bet: bet || 100, spinning:false};
  paintSlot();
}
function paintSlot(){
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc"><span style="display:inline-flex;width:20px;height:20px">' + SLOT_SVG + '</span>' + t('slot_machine') + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="slot-frame">'
    +     '<div class="slot-reels">'
    +       '<div class="reel" id="r0">🍒</div>'
    +       '<div class="reel" id="r1">🍋</div>'
    +       '<div class="reel" id="r2">🔔</div>'
    +     '</div>'
    +     '<div class="slot-result" id="slotRes"></div>'
    +   '</div>'
    +   '<div class="bet-ctrl">'
    +     '<button onclick="slotBet(-100)"><i data-lucide="minus"></i></button>'
    +     '<div class="bv">'
    +       '<b><span id="slotBetVal">' + fmt(SLOT.bet) + '</span></b>'
    +       '<small>' + t('bet') + '</small>'
    +     '</div>'
    +     '<button onclick="slotBet(100)"><i data-lucide="plus"></i></button>'
    +   '</div>'
    +   '<div class="chips" style="justify-content:center">'
    +     [50,100,500,1000,2500,5000].map(function(v){
          return '<div class="chip" data-sfx="bet" onclick="setSlot(' + v + ')">' + fmt(v) + coinIcon() + '</div>';
        }).join('')
    +   '</div>'
    +   '<div style="text-align:center;margin-top:22px">'
    +     '<button class="btn gold big" id="spinBtn" onclick="slotSpin()"><i data-lucide="play"></i>' + t('spin') + '</button>'
    +   '</div>'
    +   '<div class="modal-actions" style="justify-content:center;margin-top:20px">'
    +     '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}
function slotBet(delta){
  SLOT.bet = Math.max(50, Math.min(5000, SLOT.bet + delta));
  document.getElementById('slotBetVal').textContent = fmt(SLOT.bet);
}
function setSlot(v){
  SLOT.bet = Math.max(50, Math.min(5000, v));
  document.getElementById('slotBetVal').textContent = fmt(SLOT.bet);
  SFX.selectBet();
}
async function slotSpin(){
  if(SLOT.spinning) return;
  SLOT.spinning = true;
  document.getElementById('spinBtn').disabled = true;
  document.getElementById('slotRes').textContent = '';
  document.getElementById('slotRes').className = 'slot-result';

  const stakeOnly = ME.balance - SLOT.bet;
  ME.balance = stakeOnly; updateHeader('dn');

  const reels = [0,1,2].map(function(i){ return document.getElementById('r'+i); });
  reels.forEach(function(r){ r.classList.add('spinning'); });
  SFX.loop('slotSpin', { vol: .7 });

  const syms = ['🍒','🍋','🔔','💎','7️⃣','🎰'];
  const intervals = reels.map(function(r, i){
    return setInterval(function(){
      r.textContent = syms[Math.floor(Math.random()*syms.length)];
    }, 70 + i*20);
  });

  try {
    const r = await api('/api/casino/slot/spin', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: SLOT.bet})
    });
    [900, 1150, 1400].forEach(function(delay, i){
      setTimeout(function(){
        clearInterval(intervals[i]);
        reels[i].classList.remove('spinning');
        reels[i].textContent = r.reels[i];
      }, delay);
    });
    setTimeout(async function(){
      SFX.stop('slotSpin');
      const res = document.getElementById('slotRes');
      // IMPORTANT: use innerHTML because money() returns HTML markup.
      if(r.multiplier >= 25){
        res.className = 'slot-result jack';
        res.innerHTML = '🎉 x' + r.multiplier + ' ' + money(r.payout,{sign:true});
        SFX.jackpot();
      } else if(r.multiplier >= 2){
        res.className = 'slot-result win';
        res.innerHTML = '🔥 x' + r.multiplier + ' ' + money(r.payout,{sign:true});
        SFX.slotWin();
      } else if(r.multiplier > 0){
        res.className = 'slot-result win';
        res.innerHTML = money(r.payout,{sign:true});
        SFX.slotWin();
      } else {
        res.className = 'slot-result lose';
        res.textContent = t('defeat');
        SFX.slotLose();
      }
      if(typeof r.balance === 'number'){ ME.balance = r.balance; updateHeader(r.balance > stakeOnly ? 'up' : 'dn'); }
      SLOT.spinning = false;
      document.getElementById('spinBtn').disabled = false;
    }, 1550);
  } catch(e){
    SFX.stop('slotSpin');
    intervals.forEach(clearInterval);
    reels.forEach(function(r){ r.classList.remove('spinning'); });
    const res = document.getElementById('slotRes');
    res.className = 'slot-result lose'; res.textContent = e.message;
    SLOT.spinning = false;
    document.getElementById('spinBtn').disabled = false;
    SFX.lose();
    await refreshBalance();
  }
}

/* SNAKE */
let SNAKE_LOOP = null;
async function startSnake(bet){
  try {
    const r = await api('/api/solo/snake/start', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: bet})
    });
    VIEW = 'snake'; clearPolls();
    ME.balance -= bet; updateHeader('dn');
    paintSnakeSetup(r.id, bet, r.config || {});
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}
function paintSnakeSetup(gid, bet, config){
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('snake') + t('snake') + '</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(bet) + '</div>'
    +   (config.label ? ('<div class="pill ok">' + config.label + '</div>') : '')
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="center" style="min-height:auto;padding:40px">'
    +     '<h2>' + t('snake') + '</h2>'
    +     '<p>' + t('snake_hint') + '</p>'
    +     '<p style="color:var(--txt-3);font-size:14px">' + t('snake_controls') + '</p>'
    +     '<button class="btn pri big" onclick=\'playSnake(' + gid + ',' + bet + ',' + JSON.stringify(config).replace(/'/g,"&#39;") + ')\'><i data-lucide="play"></i>' + t('snake_start') + '</button>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}
function playSnake(gid, bet, config){
  const W = 900, H = 560, CELL = 28;
  const COLS = Math.floor(W / CELL), ROWS = Math.floor(H / CELL);
  const baseSpeed = config.base_speed || 120;
  const speedStep = config.speed_step || 7;
  const wallCount = config.walls || 14;
  const bombEvery = config.bomb_every || 60;

  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('snake') + t('snake') + '</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(bet) + '</div>'
    +   (config.label ? ('<div class="pill ok">' + config.label + '</div>') : '')
    + '</div>'
    + '<div class="match-body" style="padding:0">'
    +   '<div class="game-canvas-wrap">'
    +     '<div class="game-hud">'
    +       '<span>' + t('snake_score') + ': <span class="score" id="snakeScore">0</span></span>'
    +       '<span>' + t('snake_time') + ': <span class="timer" id="snakeTime">30</span>s</span>'
    +     '</div>'
    +     '<canvas id="snakeCv" class="game-canvas" width="' + W + '" height="' + H + '"></canvas>'
    +     '<div class="game-overlay" id="snakeEnd" style="display:none"></div>'
    +   '</div>'
    +   '<div class="mobile-dpad">'
    +     '<div class="col">'
    +       '<button onclick="snakeDir(\'up\')"><i data-lucide="chevron-up"></i></button>'
    +       '<div class="row">'
    +         '<button onclick="snakeDir(\'left\')"><i data-lucide="chevron-left"></i></button>'
    +         '<button onclick="snakeDir(\'down\')"><i data-lucide="chevron-down"></i></button>'
    +         '<button onclick="snakeDir(\'right\')"><i data-lucide="chevron-right"></i></button>'
    +       '</div>'
    +     '</div>'
    +   '</div>'
    + '</div>';
  lucideRefresh();

  const cv = document.getElementById('snakeCv');
  const ctx = cv.getContext('2d');
  let snake = [{x: 12, y: 12}, {x: 11, y: 12}, {x: 10, y: 12}];
  let dir = {x: 1, y: 0}, nextDir = {x: 1, y: 0};
  let walls = [], bombs = [], particles = [];
  let food = null;
  let score = 0, timeLeft = 30, alive = true;
  let speed = baseSpeed;

  function rnd(a,b){ return Math.floor(Math.random()*(b-a+1))+a; }
  function hit(x,y){
    return snake.some(function(s){ return s.x===x && s.y===y; })
        || walls.some(function(w){ return w.x===x && w.y===y; })
        || bombs.some(function(b){ return b.x===x && b.y===y; });
  }
  function spawnFood(){ let p; do{p={x:rnd(1,COLS-2),y:rnd(1,ROWS-2)};}while(hit(p.x,p.y)); return p; }
  function spawnWall(){ let p; do{p={x:rnd(2,COLS-3),y:rnd(2,ROWS-3)};}while(hit(p.x,p.y)); return p; }
  function spawnBomb(){ let p; do{p={x:rnd(1,COLS-2),y:rnd(1,ROWS-2)};}while(hit(p.x,p.y)); return p; }

  for(let i=0;i<wallCount;i++) walls.push(spawnWall());
  food = spawnFood();

  window.snakeDir = function(d){
    if(d === 'up' && dir.y !== 1) nextDir = {x:0,y:-1};
    else if(d === 'down' && dir.y !== -1) nextDir = {x:0,y:1};
    else if(d === 'left' && dir.x !== 1) nextDir = {x:-1,y:0};
    else if(d === 'right' && dir.x !== -1) nextDir = {x:1,y:0};
  };

  const keyHandler = function(e){
    const k = e.key;
    if(k === 'ArrowUp' || k === 'w' || k === 'W') snakeDir('up');
    else if(k === 'ArrowDown' || k === 's' || k === 'S') snakeDir('down');
    else if(k === 'ArrowLeft' || k === 'a' || k === 'A') snakeDir('left');
    else if(k === 'ArrowRight' || k === 'd' || k === 'D') snakeDir('right');
    else return;
    e.preventDefault();
  };
  document.addEventListener('keydown', keyHandler);

  let touchStart = null;
  const tsh = function(e){ const t = e.touches[0]; touchStart = {x:t.clientX, y:t.clientY}; };
  const teh = function(e){
    if(!touchStart) return;
    const t = e.changedTouches[0];
    const dx = t.clientX - touchStart.x, dy = t.clientY - touchStart.y;
    if(Math.abs(dx) > Math.abs(dy)){ if(dx > 24) snakeDir('right'); else if(dx < -24) snakeDir('left'); }
    else { if(dy > 24) snakeDir('down'); else if(dy < -24) snakeDir('up'); }
    touchStart = null;
  };
  cv.addEventListener('touchstart', tsh, {passive:true});
  cv.addEventListener('touchend', teh, {passive:true});

  pushTimer(setInterval(function(){
    timeLeft--;
    const el = document.getElementById('snakeTime');
    if(el) el.textContent = timeLeft;
    if(timeLeft <= 0) finish();
  }, 1000));

  function loop(){
    if(!alive) return;
    dir = nextDir;
    const head = {x: snake[0].x, y: snake[0].y};
    head.x += dir.x; head.y += dir.y;
    if(head.x < 0 || head.x >= COLS || head.y < 0 || head.y >= ROWS){ SFX.bomb(); finish(); return; }
    if(snake.some(function(s){ return s.x === head.x && s.y === head.y; })){ SFX.lose(); finish(); return; }
    if(walls.some(function(w){ return w.x === head.x && w.y === head.y; })){ SFX.bomb(); finish(); return; }
    if(bombs.some(function(b){ return b.x === head.x && b.y === head.y; })){ SFX.bomb(); finish(); return; }
    snake.unshift(head);
    if(head.x === food.x && head.y === food.y){
      score += 10; SFX.gem();
      document.getElementById('snakeScore').textContent = score;
      for(let k=0;k<8;k++) particles.push({
        x: head.x*CELL+CELL/2, y: head.y*CELL+CELL/2,
        vx: (Math.random()-.5)*5, vy: (Math.random()-.5)*5, life: .6, color: '#3ecf8e'
      });
      food = spawnFood();
      if(score % bombEvery === 0 && bombs.length < 10) bombs.push(spawnBomb());
      if(score % 30 === 0 && speed > 60) speed -= speedStep;
      if(score % 50 === 0) walls.push(spawnWall());
    } else snake.pop();
    draw();
    SNAKE_LOOP = setTimeout(loop, speed);
  }

  function draw(){
    ctx.fillStyle = '#0a0d12'; ctx.fillRect(0,0,W,H);
    ctx.strokeStyle = 'rgba(120,140,200,.05)'; ctx.lineWidth = 1;
    for(let i = 0; i <= COLS; i++){ ctx.beginPath(); ctx.moveTo(i*CELL,0); ctx.lineTo(i*CELL,H); ctx.stroke(); }
    for(let i = 0; i <= ROWS; i++){ ctx.beginPath(); ctx.moveTo(0,i*CELL); ctx.lineTo(W,i*CELL); ctx.stroke(); }
    for(const w of walls){ ctx.fillStyle = '#3a3f4a'; ctx.fillRect(w.x*CELL+2, w.y*CELL+2, CELL-4, CELL-4); }
    for(const b of bombs){
      ctx.fillStyle = '#dc2626';
      ctx.beginPath(); ctx.arc(b.x*CELL+CELL/2, b.y*CELL+CELL/2, CELL/2-3, 0, 7); ctx.fill();
      ctx.fillStyle = '#fff';
      ctx.beginPath(); ctx.arc(b.x*CELL+CELL/2-2, b.y*CELL+CELL/2-3, 2, 0, 7); ctx.fill();
    }
    ctx.font = (CELL-4)+'px serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('💎', food.x*CELL+CELL/2, food.y*CELL+CELL/2);
    snake.forEach(function(s, i){
      const tt = i / snake.length;
      const g = ctx.createLinearGradient(s.x*CELL, s.y*CELL, (s.x+1)*CELL, (s.y+1)*CELL);
      if(i === 0){ g.addColorStop(0,'#7dffcb'); g.addColorStop(1,'#3ecf8e'); }
      else {
        g.addColorStop(0, 'rgba(62,' + Math.floor(180 - tt*40) + ',' + Math.floor(142 - tt*30) + ',1)');
        g.addColorStop(1, 'rgba(30,' + Math.floor(140 - tt*40) + ',' + Math.floor(100 - tt*30) + ',1)');
      }
      ctx.fillStyle = g;
      ctx.fillRect(s.x*CELL+2, s.y*CELL+2, CELL-4, CELL-4);
      if(i === 0){
        ctx.fillStyle = '#0a0d12';
        ctx.fillRect(s.x*CELL+CELL/2 - 5, s.y*CELL+CELL/2 - 2, 4, 4);
        ctx.fillRect(s.x*CELL+CELL/2 + 1, s.y*CELL+CELL/2 - 2, 4, 4);
      }
    });
    for(let i = particles.length - 1; i >= 0; i--){
      const p = particles[i];
      p.x += p.vx; p.y += p.vy; p.vy += 0.15; p.life -= 0.016;
      if(p.life <= 0){ particles.splice(i,1); continue; }
      ctx.globalAlpha = Math.max(0, p.life * 1.8);
      ctx.fillStyle = p.color;
      ctx.beginPath(); ctx.arc(p.x, p.y, 3, 0, 7); ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  async function finish(){
    if(!alive) return;
    alive = false;
    if(SNAKE_LOOP) clearTimeout(SNAKE_LOOP);
    document.removeEventListener('keydown', keyHandler);
    cv.removeEventListener('touchstart', tsh);
    cv.removeEventListener('touchend', teh);
    clearGameTimers();
    const overlay = document.getElementById('snakeEnd');
    overlay.style.display = 'grid';
    overlay.innerHTML = '<div><h2>' + t('snake_over') + '</h2><div class="final" style="color:var(--accent-2)">' + t('snake_score') + ': ' + score + '</div><div class="spinner" style="margin:0 auto"></div></div>';
    try {
      const r = await api('/api/solo/snake/' + gid + '/finish', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({score: score})
      });
      ME.balance = r.balance; updateHeader('up');
      const won = r.payout > bet;
      if(won) SFX.win(); else if(r.payout > 0) SFX.gem(); else SFX.lose();
      overlay.innerHTML = '<div>'
        + '<h2 class="' + (won?'win':'lose') + '">' + (won ? '🏆 ' + t('victory') : '💀 ' + t('defeat')) + '</h2>'
        + '<div class="final">' + t('snake_score') + ': ' + score + '</div>'
        + '<div class="final" style="font-size:26px" class="' + (won?'win':'lose') + '">' + money(r.payout,{sign:true}) + '</div>'
        + '<div class="modal-actions" style="justify-content:center">'
        +   '<button class="btn pri" onclick="startSnake(' + bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
        +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
        + '</div>'
        + '</div>';
      lucideRefresh();
    } catch(e){
      overlay.innerHTML = '<div><h2>' + t('error_generic') + '</h2><button class="btn" onclick="location.href=\'/\'">' + t('back_home') + '</button></div>';
    }
  }

  draw();
  SNAKE_LOOP = setTimeout(loop, 500);
}

/* AIM RUSH */
let AIM_RAF = null, AIM_TIMERS = [];
async function startAim(bet){
  try {
    const r = await api('/api/solo/aimrush/start', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({bet: bet})
    });
    VIEW = 'aim'; clearPolls();
    ME.balance -= bet; updateHeader('dn');
    paintAimSetup(r.id, bet);
  } catch(e){ SFX.lose(); toast(e.message||t('error_generic'), 'err'); }
}
function paintAimSetup(gid, bet){
  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('aimrush') + t('aim') + '</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(bet) + '</div>'
    + '</div>'
    + '<div class="match-body">'
    +   '<div class="center" style="min-height:auto;padding:40px">'
    +     '<h2>' + t('aim') + '</h2>'
    +     '<p>' + t('aim_hint') + '</p>'
    +     '<button class="btn pri big" onclick="playAim(' + gid + ',' + bet + ')"><i data-lucide="play"></i>' + t('aim_start') + '</button>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}
function playAim(gid, bet){
  const W = 900, H = 560;
  const cfgMap = {
    100:  {sizeBase: 30, speedBase: 110, spawnMs: 380, lifetime: 2.6, name: 'Normal'},
    200:  {sizeBase: 26, speedBase: 140, spawnMs: 340, lifetime: 2.2, name: 'Hard'},
    300:  {sizeBase: 22, speedBase: 175, spawnMs: 300, lifetime: 1.9, name: 'Harder'},
    400:  {sizeBase: 20, speedBase: 205, spawnMs: 270, lifetime: 1.7, name: 'Expert'},
    500:  {sizeBase: 18, speedBase: 235, spawnMs: 240, lifetime: 1.5, name: 'Master'},
    1000: {sizeBase: 16, speedBase: 280, spawnMs: 200, lifetime: 1.3, name: 'Insane'},
  };
  const cfg = cfgMap[bet] || {sizeBase: 26, speedBase: 140, spawnMs: 340, lifetime: 2.2, name: 'Hard'};

  document.getElementById('root').innerHTML = ''
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon('aimrush') + t('aim') + ' · ' + cfg.name + '</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(bet) + '</div>'
    + '</div>'
    + '<div class="match-body" style="padding:0">'
    +   '<div class="game-canvas-wrap">'
    +     '<div class="game-hud">'
    +       '<span>' + t('aim_score') + ': <span class="score" id="aimScore">0</span></span>'
    +       '<span>' + t('aim_time') + ': <span class="timer" id="aimTime">25</span>s</span>'
    +     '</div>'
    +     '<canvas id="aimCv" class="game-canvas" width="' + W + '" height="' + H + '"></canvas>'
    +     '<div class="game-overlay" id="aimEnd" style="display:none"></div>'
    +   '</div>'
    + '</div>';
  lucideRefresh();

  const cv = document.getElementById('aimCv');
  const ctx = cv.getContext('2d');
  let targets = [], particles = [];
  let score = 0, timeLeft = 25, alive = true;
  let diffScale = 1.0, speedScale = 1.0;

  function spawnTarget(){
    const r = Math.random();
    let type = 'normal';
    if(r > 0.70) type = 'trap';
    else if(r > 0.55) type = 'bonus';
    const size = (type === 'trap' ? cfg.sizeBase * 0.9 : (type === 'bonus' ? cfg.sizeBase * 0.75 : cfg.sizeBase)) * diffScale;
    const speed = cfg.speedBase * speedScale;
    const ang = Math.random() * Math.PI * 2;
    targets.push({
      x: Math.random()*(W - size*2) + size,
      y: Math.random()*(H - size*2) + size,
      vx: Math.cos(ang) * speed, vy: Math.sin(ang) * speed,
      size: size, type: type,
      ttl: cfg.lifetime * (type === 'bonus' ? 0.7 : 1.0),
      born: performance.now(),
    });
  }

  const clickHandler = function(e){
    const rect = cv.getBoundingClientRect();
    const sx = (e.clientX - rect.left) * (W / rect.width);
    const sy = (e.clientY - rect.top) * (H / rect.height);
    for(let i = targets.length - 1; i >= 0; i--){
      const tg = targets[i];
      const d = Math.hypot(tg.x - sx, tg.y - sy);
      if(d <= tg.size){
        if(tg.type === 'trap'){
          score = Math.max(0, score - 25); SFX.lose();
          for(let k=0;k<12;k++) particles.push({x:tg.x,y:tg.y,vx:(Math.random()-.5)*7,vy:(Math.random()-.5)*7,life:.6,color:'#ff5a6c'});
        } else if(tg.type === 'bonus'){
          score += 35; SFX.win();
          for(let k=0;k<14;k++) particles.push({x:tg.x,y:tg.y,vx:(Math.random()-.5)*7,vy:(Math.random()-.5)*7,life:.7,color:'#e0b050'});
        } else {
          score += 10; SFX.gem();
          for(let k=0;k<8;k++) particles.push({x:tg.x,y:tg.y,vx:(Math.random()-.5)*5,vy:(Math.random()-.5)*5,life:.55,color:'#3ecf8e'});
        }
        document.getElementById('aimScore').textContent = score;
        targets.splice(i, 1); break;
      }
    }
  };
  cv.addEventListener('click', clickHandler);

  let lastT = performance.now();
  function draw(now){
    if(!alive) return;
    const dt = Math.min((now - lastT) / 1000, 0.05);
    lastT = now;
    ctx.fillStyle = '#0a0d12'; ctx.fillRect(0,0,W,H);
    const grd = ctx.createRadialGradient(W/2,H/2,80, W/2,H/2, Math.max(W,H));
    grd.addColorStop(0, 'rgba(30,40,80,.22)');
    grd.addColorStop(1, 'rgba(0,0,0,.6)');
    ctx.fillStyle = grd; ctx.fillRect(0,0,W,H);

    for(let i = targets.length - 1; i >= 0; i--){
      const tg = targets[i];
      tg.x += tg.vx * dt; tg.y += tg.vy * dt;
      if(tg.x < tg.size || tg.x > W - tg.size){ tg.vx *= -1; tg.x = Math.max(tg.size, Math.min(W-tg.size, tg.x)); }
      if(tg.y < tg.size || tg.y > H - tg.size){ tg.vy *= -1; tg.y = Math.max(tg.size, Math.min(H-tg.size, tg.y)); }
      const age = (now - tg.born) / 1000;
      if(age > tg.ttl){
        if(tg.type === 'normal'){ score = Math.max(0, score - 5); document.getElementById('aimScore').textContent = score; }
        targets.splice(i,1); continue;
      }
      const fade = age > tg.ttl - 0.5 ? 1 - (age - (tg.ttl-0.5))/0.5 : 1;
      ctx.globalAlpha = Math.max(0.15, fade);
      if(tg.type === 'trap'){
        ctx.fillStyle = '#dc2626';
        ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.size, 0, 7); ctx.fill();
        ctx.strokeStyle = '#fff'; ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(tg.x - tg.size*0.4, tg.y - tg.size*0.4);
        ctx.lineTo(tg.x + tg.size*0.4, tg.y + tg.size*0.4);
        ctx.moveTo(tg.x + tg.size*0.4, tg.y - tg.size*0.4);
        ctx.lineTo(tg.x - tg.size*0.4, tg.y + tg.size*0.4);
        ctx.stroke();
      } else if(tg.type === 'bonus'){
        ctx.fillStyle = '#e0b050';
        ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.size, 0, 7); ctx.fill();
        ctx.fillStyle = '#2a1d00'; ctx.font = 'bold ' + (tg.size*0.9) + 'px sans-serif';
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText('★', tg.x, tg.y);
      } else {
        const gr2 = ctx.createRadialGradient(tg.x - tg.size/3, tg.y - tg.size/3, 4, tg.x, tg.y, tg.size);
        gr2.addColorStop(0, '#7dffcb'); gr2.addColorStop(1, '#1a9e6b');
        ctx.fillStyle = gr2;
        ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.size, 0, 7); ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(tg.x, tg.y, tg.size*0.4, 0, 7); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    for(let i = particles.length - 1; i >= 0; i--){
      const p = particles[i];
      p.x += p.vx; p.y += p.vy; p.vy += 0.15; p.life -= dt;
      if(p.life <= 0){ particles.splice(i,1); continue; }
      ctx.globalAlpha = Math.max(0, p.life * 2);
      ctx.fillStyle = p.color;
      ctx.beginPath(); ctx.arc(p.x, p.y, 3, 0, 7); ctx.fill();
    }
    ctx.globalAlpha = 1;
    AIM_RAF = requestAnimationFrame(draw);
  }
  AIM_RAF = requestAnimationFrame(draw);

  AIM_TIMERS.push(setInterval(function(){ if(alive && targets.length < 4) spawnTarget(); if(alive && targets.length < 2) spawnTarget(); }, cfg.spawnMs));
  AIM_TIMERS.push(setInterval(function(){ diffScale = Math.max(0.5, diffScale - 0.05); }, 2200));
  AIM_TIMERS.push(setInterval(function(){ speedScale = Math.min(1.7, speedScale + 0.07); }, 2200));
  AIM_TIMERS.push(setInterval(function(){
    timeLeft--;
    const el = document.getElementById('aimTime'); if(el) el.textContent = timeLeft;
    if(timeLeft <= 0) finish();
  }, 1000));

  async function finish(){
    if(!alive) return;
    alive = false;
    if(AIM_RAF) cancelAnimationFrame(AIM_RAF);
    AIM_TIMERS.forEach(clearInterval); AIM_TIMERS = [];
    cv.removeEventListener('click', clickHandler);
    const overlay = document.getElementById('aimEnd');
    overlay.style.display = 'grid';
    overlay.innerHTML = '<div><h2>' + t('aim_over') + '</h2><div class="final" style="color:var(--accent-2)">' + t('aim_score') + ': ' + score + '</div><div class="spinner" style="margin:0 auto"></div></div>';
    try {
      const r = await api('/api/solo/aimrush/' + gid + '/finish', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({score: score})
      });
      ME.balance = r.balance; updateHeader('up');
      const won = r.payout > bet;
      if(won) SFX.win(); else if(r.payout > 0) SFX.gem(); else SFX.lose();
      overlay.innerHTML = '<div>'
        + '<h2 class="' + (won?'win':'lose') + '">' + (won ? '🏆 ' + t('victory') : '💀 ' + t('defeat')) + '</h2>'
        + '<div class="final">' + t('aim_score') + ': ' + score + '</div>'
        + '<div class="final" style="font-size:26px" class="' + (won?'win':'lose') + '">' + money(r.payout,{sign:true}) + '</div>'
        + '<div class="modal-actions" style="justify-content:center">'
        +   '<button class="btn pri" onclick="startAim(' + bet + ')"><i data-lucide="rotate-ccw"></i>' + t('play_again') + '</button>'
        +   '<button class="btn" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
        + '</div>'
        + '</div>';
      lucideRefresh();
    } catch(e){
      overlay.innerHTML = '<div><h2>' + t('error_generic') + '</h2><button class="btn" onclick="location.href=\'/\'">' + t('back_home') + '</button></div>';
    }
  }
}

/* ============================================================
   LOBBY
   ============================================================ */
async function renderLobby(code){
  VIEW = 'lobby:'+code; clearPolls(); closeAllPanels();
  document.getElementById('root').innerHTML = '<div class="center"><div class="spinner"></div><p>' + t('loading') + '</p></div>';
  try {
    const lob = await api('/api/lobby/'+code);
    paintLobby(code, lob);
  } catch(e){
    document.getElementById('root').innerHTML = ''
      + '<div class="center"><h2>' + t('lobby_not_found') + '</h2>'
      + '<button class="btn pri" onclick="location.href=\'/\'">' + t('back_home') + '</button></div>';
    lucideRefresh(); return;
  }
  LOBBY_POLL = setInterval(async function(){
    try {
      const lob = await api('/api/lobby/'+code);
      if(lob.status === 'playing' && lob.current_match_id){
        clearPolls(); renderMatch(lob.current_match_id); return;
      }
      paintLobby(code, lob);
    } catch(e){}
  }, 2200);
}

function paintLobby(code, lob){
  const me = ME.user_id;
  const isHost = lob.host_id === me;
  const players = lob.players || [];
  const playerIds = players.map(function(p){ return p.user_id; });
  if(playerIds.indexOf(me) === -1){ autoJoin(code, lob); return; }
  const invUrl = location.origin + '/lobby/' + code;
  const slotHtml = function(p){
    if(!p) return '<div class="slot empty"><div class="av"></div><div class="nm">' + t('empty') + '</div></div>';
    const isMe = p.user_id === me;
    return ''
      + '<div class="slot filled ' + (isMe?'me':'') + '">'
      +   '<div class="av" style="background-image:url(\'' + esc(p.avatar||'') + '\')"></div>'
      +   '<div class="nm">' + esc(p.name||('User '+p.user_id)) + (isMe?(' · '+t('you')):'') + '</div>'
      +   '<div class="rl">' + (p.user_id===lob.host_id ? t('host') : t('guest')) + '</div>'
      + '</div>';
  };
  const gamesHtml = (lob.available_games || []).map(function(g){
    const sel = lob.game === g.id;
    return ''
      + '<div class="gcard" style="padding:20px" onclick="' + (isHost?'selectGame':'') + '(\'' + code + '\',\'' + g.id + '\')">'
      +   '<div class="gicon ' + g.id + '">' + gameIcon(g.id) + '</div>'
      +   '<h3 style="font-size:16px">' + esc(LANG==='ar'?g.name_ar:g.name_en) + '</h3>'
      +   '<p class="gdesc" style="font-size:13px;min-height:0">' + esc(LANG==='ar'?g.desc_ar:g.desc_en) + '</p>'
      +   (sel ? '<div style="text-align:center;color:var(--accent);font-weight:800;font-size:15px">✓</div>' : '')
      + '</div>';
  }).join('');
  const hist = (lob.round_history || []);
  const histHTML = hist.length ?
    ('<div class="lobby-history">'
      + hist.slice().reverse().map(function(h){
          return '<div class="hist-row"><span>' + esc(h.game) + '</span><span class="dim">' + esc(h.winner_name||'—') + '</span></div>';
        }).join('')
      + '</div>')
    : '';

  document.getElementById('root').innerHTML = ''
    + '<div class="match-body" style="max-width:900px;margin-inline:auto">'
    +   '<div style="text-align:center">'
    +     '<div class="pill" style="margin-bottom:8px"><i data-lucide="users"></i>Lobby · ' + players.length + '/' + (lob.max_players||2) + ' · ' + t('rounds') + ': ' + (lob.round_count||0) + '</div>'
    +     '<div class="lobby-code">' + code + '</div>'
    +     '<div class="dim-2" style="font-size:14px">' + t('share_hint') + '</div>'
    +   '</div>'
    +   '<div class="share-row">'
    +     '<input value="' + esc(invUrl) + '" readonly onclick="this.select()"/>'
    +     '<button class="btn" onclick="copyInvite(\'' + esc(invUrl) + '\')"><i data-lucide="copy"></i>' + t('copy') + '</button>'
    +   '</div>'
    +   '<div class="lobby-players">'
    +     slotHtml(players[0])
    +     '<div class="vs-tag">VS</div>'
    +     slotHtml(players[1])
    +   '</div>'
    +   '<div class="pills">'
    +     '<div class="pill">' + t('bet') + ' ' + money(lob.stake) + '</div>'
    +     '<div class="pill ok">' + t('prize') + ' ' + money(Math.floor(lob.stake*2*(1-(CATALOG.fee_percent||5)/100))) + '</div>'
    +   '</div>'
    +   (players.length >= 2 ?
        ('<div style="text-align:center;font-weight:800;margin:24px 0 16px;font-size:18px">' + t('choose_game') + '</div>'
          + '<div class="grid-2" style="gap:16px">' + gamesHtml + '</div>'
          + (isHost ?
              ('<div style="text-align:center;margin-top:22px">'
                + '<button class="btn ok big" ' + (lob.game?'':'disabled') + ' onclick="startLobby(\'' + code + '\')">'
                + '<i data-lucide="play"></i>' + (lob.game ? t('start_match') : t('choose_game'))
                + '</button></div>')
            : ('<div class="dim-2" style="text-align:center;margin-top:18px;font-size:15px">' + t('waiting_host') + '</div>')))
        :
        ('<div class="dim-2" style="text-align:center;margin-top:22px;padding:16px;font-size:16px">' + t('waiting_opponent') + '</div>'))
    +   histHTML
    +   '<div class="modal-actions" style="justify-content:center;margin-top:24px">'
    +     '<button class="btn dg" onclick="leaveLobby(\'' + code + '\')"><i data-lucide="log-out"></i>' + t('leave_lobby') + '</button>'
    +   '</div>'
    + '</div>';
  lucideRefresh();
}

async function autoJoin(code, lob){
  if(!ME) return;
  if(lob.status === 'playing'){ location.href = '/'; return; }
  try {
    await api('/api/lobby/'+code+'/join', {method:'POST'});
    renderLobby(code);
  } catch(e){
    document.getElementById('root').innerHTML = ''
      + '<div class="center"><h2>' + esc(e.message) + '</h2>'
      + '<button class="btn" onclick="location.href=\'/\'">' + t('back_home') + '</button></div>';
    lucideRefresh();
  }
}

function copyInvite(url){
  navigator.clipboard.writeText(url).then(function(){ toast(t('copied'), 'ok', 1400); });
}
async function selectGame(code, game){
  try {
    await api('/api/lobby/'+code+'/select', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({game: game})
    });
    const lob = await api('/api/lobby/'+code);
    paintLobby(code, lob);
  } catch(e){ SFX.lose(); toast(e.message, 'err'); }
}
async function startLobby(code){
  try {
    const r = await api('/api/lobby/'+code+'/start', {method:'POST'});
    clearPolls(); renderMatch(r.match_id);
  } catch(e){ SFX.lose(); toast(e.message, 'err'); }
}
async function leaveLobby(code){
  if(!confirm(t('leave_confirm'))) return;
  try { await api('/api/lobby/'+code+'/leave', {method:'POST'}); } catch(e){}
  location.href = '/';
}

/* ============================================================
   MATCH — polling stops on terminal state
   ============================================================ */
async function renderMatch(mid){
  VIEW = 'match:'+mid; clearPolls(); closeAllPanels();
  document.getElementById('root').innerHTML = '<div class="center"><div class="spinner"></div></div>';
  let lastHash = '';
  let stopped = false;
  const stop = function(){
    stopped = true;
    if(MATCH_POLL){ clearInterval(MATCH_POLL); MATCH_POLL = null; }
  };
  const paint = async function(){
    if(stopped) return;
    try {
      const r = await api('/api/match/'+mid);
      const hash = JSON.stringify({s:r.match.status, w:r.match.winner_id, st:r.state});
      if(hash === lastHash) return;
      lastHash = hash;
      paintMatch(mid, r);

      const isFinal = r.match.status === 'settled' || r.match.status === 'cancelled';
      if(isFinal){
        stop();
        await refreshBalance();
        const won = r.match.winner_id === ME.user_id;
        if(r.match.status === 'settled'){
          if(won) SFX.win(); else SFX.lose();
        }
      }
    } catch(e){}
  };
  await paint();
  if(!stopped) MATCH_POLL = setInterval(paint, 1600);
}

function paintMatch(mid, r){
  const m = r.match, st = r.state;
  const me = ME.user_id;
  const players = m.players || [];
  const mePlayer = players.find(function(p){ return p.id === me; }) || {id:me, name:t('you'), avatar:null};
  const others = players.filter(function(p){ return p.id !== me; });

  let body = '';
  if(m.status === 'settled'){
    const won = m.winner_id === me;
    body = ''
      + '<div class="center" style="min-height:auto">'
      +   '<h2 style="font-size:42px;font-weight:900" class="' + (won?'win':'lose') + '">' + (won ? '🏆 ' + t('victory') : '💀 ' + t('defeat')) + '</h2>'
      +   '<div style="font-size:34px;font-weight:900;margin-top:10px" class="' + (won?'win':'lose') + '">'
      +     (won ? money(m.prize,{sign:true}) : money(-m.stake))
      +   '</div>'
      +   '<div class="modal-actions" style="justify-content:center;margin-top:26px;max-width:520px">'
      +     (m.lobby_code ? '<button class="btn pri big" onclick="returnToLobby(\'' + esc(m.lobby_code) + '\')"><i data-lucide="users-round"></i>' + t('return_to_lobby') + '</button>' : '')
      +     '<button class="btn big" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
      +   '</div>'
      + '</div>';
  } else if(m.status === 'cancelled'){
    body = ''
      + '<div class="center" style="min-height:auto">'
      +   '<h2>' + t('refund') + '</h2>'
      +   '<div class="modal-actions" style="justify-content:center;margin-top:22px;max-width:520px">'
      +     (m.lobby_code ? '<button class="btn pri big" onclick="returnToLobby(\'' + esc(m.lobby_code) + '\')"><i data-lucide="users-round"></i>' + t('return_to_lobby') + '</button>' : '')
      +     '<button class="btn big" onclick="location.href=\'/\'"><i data-lucide="home"></i>' + t('back_home') + '</button>'
      +   '</div>'
      + '</div>';
  } else if(m.status === 'active'){
    if(m.game === 'xo') body = renderXO(mid, m, st, me);
    else body = '<div class="center"><div class="dim">…</div></div>';
  }

  document.getElementById('root').innerHTML = ''
    + '<div class="match-head">'
    +   '<div class="pcard-mini me">'
    +     '<div class="av" style="background-image:url(\'' + esc(mePlayer.avatar||'') + '\')"></div>'
    +     '<div><div class="nm">' + esc(mePlayer.name||t('you')) + '</div><div class="sc">' + t('you') + '</div></div>'
    +   '</div>'
    +   '<div class="vs-tag">VS</div>'
    +   '<div class="pcard-mini">'
    +     '<div class="av" style="background-image:url(\'' + esc((others[0]||{}).avatar||'') + '\')"></div>'
    +     '<div><div class="nm">' + esc((others[0]||{}).name||'—') + (others.length>1?' +'+(others.length-1):'') + '</div><div class="sc">' + t('their_turn') + '</div></div>'
    +   '</div>'
    + '</div>'
    + '<div class="pills">'
    +   '<div class="pill acc">' + gameIcon(m.game) + esc(m.game) + '</div>'
    +   '<div class="pill">' + t('bet') + ' ' + money(m.stake) + '</div>'
    +   '<div class="pill ok">' + t('prize') + ' ' + money(m.prize) + '</div>'
    + '</div>'
    + '<div class="match-body">' + body + '</div>';
  lucideRefresh();
}

function returnToLobby(code){
  clearPolls();
  history.pushState({}, '', '/lobby/'+code);
  renderLobby(code);
}

/* ============================================================
   XO
   ============================================================ */
function renderXO(mid, m, st, me){
  const board = st.board || [null,null,null,null,null,null,null,null,null];
  const myMark = st.marks[String(me)];
  const isMyTurn = st.turn === me;
  const done = st.phase === 'done';
  const winner = st.winner;
  const winningLine = st.winning_line || [];

  const cells = board.map(function(val, i){
    let cls = 'xo-cell';
    if(val) cls += ' taken ' + val;
    if(winningLine.indexOf(i) !== -1) cls += ' win';
    if(done) cls += ' done';
    return '<div class="' + cls + '" data-cell="' + i + '" onclick="xoCellClick(' + mid + ',' + i + ')">' + (val || '') + '</div>';
  }).join('');

  let status = '';
  if(done){
    if(winner === me) status = '<div class="win" style="font-size:28px;font-weight:900">🏆 ' + t('xo_win') + '</div>';
    else if(winner) status = '<div class="lose" style="font-size:28px;font-weight:900">💀 ' + t('defeat') + '</div>';
    else status = '<div class="dim" style="font-size:28px;font-weight:900">🤝 ' + t('xo_draw') + '</div>';
  } else {
    status = isMyTurn
      ? '<div class="pill acc">' + t('xo_your_turn') + ' · ' + myMark + '</div>'
      : '<div class="pill">' + t('xo_wait') + '</div>';
  }

  return ''
    + '<div class="pills">'
    +   '<div class="pill acc"><i data-lucide="hash"></i>' + t('xo') + '</div>'
    +   '<div class="pill">' + t('you') + ': <b style="color:var(--accent-2);font-size:18px">' + myMark + '</b></div>'
    + '</div>'
    + '<div class="xo-board">' + cells + '</div>'
    + '<div style="text-align:center;margin-top:18px">' + status + '</div>';
}

let XO_LAST = 0;
async function xoCellClick(mid, cell){
  const now = performance.now();
  if(now - XO_LAST < 200) return;
  XO_LAST = now;
  const el = document.querySelector('.xo-cell[data-cell="' + cell + '"]');
  if(!el) return;
  if(el.classList.contains('taken') || el.classList.contains('done')) return;
  el.style.pointerEvents = 'none';
  try {
    await api('/api/match/' + mid + '/xo/move', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({cell: cell})
    });
  } catch(e){
    el.style.pointerEvents = '';
    SFX.lose(); toast(e.message, 'err');
  }
}

/* Kickoff */
window.addEventListener('popstate', function(){ route(); });
applyI18n();
boot();
</script>
</body>
</html>
"""