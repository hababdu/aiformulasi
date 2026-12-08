(() => {
"use strict";
const tg = window.Telegram && Telegram.WebApp;
const $app = document.getElementById("app"), $tabs = document.getElementById("tabs"), $toast = document.getElementById("toast");
let ME = null, token = 0, mainHandler = null, toastTimer = 0;

/* ---------- yordamchilar ---------- */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "–" : Number.isInteger(n) ? String(n) : (Math.round(n * 10) / 10).toFixed(1));
const bar = (a, b) => { const p = b ? Math.round((100 * a) / b) : 0; return `<div class="bar"><i style="width:0" data-w="${p}"></i></div>`; };
const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);
const haptic = (k = "light") => { try { tg.HapticFeedback.impactOccurred(k); } catch (_) {} };
const notify = (k) => { try { tg.HapticFeedback.notificationOccurred(k); } catch (_) {} };
const alertBox = (m) => (tg && tg.showAlert ? tg.showAlert(m) : alert(m));
const confirmBox = (m) => new Promise((res) => (tg && tg.showConfirm ? tg.showConfirm(m, res) : res(confirm(m))));
function toast(m) { $toast.textContent = m; $toast.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => ($toast.hidden = true), 2600); }

const I = { // 24x24 chiziqli ikonkalar
  tasks: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3.5 6 1.2 1.2L7 5M3.5 12l1.2 1.2L7 11M3.5 18l1.2 1.2L7 17"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
  trophy: '<path d="M8 4h8v6a4 4 0 0 1-8 0z"/><path d="M8 6H4v1a4 4 0 0 0 4 4M16 6h4v1a4 4 0 0 1-4 4M12 14v4M8 21h8M10 18h4"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.8 2.8L16.5 9.5"/>',
  more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.3c2 .7 3.5 2.6 3.5 5.7"/>',
  box: '<path d="M4 8l8-4 8 4v8l-8 4-8-4z"/><path d="m4 8 8 4 8-4M12 12v8"/>', gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  clip: '<path d="m20 11-8.5 8.5a5 5 0 0 1-7-7L13 4a3.3 3.3 0 0 1 4.7 4.7L9.2 17.2a1.7 1.7 0 0 1-2.4-2.4L14.5 7"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>', pencil: '<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z"/><path d="m14.5 6.5 3 3"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>', star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
  redo: '<path d="M4 12a8 8 0 1 1 2.6 5.9"/><path d="M4 18v-5h5"/>', hourglass: '<path d="M7 3h10M7 21h10M8 3c0 5 8 5 8 9s-8 4-8 9M16 3c0 5-8 5-8 9"/>',
  bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4"/>', flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>', cap: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2.5 9 2.5 12 0v-5"/>',
  mega: '<path d="M3 10v4h4l7 4V6L7 10z"/><path d="M17.5 8.5a5 5 0 0 1 0 7"/>', sheet: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 9h16M4 15h16M10 3v18"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>', inbox: '<path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1 2h6l1-2h5"/>',
  cls: '<path d="M12 3 2 8l10 5 10-5z"/><path d="M6 10.5V16c0 1.5 3 3 6 3s6-1.5 6-3v-5.5"/>',
  coin: '<circle cx="12" cy="12" r="9"/><path d="M14.8 9.2c-.5-.9-1.5-1.4-2.8-1.4-1.6 0-2.7.8-2.7 2 0 3 5.6 1.4 5.6 4.3 0 1.2-1.1 2.1-2.9 2.1-1.4 0-2.5-.6-3-1.6M12 6.5v1.3M12 16.4v1.3"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
};
const svg = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${I[n]}</svg>`;
const CHEV = '<svg class="chev" viewBox="0 0 8 14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m1 1 6 6-6 6"/></svg>';

function cell({ lead, href, icon, color, title, sub, val, chev = true, cls = "", wrap = false, action, id, data }) {
  const tag = href || action ? "a" : "div";
  const attrs = (href ? ` href="${href}"` : "") + (action ? ` data-action="${action}" href="javascript:void(0)"` : "") + (id != null ? ` data-id="${esc(id)}"` : "") + (data ? ` data-cls="${esc(data)}"` : "");
  return `<${tag} class="cell ${icon || lead ? "has-icon" : ""} ${cls}"${attrs}>` +
    (lead ? lead : "") + (icon ? `<span class="ico" style="--c:${color || "var(--button)"}">${svg(icon)}</span>` : "") +
    `<span class="body"><div class="title ${wrap ? "wrap" : ""}">${title}</div>${sub ? `<div class="sub ${wrap ? "wrap" : ""}">${sub}</div>` : ""}</span>` +
    (val != null ? `<span class="val">${val}</span>` : "") + (chev && (href || action) ? CHEV : "") + `</${tag}>`;
}
const section = (title, inner, note) => (inner ? `${title ? `<div class="section-title">${esc(title)}</div>` : ""}<div class="section">${inner}</div>${note ? `<div class="section-note">${note}</div>` : ""}` : "");
const empty = (emoji, t, s = "") => `<div class="empty"><div class="big">${emoji}</div><b>${esc(t)}</b>${esc(s)}</div>`;
const seg = (items, cur, key) => `<div class="seg" data-key="${key}">${items.map(([k, label, href]) => `<a href="${href}" class="${k === cur ? "on" : ""}">${label}</a>`).join("")}</div>`;
const PAL = ["#ff6b6b", "#ff9f43", "#feca57", "#1dd1a1", "#48dbfb", "#54a0ff", "#a29bfe", "#f368e0", "#ff7aa2", "#26c6da"];
const hue = (n) => { let h = 0; for (const c of String(n || "?")) h = (h * 31 + c.charCodeAt(0)) >>> 0; return PAL[h % PAL.length]; };
const ava = (n) => `<span class="ava" style="--c:${hue(n)}">${esc((n || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase())}</span>`;
const stIcon = (s, overdue) => !s ? (overdue ? { icon: "flag", color: "var(--red)" } : { icon: "star", color: "var(--button)" })
  : s.status === "graded" ? { icon: "check", color: "var(--green)" } : s.status === "redo" ? { icon: "redo", color: "var(--red)" } : { icon: "hourglass", color: "var(--orange)" };
function pill(s) {
  if (!s) return '<span class="pill blue">🆕 Yangi</span>';
  if (s.status === "graded") return `<span class="pill green">✅ ${esc(s.grade)}/10</span>`;
  if (s.status === "redo") return '<span class="pill red">🔁 Qaytarilgan</span>';
  return '<span class="pill orange">⏳ Tekshirilmoqda</span>';
}
const dt = (s) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ""); return m ? `${m[3]}.${m[2]}.${m[1]}` : ""; };

/* ---------- API ---------- */
async function api(path, opts = {}) {
  const headers = { "X-Init-Data": tg ? tg.initData : "", ...(opts.headers || {}) };
  let body = opts.body;
  if (body && !(body instanceof FormData)) { headers["Content-Type"] = "application/json"; body = JSON.stringify(body); }
  let r;
  try { r = await fetch("/api" + path, { method: opts.method || "GET", headers, body }); }
  catch (_) { throw new Error("Internet bilan aloqa yo'q"); }
  if (opts.raw && r.ok) return r;
  let j = {};
  try { j = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error(j.error || "Xatolik: " + r.status);
  return j;
}
async function fileUrl(path) { const r = await api(path, { raw: true }); return URL.createObjectURL(await r.blob()); }

/* ---------- Telegram tugmalari (MainButton / BackButton) ---------- */
function setMain(text, handler, { disabled = false, danger = false } = {}) {
  clearMain();
  mainHandler = handler;
  if (tg && tg.MainButton && tg.initData) {
    const mb = tg.MainButton;
    mb.setParams({ text, is_active: !disabled, is_visible: true, ...(danger ? { color: "#ff3b30", text_color: "#ffffff" } : {}) });
    mb.onClick(handler);
  } else { // Telegramdan tashqarida (sinov): pastki tugma
    let el = document.getElementById("mainbtn");
    if (!el) { el = document.createElement("div"); el.id = "mainbtn"; document.body.appendChild(el); }
    el.hidden = false; el.innerHTML = `<button class="btn" ${disabled ? "disabled" : ""}>${esc(text)}</button>`;
    el.firstChild.onclick = handler;
  }
}
function clearMain() {
  if (tg && tg.MainButton && mainHandler) { try { tg.MainButton.offClick(mainHandler); tg.MainButton.hide(); tg.MainButton.setParams({ color: tg.themeParams.button_color, text_color: tg.themeParams.button_text_color }); } catch (_) {} }
  const el = document.getElementById("mainbtn"); if (el) el.hidden = true;
  mainHandler = null;
}
function progress(on) { try { on ? tg.MainButton.showProgress() : tg.MainButton.hideProgress(); } catch (_) {} const b = document.querySelector("#mainbtn .btn"); if (b) b.disabled = on; }
function back(show) { try { show ? tg.BackButton.show() : tg.BackButton.hide(); } catch (_) {} }

/* ---------- Tablar ---------- */
function tabsFor(role, badge) {
  const t = role === "admin"
    ? [["tasks", "#/", "Vazifalar", "tasks"], ["review", "#/review", "Tekshirish", "check"], ["stats", "#/stats", "Statistika", "chart"], ["more", "#/more", "Yana", "more"]]
    : [["tasks", "#/", "Vazifalar", "tasks"], ["profile", "#/profile", "Profil", "user"], ["ranking", "#/ranking", "Reyting", "trophy"]];
  return t.map(([k, h, l, ic]) => `<a href="${h}" data-tab="${k}">${svg(ic)}<span>${l}</span>${k === "review" && badge ? `<span class="badge">${badge}</span>` : ""}</a>`).join("");
}
function showTabs(active) {
  if (!ME) return;
  $tabs.hidden = false; $tabs.classList.remove("hide"); $app.classList.remove("no-tabs");
  if (!$tabs.dataset.role) { $tabs.dataset.role = ME.admin ? "admin" : "user"; $tabs.innerHTML = tabsFor(ME.admin ? "admin" : "user", ME.pending); }
  $tabs.querySelectorAll("a").forEach((a) => a.classList.toggle("on", a.dataset.tab === active));
}
function hideTabs() { $tabs.classList.add("hide"); $app.classList.add("no-tabs"); }
function setBadge(n) { ME.pending = n; if ($tabs.dataset.role) $tabs.innerHTML = tabsFor(ME.admin ? "admin" : "user", n), showTabs(currentTab); }
let currentTab = "tasks";

/* ---------- Ekranlar: o'quvchi ---------- */
async function studentTasks() {
  const { tasks } = await api("/tasks");
  return section("📚 Faol vazifalar", tasks.map((t) => cell({ href: "#/task/" + t.id, ...stIcon(t.mine, t.overdue), title: esc(t.title), sub: t.deadline ? (t.overdue ? "⌛ Muddat o'tgan: " : "⏰ ") + esc(t.deadline) : "Muddatsiz", val: pill(t.mine), wrap: true })).join("")) ||
    empty("📚", "Hozircha vazifa yo'q", "Yangi vazifa berilganda shu yerda ko'rinadi");
}

const attach = (t) => (t.files && t.files.length) ? section("📎 Biriktirilgan fayllar", t.files.map((f) => cell({ icon: "clip", color: "var(--orange)", title: esc(f.name || (f.type === "photo" ? "Rasm" : "Fayl")), sub: "Yuklab olish", action: "dl", id: "/taskfile/" + f.id, chev: false })).join("")) : "";
function lateInfo(t) {
  if (!t.deadline) return "";
  if (t.late_mode === "block") return `<p class="hint" style="margin-top:6px">${t.overdue ? "🚫 Muddat tugagan, topshirib bo'lmaydi" : "🚫 Muddatdan keyin topshirib bo'lmaydi"}</p>`;
  const pen = t.late_penalty ? ` (−${t.late_penalty} ball)` : "";
  return `<p class="hint" style="margin-top:6px">${t.overdue ? "⌛ Muddat o'tgan: kechikib topshirilsa belgilanadi" + pen : "Kechiksangiz belgilanadi" + pen}</p>`;
}
async function taskPage(id) {
  const t = await api("/tasks/" + id);
  if (ME.admin) return adminTask(t);
  const last = t.mine[0];
  const canSubmit = t.can_submit;
  const hist = t.mine.map((s) => `<div class="pad" style="padding-top:12px;padding-bottom:12px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span class="hint">${dt(s.created_at)}${s.late ? " · <b style=\"color:var(--red)\">kechikdi</b>" : ""}</span>${pill(s)}</div>
      ${s.text ? `<p class="p">${esc(s.text)}</p>` : ""}
      ${s.has_file ? `<div class="hint" style="margin-top:6px">📎 ${s.files.length > 1 ? s.files.length + " ta fayl" : s.type === "photo" ? "Rasm" : "Fayl"} biriktirilgan</div>` : ""}
      ${s.comment ? `<div class="quote" style="margin-top:8px">💬 ${esc(s.comment)}</div>` : ""}</div>`).join('<div style="border-top:.5px solid var(--sep);margin-left:14px"></div>');
  const html = `<div class="section"><div class="pad"><h1 class="h1">${esc(t.title)}</h1><p class="p">${esc(t.description)}</p>
      ${t.deadline ? `<p class="hint" style="margin-top:10px">⏰ Muddat: ${esc(t.deadline)}</p>` : ""}${lateInfo(t)}</div></div>` + attach(t) +
    section("🗂 Mening topshiriqlarim", hist) +
    (!t.active ? `<div class="section-note">Bu vazifa yopilgan.</div>` : (!canSubmit && t.why && !last) ? `<div class="section-note" style="color:var(--red)">${esc(t.why)}</div>` : last && last.status === "pending" ? `<div class="section-note">Ishingiz tekshirilmoqda. Natija chiqqach, bot sizga xabar yuboradi.</div>` : last && last.status === "graded" ? `<div class="section-note">Bu vazifa baholangan.</div>` : "");
  return { html, after: () => canSubmit && setMain(last ? "Qayta topshirish" : "Topshirish", () => (location.hash = "#/submit/" + id)) };
}

let picked = [];
const MAXF = 5;
const pickedHtml = () => picked.length
  ? picked.map((f, i) => cell({ icon: "clip", color: "var(--green)", title: esc(f.name), sub: (f.size / 1048576).toFixed(1) + " MB · olib tashlash", action: "unpick", id: i, chev: false })).join("") +
    (picked.length < MAXF ? cell({ icon: "plus", color: "var(--orange)", title: "Yana fayl qo'shish", sub: `${picked.length}/${MAXF}`, action: "pick" }) : "")
  : cell({ icon: "clip", color: "var(--orange)", title: "Rasm yoki fayl biriktirish", sub: `${MAXF} tagacha, har biri 15 MB gacha`, action: "pick" });
const refreshPicked = () => { const el = document.getElementById("filebox") || document.getElementById("tpicked"); if (el) el.innerHTML = pickedHtml(); };
function wirePick(room = MAXF) {
  const file = document.getElementById("file");
  file.onchange = () => {
    for (const f of file.files) { if (picked.length < room) picked.push(f); else { toast(`Ko'pi bilan ${MAXF} ta fayl`); break; } }
    file.value = ""; refreshPicked();
  };
}
async function submitPage(id) {
  const t = await api("/tasks/" + id);
  picked = [];
  const html = `<div class="section-title">${esc(t.title)}</div>
    <div class="section"><textarea id="txt" class="field" placeholder="Javobingizni yozing…"></textarea></div>
    <div class="section-title">Fayllar</div>
    <div class="section" id="filebox">${pickedHtml()}</div>
    <input type="file" id="file" multiple hidden>
    <div class="section-note">Matn, rasm yoki fayl yuborishingiz mumkin (kamida bittasi kerak).</div>`;
  return { html, after: () => {
    wirePick();
    setMain("Yuborish", async () => {
      const text = document.getElementById("txt").value.trim();
      if (!text && !picked.length) { notify("error"); return alertBox("Matn yozing yoki fayl biriktiring"); }
      if (picked.some((f) => f.size > 15 * 1048576)) { notify("error"); return alertBox("Har bir fayl 15 MB dan katta bo'lmasligi kerak"); }
      const fd = new FormData(); fd.append("task_id", id); fd.append("text", text); picked.forEach((f) => fd.append("file", f));
      progress(true);
      try { await api("/submit", { method: "POST", body: fd }); notify("success"); toast("✅ Vazifa qabul qilindi"); location.hash = "#/"; }
      catch (e) { notify("error"); alertBox(e.message); }
      finally { progress(false); }
    });
  } };
}

