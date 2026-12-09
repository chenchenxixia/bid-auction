/* 管理员界面：导航 + 报价单列表 + 新建报价单 */
function nowLocal(offsetMin) {
  const d = new Date(Date.now() + (offsetMin || 0) * 60000);
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function adminNav() {
  const tabs = [{ k: "orders", t: "竞拍报价管理" }, { k: "clients", t: "客户管理" }, { k: "report", t: "报表查询" }, { k: "logs", t: "操作日志" }];
  if (ME.role === "super") tabs.push({ k: "subadmins", t: "子管理员" });
  return tabs.map(t => `<div class="tab ${CUR_TAB === t.k ? "active" : ""}" data-key="${t.k}" onclick="${t.k === "orders" ? "loadOrders()" : t.k === "clients" ? "loadClients()" : t.k === "report" ? "loadReport()" : t.k === "logs" ? "loadLogs()" : "loadSubadmins()"}">${t.t}</div>`).join("");
}

function renderAdmin() {
  document.getElementById("nav").innerHTML = adminNav();
  loadOrders();
}

async function loadOrders() {
  CUR_TAB = "orders";
  document.getElementById("nav").innerHTML = adminNav();
  const page = document.getElementById("page");
  const q = (document.getElementById("sr-q") && document.getElementById("sr-q").value.trim()) || "";
  const date = (document.getElementById("sr-date") && document.getElementById("sr-date").value) || "";
  page.innerHTML = `<div class="card"><div class="muted">加载中…</div></div>`;
  const qs = new URLSearchParams({ q, date }).toString();
  const r = await api("/api/admin/orders?" + qs);
  if (!r.ok) { page.innerHTML = `<div class="card"><div class="notice notice-danger">${esc(r.message)}</div></div>`; return; }
  let rows = r.orders.map(o => `
    <tr>
      <td>${esc(o.order_no || "#" + o.id)}</td>
      <td>${esc(o.title)}</td>
      <td>${esc(o.material_name)}</td>
      <td>${fmt(o.bid_start_time)}</td>
      <td>${fmt(o.bid_end_time)}</td>
      <td>${fmt(o.created_at)}</td>
      <td>${o.cust_cnt}</td>
      <td>${o.bid_cnt}</td>
      <td>${statusTag(o.status)}</td>
      <td style="white-space:nowrap;display:flex;gap:8px">
        <button class="btn btn-ghost" onclick="showOrderDetail(${o.id})">查看</button>
        <button class="btn btn-ghost" onclick="editOrder(${o.id})">修改</button>
        ${o.status === "active" ? `<button class="btn btn-warn" onclick="toggleOrder(${o.id},'disabled')">停用</button>` : ""}
        ${o.status === "disabled" ? `<button class="btn btn-success" onclick="toggleOrder(${o.id},'active')">启用</button>` : ""}
        <button class="btn btn-danger" onclick="deleteOrder(${o.id})">删除</button>
      </td>
    </tr>`).join("");
  const isM = window.innerWidth <= 768;
  const cards = r.orders.map(o => `
    <div class="order-card" onclick="showOrderDetail(${o.id})">
      <div class="oc-no">${esc(o.order_no || "#" + o.id)}</div>
      <div class="oc-title">${esc(o.title)}</div>
      <div class="oc-meta"><span>物料：${esc(o.material_name)}</span><span>日期：${esc(o.order_date || "-")}</span></div>
      <div class="oc-meta2">
        <div class="oc-mrow"><span>参与客户：${o.cust_cnt}</span><span>已报价：${o.bid_cnt}</span></div>
        <div class="oc-mrow">报价开始时间：${fmt(o.bid_start_time)}</div>
        <div class="oc-mrow">报价结束时间：${fmt(o.bid_end_time)}</div>
      </div>
    </div>`).join("");
  const searchBar = `
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
      <input id="sr-q" placeholder="编号 / 物料名称" value="${esc(q)}" style="flex:1;min-width:180px;padding:8px 10px;border:1px solid #d9dce1;border-radius:5px">
      <input id="sr-date" type="date" value="${esc(date)}" style="padding:8px 10px;border:1px solid #d9dce1;border-radius:5px">
      <button class="btn btn-primary" onclick="loadOrders()">搜索</button>
      <button class="btn btn-ghost" onclick="resetSearch()">重置</button>
    </div>`;
  const header = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px">
      <h2 style="margin:0">竞拍报价管理</h2>
      <button class="btn btn-primary" onclick="showCreateOrder()">+ ${isM ? "新建" : "新建报价单"}</button>
    </div>`;
  page.innerHTML = isM ? `
    <div class="card">${header}${searchBar}
      <div class="oc-list">${cards || `<div class="muted" style="text-align:center;padding:24px">暂无匹配报价单</div>`}</div>
    </div>` : `
    <div class="card">${header}${searchBar}
      <div class="overflow"><table>
        <thead><tr><th>编号</th><th>标题</th><th>物料</th><th>报价开始</th><th>报价截止</th><th>创建时间</th><th>参与客户</th><th>已报价</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="10" class="muted" style="text-align:center">暂无匹配报价单</td></tr>`}</tbody>
      </table></div>
    </div>`;
}

function resetSearch() {
  const a = document.getElementById("sr-q"); if (a) a.value = "";
  const b = document.getElementById("sr-date"); if (b) b.value = "";
  loadOrders();
}

let __actClients = [];
let __cpSel = [];   // 每个客商槽位已选客户（index -> client）
function coModeChange() {
  const f = document.getElementById("co-sp-f");
  if (f) f.classList.toggle("hidden", document.getElementById("co-mode").value !== "auction");
}
async function showCreateOrder() {
  const rc = await api("/api/admin/clients?status=active");
  __actClients = rc.ok ? rc.clients : [];
  showModal(`
    <h3>新建报价单</h3>
    <div class="form-row">
      <div class="field"><label>物料名称 <span style="color:#e5484d">*</span></label><input id="co-material" placeholder="如：废钢"></div>
      <div class="field"><label>规格（选填）</label><input id="co-spec" placeholder="如：Q235"></div>
      <div class="field"><label>数量（选填）</label><input id="co-quantity" placeholder="如：50"></div>
      <div class="field"><label>单位（选填）</label><input id="co-unit" placeholder="如：吨"></div>
      <div class="field full"><label>备注（选填）</label><input id="co-remark" placeholder="提货地点、付款方式等"></div>
      <div class="field"><label>竞拍方式</label>
        <select id="co-mode" onchange="coModeChange()">
          <option value="one_price">一口价（截止前可修改，截止时报价为准）</option>
          <option value="auction">竞拍（起拍价 +1/+3/+5/+10 元加价，最高价中标）</option>
        </select></div>
      <div class="field hidden" id="co-sp-f"><label>起拍价（元）<span style="color:#e5484d">*</span></label><input id="co-sp" type="number" step="0.01" min="0" placeholder="如：100"></div>
      <div class="field"><label>报价开始时间 <span style="color:#e5484d">*</span></label><input id="co-start" type="datetime-local" value="${nowLocal(0)}"></div>
      <div class="field"><label>报价截止时间 <span style="color:#e5484d">*</span></label><input id="co-end" type="datetime-local" value="${nowLocal(120)}"></div>
      <div class="field"><label>参与报价客户数量 <span style="color:#e5484d">*</span></label>
        <div style="display:flex;gap:8px"><input id="co-custnum" type="number" min="1" value="2" style="flex:1">
        <button class="btn btn-ghost" onclick="genCustInputs()">生成</button></div></div>
      <div class="field full"><label>参与报价客户 <span style="color:#e5484d">*</span>
        ${__actClients.length ? "" : `<span style="color:#e5484d;font-size:12px">（暂无启用客户，请先到「客户管理」添加）</span>`}
      </label><div id="co-custs"></div></div>
    </div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="createOrder()">发布并生成临时账号</button>
    </div>`);
  genCustInputs();
}

/* 可搜索客户下拉：输入客商简称/编号实时匹配，点击选中 */
function genCustInputs() {
  const n = Math.max(1, parseInt(document.getElementById("co-custnum").value || "1"));
  __cpSel = new Array(n).fill(null);
  let html = "";
  for (let i = 0; i < n; i++) {
    html += `<div class="cust-pick" style="margin-bottom:8px">
      <input class="cp-input" id="cp-input-${i}" placeholder="输入客商简称搜索选择" autocomplete="off"
        onfocus="cpOpen(${i})" oninput="cpFilter(${i},this.value)">
      <div class="cp-drop hidden" id="cp-drop-${i}"></div>
    </div>`;
  }
  document.getElementById("co-custs").innerHTML = html;
  // 默认空（不预选），由管理员点击/输入搜索选择
}

function cpOpen(i) { cpRender(i); }
function cpFilter(i, val) { cpRender(i); }
function cpPick(i, cid, silent) {
  const c = (__actClients || []).find(x => x.id === cid);
  if (!c) return;
  __cpSel[i] = c;
  const inp = document.getElementById("cp-input-" + i);
  if (inp) inp.value = c.client_name;
  const drop = document.getElementById("cp-drop-" + i);
  if (drop) drop.classList.add("hidden");
  if (!silent) toast(`已选择：${c.client_name}`);
}
function cpRender(i) {
  const inp = document.getElementById("cp-input-" + i);
  const drop = document.getElementById("cp-drop-" + i);
  if (!drop) return;
  const raw = inp.value.trim();
  const kw = raw.replace(/\s+/g, "");
  const list = (__actClients || []).filter(c => {
    if (!kw) return true;
    const s = (c.client_no + c.client_name).replace(/\s+/g, "");
    return s.includes(kw) || c.client_name.includes(raw) || c.client_no.includes(raw);
  });
  drop.innerHTML = list.length
    ? list.map(c => `<div class="cp-item" onclick="cpPick(${i},${c.id})">${esc(c.client_name)}</div>`).join("")
    : `<div class="cp-empty">无匹配客户</div>`;
  drop.classList.remove("hidden");
}
function cpHideAll() {
  document.querySelectorAll(".cp-drop").forEach(d => d.classList.add("hidden"));
}
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest(".cust-pick")) cpHideAll();
});

