/* 管理员界面：报表查询 / 客商汇总 / 操作日志 / 子管理员管理 */

/* ---------- 报表查询 ---------- */
async function loadReport() {
  CUR_TAB = "report";
  document.getElementById("nav").innerHTML = adminNav();
  const page = document.getElementById("page");
  page.innerHTML = `
    <div class="card">
      <h2>报表查询</h2>
      <div class="grid-2">
        <div class="field"><label>编号</label><input id="rp-oid" placeholder="如：1"></div>
        <div class="field"><label>开始日期</label><input id="rp-start" type="date"></div>
        <div class="field"><label>结束日期</label><input id="rp-end" type="date"></div>
        <div class="field"><label>物料名称（模糊）</label><input id="rp-material" placeholder="如：废钢"></div>
        <div class="field"><label>客户名称（模糊）</label><input id="rp-cust" placeholder="如：甲方"></div>
      </div>
      <div style="display:flex;gap:10px;margin-top:6px">
        <button class="btn btn-primary" onclick="doReport()">查询</button>
        <button class="btn btn-success" onclick="exportReportCSV()">导出 CSV</button>
      </div>
    </div>
    <div class="card"><div id="rp-result"><div class="muted">请选择条件后查询</div></div></div>`;
  window.__reportRows = [];
}

async function doReport() {
  const q = new URLSearchParams({
    oid: document.getElementById("rp-oid").value.trim(),
    start: document.getElementById("rp-start").value || "",
    end: document.getElementById("rp-end").value || "",
    material: document.getElementById("rp-material").value.trim(),
    cust: document.getElementById("rp-cust").value.trim(),
  });
  const r = await api("/api/admin/report?" + q.toString());
  window.__reportRows = r.rows || [];
  const rows = window.__reportRows.map(x => `
    <tr>
      <td>${x.order_date || "-"}</td><td>${esc(x.title)}</td><td>${esc(x.material_name)}</td>
      <td>${esc(x.cust_name)}</td><td><b>${esc(x.price)}</b></td>
      <td>${esc(x.remark || "-")}</td><td>${fmt(x.updated_at)}</td>
      <td>${statusTag(x.order_status)}</td>
      <td>${x.is_winner ? '<span class="tag tag-blue">中标</span>' : "-"}</td>
    </tr>`).join("");
  document.getElementById("rp-result").innerHTML = `<h2 style="font-size:15px;margin-bottom:12px">查询结果（${window.__reportRows.length} 条）</h2>
    <div class="overflow"><table>
      <thead><tr><th>日期</th><th>报价单</th><th>物料</th><th>客户</th><th>报价</th><th>备注</th><th>提交时间</th><th>状态</th><th>中标</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="9" class="muted" style="text-align:center">无匹配记录</td></tr>`}</tbody>
    </table></div>`;
}

function csvCell(v) {
  let s = String(v == null ? "" : v);
  // 防 Excel 公式注入：以 = + - @ 或制表符/回车开头的单元格前置单引号
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return `"${s.replace(/"/g, '""')}"`;
}
function exportReportCSV() {
  const rows = window.__reportRows || [];
  if (!rows.length) { toast("没有可导出的数据", false); return; }
  const head = ["日期", "报价单", "物料", "规格", "数量", "单位", "客户", "报价", "备注", "提交时间", "状态", "中标"];
  const lines = [head.join(",")];
  rows.forEach(x => {
    lines.push([x.order_date, x.title, x.material_name, x.spec || "", x.quantity || "", x.unit || "",
      x.cust_name, x.price, x.remark || "", x.updated_at, x.order_status,
      x.is_winner ? "是" : "否"].map(csvCell).join(","));
  });
  downloadCSV(lines.join("\n"), "报价报表.csv");
}

