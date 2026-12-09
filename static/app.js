/* 报价竞拍系统 - 通用前端逻辑 */
let ME = null;          // 当前登录人
let CUR_TAB = "";

function esc(s) {
  if (s === null || s === undefined) return "";
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function fmt(s) { return s ? esc(s.replace("T", " ")) : "-"; }

async function api(path, method = "GET", body = null) {
  const opt = { method, credentials: "same-origin", headers: { "Content-Type": "application/json" } };
  if (body) opt.body = JSON.stringify(body);
  const r = await fetch(path, opt);
  let j;
  try { j = await r.json(); } catch (e) { j = { ok: false, message: "服务器响应异常" }; }
  return j;
}

function showModal(html) {
  document.getElementById("modal-root").innerHTML =
    `<div class="modal-mask" onclick="if(event.target===this)closeModal()"><div class="modal">${html}</div></div>`;
}
function closeModal() { document.getElementById("modal-root").innerHTML = ""; }
function confirmModal(title, msg, okLabel, onOk) {
  showModal(`<h3>${esc(title)}</h3><p style="margin:12px 0;color:#555;line-height:1.7">${msg}</p>
    <div class="actions"><button class="btn btn-ghost" onclick="closeModal()">取消</button>
    <button class="btn btn-primary" id="cm-ok">${esc(okLabel || "确认")}</button></div>`);
  document.getElementById("cm-ok").onclick = () => { closeModal(); onOk(); };
}
function toast(msg, ok = true) {
  const d = document.createElement("div");
  d.style.cssText = "position:fixed;top:20px;left:50%;transform:translateX(-50%);z-index:999;padding:10px 22px;border-radius:6px;color:#fff;font-size:14px;box-shadow:0 4px 12px rgba(0,0,0,.2)";
  d.style.background = ok ? "#20b26b" : "#e5484d";
  d.textContent = msg;
  document.body.appendChild(d);
  setTimeout(() => d.remove(), 2600);
}
function statusTag(s) {
  const m = {
    active: ["green", "进行中"], disabled: ["orange", "已停用"], deleted: ["red", "已删除"],
    finished: ["gray", "已结束"], expired: ["gray", "已失效"], sub: ["blue", "子管理员"], super: ["blue", "总管理员"]
  };
  const [c, t] = m[s] || ["gray", s];
  return `<span class="tag tag-${c}">${t}</span>`;
}

function showLogin() {
  document.getElementById("login").classList.remove("hidden");
  document.getElementById("main").classList.add("hidden");
}
function showMain() {
  document.getElementById("login").classList.add("hidden");
  document.getElementById("main").classList.remove("hidden");
  document.getElementById("who").textContent = ME.name || "";
  document.getElementById("btn-chpwd").classList.toggle("hidden", ME.type !== "admin");
  if (ME.type === "admin") renderAdmin();
  else renderCustomer();
}

/* 管理员修改自己的登录密码 */
function showChangePwd() {
  showModal(`
    <h3>修改登录密码</h3>
    <div class="field"><label>原密码 <span style="color:#e5484d">*</span></label><input id="cp-old" type="password" placeholder="请输入原密码"></div>
    <div class="field"><label>新密码（至少6位）<span style="color:#e5484d">*</span></label><input id="cp-new" type="password" placeholder="请输入新密码"></div>
    <div class="field"><label>确认新密码 <span style="color:#e5484d">*</span></label><input id="cp-new2" type="password" placeholder="请再次输入新密码"></div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveChangePwd()">确认修改</button>
    </div>`);
}

async function saveChangePwd() {
  const oldp = document.getElementById("cp-old").value;
  const np = document.getElementById("cp-new").value;
  const np2 = document.getElementById("cp-new2").value;
  if (!oldp) { toast("请输入原密码", false); return; }
  if (np.length < 6) { toast("新密码至少 6 位", false); return; }
  if (np !== np2) { toast("两次输入的新密码不一致", false); return; }
  const r = await api("/api/change-password", "POST", { old_password: oldp, new_password: np });
  if (r.ok) {
    toast("密码修改成功");
    closeModal();
    // 修改成功后自动登出，用新密码重新登录
    await doLogout();
  } else {
    toast(r.message || "修改失败", false);
  }
}

async function doLogin() {
  const u = document.getElementById("lg-user").value.trim();
  const p = document.getElementById("lg-pass").value;
  const msg = document.getElementById("lg-msg");
  msg.classList.add("hidden");
  if (!u || !p) { msg.textContent = "请输入账号和密码"; msg.classList.remove("hidden"); return; }
  const r = await api("/api/login", "POST", { username: u, password: p });
  if (!r.ok) { msg.textContent = r.message || "登录失败"; msg.classList.remove("hidden"); return; }
  ME = r;
  showMain();
}
async function doLogout() {
  await api("/api/logout", "POST");
  ME = null;
  document.getElementById("lg-pass").value = "";
  showLogin();
}

function switchTab(key, renderFn) {
  CUR_TAB = key;
  document.querySelectorAll("#nav .tab").forEach(t => t.classList.toggle("active", t.dataset.key === key));
  renderFn();
}

document.addEventListener("keydown", e => {
  if (e.key === "Enter" && !document.getElementById("login").classList.contains("hidden")) doLogin();
});

/* 启动：尝试取当前会话 */
(async function boot() {
  const r = await api("/api/me");
  if (r.ok) { ME = r; showMain(); }
  else showLogin();
})();

/* 竞拍毫秒级倒计时（客户页 / 管理后台详情页共用） */
let __cdTimer = null;
let __serverOffset = 0;
function syncServerTime(ms) {
  const n = Number(ms);
  if (n > 0) __serverOffset = n - Date.now();
}
function startCountdown(endStr, elId) {
  stopCountdown();
  const end = new Date((endStr || "").replace(" ", "T")).getTime();
  const el = document.getElementById(elId);
  if (!el || isNaN(end)) return;
  const tick = () => {
    const d = end - (Date.now() + __serverOffset);
    if (d <= 0) {
      el.textContent = "已结束";
      clearInterval(__cdTimer);
      __cdTimer = null;
      return;
    }
    const ms = d % 1000, s = Math.floor(d / 1000) % 60,
          m = Math.floor(d / 60000) % 60, h = Math.floor(d / 3600000);
    el.textContent = `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${String(ms).padStart(3, "0")}`;
  };
  tick();
  __cdTimer = setInterval(tick, 50);
}
function stopCountdown() { if (__cdTimer) { clearInterval(__cdTimer); __cdTimer = null; } }