const initials = (n) => (n || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
async function profilePage() {
  const p = await api("/profile");
  const rows = p.items.map((i) => cell({ href: "#/task/" + i.task_id, ...stIcon(i), title: esc(i.task), sub: i.comment ? "💬 " + esc(i.comment) : dt(i.created_at), val: pill(i), wrap: true })).join("");
  const miss = p.missing.map((m) => cell({ icon: "flag", color: "var(--red)", title: esc(m), chev: false, sub: "Topshirilmagan" })).join("");
  return `<div class="hero"><div class="avatar" style="background:linear-gradient(135deg,${hue(p.name)},var(--button))">${esc(initials(p.name))}</div><div class="name">${esc(p.name)}</div>
      <div class="points">🌟 ${fmt(p.points)} <small>ball</small></div></div>
    <div class="stats"><div class="t1"><i>⭐</i><b>${p.graded ? fmt(p.avg) : "–"}</b><span>O'rtacha</span></div>
      <div class="t2"><i>🏆</i><b>${p.rank ? p.rank + "-o'rin" : "–"}</b><span>${p.ranked_total ? p.ranked_total + " tadan" : "Reyting"}</span></div>
      <div class="t3"><i>✅</i><b>${p.submitted}/${p.total_tasks}</b><span>Topshirilgan</span></div></div>` +
    badgeGrid(p.badges) + section("⭐ Ishlar bo'yicha ballar", rows) + section("🚩 Topshirilmagan vazifalar", miss) + (rows || miss ? "" : empty("⭐", "Hali ball yo'q", "Birinchi vazifani topshiring"));
}

function badgeGrid(bs) {
  if (!bs || !bs.length) return "";
  const got = bs.filter((b) => b.earned).length;
  return `<div class="section-title">🎖 Nishonlar · ${got}/${bs.length}</div><div class="section"><div class="badges">` +
    bs.map((b) => `<div class="badge-i ${b.earned ? "on" : ""}" data-b="${esc(b.id)}"><i>${b.emoji}</i><b>${esc(b.title)}</b><span>${esc(b.earned ? b.desc : b.progress || b.desc)}</span></div>`).join("") + "</div></div>";
}
const MEDAL = ["🥇", "🥈", "🥉"];
async function rankingPage(period = "") {
  const r = await api("/ranking" + (period === "week" ? "?period=week" : ""));
  const tabs = seg([["", "🏆 Hammasi", "#/ranking"], ["week", "📅 Hafta", "#/ranking/week"]], period, "ranking");
  if (!r.top.length) return tabs + empty(period === "week" ? "📅" : "🏆", period === "week" ? "Bu hafta hali baho yo'q" : "Reyting bo'sh", period === "week" ? "Hafta dushanba kuni boshlanadi" : "Birinchi baholar qo'yilgach, ro'yxat shakllanadi");
  const list = r.top.map((s) => `<div class="cell ${s.me ? "me" : ""}"><span class="place ${s.place > 3 ? "num" : ""}">${s.place <= 3 ? MEDAL[s.place - 1] : s.place}</span>
      ${ava(s.name)}<span class="body"><div class="title">${esc(s.name)}${s.me ? ' <span class="hint">(siz)</span>' : ""}</div><div class="sub">${s.avg != null ? "O'rtacha " + fmt(s.avg) + " · " : ""}${s.graded} ta ish</div></span>
      <span class="val" style="color:var(--text);font-weight:600">${fmt(s.points)}</span></div>`).join("");
  const me = r.me && r.me.place > r.top.length ? section("Sizning o'rningiz", `<div class="cell me"><span class="place num">${r.me.place}</span><span class="body"><div class="title">Siz</div></span><span class="val" style="color:var(--text);font-weight:600">${fmt(r.me.points)}</span></div>`) : "";
  return tabs + section(period === "week" ? "Shu haftadagi ball (dushanbadan)" : "Yig'ilgan ball bo'yicha", list, r.without ? `Hali bahosi yo'q: ${r.without} ta o'quvchi` : "") + me;
}

/* ---------- Ekranlar: o'qituvchi ---------- */
async function adminTasks() {
  const { tasks } = await api("/tasks");
  const act = tasks.filter((t) => t.active), done = tasks.filter((t) => !t.active);
  const row = (t) => cell({ href: "#/task/" + t.id, icon: t.pending ? "hourglass" : "tasks", color: t.pending ? "var(--orange)" : "var(--blue)", title: esc(t.title), wrap: true,
    sub: `<div class="bar" style="margin:6px 0 4px"><i style="width:0" data-w="${pct(t.submitted, t.students)}"></i></div>${t.class_name ? `🎓 ${esc(t.class_name)} · ` : ""}${t.submitted}/${t.students} topshirdi${t.pending ? ` · <span style="color:var(--orange)">${t.pending} ta tekshirilmagan</span>` : ""}`, chev: true });
  return section("", cell({ href: "#/new", icon: "plus", color: "var(--green)", title: '<span style="color:var(--link)">Yangi vazifa</span>' })) +
    section("🟢 Faol vazifalar", act.map(row).join("")) + section("🔒 Yopilgan", done.slice(0, 10).map((t) => cell({ href: "#/task/" + t.id, icon: "lock", color: "var(--hint)", title: esc(t.title), val: `${t.submitted}/${t.students}` })).join("")) +
    (tasks.length ? "" : empty("📋", "Vazifa yo'q", "«Yangi vazifa» tugmasi bilan birinchisini bering"));
}

async function adminTask(t) {
  const list = t.submissions.map((s) => cell({ href: "#/review/" + s.id, ...stIcon(s), title: esc(s.who), sub: (s.username ? "@" + esc(s.username) : dt(s.created_at)) + (s.late ? " · kechikdi" : ""), val: pill(s) })).join("");
  const html = `<div class="section"><div class="pad"><h1 class="h1">${esc(t.title)}</h1><p class="p">${esc(t.description)}</p>
      ${t.class_name ? `<p class="hint" style="margin-top:10px">🎓 Sinf: ${esc(t.class_name)}</p>` : ""}${t.deadline ? `<p class="hint" style="margin-top:10px">⏰ Muddat: ${esc(t.deadline)}</p>` : ""}${lateInfo(t)}</div></div>` + attach(t) +
    section(`📥 Topshirganlar (${t.submissions.length})`, list) +
    section("", cell({ href: "#/edit/" + t.id, icon: "pencil", color: "var(--blue)", title: "Tahrirlash" }) +
      (t.active ? cell({ action: "close", id: t.id, icon: "lock", color: "var(--orange)", title: "Vazifani yopish", cls: "danger", chev: false }) : "") +
      cell({ action: "del", id: t.id, icon: "trash", color: "var(--red)", title: "O'chirish", cls: "danger", chev: false })) +
    (t.active ? "" : '<div class="section-note">Bu vazifa yopilgan.</div>');
  return { html };
}

const penChips = (cur) => [0, 1, 2, 3].map((n) => `<button data-p="${n}" class="${n === cur ? "on" : ""}">${n ? "−" + n : "Yo'q"}</button>`).join("");
async function taskForm(id) {
  const t = id ? await api("/tasks/" + id) : { title: "", description: "", deadline_input: "", late_mode: "mark", late_penalty: 0 };
  const edit = !!id;
  picked = [];
  const classes = (await api("/classes")).items;
  const html = `<div class="section"><input id="t_title" class="field" placeholder="Vazifa nomi" maxlength="200" value="${esc(t.title)}"><textarea id="t_desc" class="field" placeholder="Tavsif: nima qilish kerak?">${esc(t.description)}</textarea></div>
    ${classes.length ? `<div class="section-title">Kimga beriladi</div><div class="section"><div class="chips" id="t_cls" style="flex-wrap:wrap"><button data-c="0" class="${!t.class_id ? "on" : ""}">👥 Hamma</button>${classes.map((k) => `<button data-c="${k.id}" class="${t.class_id === k.id ? "on" : ""}">🎓 ${esc(k.name)}</button>`).join("")}</div></div>` : ""}
    <div class="section-title">Muddat (ixtiyoriy)</div><div class="section"><input id="t_dl" type="datetime-local" class="field" value="${esc(t.deadline_input || "")}"></div>
    <div class="section-note">Muddatdan 1 kun va 2 soat oldin topshirmaganlarga bot eslatma yuboradi.${edit && t.deadline && !t.deadline_input ? " Hozirgi muddat: " + esc(t.deadline) : ""}</div>
    <div class="section-title">Fayllar (ixtiyoriy)</div>
    <div class="section" id="tfiles">${(t.files || []).map((f) => cell({ icon: "clip", color: "var(--green)", title: esc(f.name || "Fayl"), sub: "O'chirish", action: "delfile", id: f.id, chev: false })).join("")}<div id="tpicked">${pickedHtml()}</div></div>
    <input type="file" id="file" multiple hidden>
    <div class="section-title">Muddatdan keyin</div>
    <div class="section"><div class="seg" id="t_mode" style="margin:10px"><a data-m="mark" class="${t.late_mode !== "block" ? "on" : ""}">Qabul qilish</a><a data-m="block" class="${t.late_mode === "block" ? "on" : ""}">Taqiqlash</a></div></div>
    <div id="t_penbox"><div class="section-title">Kechikish jarimasi</div><div class="section"><div class="chips" id="t_pen">${penChips(t.late_penalty || 0)}</div></div>
    <div class="section-note">Kechikib topshirilgan ish bahosidan shuncha ball ayriladi.</div></div>
    ${edit ? `<div class="section" style="margin-top:16px">${cell({ action: "notify", title: '<span id="nt">🔔 O\'quvchilarga xabar berish: ha</span>', chev: false })}</div>` : `<div class="section-note">Yaratilgach, vazifa botga kirgan hamma o'quvchilarga xabar bo'lib yuboriladi.</div>`}`;
  return { html, after: () => {
    wirePick(MAXF - (t.files || []).length);
    let clsId = t.class_id || 0;
    const cc = document.getElementById("t_cls");
    if (cc) cc.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; haptic(); clsId = +b.dataset.c; cc.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); };
    let mode = t.late_mode === "block" ? "block" : "mark", pen = t.late_penalty || 0, notifyOn = true;
    const sync = () => (document.getElementById("t_penbox").style.display = mode === "block" ? "none" : "");
    sync();
    document.getElementById("t_mode").onclick = (e) => { const a = e.target.closest("a"); if (!a) return; haptic(); mode = a.dataset.m; document.querySelectorAll("#t_mode a").forEach((x) => x.classList.toggle("on", x === a)); sync(); };
    document.getElementById("t_pen").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; haptic(); pen = +b.dataset.p; document.querySelectorAll("#t_pen button").forEach((x) => x.classList.toggle("on", x === b)); };
    const nb = document.querySelector('[data-action="notify"]');
    if (nb) nb.onclick = (e) => { e.stopPropagation(); notifyOn = !notifyOn; document.getElementById("nt").textContent = "🔔 O'quvchilarga xabar berish: " + (notifyOn ? "ha" : "yo'q"); };
    setMain(edit ? "Saqlash" : "Yaratish va yuborish", async () => {
      const title = document.getElementById("t_title").value.trim(), description = document.getElementById("t_desc").value.trim();
      const raw = document.getElementById("t_dl").value;
      if (!title || !description) { notify("error"); return alertBox("Nom va tavsifni kiriting"); }
      let deadline = "";
      if (raw) { const d = new Date(raw); const z = (n) => String(n).padStart(2, "0"); deadline = `${z(d.getDate())}.${z(d.getMonth() + 1)}.${d.getFullYear()} ${z(d.getHours())}:${z(d.getMinutes())}`; }
      else if (edit && t.deadline && !t.deadline_input) deadline = t.deadline;
      const body = { title, description, deadline, late_mode: mode, late_penalty: pen, notify: notifyOn, class_id: clsId };
      progress(true);
      try {
        if (edit) { const r = await api(`/tasks/${id}/update`, { method: "POST", body }); if (picked.length) { const fd = new FormData(); picked.forEach((f) => fd.append("file", f)); await api(`/tasks/${id}/files`, { method: "POST", body: fd }); } notify("success"); toast(r.notified ? `✅ Saqlandi, ${r.notified} ta o'quvchiga xabar ketdi` : "✅ Saqlandi"); location.replace("#/task/" + id); }
        else { let payload = body; if (picked.length) { payload = new FormData(); payload.append("data", JSON.stringify(body)); picked.forEach((f) => payload.append("file", f)); } const r = await api("/tasks", { method: "POST", body: payload }); notify("success"); toast(`✅ Yuborildi: ${r.sent} ta o'quvchi`); location.hash = "#/"; }
      } catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
    });
  } };
}
const newTaskPage = () => taskForm(null);