async function createOrder() {
  const customers = [];
  const n = Math.max(1, parseInt(document.getElementById("co-custnum").value || "1"));
  for (let i = 0; i < n; i++) {
    const c = __cpSel[i];
    if (c) customers.push({ client_id: c.id });
  }
  if (!customers.length) { toast("请选择参与报价的客户", false); return; }
  const mode = document.getElementById("co-mode").value;
  let start_price = null;
  if (mode === "auction") {
    const sp = parseFloat(document.getElementById("co-sp").value);
    if (!sp || sp <= 0) { toast("竞拍模式请填写起拍价（大于 0）", false); return; }
    start_price = sp;
  }
  const body = {
    material_name: document.getElementById("co-material").value.trim(),
    spec: document.getElementById("co-spec").value.trim(),
    quantity: document.getElementById("co-quantity").value.trim(),
    unit: document.getElementById("co-unit").value.trim(),
    remark: document.getElementById("co-remark").value.trim(),
    bid_start_time: document.getElementById("co-start").value,
    bid_end_time: document.getElementById("co-end").value,
    mode,
    start_price,
    customers,
  };
  const r = await api("/api/admin/orders", "POST", body);
  if (!r.ok) { toast(r.message || "创建失败", false); return; }
  showTempAccounts(r);
}

function showTempAccounts(r) {
  const list = r.accounts.map(a => `
    <tr><td>${esc(a.cust_name)}</td><td>${esc(a.username)}</td><td><code>${esc(a.password)}</code></td></tr>`).join("");
  showModal(`
    <h3>报价单已发布，临时账号如下（请线下分发给各客户）</h3>
    <div class="notice notice-info">报价单「${esc(r.title)}」编号 #${r.order_id}，请妥善保管并及时分发账号密码。</div>
    <div class="overflow"><table>
      <thead><tr><th>客户</th><th>账号</th><th>初始密码</th></tr></thead>
      <tbody>${list}</tbody>
    </table></div>
    <div class="actions"><button class="btn btn-primary" onclick="closeModal();loadOrders()">完成</button></div>`);
}
