/* 管理员界面：报价单详情（全部报价、高低价标识、标记中标、临时账号）、修改/删除/停用 */

async function showOrderDetail(id) {
  const page = document.getElementById("page");
  page.innerHTML = `<div class="card"><div class="muted">加载中…</div></div>`;
  const r = await api(`/api/admin/orders/${id}`);
  if (!r.ok) { page.innerHTML = `<div class="card"><div class="notice notice-danger">${esc(r.message)}</div></div>`; return; }
  syncServerTime(r.server_time);
  const o = r.order;
  const isAuc = o.mode === "auction";
  __curDetail = { isAuc, oid: o.id };
  let bidHead = isAuc
    ? `<thead><tr><th>客户</th><th>报价单价</th><th>最近提交时间</th><th>提交次数</th></tr></thead>`
    : `<thead><tr><th>客户</th><th>报价单价</th><th>备注</th><th>最近提交时间</th><th>提交次数</th><th>中标</th></tr></thead>`;
  const bidRows = bidRowsHtml(r.bids, r.min_bid_id, r.max_bid_id, r.winner_bid_id, isAuc, o.id);
  __detailCustomers = r.customers;
  const custRows = r.customers.map(c => {
    const st = c.status === "active" ? "启用" : c.status === "disabled" ? "停用" : "已失效";
    const stCls = c.status === "active" ? "tag-green" : "tag-orange";
    const btn = r.can_manage ? (c.status === "active"
      ? `<button class="btn btn-warn btn-sm" onclick="toggleCustomer(${o.id},${c.id},'disabled')">停用</button>`
      : c.status === "disabled"
        ? `<button class="btn btn-success btn-sm" onclick="toggleCustomer(${o.id},${c.id},'active')">启用</button>`
        : "") : "";
    const pwdCell = r.can_manage
      ? `<code>${esc(c.password_plain || "-")}</code>`
      : `<span class="muted">仅创建者可查看</span>`;
    const copyBtn = r.can_manage
      ? `<button class="btn btn-ghost btn-sm" onclick="copyAccount(${c.id})">信息复制</button>` : "";
    return `<tr><td>${esc(c.cust_name)}</td><td>${esc(c.username)}</td>
      <td>${pwdCell}</td>
      <td><span class="tag ${stCls}">${st}</span></td>
      <td style="white-space:nowrap;display:flex;gap:8px">
        ${copyBtn}
        ${btn}
      </td></tr>`;
  }).join("");

  page.innerHTML = `
    <div style="margin-bottom:12px"><button class="btn btn-ghost" onclick="loadOrders()">← 返回列表</button></div>
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <div>
          <h2 style="margin:0 0 8px">${esc(o.title)}</h2>
          <div style="margin-bottom:6px;font-size:14px;color:#475569">编号：${esc(o.order_no || "#" + o.id)}</div>
          <div style="font-size:14px;color:#475569">物料 ${esc(o.material_name)} ${o.spec ? "｜规格 " + esc(o.spec) : ""} ${o.quantity ? "｜数量 " + esc(o.quantity) + esc(o.unit || "") : ""}　${statusTag(o.status)}</div>
          <div style="margin-top:8px;font-size:14px;color:#475569">报价时间：${fmt(o.bid_start_time)} 至 ${fmt(o.bid_end_time)}</div>
          <div style="margin-top:8px;font-size:14px;color:#475569">竞拍方式：${o.mode === "auction" ? `竞拍（起拍价 ${esc(o.start_price)} 元）` : "一口价"}</div>
          ${o.mode === "auction" ? `<div style="margin-top:8px;font-size:14px;color:#475569">当前最高价：<b id="ad-top" style="color:#e5484d">${esc(r.current_top_price ?? o.start_price ?? 0)}</b> 元（实时）</div>
          <div style="margin-top:8px;font-size:14px;color:#475569">距结束：<b id="ad-count" style="color:#e5484d">--:--:--.---</b></div>` : ""}
          ${o.remark ? `<div style="margin-top:8px;font-size:14px;color:#475569">备注：${esc(o.remark)}</div>` : ""}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn btn-ghost" onclick="showBidEvents(${o.id})">报价流水</button>
          <button class="btn btn-ghost" onclick="showOrderLogs(${o.id})">修改记录</button>
          ${r.can_manage ? `
          <button class="btn btn-ghost" onclick="editOrder(${o.id})">修改</button>
          ${o.status === "active" ? `<button class="btn btn-warn" onclick="toggleOrder(${o.id},'disabled')">停用</button>` : ""}
          ${o.status === "disabled" ? `<button class="btn btn-success" onclick="toggleOrder(${o.id},'active')">启用</button>` : ""}
          ${ME.role === "super" ? `<button class="btn btn-ghost" onclick="showOwner(${o.id})">归属</button>` : ""}
          <button class="btn btn-ghost" onclick="showAuthorize(${o.id})">授权</button>
          <button class="btn btn-danger" onclick="deleteOrder(${o.id})">删除</button>` : ""}
        </div>
      </div>
    </div>
    <div class="card">
      <h2>全部报价（${r.bids.length} 家）<span class="muted">　绿色=最低价　黄色=最高价</span>
        ${isAuc ? `<span style="font-size:12px;color:#475569">　※ 竞拍按结束时最高价自动中标，无需手动设置</span>` : ""}
      </h2>
      <div class="overflow"><table>
        ${bidHead}
        <tbody id="bid-tbody">${bidRows}</tbody>
      </table></div>
    </div>
    <div class="card">
      <h2>临时账号（请线下分发）</h2>
      <div class="overflow"><table>
        <thead><tr><th>客户</th><th>账号</th><th>初始密码</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>${custRows}</tbody>
      </table></div>
    </div>`;
  if (isAuc) { startAdminStream(o.id); startCountdown(o.bid_end_time, "ad-count"); }
  else { stopAdminStream(); stopCountdown(); }
}