/* Tekshirish: bittadan chiqadi, baholangach keyingisi */
let reviewState = { grade: null, mode: "grade" };
function reviewCard(it, readonly) {
  return `<div class="section"><div class="pad">
      <div style="display:flex;justify-content:space-between;gap:8px"><b>${esc(it.who)}</b>${readonly ? pill(it) : ""}</div>${it.late ? `<div class="hint" style="color:var(--red)">⌛ Kechikib topshirilgan</div>` : ""}
      <div class="hint" style="margin:2px 0 10px">${esc(it.task)}${it.username ? " · @" + esc(it.username) : ""}</div>
      ${it.text ? `<p class="p">${esc(it.text)}</p>` : ""}</div>
      ${(it.files || []).map((f) => f.type === "photo" ? `<img class="img" data-fi="${f.i}" alt="">` : cell({ icon: "clip", color: "var(--orange)", title: esc(f.name || "Faylni ochish"), sub: "Yuklab olinadi", action: "dl", id: `/file/${it.id}?i=${f.i}` })).join("")}
    </div>${readonly && it.comment ? `<div class="section-note">💬 ${esc(it.comment)}</div>` : ""}`;
}
async function loadImg(id) { for (const el of document.querySelectorAll("img[data-fi]")) { try { el.src = await fileUrl(`/file/${id}?i=${el.dataset.fi}`); } catch (_) { el.replaceWith(Object.assign(document.createElement("div"), { className: "pad hint", textContent: "Rasmni yuklab bo'lmadi" })); } } }

