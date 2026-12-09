/* 客户界面：查看本报价单 + 提交/修改报价（一口价）/ 竞拍加价 */
let CUR_ORDER = null;
let __aucPoll = null;
let __aucWanted = false;
let __aucRetry = 0;
let __aucTimer = null;
let __aucPing = null;

let __myPrice = null;
function startAuctionPoll() {
  // 已经连上/正在连时不要重复重建（每次加价后 renderCustomer 会再次调用）
  if (__aucWanted && __aucPoll &&
      (__aucPoll.readyState === WebSocket.CONNECTING || __aucPoll.readyState === WebSocket.OPEN)) return;
  __aucWanted = true;
  __aucRetry = 0;
  connectAuctionPoll();
}
function connectAuctionPoll() {
  if (!__aucWanted) return;
  if (__aucTimer) { clearTimeout(__aucTimer); __aucTimer = null; }
  if (__aucPoll) { try { __aucPoll.close(); } catch (e) {} __aucPoll = null; }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/order`);
  __aucPoll = ws;
  ws.onopen = () => {
    __aucRetry = 0;
    if (__aucPing) clearInterval(__aucPing);
    // 浏览器没有原生 ping，发文本帧保活，避免反代空闲超时断连
    __aucPing = setInterval(() => { try { ws.send("ping"); } catch (e) {} }, 25000);
  };
  ws.onmessage = (e) => {
    try {
      const d = JSON.parse(e.data);
      if (d.my_price !== undefined) __myPrice = d.my_price;
      if (d.top !== undefined) updateAucTop(d.top);
    } catch (err) { /* ignore */ }
  };
  ws.onerror = () => { try { ws.close(); } catch (e) {} };
  ws.onclose = () => {
    if (__aucPing) { clearInterval(__aucPing); __aucPing = null; }
    if (__aucPoll === ws) __aucPoll = null;
    if (!__aucWanted) return;
    if (__aucPoll) return; // 已经有更新的一条连接，不要在旧连接关闭时再排重连
    const delay = Math.min(1000 * Math.pow(2, __aucRetry), 15000);
    __aucRetry += 1;
    __aucTimer = setTimeout(connectAuctionPoll, delay);
  };
}
function updateAucTop(top) {
  const el = document.getElementById("auc-top");
  if (el) el.textContent = top;
  const hold = document.getElementById("auc-hold");
  if (hold) {
    const leading = __myPrice !== null && Math.abs(parseFloat(__myPrice) - parseFloat(top)) < 0.001;
    hold.textContent = leading ? "已持有" : "未持有";
    hold.style.color = leading ? "#e5484d" : "#20b26b";
  }
}
function stopAuctionPoll() {
  __aucWanted = false;
  if (__aucTimer) { clearTimeout(__aucTimer); __aucTimer = null; }
  if (__aucPing) { clearInterval(__aucPing); __aucPing = null; }
  if (__aucPoll) { try { __aucPoll.close(); } catch (e) {} __aucPoll = null; }
}

async function renderCustomer() {
  const r = await api("/api/order");
  if (r.ok) syncServerTime(r.server_time);
  const page = document.getElementById("page");
  document.getElementById("nav").innerHTML = "";
  if (!r.ok) {
    stopAuctionPoll();
    page.innerHTML = `<div class="card"><div class="notice notice-danger">${esc(r.message || "无法加载报价单")}</div></div>`;
    return;
  }
  CUR_ORDER = r;
  const o = r.order, m = r.mybid, c = r.customer;
  const canBid = !r.message && o.status === "active" && c.status === "active";
  const isAuc = o.mode === "auction";
  const top = o.current_top_price ?? o.start_price ?? 0;

  let notice = "";
  if (r.message) notice = `<div class="notice notice-danger">${esc(r.message)}</div>`;
  else if (canBid && !isAuc) notice = `<div class="notice notice-info">报价进行中，截止前可多次修改报价，每次提交需二次确认。</div>`;
  // 竞拍：顶部不显示提示，倒计时放到该位置
  const aucBanner = (canBid && isAuc)
    ? `<div class="notice notice-info" style="display:flex;align-items:center;gap:8px;justify-content:center">距结束：<b id="auc-count" style="font-size:20px;color:#e5484d">--:--:--.---</b></div>`
    : "";

  let bidBlock = "";
  if (canBid && isAuc) {
    const isLeading = m && parseFloat(m.price) === parseFloat(top);
    bidBlock = `
      <div class="bid-form">
        <h2 style="font-size:17px;margin-bottom:14px">竞拍出价</h2>
        <div class="notice notice-success">当前最高价：<b id="auc-top" style="font-size:20px">${esc(top)}</b> 元</div>
        <div style="margin:10px 0;font-size:14px;color:#475569">${m ? `您当前出价 <b>${esc(m.price)}</b> 元，已加价 ${m.submit_count} 次` : "您尚未出价"}</div>
        <div style="margin:8px 0;font-size:14px;color:#475569">持有标记：<span id="auc-hold" style="color:${isLeading ? "#e5484d" : "#20b26b"};font-weight:bold">${isLeading ? "已持有" : "未持有"}</span></div>
        <div style="margin:14px 0;font-size:14px;color:#475569">点击按钮在当前最高价基础上加价，每次 <b>+1、+3、+5 或 +10</b> 元；竞拍时间内可无限加价，以结束时最高价为准。</div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <button class="btn btn-primary" style="flex:1;min-width:45%;font-size:16px;padding:12px" onclick="askAuction(1)">+1 元</button>
          <button class="btn btn-primary" style="flex:1;min-width:45%;font-size:16px;padding:12px" onclick="askAuction(3)">+3 元</button>
          <button class="btn btn-primary" style="flex:1;min-width:45%;font-size:16px;padding:12px" onclick="askAuction(5)">+5 元</button>
          <button class="btn btn-primary" style="flex:1;min-width:45%;font-size:16px;padding:12px" onclick="askAuction(10)">+10 元</button>
        </div>
      </div>`;
  } else if (canBid) {
    bidBlock = `
      <div class="bid-form">
        <h2 style="font-size:17px;margin-bottom:14px">${m ? "修改报价" : "提交报价"}</h2>
        ${m ? `<div class="notice notice-success">您已报价：当前单价 <b>${esc(m.price)}</b> 元，已提交 ${m.submit_count} 次，最近修改 ${fmt(m.updated_at)}。</div>` : ""}
        <div class="field"><label>输入报价价格（元 / ${esc(o.unit || "单位")}）<span style="color:#e5484d">*</span></label>
          <input class="price-input" id="bid-price" type="number" step="0.01" min="0" value="${m ? esc(m.price) : ""}" placeholder="请输入报价价格"></div>
        <div class="field"><label>备注（选填）</label>
          <textarea id="bid-remark" placeholder="如：含税与否、付款方式、交期等">${m ? esc(m.remark || "") : ""}</textarea></div>
        <button class="btn btn-primary" style="width:100%;margin-top:6px" onclick="askBid()">${m ? "修改并重新提交" : "提交报价"}</button>
      </div>`;
  }

  page.innerHTML = `
    <div class="order-hero">
      <h1>${esc(o.title)}</h1>
      <div class="meta">
        <div>物料：<b>${esc(o.material_name)}</b> ${o.spec ? "｜规格：" + esc(o.spec) : ""} ${o.quantity ? "｜数量：" + esc(o.quantity) + (o.unit ? esc(o.unit) : "") : ""}</div>
        <div>报价时间：<b>${fmt(o.bid_start_time)}</b> 至 <b>${fmt(o.bid_end_time)}</b></div>
        <div>竞拍方式：${isAuc ? `竞拍（起拍价 ${esc(o.start_price)} 元）` : "一口价"}</div>
        ${o.remark ? `<div>备注：${esc(o.remark)}</div>` : ""}
        <div>状态：${statusTag(o.status)}</div>
      </div>
    </div>
    ${notice}
    ${aucBanner}
    ${bidBlock}
    ${!canBid && m ? `<div class="card"><h2>我的报价</h2><p>单价 <b>${esc(m.price)}</b> 元，已提交 ${m.submit_count} 次，最近修改 ${fmt(m.updated_at)}</p></div>` : ""}
  `;

  if (isAuc) startCountdown(o.bid_end_time, "auc-count");
  else stopCountdown();
  if (canBid && isAuc) { __myPrice = m ? parseFloat(m.price) : null; startAuctionPoll(); }
  else stopAuctionPoll();
}

function askAuction(delta) {
  const top = parseFloat(CUR_ORDER.order.current_top_price ?? CUR_ORDER.order.start_price ?? 0) || 0;
  confirmModal(`确认加价 ${delta} 元`,
    `当前最高价 <b>${top}</b> 元，加价后为 <b>${(top + delta).toFixed(2)}</b> 元。<br>确认提交本次加价？`,
    "确认加价", () => doAuction(delta));
}
async function doAuction(delta) {
  const r = await api("/api/order/auction-bid", "POST", { delta });
  if (r.ok) {
    __myPrice = r.current_top_price;
    if (CUR_ORDER && CUR_ORDER.order) CUR_ORDER.order.current_top_price = r.current_top_price;
    toast("加价成功，已更新最高价");
    renderCustomer();
  } else toast(r.message || "加价失败", false);
}

function askBid() {
  const price = document.getElementById("bid-price").value;
  if (!price || parseFloat(price) <= 0) { toast("请输入有效的报价单价", false); return; }
  const isModify = CUR_ORDER.mybid ? "修改" : "提交";
  confirmModal(`确认${isModify}报价`,
    `报价单价：<b>${esc(price)}</b> 元<br>${CUR_ORDER.mybid ? "提交后截止前仍可再次修改。" : "确认后截止前可多次修改。"}`,
    "确认" + isModify, doBid);
}

async function doBid() {
  const price = parseFloat(document.getElementById("bid-price").value);
  const remark = document.getElementById("bid-remark").value.trim();
  const r = await api("/api/order/bid", "POST", { price, remark });
  if (r.ok) { toast("报价已提交"); renderCustomer(); }
  else toast(r.message || "提交失败", false);
}