let __adStream = null;
let __adWanted = false;
let __adRetry = 0;
let __adTimer = null;
let __adPing = null;
let __adOid = null;
let __curDetail = null;
let __detailCustomers = [];
function bidRowsHtml(bids, minId, maxId, winnerId, isAuc, oid) {
  if (!bids || !bids.length) {
    return `<tr><td colspan="${isAuc ? 4 : 6}" class="muted" style="text-align:center">${isAuc ? "暂无客户出价" : "暂无客户报价"}</td></tr>`;
  }
  return bids.map(b => {
    let cls = "";
    if (b.id === minId) cls += " row-low";
    if (b.id === maxId) cls += " row-high";
    const isWin = b.id === winnerId;
    const winTag = isWin ? " " + statusTag("sub").replace("子管理员", "中标") : "";
    const tags = `${b.id === minId ? ` <span class="tag tag-green">最低</span>` : ""}${b.id === maxId ? ` <span class="tag tag-orange">最高</span>` : ""}`;
    if (isAuc) {
      return `<tr class="${cls}"><td>${esc(b.cust_name)}${winTag}</td><td><b>${esc(b.price)}</b>${tags}</td><td>${fmt(b.updated_at)}</td><td>${b.submit_count} 次</td></tr>`;
    }
    return `<tr class="${cls}"><td>${esc(b.cust_name)}${winTag}</td><td><b>${esc(b.price)}</b>${tags}</td><td>${esc(b.remark || "-")}</td><td>${fmt(b.updated_at)}</td><td>${b.submit_count} 次</td><td>${isWin ? `<button class="btn btn-ghost btn-sm" onclick="markWinner(${oid}, null)">取消中标</button>` : `<button class="btn btn-primary btn-sm" onclick="markWinner(${oid}, ${b.id})">设为中标</button>`}</td></tr>`;
  }).join("");
}
function startAdminStream(id) {
  if (__adWanted && __adOid === id && __adStream &&
      (__adStream.readyState === WebSocket.CONNECTING || __adStream.readyState === WebSocket.OPEN)) return;
  __adWanted = true;
  __adOid = id;
  __adRetry = 0;
  connectAdminStream();
}
function connectAdminStream() {
  if (!__adWanted || !__adOid) return;
  if (__adTimer) { clearTimeout(__adTimer); __adTimer = null; }
  if (__adStream) { try { __adStream.close(); } catch (e) {} __adStream = null; }
  const id = __adOid;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/admin/order/${id}`);
  __adStream = ws;
  ws.onopen = () => {
    __adRetry = 0;
    if (__adPing) clearInterval(__adPing);
    __adPing = setInterval(() => { try { ws.send("ping"); } catch (e) {} }, 25000);
  };
  ws.onmessage = (e) => {
    try {
      const d = JSON.parse(e.data);
      const el = document.getElementById("ad-top");
      if (el && d.top !== undefined) el.textContent = d.top;
      // 实时重绘全部报价表（含最低/最高/中标标记）
      if (d.bids !== undefined && __curDetail) {
        const tb = document.getElementById("bid-tbody");
        if (tb) tb.innerHTML = bidRowsHtml(d.bids, d.min_bid_id, d.max_bid_id, d.winner_bid_id, __curDetail.isAuc, __curDetail.oid);
      }
    } catch (err) { /* ignore */ }
  };
  ws.onerror = () => { try { ws.close(); } catch (e) {} };
  ws.onclose = () => {
    if (__adPing) { clearInterval(__adPing); __adPing = null; }
    if (__adStream === ws) __adStream = null;
    if (!__adWanted || __adOid !== id) return;
    if (__adStream) return; // 已经有更新的一条连接，不要在旧连接关闭时再排重连
    const delay = Math.min(1000 * Math.pow(2, __adRetry), 15000);
    __adRetry += 1;
    __adTimer = setTimeout(connectAdminStream, delay);
  };
}
function stopAdminStream() {
  __adWanted = false;
  __adOid = null;
  if (__adTimer) { clearTimeout(__adTimer); __adTimer = null; }
  if (__adPing) { clearInterval(__adPing); __adPing = null; }
  if (__adStream) { try { __adStream.close(); } catch (e) {} __adStream = null; }
}

async function markWinner(id, bidId) {
  confirmModal(bidId ? "标记中标" : "取消中标",
    bidId ? "确认将该报价设为中标？结果仅管理员可见。" : "确认取消当前中标结果？",
    "确认", async () => {
      const r = await api(`/api/admin/orders/${id}/winner`, "POST", { bid_id: bidId });
      if (r.ok) { toast("已更新中标结果"); showOrderDetail(id); }
      else toast(r.message, false);
    });
}

async function editOrder(id) {
  const r = await api(`/api/admin/orders/${id}`);
  if (!r.ok) { toast(r.message, false); return; }
  const o = r.order;
  showModal(`
    <h3>修改报价单 #${o.id}</h3>
    <div class="form-row">
      <div class="field"><label>物料名称</label><input id="eo-material" value="${esc(o.material_name)}"></div>
      <div class="field"><label>规格（选填）</label><input id="eo-spec" value="${esc(o.spec || "")}"></div>
      <div class="field"><label>数量（选填）</label><input id="eo-quantity" value="${esc(o.quantity || "")}"></div>
      <div class="field"><label>单位（选填）</label><input id="eo-unit" value="${esc(o.unit || "")}"></div>
      <div class="field full"><label>备注</label><input id="eo-remark" value="${esc(o.remark || "")}"></div>
      <div class="field"><label>竞拍方式</label>
        <select id="eo-mode" onchange="eoModeChange()">
          <option value="one_price" ${o.mode !== "auction" ? "selected" : ""}>一口价（截止前可修改，截止时报价为准）</option>
          <option value="auction" ${o.mode === "auction" ? "selected" : ""}>竞拍（起拍价 +1/+3/+5/+10 元加价，最高价中标）</option>
        </select></div>
      <div class="field ${o.mode === "auction" ? "" : "hidden"}" id="eo-sp-f"><label>起拍价（元）<span style="color:#e5484d">*</span></label><input id="eo-sp" type="number" step="0.01" min="0" value="${esc(o.start_price || "")}"></div>
      <div class="field"><label>报价开始时间</label><input id="eo-start" type="datetime-local" value="${(o.bid_start_time || "").replace(" ", "T")}"></div>
      <div class="field"><label>报价截止时间</label><input id="eo-end" type="datetime-local" value="${(o.bid_end_time || "").replace(" ", "T")}"></div>
    </div>
    <div class="muted mt10">注：参与客户与临时账号不变，如需调整请停用后重建。</div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveOrder(${o.id})">保存</button>
    </div>`);
}

async function saveOrder(id) {
  const mode = document.getElementById("eo-mode").value;
  let start_price = null;
  if (mode === "auction") {
    const sp = parseFloat(document.getElementById("eo-sp").value);
    if (!sp || sp <= 0) { toast("竞拍模式请填写起拍价（大于 0）", false); return; }
    start_price = sp;
  }
  const body = {
    material_name: document.getElementById("eo-material").value.trim(),
    spec: document.getElementById("eo-spec").value.trim(),
    quantity: document.getElementById("eo-quantity").value.trim(),
    unit: document.getElementById("eo-unit").value.trim(),
    remark: document.getElementById("eo-remark").value.trim(),
    bid_start_time: document.getElementById("eo-start").value,
    bid_end_time: document.getElementById("eo-end").value,
    mode,
    start_price,
  };
  const r = await api(`/api/admin/orders/${id}`, "PUT", body);
  if (r.ok) { toast("已保存"); closeModal(); showOrderDetail(id); }
  else toast(r.message || "保存失败", false);
}

function eoModeChange() {
  const f = document.getElementById("eo-sp-f");
  if (f) f.classList.toggle("hidden", document.getElementById("eo-mode").value !== "auction");
}

async function toggleOrder(id, status) {
  const label = status === "disabled" ? "停用" : "启用";
  confirmModal(label + "报价单", `确认${label}该报价单？${status === "disabled" ? "停用后关联临时账号即失效，客户将无法报价。" : "启用后临时账号恢复可报价。"}`,
    "确认", async () => {
      const r = await api(`/api/admin/orders/${id}/status`, "POST", { status });
      if (r.ok) { toast("已" + label); loadOrders(); }
      else toast(r.message || "操作失败", false);
    });
}

async function deleteOrder(id) {
  confirmModal("删除报价单", "删除后关联临时账号随即失效，客户登录将提示该报价单已删除。<br><b>此操作不可恢复。</b>", "确认删除", async () => {
    const r = await api(`/api/admin/orders/${id}`, "DELETE");
    if (r.ok) { toast("已删除"); loadOrders(); }
    else toast(r.message || "删除失败", false);
  });
}

/* 修改记录：该报价单全部相关操作日志（子管理员/总管理员可见） */
async function showOrderLogs(id) {
  const r = await api(`/api/admin/orders/${id}/logs`);
  if (!r.ok) { toast(r.message || "加载失败", false); return; }
  const rows = r.rows.map(x => `<tr>
    <td>${fmt(x.ts)}</td><td>${esc(x.operator_name)}${x.operator_type === "customer" ? " (客户)" : ""}</td>
    <td>${esc(x.action)}</td><td>${esc(x.target || "-")}</td><td>${esc(x.detail || "-")}</td></tr>`).join("");
  showModal(`
    <h3>报价单修改记录</h3>
    <div style="overflow:auto;max-height:60vh"><table>
      <thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th><th>详情</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5" class="muted" style="text-align:center">暂无记录</td></tr>`}</tbody>
    </table></div>
    <div class="actions"><button class="btn btn-primary" onclick="closeModal()">关闭</button></div>`);
}

/* 报价/加价流水：完整时间线 */
async function showBidEvents(id) {
  const r = await api(`/api/admin/orders/${id}/bid-events`);
  if (!r.ok) { toast(r.message || "加载失败", false); return; }
  const rows = r.rows.map(x => `<tr>
    <td>${fmt(x.created_at)}</td><td>${esc(x.cust_name)}</td>
    <td><b>${esc(x.price)}</b></td><td>${x.delta == null ? "-" : "+" + esc(x.delta)}</td>
    <td>${esc(x.remark || "-")}</td></tr>`).join("");
  showModal(`
    <h3>报价流水</h3>
    <div style="overflow:auto;max-height:60vh"><table>
      <thead><tr><th>时间</th><th>客户</th><th>报价单价</th><th>加价</th><th>备注</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5" class="muted" style="text-align:center">暂无报价记录</td></tr>`}</tbody>
    </table></div>
    <div class="actions"><button class="btn btn-primary" onclick="closeModal()">关闭</button></div>`);
}

/* 授权其他子管理员查看（仅创建者/总管理员） */
async function showAuthorize(id) {
  const [d, opts] = await Promise.all([api(`/api/admin/orders/${id}`), api("/api/admin/subadmins/options")]);
  if (!d.ok || !opts.ok) { toast("加载失败", false); return; }
  const cur = (d.order.authorized_ids || "").split(",").filter(Boolean);
  const items = (opts.rows || []).filter(x => String(x.id) !== String(d.order.created_by_id)).map(x => `
    <label style="display:block;padding:8px;border:1px solid #eee;border-radius:6px;margin-bottom:6px">
      <input type="checkbox" class="au-chk" value="${x.id}" ${cur.includes(String(x.id)) ? "checked" : ""}> ${esc(x.display_name || x.username)}（${esc(x.username)}）
    </label>`).join("");
  showModal(`
    <h3>授权子管理员查看</h3>
    <div class="muted" style="margin-bottom:10px">勾选后，对应子管理员可查看该报价单（仅查看，不能修改）。</div>
    <div style="max-height:50vh;overflow:auto">${items || '<div class="muted">暂无其他子管理员</div>'}</div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveAuthorize(${id})">保存授权</button>
    </div>`);
}

async function saveAuthorize(id) {
  const ids = [...document.querySelectorAll(".au-chk:checked")].map(c => c.value);
  const r = await api(`/api/admin/orders/${id}/authorize`, "POST", { sub_ids: ids });
  if (r.ok) { toast("授权已保存"); closeModal(); showOrderDetail(id); }
  else toast(r.message || "保存失败", false);
}

/* 修改归属者（仅总管理员） */
async function showOwner(id) {
  const [d, opts] = await Promise.all([api(`/api/admin/orders/${id}`), api("/api/admin/subadmins/options")]);
  if (!d.ok || !opts.ok) { toast("加载失败", false); return; }
  const cur = d.order.created_by_id ? String(d.order.created_by_id) : "";
  const items = (opts.rows || []).map(x => `<option value="${x.id}" ${cur === String(x.id) ? "selected" : ""}>${esc(x.display_name || x.username)}（${esc(x.username)}）</option>`).join("");
  showModal(`
    <h3>修改报价单归属者</h3>
    <div class="field"><label>归属者（默认总管理员）</label>
      <select id="ow-sel"><option value="">总管理员</option>${items}</select></div>
    <div class="muted">归属者（子管理员）可管理该报价单；其他子管理员需被授权才能查看。</div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveOwner(${id})">保存</button>
    </div>`);
}

async function saveOwner(id) {
  const owner_id = document.getElementById("ow-sel").value || null;
  const r = await api(`/api/admin/orders/${id}/owner`, "POST", { owner_id });
  if (r.ok) { toast("归属已修改"); closeModal(); showOrderDetail(id); }
  else toast(r.message || "保存失败", false);
}

/* 停用/启用临时账号 */
async function toggleCustomer(oid, cid, status) {
  const r = await api(`/api/admin/orders/${oid}/customer/${cid}/status`, "POST", { status });
  if (r.ok) { toast("已更新"); showOrderDetail(oid); }
  else toast(r.message || "操作失败", false);
}

/* 一键复制 客商名称/临时账号/临时密码 */
async function copyAccount(cid) {
  const c = (__detailCustomers || []).find(x => x.id === cid);
  if (!c) return;
  const txt = `客商名称：${c.cust_name}\n临时账号：${c.username}\n临时密码：${c.password_plain || ""}`;
  try {
    await navigator.clipboard.writeText(txt);
    toast("已复制，可直接转发给客户");
  } catch (e) {
    const ta = document.createElement("textarea");
    ta.value = txt;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); toast("已复制，可直接转发给客户"); }
    catch (e2) { toast("复制失败", false); }
    document.body.removeChild(ta);
  }
}