function gradeUI(change) {
  return `<div class="section-title">${change ? "Bahoni o'zgartirish" : "Baho"}</div><div class="section"><div class="grades" id="grades">${[10, 9, 8, 7, 6, 5, 4, 3, 2, 1].map((g) => `<button data-g="${g}">${g}</button>`).join("")}</div></div>
    <div class="section-title">Izoh</div><div class="section"><div class="qchips" id="qc" data-noswipe></div><textarea id="cm" class="field" style="min-height:84px" placeholder="Izoh (ixtiyoriy). Qaytarish uchun izoh majburiy"></textarea></div>
    <div class="section" style="margin-top:16px">${cell({ action: "redo", title: "🔁 Qayta topshirishga qaytarish", cls: "danger center", chev: false })}</div>`;
}
function wireReview(it, onDone, change = false) {
  reviewState = { grade: null };
  const q = ME.quick || { good: [], redo: [] }, qc = document.getElementById("qc");
  if (qc) {
    qc.innerHTML = [...q.good.map((t) => `<button data-t="${esc(t)}">${esc(t)}</button>`), ...q.redo.map((t) => `<button class="r" data-t="${esc(t)}">${esc(t)}</button>`)].join("");
    qc.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; haptic(); const cm = document.getElementById("cm"); cm.value = cm.value.trim() ? cm.value.trim() + " " + b.dataset.t : b.dataset.t; };
  }
  const send = async (grade) => {
    const comment = document.getElementById("cm").value.trim();
    if (grade === "redo" && !comment) { notify("error"); return alertBox("Qaytarilgan ishga izoh yozing: o'quvchi nimani tuzatishini bilishi kerak"); }
    progress(true);
    try { const r = await api(change ? "/review/change" : "/review", { method: "POST", body: { sub_id: it.id, grade, comment } }); notify("success"); toast(r.delivered ? "✅ Natija o'quvchiga yuborildi" : "Saqlandi, o'quvchiga xabar bormadi"); onDone(r); }
    catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
  };
  reviewState.send = send;
  document.getElementById("grades").onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return; haptic();
    reviewState.grade = b.dataset.g;
    document.querySelectorAll("#grades button").forEach((x) => x.classList.toggle("on", x === b));
    setMain(`${change ? "O'zgartirish: " : ""}Baho ${b.dataset.g}/10 ni saqlash`, () => send(reviewState.grade));
  };
}

async function reviewTab(kind = "pending", page = 0) {
  const tabs = seg([["pending", "Kutilmoqda", "#/review"], ["graded", "Baholangan", "#/review/graded"], ["redo", "Qaytarilgan", "#/review/redo"]], kind, "review");
  if (kind !== "pending") {
    const r = await api(`/checked?kind=${kind}&page=${page}`);
    const list = r.items.map((i) => cell({ href: "#/review/" + i.id, ...stIcon(i), title: esc(i.who), sub: esc(i.task) + (i.comment ? " · 💬 " + esc(i.comment) : ""), val: kind === "graded" ? `<span class="pill green">${esc(i.grade)}/10</span>` : '<span class="pill red">Qaytarilgan</span>', wrap: true })).join("");
    const nav = r.pages > 1 ? `<div class="seg" style="margin-top:14px">${page > 0 ? `<a href="#/review/${kind}/${page - 1}">‹ Oldingi</a>` : ""}<a>${page + 1}/${r.pages}</a>${page < r.pages - 1 ? `<a href="#/review/${kind}/${page + 1}">Keyingi ›</a>` : ""}</div>` : "";
    return tabs + section(`Jami: ${r.total}`, list) + (list ? nav : empty(kind === "graded" ? "✅" : "🔁", "Hozircha yo'q"));
  }
  const p = await api("/pending"); setBadge(p.left + (p.item ? 1 : 0));
  if (!p.item) return { html: tabs + empty("🎉", "Hammasi tekshirildi", "Yangi ishlar kelganda shu yerda chiqadi"), after: () => {} };
  const html = tabs + `<div class="section-title">Navbatda yana ${p.left} ta</div>` + reviewCard(p.item) + gradeUI();
  return { html, after: () => {
    loadImg(p.item.id);
    wireReview(p.item, () => { clearMain(); route("next"); });
    document.querySelector('[data-action="redo"]').onclick = () => reviewState.send("redo");
  } };
}

async function reviewOne(id) {
  const it = await api("/submissions/" + id);
  const pending = it.status === "pending";
  const html = reviewCard(it, !pending) + (pending ? gradeUI() : (it.status === "graded" || it.status === "redo") ? gradeUI(true) : "");
  return { html, after: () => {
    loadImg(it.id);
    if (pending) { wireReview(it, () => { clearMain(); location.hash = "#/review"; }); document.querySelector('[data-action="redo"]').onclick = () => reviewState.send("redo"); }
    else if (it.status === "graded" || it.status === "redo") {
      wireReview(it, () => { clearMain(); location.replace("#/review/" + (it.status === "graded" ? "graded" : "redo")); }, true);
      document.querySelector('[data-action="redo"]').onclick = () => reviewState.send("redo");
      document.getElementById("cm").value = it.comment || "";
      if (it.status === "graded") { const b = document.querySelector(`#grades button[data-g="${it.grade}"]`); if (b) b.classList.add("on"); }
    }
  } };
}

async function statsPage(tab = "home") {
  const s = await api("/stats");
  const tabs = seg([["home", "Umumiy", "#/stats"], ["tasks", "Vazifalar", "#/stats/tasks"], ["top", "Reyting", "#/stats/top"], ["missing", "Topshirmagan", "#/stats/missing"]], tab, "stats");
  if (tab === "tasks") {
    return tabs + (section("Vazifalar bo'yicha", s.tasks.slice(0, 10).map((t) => cell({ title: `${t.active ? "🟢" : "🔒"} ${esc(t.title)}`, wrap: true, chev: false,
      sub: `<div class="bar" style="margin:6px 0 4px"><i style="width:0" data-w="${pct(t.submitted, s.students)}"></i></div>${t.submitted}/${s.students} (${pct(t.submitted, s.students)}%)${t.avg != null ? " · ⭐ " + fmt(t.avg) : ""}${t.pending ? " · ⏳ " + t.pending : ""}${t.redo ? " · 🔁 " + t.redo : ""}` })).join("")) || empty("📚", "Vazifa yo'q"));
  }
  if (tab === "top") {
    return tabs + (section("Yig'ilgan ball bo'yicha", s.top.slice(0, 30).map((x) => `<div class="cell"><span class="place ${x.place > 3 ? "num" : ""}">${x.place <= 3 ? MEDAL[x.place - 1] : x.place}</span>${ava(x.name)}<span class="body"><div class="title">${esc(x.name)}</div><div class="sub">O'rtacha ${fmt(x.avg)} · ${x.graded} ta ish</div></span><span class="val" style="color:var(--text);font-weight:600">${fmt(x.points)}</span></div>`).join("")) || empty("🏆", "Hali baholangan ish yo'q"));
  }
  if (tab === "missing") {
    const act = s.tasks.filter((t) => t.active);
    return tabs + (act.map((t) => section(t.title, t.missing.length ? t.missing.slice(0, 40).map((m) => cell({ icon: "flag", color: "var(--red)", title: esc(m), chev: false })).join("") : cell({ title: "Hamma topshirgan ✅", chev: false }))).join("") || empty("⚠️", "Faol vazifa yo'q"));
  }
  return tabs + `<div class="stats" style="margin-top:12px"><div><b>${s.students}</b><span>O'quvchi</span></div><div><b>${s.tasks_active}</b><span>Faol vazifa</span></div><div><b>${fmt(s.avg)}</b><span>O'rtacha baho</span></div></div>` +
    section("Faol vazifalar topshirilishi", `<div class="pad">${bar(s.done, s.possible)}<div style="display:flex;justify-content:space-between;margin-top:8px"><b>${pct(s.done, s.possible)}%</b><span class="hint">${s.done}/${s.possible}</span></div></div>`) +
    section("📊 Topshirilgan ishlar", cell({ icon: "check", color: "var(--green)", title: "Tekshirilgan", val: s.graded, chev: false, href: "#/review/graded" }) +
      cell({ icon: "hourglass", color: "var(--orange)", title: "Tekshirilmagan", val: s.pending, chev: false, href: "#/review" }) +
      cell({ icon: "redo", color: "var(--red)", title: "Qayta topshirish", val: s.redo, chev: false, href: "#/review/redo" }));
}

async function morePage() {
  const fbNew = (await api("/me")).feedback_new;
  return section("", cell({ href: "#/students", icon: "people", color: "var(--blue)", title: "O'quvchilar" }) +
    cell({ href: "#/inbox", icon: "inbox", color: "var(--orange)", title: "Murojaatlar", sub: "O'quvchilarning muammo va takliflari", val: fbNew ? `<span class="pill red">${fbNew}</span>` : "" }) +
    cell({ href: "#/feedback", icon: "chat", color: "var(--blue)", title: "Muammo yoki taklif yuborish", sub: "Bot yaratuvchisiga" }) +
    cell({ href: "#/announce", icon: "mega", color: "var(--pink, #ff2d55)", title: "E'lon yuborish", sub: "Hamma o'quvchilarga xabar" }) +
    cell({ href: "#/pay", icon: "coin", color: "var(--green)", title: "To'lovlar", sub: "Oylik hisob, qarzdorlar, eslatma" }) +
    cell({ action: "journal", icon: "sheet", color: "var(--green)", title: "Excel jurnal", sub: "Fayl Telegram'ga yuboriladi", chev: false }) +
    cell({ action: "backup", icon: "box", color: "var(--teal)", title: "Zahira nusxa", sub: "Kanalga va sizga CSV yuboriladi", chev: false }) +
    cell({ href: "#/settings", icon: "gear", color: "var(--purple)", title: "Sozlamalar", sub: "Baza kanali va o'quvchilar guruhi" }));
}