function downloadCSV(text, name) {
  const blob = new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

/* ---------- 操作日志 ---------- */
async function loadLogs() {
  CUR_TAB = "logs";
  document.getElementById("nav").innerHTML = adminNav();
  document.getElementById("page").innerHTML = `
    <div class="card">
      <h2>操作日志 <span class="muted">${ME.role === "sub" ? "（仅显示本人的操作记录）" : "（全部操作日志）"}</span></h2>
      <div class="grid-2">
        <div class="field"><label>开始日期</label><input id="lg-start" type="date"></div>
        <div class="field"><label>结束日期</label><input id="lg-end" type="date"></div>
        <div class="field"><label>操作人</label><input id="lg-op" placeholder="如：总管理员 / 甲方公司"></div>
        <div class="field"><label>动作</label><input id="lg-act" placeholder="如：登录 / 提交报价"></div>
      </div>
      <button class="btn btn-primary" onclick="doLogs()">查询</button>
    </div>
    <div class="card"><div id="lg-result"><div class="muted">点击查询查看日志</div></div></div>`;
}

async function doLogs() {
  const q = new URLSearchParams({
    start: document.getElementById("lg-start").value || "",
    end: document.getElementById("lg-end").value || "",
    operator: document.getElementById("lg-op").value.trim(),
    action: document.getElementById("lg-act").value.trim(),
  });
  const r = await api("/api/admin/logs?" + q.toString());
  const rows = r.rows || [];
  const html = rows.map(x => `
    <tr>
      <td>${fmt(x.ts)}</td><td>${esc(x.ip)}</td>
      <td>${esc(x.operator_name)}${x.operator_type === "customer" ? ' <span class="muted">(客户)</span>' : x.operator_role === "super" ? ' <span class="muted">(总管理员)</span>' : ' <span class="muted">(子管理员)</span>'}</td>
      <td>${esc(x.action)}</td><td>${esc(x.target || "-")}</td><td>${esc(x.detail || "-")}</td>
    </tr>`).join("");
  document.getElementById("lg-result").innerHTML = `<h2 style="font-size:15px;margin-bottom:12px">日志（${rows.length} 条，最多500）</h2>
    <div class="overflow"><table>
      <thead><tr><th>时间</th><th>IP</th><th>操作人</th><th>动作</th><th>对象</th><th>详情</th></tr></thead>
      <tbody>${html || `<tr><td colspan="6" class="muted" style="text-align:center">无日志</td></tr>`}</tbody>
    </table></div>`;
}

/* ---------- 子管理员管理（仅总管理员） ---------- */
async function loadSubadmins() {
  CUR_TAB = "subadmins";
  document.getElementById("nav").innerHTML = adminNav();
  const r = await api("/api/admin/subadmins");
  window.__subRows = r.rows || [];
  const rows = (r.rows || []).map(x => `
    <tr>
      <td>${esc(x.username)}</td><td>${esc(x.display_name || "-")}</td>
      <td>${x.status === "active" ? '<span class="tag tag-green">启用</span>' : '<span class="tag tag-orange">停用</span>'}</td>
      <td>${fmt(x.created_at)}</td>
      <td>
        <button class="btn btn-ghost btn-sm" onclick="showEditSub(${x.id})">修改</button>
        ${x.status === "active" ? `<button class="btn btn-warn btn-sm" onclick="toggleSub(${x.id},'disabled')">停用</button>`
            : `<button class="btn btn-success btn-sm" onclick="toggleSub(${x.id},'active')">启用</button>`}
        <button class="btn btn-danger btn-sm" onclick="deleteSub(${x.id})">删除</button>
      </td>
    </tr>`).join("");
  document.getElementById("page").innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
        <h2 style="margin:0">子管理员管理</h2>
        <button class="btn btn-primary" onclick="showNewSub()">+ 开通子管理员</button>
      </div>
      <div class="overflow"><table>
        <thead><tr><th>用户名</th><th>名称</th><th>状态</th><th>创建时间</th><th>操作</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="5" class="muted" style="text-align:center">暂无子管理员</td></tr>`}</tbody>
      </table></div>
    </div>`;
}

function showNewSub() {
  showModal(`
    <h3>开通子管理员</h3>
    <div class="field"><label>用户名 <span style="color:#e5484d">*</span></label><input id="ns-user" placeholder="登录账号"></div>
    <div class="field"><label>名称（显示）</label><input id="ns-name" placeholder="如：采购专员"></div>
    <div class="field"><label>密码（至少6位）<span style="color:#e5484d">*</span></label><input id="ns-pass" placeholder="登录密码"></div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="createSub()">开通</button>
    </div>`);
}

async function createSub() {
  const body = {
    username: document.getElementById("ns-user").value.trim(),
    display_name: document.getElementById("ns-name").value.trim(),
    password: document.getElementById("ns-pass").value,
  };
  const r = await api("/api/admin/subadmins", "POST", body);
  if (r.ok) { toast("已开通子管理员"); closeModal(); loadSubadmins(); }
  else toast(r.message || "开通失败", false);
}

async function toggleSub(id, status) {
  confirmModal((status === "disabled" ? "停用" : "启用") + "子管理员",
    status === "disabled" ? "停用后该子管理员将无法登录。" : "启用后该子管理员可重新登录。",
    "确认", async () => {
      const r = await api(`/api/admin/subadmins/${id}/toggle`, "POST", { status });
      if (r.ok) { toast("已更新"); loadSubadmins(); }
      else toast(r.message, false);
    });
}

function showEditSub(id) {
  const row = (window.__subRows || []).find(x => x.id === id);
  if (!row) { toast("未找到该子管理员", false); return; }
  showModal(`
    <h3>修改子管理员</h3>
    <div class="field"><label>用户名</label><input id="es-user" value="${esc(row.username)}"></div>
    <div class="field"><label>名称（显示）</label><input id="es-name" value="${esc(row.display_name || "")}"></div>
    <div class="field"><label>重置密码（留空则不修改）</label><input id="es-pass" placeholder="输入新密码可重置"></div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveSub(${id})">保存</button>
    </div>`);
}

async function saveSub(id) {
  const body = {
    username: document.getElementById("es-user").value.trim(),
    display_name: document.getElementById("es-name").value.trim(),
    password: document.getElementById("es-pass").value,
  };
  const r = await api(`/api/admin/subadmins/${id}`, "PUT", body);
  if (r.ok) { toast("已保存"); closeModal(); loadSubadmins(); }
  else toast(r.message || "保存失败", false);
}

async function deleteSub(id) {
  const row = (window.__subRows || []).find(x => x.id === id);
  confirmModal("删除子管理员",
    `确认删除「${esc(row ? row.username : id)}」？删除后该账号不可再登录。`,
    "确认删除", async () => {
      const r = await api(`/api/admin/subadmins/${id}`, "DELETE");
      if (r.ok) { toast("已删除"); loadSubadmins(); }
      else toast(r.message || "删除失败", false);
    });
}
