/* 客户主数据管理：添加 / 修改 / 启用 / 停用 / 删除（编号自动生成、名称、备注） */
let __clientsList = [];
function loadClients() {
  CUR_TAB = "clients";
  document.getElementById("nav").innerHTML = adminNav();
  const page = document.getElementById("page");
  page.innerHTML = `<div class="card"><div class="muted">加载中…</div></div>`;
  api("/api/admin/clients").then(r => {
    if (!r.ok) { page.innerHTML = `<div class="card"><div class="notice notice-danger">${esc(r.message)}</div></div>`; return; }
    __clientsList = r.clients;
    const isM = window.innerWidth <= 768;
    const header = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px">
        <h2 style="margin:0">客户管理</h2>
        <button class="btn btn-primary" onclick="showAddClient()">+ ${isM ? "添加" : "添加客户"}</button>
      </div>`;
    if (isM) {
      const cards = r.clients.map(c => `
        <div class="order-card">
          <div class="oc-no">${esc(c.client_no)}</div>
          <div class="oc-title">${esc(c.client_name)}</div>
          <div class="oc-meta"><span>备注：${esc(c.remark || "-")}</span><span>${c.status === "active" ? `<span class="tag tag-green">启用</span>` : `<span class="tag tag-orange">停用</span>`}</span></div>
          <div style="display:flex;gap:8px;margin-top:10px">
            <button class="btn btn-ghost" onclick="showEditClient(${c.id})">修改</button>
            ${c.status === "active" ? `<button class="btn btn-warn" onclick="toggleClient(${c.id},'disabled')">停用</button>` : `<button class="btn btn-success" onclick="toggleClient(${c.id},'active')">启用</button>`}
            <button class="btn btn-danger" onclick="deleteClient(${c.id})">删除</button>
          </div>
        </div>`).join("") || `<div class="muted" style="text-align:center;padding:24px">暂无客户</div>`;
      page.innerHTML = `<div class="card">${header}<div class="oc-list">${cards}</div></div>`;
    } else {
      const rows = r.clients.map(c => `
        <tr>
          <td>${esc(c.client_no)}</td><td>${esc(c.client_name)}</td><td>${esc(c.remark || "-")}</td>
          <td>${c.status === "active" ? `<span class="tag tag-green">启用</span>` : `<span class="tag tag-orange">停用</span>`}</td>
          <td style="white-space:nowrap;display:flex;gap:8px">
            <button class="btn btn-ghost" onclick="showEditClient(${c.id})">修改</button>
            ${c.status === "active" ? `<button class="btn btn-warn" onclick="toggleClient(${c.id},'disabled')">停用</button>` : `<button class="btn btn-success" onclick="toggleClient(${c.id},'active')">启用</button>`}
            <button class="btn btn-danger" onclick="deleteClient(${c.id})">删除</button>
          </td>
        </tr>`).join("") || `<tr><td colspan="5" class="muted" style="text-align:center">暂无客户</td></tr>`;
      page.innerHTML = `<div class="card">${header}
        <div class="overflow"><table>
          <thead><tr><th>编号</th><th>名称</th><th>备注</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div></div>`;
    }
  });
}

function showAddClient() {
  showModal(`
    <h3>添加客户</h3>
    <div class="field"><label>客户编号</label><div class="muted" style="font-size:12px">保存后自动生成（唯一）</div></div>
    <div class="field"><label>客户名称 <span style="color:#e5484d">*</span></label><input id="cl-name" placeholder="如：某某贸易"></div>
    <div class="field"><label>备注（选填）</label><input id="cl-remark" placeholder="联系方式、地址等"></div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveClient()">保存</button>
    </div>`);
}

async function saveClient() {
  const r = await api("/api/admin/clients", "POST", {
    client_name: document.getElementById("cl-name").value.trim(),
    remark: document.getElementById("cl-remark").value.trim(),
  });
  if (!r.ok) { toast(r.message || "保存失败", false); return; }
  toast(`客户已添加，编号 ${r.client_no}`);
  closeModal();
  loadClients();
}

function showEditClient(id) {
  const c = (__clientsList || []).find(x => x.id === id);
  if (!c) return;
  showModal(`
    <h3>修改客户</h3>
    <div class="field"><label>客户编号</label><div class="muted" style="font-size:12px">${esc(c.client_no)}（编号唯一，不可修改）</div></div>
    <div class="field"><label>客户名称 <span style="color:#e5484d">*</span></label><input id="cl-name" value="${esc(c.client_name)}"></div>
    <div class="field"><label>备注（选填）</label><input id="cl-remark" value="${esc(c.remark || "")}"></div>
    <div class="actions">
      <button class="btn btn-ghost" onclick="closeModal()">取消</button>
      <button class="btn btn-primary" onclick="saveEditClient(${id})">保存</button>
    </div>`);
}

async function saveEditClient(id) {
  const r = await api(`/api/admin/clients/${id}`, "PUT", {
    client_name: document.getElementById("cl-name").value.trim(),
    remark: document.getElementById("cl-remark").value.trim(),
  });
  if (!r.ok) { toast(r.message || "保存失败", false); return; }
  toast("客户已修改");
  closeModal();
  loadClients();
}

async function toggleClient(id, status) {
  const r = await api(`/api/admin/clients/${id}/status`, "POST", { status });
  if (r.ok) { toast("已更新"); loadClients(); }
  else toast(r.message || "操作失败", false);
}

async function deleteClient(id) {
  confirmModal("删除客户", "确定删除该客户？删除后不影响历史报价单记录。", "删除", async () => {
    const r = await api(`/api/admin/clients/${id}`, "DELETE");
    if (r.ok) { toast("已删除"); loadClients(); }
    else toast(r.message || "删除失败", false);
  });
}