async function studentsPage() {
  const s = await api("/students");
  const top = section("", cell({ href: "#/classes", icon: "cls", color: "var(--purple)", title: "Sinflar", sub: s.classes.length ? s.classes.map((k) => esc(k.name)).join(", ") : "Sinf yaratib, o'quvchilarni guruhlang", val: s.classes.length || "" }));
  if (!s.items.length) return top + empty("👥", "Hali o'quvchi yo'q", s.group ? "O'quvchi botni ishga tushirgach yoki guruhga yozgach shu yerda ko'rinadi" : "Sozlamalardan o'quvchilar guruhini ulang");
  const list = s.items.map((i) => cell({ href: "#/student/" + i.id, lead: ava(i.name), title: esc(i.name), sub: (i.username ? "@" + esc(i.username) : "") + (i.started ? "" : (i.username ? " · " : "") + "⚠️ botni ishga tushirmagan"), val: i.class_name ? `<span class="pill blue">🎓 ${esc(i.class_name)}</span>` : "" })).join("");
  return top + section(`Ro'yxatda: ${s.items.length}${s.total != null ? ` (guruhda jami ${s.total})` : ""}`, list, "O'quvchini bosib, sinfini tanlang. Sinfsiz o'quvchilar faqat «hamma uchun» vazifalarni ko'radi.");
}

async function studentPage(id) {
  const s = await api("/students");
  const st = s.items.find((i) => String(i.id) === String(id));
  if (!st) return empty("🤷", "O'quvchi topilmadi");
  const opts = [{ id: 0, name: "Sinfsiz" }, ...s.classes].map((k) => cell({ action: "setcls", id: st.id, data: k.id, icon: k.id ? "cls" : "people", color: k.id ? "var(--purple)" : "var(--hint)", title: esc(k.name), val: (k.id || 0) === (st.class_id || 0) ? `<span style="color:var(--button)">✓</span>` : "", chev: false })).join("");
  return `<div class="hero"><div class="avatar" style="background:linear-gradient(135deg,${hue(st.name)},var(--button))">${esc(initials(st.name))}</div><div class="name">${esc(st.name)}</div><div class="hint">${st.username ? "@" + esc(st.username) : ""}</div></div>` +
    section("Sinfi", opts, s.classes.length ? "" : "Avval «O'quvchilar → Sinflar» bo'limida sinf yarating.");
}

async function classesPage() {
  const { items } = await api("/classes");
  const list = items.map((k) => cell({ href: "#/class/" + k.id, icon: "cls", color: "var(--purple)", title: esc(k.name), sub: `${k.students} o'quvchi · ${k.tasks} vazifa` })).join("");
  return section("", cell({ href: "#/class/new", icon: "plus", color: "var(--green)", title: '<span style="color:var(--link)">Yangi sinf</span>' })) +
    (items.length ? section("🎓 Sinflar", list) : empty("🎓", "Sinf yo'q", "Masalan: 9-A yoki «Ertalabki guruh»")) +
    '<div class="section-note">Vazifa yaratganda uni butun o\'quvchilarga yoki bitta sinfga berishingiz mumkin.</div>';
}

async function classForm(id) {
  const isNew = id === "new";
  const k = isNew ? { name: "", students: 0, tasks: 0, fee: 0 } : (await api("/classes")).items.find((x) => String(x.id) === String(id));
  if (!k) return empty("🤷", "Sinf topilmadi");
  const html = `<div class="section"><input id="cn" class="field" maxlength="40" placeholder="Sinf nomi, masalan: 9-A" value="${esc(k.name)}"><input id="cfee" class="field" inputmode="numeric" placeholder="Oylik to'lov, so'm (bo'sh = umumiy narx)" value="${k.fee || ""}"></div>` +
    (isNew ? "" : `<div class="section-note">${k.students} o'quvchi · ${k.tasks} vazifa</div><div class="section" style="margin-top:16px">${cell({ action: "delcls", id: k.id, icon: "trash", color: "var(--red)", title: "Sinfni o'chirish", cls: "danger", chev: false })}</div>`);
  return { html, after: () => setMain(isNew ? "Yaratish" : "Saqlash", async () => {
    const name = document.getElementById("cn").value.trim();
    if (!name) { notify("error"); return alertBox("Sinf nomini kiriting"); }
    progress(true);
    try { await api(isNew ? "/classes" : "/classes/" + id, { method: "POST", body: { name, fee: document.getElementById("cfee").value } }); notify("success"); toast("✅ Saqlandi"); location.replace("#/classes"); }
    catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
  }) };
}

async function announcePage() {
  const { items } = await api("/announcements");
  const hist = items.map((a) => cell({ title: esc(a.text.length > 80 ? a.text.slice(0, 80) + "…" : a.text), wrap: true, chev: false, sub: `${dt(a.created_at)} · ${a.sent} ta o'quvchiga`, icon: "mega", color: "var(--pink, #ff2d55)" })).join("");
  const html = `<div class="section"><textarea id="ann" class="field" style="min-height:120px" placeholder="E'lon matni…" maxlength="3500"></textarea></div>
    <div class="section-note">E'lon botga kirgan hamma o'quvchilarga xabar bo'lib yuboriladi.</div>` + section("🕘 Oldingi e'lonlar", hist);
  return { html, after: () => setMain("E'lonni yuborish", async () => {
    const text = document.getElementById("ann").value.trim();
    if (!text) { notify("error"); return alertBox("E'lon matnini yozing"); }
    if (!(await confirmBox("E'lon hamma o'quvchilarga yuborilsinmi?"))) return;
    progress(true);
    try { const r = await api("/announce", { method: "POST", body: { text } }); notify("success"); toast(`✅ ${r.sent} ta o'quvchiga yuborildi`); route(); }
    catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
  }) };
}

const FBK = { problem: "🐞 Muammo", idea: "💡 Taklif" };
const FBS = { new: ["🆕 Yangi", "blue"], seen: ["👀 Ko'rildi", "orange"], done: ["✅ Hal qilindi", "green"] };
const fbPill = (f) => `<span class="pill ${FBS[f.status][1]}">${FBS[f.status][0]}</span>`;

async function feedbackPage() {
  const { items } = await api("/feedback/mine");
  const mine = items.map((f) => cell({ icon: f.kind === "problem" ? "flag" : "star", color: f.kind === "problem" ? "var(--red)" : "var(--orange)", title: esc(f.text.length > 90 ? f.text.slice(0, 90) + "…" : f.text), wrap: true, chev: false, val: fbPill(f),
    sub: dt(f.created_at) + (f.reply ? `<br>↩️ <b>Javob:</b> ${esc(f.reply)}` : "") })).join("");
  const html = `<div class="section-title">Nima yubormoqchisiz?</div>
    <div class="section"><div class="seg" id="fk" style="margin:10px"><a data-k="problem" class="on">🐞 Muammo</a><a data-k="idea">💡 Taklif</a></div>
    <textarea id="ftx" class="field" style="min-height:110px" maxlength="3000" placeholder="Muammoni batafsil yozing: nima qildingiz va nima bo'ldi?"></textarea></div>
    <div class="section-note">Javob bo'lsa, bot orqali sizga yuboriladi. Bir soatda 5 tagacha murojaat yuborish mumkin.</div>` +
    (mine ? section("📜 Mening murojaatlarim", mine) : "");
  return { html, after: () => {
    let kind = "problem";
    document.getElementById("fk").onclick = (e) => { const a = e.target.closest("a"); if (!a) return; haptic(); kind = a.dataset.k;
      document.querySelectorAll("#fk a").forEach((x) => x.classList.toggle("on", x === a));
      document.getElementById("ftx").placeholder = kind === "problem" ? "Muammoni batafsil yozing: nima qildingiz va nima bo'ldi?" : "Taklifingizni yozing…"; };
    setMain("Yuborish", async () => {
      const text = document.getElementById("ftx").value.trim();
      if (!text) { notify("error"); return alertBox("Matn yozing"); }
      progress(true);
      try { await api("/feedback", { method: "POST", body: { kind, text } }); notify("success"); toast("✅ Rahmat! Murojaat yuborildi"); route(); }
      catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
    });
  } };
}

async function inboxPage(filter = "") {
  const r = await api("/inbox?status=" + (filter === "all" ? "" : "open"));
  const tabs = seg([["", "📬 Ochiq", "#/inbox"], ["all", "📚 Hammasi", "#/inbox/all"]], filter, "inbox");
  if (!r.items.length) return tabs + empty("📭", "Murojaat yo'q", filter === "all" ? "Hali hech kim yozmagan" : "Hamma murojaatga javob berilgan");
  return tabs + section(`${r.items.length} ta`, r.items.map((f) => cell({ href: "#/inbox/" + f.id, lead: ava(f.who), title: esc(f.who) + (f.role === "teacher" ? " 👨‍🏫" : ""), wrap: true, val: fbPill(f),
    sub: `${FBK[f.kind]} · ${esc(f.text.length > 70 ? f.text.slice(0, 70) + "…" : f.text)}` })).join(""));
}

async function inboxItem(id) {
  const f = await api("/inbox/" + id);
  const html = `<div class="section"><div class="pad"><div style="display:flex;justify-content:space-between;gap:8px"><b>${esc(f.who)}${f.role === "teacher" ? " 👨‍🏫" : ""}</b>${fbPill(f)}</div>
    <div class="hint" style="margin:2px 0 10px">${FBK[f.kind]} · ${dt(f.created_at)}${f.username ? " · @" + esc(f.username) : ""}</div><p class="p">${esc(f.text)}</p></div>
    ${f.has_file ? `<img class="img" id="fbimg" alt="">` : ""}</div>
    ${f.reply ? `<div class="section-title">Sizning javobingiz</div><div class="section"><div class="pad"><p class="p">${esc(f.reply)}</p></div></div>` : ""}
    <div class="section-title">${f.reply ? "Yangi javob" : "Javob"}</div>
    <div class="section"><textarea id="frp" class="field" style="min-height:90px" maxlength="3000" placeholder="Javobingizni yozing (yozgan odamga botdan yuboriladi)…"></textarea></div>
    ${f.status !== "done" ? `<div class="section" style="margin-top:16px">${cell({ action: "fbdone", id: f.id, icon: "check", color: "var(--green)", title: "Javobsiz «Hal qilindi» deb belgilash", chev: false })}</div>` : ""}`;
  return { html, after: async () => {
    if (f.has_file) { try { document.getElementById("fbimg").src = await fileUrl(`/feedback/${f.id}/file`); } catch (_) {} }
    setMain("Javob yuborish", async () => {
      const text = document.getElementById("frp").value.trim();
      if (!text) { notify("error"); return alertBox("Javob matnini yozing"); }
      progress(true);
      try { await api(`/inbox/${f.id}/reply`, { method: "POST", body: { text } }); notify("success"); toast("✅ Javob yuborildi"); location.replace("#/inbox"); }
      catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
    });
  } };
}

/* ---------- To'lovlar ---------- */
const som = (n) => Number(n || 0).toLocaleString("ru-RU").replace(/\s/g, "\u00a0") + "\u00a0so'm";
const short = (n) => { n = Number(n || 0); return n >= 1e6 ? (Math.round(n / 1e5) / 10) + " mln" : n >= 1e3 ? Math.round(n / 1e3) + " ming" : String(n); };
const PAYST = { paid: ["✅ To'ladi", "green"], part: ["🟠 Qisman", "orange"], debt: ["🔴 Qarz", "red"], none: ["⚪ Narx yo'q", "blue"] };
const payPill = (x) => `<span class="pill ${PAYST[x.status][1]}">${PAYST[x.status][0]}${x.left && x.status !== "paid" ? " · " + short(x.left) : ""}</span>`;
const monthNav = (r, hrefOf) => `<div class="monthnav"><a href="${hrefOf(r.prev)}" aria-label="Oldingi oy">‹</a><b>${esc(r.title)}</b><a href="${hrefOf(r.next)}" aria-label="Keyingi oy">›</a></div>`;

async function payPage(month = "", filt = "") {
  const r = await api("/pay" + (month ? "?month=" + month : ""));
  const m = r.month, f = ["debt", "paid"].includes(filt) ? filt : "";
  const items = r.items.filter((x) => (f === "debt" ? ["debt", "part"].includes(x.status) : f === "paid" ? x.status === "paid" : true));
  const list = items.map((x) => cell({ href: `#/payu/${x.id}/${m}`, lead: ava(x.name), title: esc(x.name), wrap: true, sub: (x.class_name ? esc(x.class_name) + " · " : "") + (x.status === "none" ? "Narx belgilanmagan" : som(x.due) + (x.discount ? ` (−${x.discount}%)` : "")), val: payPill(x) })).join("");
  const tiles = `<div class="stats"><div class="t3"><i>🧾</i><b>${short(r.expected)}</b><span>Kutilgan</span></div>
    <div class="t1"><i>💵</i><b>${short(r.collected)}</b><span>Yig'ilgan</span></div>
    <div class="t2"><i>⏳</i><b style="color:var(--red)">${short(r.debt)}</b><span>Qarz</span></div></div>`;
  const nothing = !r.items.length ? empty("👥", "Hali o'quvchi yo'q") : !r.settings.default_fee && !r.items.some((x) => x.base) ? empty("💰", "Narx belgilanmagan", "Avval «Sozlamalar»da umumiy oylik narxni yozing") : "";
  return monthNav(r, (mm) => `#/pay/${mm}${f ? "/" + f : ""}`) + tiles +
    `<div class="section" style="padding:12px 16px">${bar(r.collected, r.expected)}<div class="hint" style="margin-top:6px;font-size:13px">${pct(r.collected, r.expected)}% yig'ildi · ✅ ${r.counts.paid} · 🟠 ${r.counts.part} · 🔴 ${r.counts.debt}</div></div>` +
    seg([["", "Hammasi", `#/pay/${m}`], ["debt", "Qarzdor", `#/pay/${m}/debt`], ["paid", "To'lagan", `#/pay/${m}/paid`]], f, "pay") +
    (list ? section("", list) : nothing || empty("🎉", f === "debt" ? "Qarzdor yo'q" : "Bu yerda hech kim yo'q")) +
    section("", cell({ href: "#/paycfg", icon: "gear", color: "var(--purple)", title: "Narx va eslatma sozlamalari", sub: r.settings.default_fee ? "Umumiy narx: " + som(r.settings.default_fee) : "Umumiy oylik narxni belgilang" }) +
      cell({ action: "payxl", id: m, icon: "sheet", color: "var(--green)", title: "Excel hisobot", sub: "Fayl Telegram'ga yuboriladi", chev: false }));
}

async function payUser(uid, month) {
  const x = await api(`/pay/${uid}` + (/^\d{4}-\d{2}$/.test(month || "") ? "?month=" + month : ""));
  const m = x.month;
  const payRows = x.payments.map((p) => cell({ action: "delpay", id: p.id, icon: "coin", color: "var(--green)", title: som(p.amount), sub: dt(p.created_at) + (p.note ? " · " + esc(p.note) : "") + " · o'chirish uchun bosing", wrap: true, chev: false })).join("");
  const hist = x.history.filter((h) => h.status && h.status !== "none").map((h) => cell({ href: `#/payu/${uid}/${h.month}`, title: esc(h.title), sub: `${short(h.paid)} / ${short(h.due)}`, val: payPill(h) })).join("");
  const eff = x.own_fee != null ? "shaxsiy narx" : x.class_fee ? "sinf narxi" : "umumiy narx";
  const html = `<div class="hero"><div class="avatar" style="background:linear-gradient(135deg,${hue(x.name)},var(--button))">${esc(initials(x.name))}</div><div class="name">${esc(x.name)}</div>
      <div class="hint">${x.class_name ? "🎓 " + esc(x.class_name) : ""}</div></div>` + monthNav(x, (mm) => `#/payu/${uid}/${mm}`) +
    section("Hisob", cell({ icon: "tasks", color: "var(--blue)", title: "To'lash kerak", sub: x.base ? `${som(x.base)} (${eff})${x.discount ? ` − ${x.discount}%` : ""}` : "Narx belgilanmagan", val: `<b>${som(x.due)}</b>`, chev: false, wrap: true }) +
      cell({ icon: "check", color: "var(--green)", title: "To'langan", val: `<b>${som(x.paid)}</b>`, chev: false }) +
      cell({ icon: "flag", color: x.left ? "var(--red)" : "var(--green)", title: "Qoldi", val: `<b style="color:${x.left ? "var(--red)" : "var(--green)"}">${som(x.left)}</b>`, chev: false })) +
    section("To'lovlar · " + x.title, payRows, payRows ? "Xato kiritilgan to'lovni bosib o'chirishingiz mumkin." : "") +
    section("Yangi to'lov", `<input id="pamt" class="field" inputmode="numeric" placeholder="Summa, so'm" value="${x.left || ""}"><input id="pnote" class="field" maxlength="200" placeholder="Izoh (ixtiyoriy): naqd, Click…">
      <label style="display:flex;gap:10px;align-items:center;padding:12px 16px;border-top:.5px solid var(--sep)"><input type="checkbox" id="pnotify" checked> O'quvchiga xabar yuborish</label>`,
      "Qisman to'lov ham bo'ladi: summa yozilib, qolgani qarz bo'lib turadi.") +
    section("Narx va chegirma", `<input id="pfee" class="field" inputmode="numeric" placeholder="Shaxsiy narx (bo'sh = ${som(x.class_fee || x.default_fee)})" value="${x.own_fee != null ? x.own_fee : ""}"><input id="pdisc" class="field" inputmode="numeric" placeholder="Chegirma, %" value="${x.discount || ""}">` +
      cell({ action: "savefee", id: uid, title: "Narx va chegirmani saqlash", cls: "link center", chev: false })) +
    (x.left > 0 ? section("", cell({ action: "payremind", id: uid, data: m, icon: "bell", color: "var(--orange)", title: "Qarz haqida eslatish", sub: "O'quvchiga xabar yuboriladi", chev: false })) : "") +
    section("Oxirgi oylar", hist);
  return { html, after: () => setMain("💰 To'lovni qo'shish", async () => {
    const amount = document.getElementById("pamt").value.trim();
    if (!/^\d[\d\s]*$/.test(amount) || !Number(amount.replace(/\s/g, ""))) { notify("error"); return alertBox("Summani raqam bilan kiriting"); }
    progress(true);
    try { await api(`/pay/${uid}/add`, { method: "POST", body: { month: m, amount, note: document.getElementById("pnote").value, notify: document.getElementById("pnotify").checked } }); notify("success"); toast("✅ To'lov qo'shildi"); route(); }
    catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
  }) };
}

async function payCfgPage() {
  const r = await api("/pay");
  const html = section("Umumiy oylik narx", `<input id="cfee" class="field" inputmode="numeric" placeholder="So'm, masalan 300000" value="${r.settings.default_fee || ""}">`,
      "Sinf yoki o'quvchi uchun alohida narx bo'lmasa, shu narx olinadi.") +
    section("Eslatma kuni", `<input id="cday" class="field" inputmode="numeric" placeholder="Oyning nechanchi kuni (1–28), 0 = o'chiq" value="${r.settings.remind_day || ""}">`,
      "Shu kuni soat 10:00 dan keyin qarzdor o'quvchilarga bot bir marta eslatma yuboradi. O'qituvchilarga xulosa boradi.") +
    section("", cell({ href: "#/classes", icon: "cls", color: "var(--purple)", title: "Sinf narxlari", sub: "Har sinf uchun alohida narx sinf sozlamasida" }));
  return { html, after: () => setMain("Saqlash", async () => {
    progress(true);
    try { await api("/pay/settings", { method: "POST", body: { default_fee: document.getElementById("cfee").value, remind_day: document.getElementById("cday").value } }); notify("success"); toast("✅ Saqlandi"); location.replace("#/pay"); }
    catch (e) { notify("error"); alertBox(e.message); } finally { progress(false); }
  }) };
}

async function myPayPage() {
  const r = await api("/mypay");
  const n = r.now, [label, color] = PAYST[n.status];
  const head = n.status === "none" ? empty("💰", "Narx belgilanmagan", "O'qituvchingiz belgilagach shu yerda ko'rinadi") :
    `<div class="hero"><div class="points">${som(n.left)} <small>qoldi</small></div><div class="hint">${esc(r.title)}</div><div style="margin-top:8px"><span class="pill ${color}">${label}</span></div></div>` +
    section("Bu oy", cell({ icon: "tasks", color: "var(--blue)", title: "To'lash kerak", sub: n.discount ? `Chegirma ${n.discount}%` : "", val: `<b>${som(n.due)}</b>`, chev: false }) +
      cell({ icon: "check", color: "var(--green)", title: "To'langan", val: `<b>${som(n.paid)}</b>`, chev: false }));
  const pays = r.payments.map((p) => cell({ icon: "coin", color: "var(--green)", title: som(p.amount), sub: dt(p.created_at) + (p.note ? " · " + esc(p.note) : ""), chev: false, wrap: true })).join("");
  const hist = r.history.map((h) => cell({ title: esc(h.title), sub: `${short(h.paid)} / ${short(h.due)}`, val: payPill(h), chev: false })).join("");
  return head + section("To'lovlarim · " + r.title, pays) + section("Oxirgi oylar", hist);
}

async function teachersBlock() {
  const t = await api("/teachers");
  return section("👨‍🏫 Qo'shimcha o'qituvchilar", t.items.map((x) => cell({ action: "rmteacher", id: x.id, icon: "people", color: "var(--teal)", title: esc(x.name || String(x.id)), sub: "Olib tashlash uchun bosing · " + x.id, chev: false })).join("") +
      `<input id="tch" class="field" placeholder="@username yoki Telegram ID">` + cell({ action: "addteacher", title: "O'qituvchi qo'shish", cls: "link center", chev: false }),
    "Qo'shiladigan odam avval botga /start bosgan bo'lishi kerak. U o'quvchilarning ishlarini tekshira oladi va vazifa bera oladi.");
}

async function settingsPage() {
  const s = await api("/settings");
  const st = (c) => (c.id ? (c.title ? esc(c.title) : '<span style="color:var(--destructive)">Kirib bo\'lmadi</span>') : "Ulanmagan");
  return section("Baza kanali", cell({ icon: "box", color: "var(--blue)", title: st(s.channel), sub: s.channel.id ? String(s.channel.id) : "Ma'lumotlar zahirasi shu yopiq kanalda saqlanadi", chev: false, wrap: true }) +
      `<input id="ch" class="field" inputmode="numeric" placeholder="Kanal ID: -100…">` + cell({ action: "setch", title: "Kanalni ulash", cls: "link center", chev: false }),
      "Botni kanalga admin qiling (xabar yuborish va tahrirlash huquqlari bilan), so'ng ID ni kiriting. Yoki botni admin qilganingizda botdagi tasdiqlash tugmasini bosing.") +
    section("O'quvchilar guruhi", cell({ icon: "people", color: "var(--green)", title: st(s.group), sub: s.group.id ? String(s.group.id) : "", chev: false }) +
      `<input id="gr" class="field" inputmode="numeric" placeholder="Guruh ID: -100…">` + cell({ action: "setgr", title: "Guruhni ulash", cls: "link center", chev: false })) + (ME.owner ? await teachersBlock() : "");
}

/* ---------- Marshrutlash va o'tish animatsiyalari ---------- */
const REDUCE = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
const EASE = "cubic-bezier(.22,.8,.24,1)";
const ROOTS = { admin: { "": 0, review: 1, stats: 2, more: 3 }, user: { "": 0, profile: 1, ranking: 2 } };
const SEGS = { review: { graded: 1, redo: 2 }, stats: { tasks: 1, top: 2, missing: 3 }, ranking: { week: 1 }, inbox: { all: 1 } };
let prevMeta = null, saved = {}, prevSeg = {};

/* Manzildan: bo'lim (tab), chuqurlik (level), segment tartibi */
function metaOf(h) {
  const [, a = "", b = "", c = ""] = h.split("/");
  const roots = ME && ME.admin ? ROOTS.admin : ROOTS.user;
  const isId = /^\d+$/.test(b);
  if (a === "submit") return { h, level: 2, tab: -1, seg: 0, key: "submit" };
  if (["task", "new", "edit", "announce", "feedback", "inbox", "students", "student", "classes", "class", "settings", "pay", "payu", "paycfg", "mypay"].includes(a) || (a === "review" && isId)) return { h, level: 1, tab: -1, seg: 0, key: a };
  return { h, level: 0, tab: roots[a] ?? 0, seg: (SEGS[a] || {})[b] || 0, key: a };
}
/* Mantiqiy "orqaga" manzili: ilovadan chiqib ketmaydi */
function parentOf(h) {
  const [, a = "", b = "", c = ""] = h.split("/");
  if (a === "payu") return "#/pay/" + c;
  if (a === "paycfg") return "#/pay";
  if (a === "pay") return "#/more";
  if (a === "mypay") return "#/profile";
  if (a === "submit" || a === "edit") return "#/task/" + b;
  if (a === "review" && /^\d+$/.test(b)) return "#/review";
  if (a === "inbox" && /^\d+$/.test(b)) return "#/inbox";
  if (a === "feedback") return ME && ME.admin ? "#/more" : "#/profile";
  if (a === "inbox") return "#/more";
  if (a === "student") return "#/students";
  if (a === "class") return "#/classes";
  if (a === "classes") return "#/students";
  if (a === "students" || a === "settings" || a === "announce") return "#/more";
  return "#/";
}
function goBack() { location.replace(parentOf(location.hash.slice(1) || "/")); }
if (tg) { try { tg.BackButton.onClick(goBack); } catch (_) {} }

function direction(prev, next, forced) {
  if (!prev || REDUCE) return "none";
  if (forced === "next") return "next";
  if (next.level > prev.level) return "push";
  if (next.level < prev.level) return "pop";
  if (next.level === 0) {
    if (next.tab !== prev.tab) return next.tab > prev.tab ? "tabL" : "tabR";
    if (next.seg !== prev.seg) return next.seg > prev.seg ? "segL" : "segR";
    return "fade";
  }
  return "fade";
}
const ANIM = {
  push: [[{ transform: "translateX(100%)" }, { transform: "none" }], [{ transform: "none", opacity: 1 }, { transform: "translateX(-28%)", opacity: .55 }]],
  pop: [[{ transform: "translateX(-28%)", opacity: .55 }, { transform: "none", opacity: 1 }], [{ transform: "none" }, { transform: "translateX(100%)" }]],
  tabL: [[{ transform: "translateX(100%)" }, { transform: "none" }], [{ transform: "none" }, { transform: "translateX(-100%)" }]],
  tabR: [[{ transform: "translateX(-100%)" }, { transform: "none" }], [{ transform: "none" }, { transform: "translateX(100%)" }]],
  segL: [[{ transform: "translateX(36px)", opacity: 0 }, { transform: "none", opacity: 1 }], [{ opacity: 1 }, { opacity: 0 }]],
  segR: [[{ transform: "translateX(-36px)", opacity: 0 }, { transform: "none", opacity: 1 }], [{ opacity: 1 }, { opacity: 0 }]],
  next: [[{ transform: "translateX(64px)", opacity: 0 }, { transform: "none", opacity: 1 }], [{ transform: "none", opacity: 1 }, { transform: "translateX(-64px)", opacity: 0 }]],
  fade: [[{ opacity: 0 }, { opacity: 1 }], [{ opacity: 1 }, { opacity: 0 }]],
};
const DUR = { push: 320, pop: 300, tabL: 280, tabR: 280, segL: 230, segR: 230, next: 260, fade: 180 };

function enhance(root) {
  root.querySelectorAll(".bar > i[data-w]").forEach((el) => requestAnimationFrame(() => requestAnimationFrame(() => (el.style.width = el.dataset.w + "%"))));
  root.querySelectorAll(".section > .cell, .section > a.cell").forEach((el, i) => { if (i < 14) { el.style.setProperty("--i", i); el.classList.add("rise"); } });
  root.querySelectorAll(".seg[data-key]").forEach((sg) => { // sirpanuvchan tanlov (iOS uslubida)
    const on = sg.querySelector("a.on"); if (!on) return;
    const th = document.createElement("i"); th.className = "thumb"; sg.prepend(th);
    const to = { l: on.offsetLeft, w: on.offsetWidth }, from = prevSeg[sg.dataset.key];
    th.style.cssText = `left:${(from || to).l}px;width:${(from || to).w}px`;
    if (from && !REDUCE) { th.getBoundingClientRect(); th.style.transition = "left .28s " + EASE + ", width .28s " + EASE; requestAnimationFrame(() => (th.style.cssText += `;left:${to.l}px;width:${to.w}px`)); }
    prevSeg[sg.dataset.key] = to;
  });
}

function swap(html, meta, dir) {
  const old = $app.querySelector(".page");
  const neu = document.createElement("div"); neu.className = "page"; neu.innerHTML = html;
  const sy = window.scrollY;
  if (prevMeta) saved[prevMeta.h] = sy;
  if (!old || dir === "none") { $app.innerHTML = ""; $app.appendChild(neu); window.scrollTo(0, 0); enhance(neu); return neu; }
  old.style.cssText = `position:fixed;left:0;right:0;top:${12 - sy}px;pointer-events:none`;
  old.classList.add("leaving");
  // Eski sahifa animatsiya tugaguncha DOM da turadi: dublikat id va tugmalar yangi sahifaga xalaqit bermasin
  old.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
  old.querySelectorAll("[data-action]").forEach((el) => el.removeAttribute("data-action"));
  $app.appendChild(neu);
  window.scrollTo(0, dir === "pop" ? saved[meta.h] || 0 : 0);
  enhance(neu);
  const [inKf, outKf] = ANIM[dir], opt = { duration: DUR[dir], easing: EASE, fill: "both" };
  const top = dir === "pop" ? old : dir === "push" ? neu : null; // ustida suriladigan sahifa soya tashlaydi
  if (top) top.classList.add("over");
  neu.animate(inKf, opt); neu.style.willChange = "transform, opacity";
  const out = old.animate(outKf, opt);
  const done = () => { old.remove(); neu.getAnimations().forEach((an) => an.cancel()); neu.style.willChange = ""; neu.classList.remove("over"); };
  out.onfinish = done; out.oncancel = done;
  return neu;
}

let loadTimer = 0;
const $load = document.getElementById("loadbar");
async function route(forced) {
  const my = ++token;
  clearMain();
  const h = (location.hash || "#/").slice(1) || "/";
  const [, a, b, c] = h.split("/");
  clearTimeout(loadTimer); loadTimer = setTimeout(() => $load.classList.add("on"), 220);
  let tab = "tasks", out;
  try {
    if (!ME) { ME = await api("/me"); }
    const adm = ME.admin;
    if (!a) { tab = "tasks"; out = adm ? await adminTasks() : await studentTasks(); }
    else if (a === "profile" && !adm) { tab = "profile"; out = (await profilePage()) + section("", cell({ href: "#/feedback", icon: "chat", color: "var(--blue)", title: "Muammo yoki taklif yuborish", sub: "Bot haqida fikringizni yozing" }) + cell({ href: "#/mypay", icon: "coin", color: "var(--green)", title: "To'lovlarim", sub: "Oylik to'lov holati" })); }
    else if (a === "ranking") { tab = "ranking"; out = await rankingPage(b || ""); }
    else if (a === "task") { out = await taskPage(b); }
    else if (a === "submit" && !adm) { out = await submitPage(b); }
    else if (a === "new" && adm) { out = await newTaskPage(); }
    else if (a === "edit" && adm) { out = await taskForm(b); }
    else if (a === "announce" && adm) { out = await announcePage(); }
    else if (a === "student" && adm) { out = await studentPage(b); }
    else if (a === "classes" && adm) { out = await classesPage(); }
    else if (a === "class" && adm) { out = await classForm(b); }
    else if (a === "feedback") { out = await feedbackPage(); }
    else if (a === "inbox" && adm) { out = /^\d+$/.test(b) ? await inboxItem(b) : await inboxPage(b || ""); }
    else if (a === "review" && adm) { tab = "review"; out = !b || b === "graded" || b === "redo" ? await reviewTab(b || "pending", Number(c || 0)) : await reviewOne(b); if (b && !["graded", "redo"].includes(b)) tab = null; }
    else if (a === "stats" && adm) { tab = "stats"; out = await statsPage(b || "home"); }
    else if (a === "more" && adm) { tab = "more"; out = await morePage(); }
    else if (a === "students" && adm) { out = await studentsPage(); }
    else if (a === "pay" && adm) { out = await payPage(/^\d{4}-\d{2}$/.test(b || "") ? b : "", c || ""); }
    else if (a === "payu" && adm) { out = await payUser(b, c); }
    else if (a === "paycfg" && adm) { out = await payCfgPage(); }
    else if (a === "mypay" && !adm) { out = await myPayPage(); }
    else if (a === "settings" && adm) { out = await settingsPage(); }
    else { location.replace("#/"); return; }
  } catch (e) {
    if (my !== token) return;
    clearTimeout(loadTimer); $load.classList.remove("on");
    $app.innerHTML = `<div class="page">${empty("⚠️", "Xatolik", e.message)}<button class="btn secondary" onclick="location.reload()">Qayta urinish</button></div>`; hideTabs(); back(false); return;
  }
  if (my !== token) return;
  clearTimeout(loadTimer); $load.classList.remove("on");
  const meta = metaOf(h), dir = direction(prevMeta, meta, forced);
  const tabless = meta.level > 0;
  currentTab = tab;
  tabless ? hideTabs() : showTabs(tab);
  back(tabless);
  swap(typeof out === "string" ? out : out.html, meta, dir);
  prevMeta = meta;
  if (out.after) out.after();
}

/* ---------- Surish (swipe) orqali almashtirish ---------- */
let tx = null;
document.addEventListener("touchstart", (e) => {
  if (e.touches.length !== 1 || (e.target.closest && e.target.closest("input, textarea, select, [data-noswipe]"))) { tx = null; return; }
  const t = e.touches[0]; tx = { x: t.clientX, y: t.clientY, t: Date.now() };
}, { passive: true });
document.addEventListener("touchend", (e) => {
  if (!tx || !prevMeta || !ME) return;
  const t = e.changedTouches[0], dx = t.clientX - tx.x, dy = t.clientY - tx.y, dt = Date.now() - tx.t; tx = null;
  if (Math.abs(dx) < 56 || Math.abs(dx) < Math.abs(dy) * 1.7 || dt > 700) return;
  const left = dx < 0;
  if (prevMeta.level > 0) { if (!left) goBack(); return; } // o'ngga surish: orqaga
  const segs = [...document.querySelectorAll(".page:not(.leaving) .seg[data-key] a")];
  const cur = segs.findIndex((a) => a.classList.contains("on"));
  if (segs.length && cur >= 0 && segs[cur + (left ? 1 : -1)]) { haptic(); location.replace(segs[cur + (left ? 1 : -1)].getAttribute("href")); return; }
  const tabs = [...$tabs.querySelectorAll("a")], ti = tabs.findIndex((a) => a.classList.contains("on"));
  const nxt = tabs[ti + (left ? 1 : -1)];
  if (nxt && ti >= 0) { haptic(); location.replace(nxt.getAttribute("href")); }
}, { passive: true });
document.addEventListener("touchcancel", () => (tx = null), { passive: true });

/* ---------- Harakatlar ---------- */
document.addEventListener("click", async (e) => {
  const el = e.target.closest("[data-action]"); if (!el) return;
  haptic();
  const act = el.dataset.action;
  try {
    if (act === "pick") document.getElementById("file").click();
    else if (act === "delfile") { if (await confirmBox("Fayl o'chirilsinmi?")) { const tid = location.hash.split("/")[2]; await api(`/tasks/${tid}/files/${el.dataset.id}/delete`, { method: "POST" }); notify("success"); route(); } }
    else if (act === "unpick") { picked.splice(+el.dataset.id, 1); refreshPicked(); }
    else if (act === "close") { if (await confirmBox("Vazifani yopasizmi? O'quvchilar uni endi topshira olmaydi.")) { await api(`/tasks/${el.dataset.id}/close`, { method: "POST" }); toast("🔒 Vazifa yopildi"); location.hash = "#/"; } }
    else if (act === "del") { if (await confirmBox("Vazifa butunlay o'chirilsinmi? Bu qaytarilmaydi.")) { await api(`/tasks/${el.dataset.id}/delete`, { method: "POST" }); notify("success"); toast("🗑 O'chirildi"); location.hash = "#/"; } }
    else if (act === "setcls") { await api(`/students/${el.dataset.id}/class`, { method: "POST", body: { class_id: +el.dataset.cls } }); notify("success"); toast("✅ Sinf o'zgartirildi"); location.replace("#/students"); }
    else if (act === "delcls") { if (await confirmBox("Sinf o'chirilsinmi? O'quvchilar sinfsiz bo'lib qoladi.")) { await api(`/classes/${el.dataset.id}/delete`, { method: "POST" }); notify("success"); toast("🗑 O'chirildi"); location.replace("#/classes"); } }
    else if (act === "addteacher") { const v = document.getElementById("tch").value.trim(); if (!v) return; const r = await api("/teachers", { method: "POST", body: { who: v } }); notify("success"); toast(`✅ ${r.name} o'qituvchi qilindi`); route(); }
    else if (act === "rmteacher") { if (await confirmBox("O'qituvchi huquqi olib tashlansinmi?")) { await api(`/teachers/${el.dataset.id}/delete`, { method: "POST" }); notify("success"); route(); } }
    else if (act === "fbdone") { await api(`/inbox/${el.dataset.id}/reply`, { method: "POST", body: { text: "" } }); notify("success"); toast("✅ Belgilandi"); location.replace("#/inbox"); }
    else if (act === "journal") { toast("Tayyorlanmoqda…"); await api("/journal", { method: "POST" }); notify("success"); toast("📒 Jurnal Telegram chatiga yuborildi"); }
    else if (act === "delpay") { if (await confirmBox("To'lov o'chirilsinmi?")) { await api(`/payments/${el.dataset.id}/delete`, { method: "POST" }); notify("success"); toast("🗑 O'chirildi"); route(); } }
    else if (act === "savefee") { await api(`/pay/${el.dataset.id}/fee`, { method: "POST", body: { fee: document.getElementById("pfee").value, discount: document.getElementById("pdisc").value } }); notify("success"); toast("✅ Saqlandi"); route(); }
    else if (act === "payremind") { await api(`/pay/${el.dataset.id}/remind?month=${el.dataset.cls}`, { method: "POST" }); notify("success"); toast("🔔 Eslatma yuborildi"); }
    else if (act === "payxl") { toast("Tayyorlanmoqda…"); await api(`/pay/excel?month=${el.dataset.id}`, { method: "POST" }); notify("success"); toast("📒 Excel Telegram chatiga yuborildi"); }
    else if (act === "dl") { toast("Yuklanmoqda…"); const url = await fileUrl(el.dataset.id); const a = document.createElement("a"); a.href = url; a.download = "fayl"; document.body.appendChild(a); a.click(); a.remove(); }
    else if (act === "backup") { if (await confirmBox("Zahira nusxa kanalga va sizga yuborilsinmi?")) { toast("Yuborilmoqda…"); const r = await api("/backup", { method: "POST" }); notify("success"); toast(r.channel ? "✅ Kanalga va sizga yuborildi" : "Sizga yuborildi (kanal ulanmagan)"); } }
    else if (act === "setch" || act === "setgr") {
      const v = document.getElementById(act === "setch" ? "ch" : "gr").value.trim();
      const r = await api(act === "setch" ? "/settings/channel" : "/settings/group", { method: "POST", body: { chat_id: v } });
      notify("success"); alertBox(r.message); route();
    }
  } catch (err) { notify("error"); alertBox(err.message); }
});

/* ---------- Boshlash ---------- */
if (tg) {
  tg.ready(); tg.expand();
  try { tg.setHeaderColor("secondary_bg_color"); tg.setBackgroundColor("secondary_bg_color"); tg.setBottomBarColor("bottom_bar_bg_color"); } catch (_) {}
  try { tg.disableVerticalSwipes(); } catch (_) {}
}
if (!tg || !tg.initData) {
  $app.innerHTML = empty("📱", "Telegram ichida oching", "Bu ilova faqat Telegram botidagi «Ilova» tugmasi orqali ishlaydi.");
} else {
  $app.innerHTML = '<div class="page"><div class="spin"></div></div>';
  window.addEventListener("hashchange", () => route());
  route();
}
})();
