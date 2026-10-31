(() => {
  "use strict";
  const q = window.quantDashboard, $ = id => document.getElementById(id), esc = q.escape;
  let latest = null, loading = false;
  const number = (v, digits = 2) => Number.isFinite(Number(v)) && v != null ? Number(v).toLocaleString("th-TH", {maximumFractionDigits:digits, minimumFractionDigits:digits}) : "—";
  const baht = v => v == null ? "—" : "฿" + number(v);
  const pct = v => number(v) + "%";
  const when = v => new Date(v * 1000).toLocaleString("th-TH", {timeZone:"Asia/Bangkok", month:"short", day:"numeric", hour:"2-digit", minute:"2-digit"});
  const labels = {ready:"พร้อมทดสอบ", reduced:"ลดขนาดความเสี่ยงครึ่งหนึ่ง", locked:"หยุดเพิ่มความเสี่ยง", not_initialized:"ยังไม่ได้ตั้งบัญชีจำลอง"};
  const reasons = {global_halt:"หยุดฉุกเฉินทั้งระบบ", manual_pause:"ผู้ใช้พักระบบ", daily_loss_lock:"ถึงเกณฑ์ขาดทุนรายวัน", drawdown_lock:"ถึงเกณฑ์ขาดทุนจากจุดสูงสุด", open_risk_limit:"ความเสี่ยงที่มีอยู่เกินงบรวม", non_positive_equity:"ทุนไม่เป็นบวก"};
  const source = {local_paper_simulator:"ราคาสถานการณ์จำลอง", paper_allocation:"รอรายงาน engine", hummingbot_paper_mark_to_market_fees_included:"Hummingbot Paper · รวม fee", freqtrade_paper_ledger_fees_included:"Freqtrade Paper · รวม fee"};
  const events = {initialize:"ตั้งทุน Paper", allocation:"จัดสรรทุนภายใน", valuation:"มูลค่าบัญชีล่าสุด", paper_fx:"ปรับ Paper FX", expense:"ค่าใช้จ่ายเพิ่มเติม", capital_flow:"เงินฝาก / ถอนจำลอง", paper_fill:"ซื้อจำลอง", paper_exit:"ปิดสถานะจำลอง", paper_marks:"ปรับราคาสมมติ", risk_reservation:"จองงบความเสี่ยง", close_paper_desk:"ปิดบัญชีจำลองและคืนทุน", pause:"พักระบบ", review_resume:"ทบทวนและปลดล็อก"};

  function chart(history) {
    const h = history || [], svg = $("growthChart");
    const width = Math.max(260, Math.min(760, svg.clientWidth)), right = width - 25;
    svg.setAttribute("viewBox", `0 0 ${width} 250`);
    if (!h.length) { svg.innerHTML = '<title>ยังไม่มีประวัติพอร์ต</title><text x="30" y="125">เริ่มเก็บกราฟเมื่อมีรายการบัญชี</text>'; return; }
    const values = h.map(p => Number(p.return_pct)), lo = Math.min(-1, ...values), hi = Math.max(1, ...values);
    const y = v => 205 - (v - lo) / (hi - lo) * 170;
    const duration = h.at(-1).at - h[0].at;
    const x = i => 60 + (duration > 0 ? (h[i].at - h[0].at) / duration : i / Math.max(1, h.length - 1)) * (right - 60);
    const points = h.map((p, i) => `${x(i).toFixed(2)},${y(p.return_pct).toFixed(2)}`);
    if (h.length === 1) points.push(`${right},${y(h[0].return_pct).toFixed(2)}`);
    svg.innerHTML = `<title>ผลตอบแทนพอร์ต Paper ล่าสุด ${esc(pct(values.at(-1)))}</title>` +
      [lo, 0, hi].map(v => `<line x1="60" x2="${right}" y1="${y(v)}" y2="${y(v)}" stroke="#e0e5dc" stroke-width="1"/><text x="0" y="${y(v)+4}">${esc(number(v,1))}%</text>`).join("") +
      `<polyline class="growth-line" points="${points.join(" ")}"/><circle cx="${h.length === 1 ? right : x(h.length-1)}" cy="${y(values.at(-1))}" r="4" fill="#234d3e"/><text x="60" y="238">${esc(when(h[0].at))}</text>${width > 400 ? `<text x="${right}" y="238" text-anchor="end">${esc(when(h.at(-1).at))}</text>` : ""}`;
    $("growthChartNote").textContent = `${h.length} จุดที่บันทึก · เวลาไทย · ผลตอบแทนปรับเงินฝาก–ถอนแล้ว${q.preview ? " · ข้อมูลตัวอย่าง" : ""}`;
  }

  function limit(name, value, cap, suffix="บาท") {
    const used = Math.max(0, Number(value) || 0), width = Math.min(100, used / Math.max(cap, .00001) * 100);
    return `<div class="growth-limit"><div class="growth-limit-line"><span>${esc(name)}</span><strong>${esc(number(used))} / ${esc(number(cap))} ${esc(suffix)}</strong></div><div class="growth-meter"><span class="${width >= 90 ? "growth-danger" : ""}" style="width:${width}%"></span></div></div>`;
  }

  function positions() {
    const a = latest?.accounts.find(a => a.id === $("growthDeskAccount").value);
    $("growthPositionInputs").innerHTML = a?.positions.length ? a.positions.map(p => `<label>${esc(p.symbol)} · ${esc(number(p.qty,0))} หุ้น<input type="number" min="0.000001" step="any" data-growth-price="${esc(p.symbol)}" value="${esc(p.mark)}" required /></label>`).join("") : '<p class="muted">ยังไม่มีสถานะ · อัปเดตบัญชีว่างได้เพื่อยืนยันการทดสอบต่อ</p>';
  }

  function render(s) {
    latest = s;
    window.dispatchEvent(new CustomEvent("quant:growth", {detail:s}));
    source.demo_only = "ข้อมูลตัวอย่าง";
    $("growthSetup").hidden = s.configured;
    $("growthWorkspace").hidden = !s.configured;
    $("growthMessage").dataset.state = s.status;
    $("growthMessage").textContent = `${labels[s.status] || s.status} · เทรดเงินจริงปิดอยู่` + (s.configured && s.reasons?.length ? " — " + s.reasons.map(r => reasons[r] || r.replace(": stale", ": ข้อมูลเก่า").replace(": unresolved_order", ": คำสั่งยังไม่ทราบผล")).join(" · ") : "");
    if (!s.configured) return;
    $("growthEquity").textContent = baht(s.equity_thb);
    $("growthPnl").textContent = (s.net_pnl_thb > 0 ? "+" : "") + baht(s.net_pnl_thb);
    $("growthReturn").textContent = pct(s.return_pct);
    $("growthCash").textContent = baht(s.unallocated_thb);
    $("growthCapitalNote").textContent = "เงินทุนสุทธิ " + baht(s.capital_thb);
    chart(s.history);
    $("growthLimits").innerHTML = `<div class="growth-limit"><div class="growth-limit-line"><span>งบเสี่ยงต่อครั้ง · ${s.risk_multiplier < 1 ? "ลดแล้ว" : "0.5%"}</span><strong>${esc(baht(s.per_trade_limit_thb))}</strong></div></div>` +
      limit("ความเสี่ยงสถานะ + คำสั่งค้าง", s.open_risk_thb, s.open_risk_limit_thb) +
      limit("ขาดทุนวันนี้", Math.max(0, -s.daily_return_pct), 2, "%") +
      limit("ลดลงจากจุดสูงสุด", s.drawdown_pct, 10, "%") +
      `<p class="muted">ลดขนาดเมื่อ Drawdown ถึง 5% · ล็อกที่ 10%</p>`;
    $("growthAccountCount").textContent = `${s.accounts.length} บัญชี`;
    $("growthAccounts").innerHTML = s.accounts.map(a => `<tr><td><strong>${esc(a.id)}</strong><small>${esc(source[a.source] || a.source)}</small><small>ต้นทุนแยก: ${a.costs?.fees == null ? "fee ไม่แยกรายการ" : "fee " + esc(number(a.costs.fees)) + " " + esc(a.currency)} · ค่าเดินระบบ ${a.costs?.infrastructure == null ? "ไม่ทราบ / บันทึกแยก" : esc(number(a.costs.infrastructure))}</small></td><td>${esc(number(a.capital_native))} ${esc(a.currency)}</td><td>${esc(number(a.equity_thb))}</td><td class="${a.net_pnl_thb < 0 ? "growth-negative" : "growth-positive"}">${esc(number(a.net_pnl_thb))}</td><td>${esc(a.data_status === "unknown" ? "ต้องตรวจสอบ" : a.age_seconds > 120 ? "ข้อมูลเก่า" : a.pending_deployment ? "รอบอทเริ่ม" : "ล่าสุด")}<small>${esc(when(a.as_of))}</small></td></tr>`).join("") || '<tr><td colspan="5">ยังไม่มีบัญชีที่ได้รับทุน เริ่มจากจัดสรรทุนจำลองด้านล่าง</td></tr>';
    $("growthFxValues").textContent = Object.entries(s.fx).map(([c,r]) => `${c}: ${number(r,4)} บาท`).join(" · ");
    s.accounts.forEach((a, index) => {
      const cell = $("growthAccounts").rows[index].cells[4];
      if (a.closed) cell.textContent = "ปิดแล้ว";
      else if (a.engine === "day_trader" && !a.positions.length) {
        const button = document.createElement("button");
        button.className = "button"; button.textContent = "คืนทุนจากบัญชีว่าง";
        button.dataset.growthClose = a.id; button.dataset.mutation = "";
        button.disabled = q.preview || !q.connected(); cell.appendChild(button);
      }
    });
    const previous = $("growthDeskAccount").value;
    $("growthDeskAccount").innerHTML = s.accounts.filter(a => a.engine === "day_trader" && !a.closed).map(a => `<option value="${esc(a.id)}">${esc(a.id)} · ${esc(a.currency)}</option>`).join("");
    if ([...$("growthDeskAccount").options].some(o => o.value === previous)) $("growthDeskAccount").value = previous;
    if (!$("growthMarkForm").contains(document.activeElement)) positions();
    $("growthLedger").innerHTML = (s.ledger || []).map(e => {
      const p = e.payload, detail = p.account || p.account_id || p.currency || p.category || p.note || "—";
      const amount = p.amount_thb ?? p.capital_thb;
      return `<tr><td>${esc(when(e.at))}</td><td>${esc(events[e.kind] || e.kind)}</td><td>${esc(detail)}${amount != null ? " · " + esc(baht(amount)) : ""}<small>${esc(e.id)}</small></td></tr>`;
    }).join("") || '<tr><td colspan="3">ยังไม่มีรายการบัญชี</td></tr>';
  }

  async function refresh() {
    if (loading || !q.preview && !q.connected()) return;
    loading = true;
    try { render(await q.api("/api/growth")); } finally { loading = false; }
  }
  function bind(id, path, payload) {
    let pending = null;
    $(id).addEventListener("submit", event => {
      event.preventDefault();
      q.action(event.submitter, async () => {
        const body = payload(), signature = JSON.stringify(body);
        if (pending && pending.signature !== signature) throw new Error("มีคำขอที่ยังไม่ทราบผล อัปเดตบัญชีและตรวจรายการก่อนเปลี่ยนคำสั่ง");
        pending ||= {signature, request_id:crypto.randomUUID()};
        try {
          await q.api("/api/growth" + path, {method:"POST", body:JSON.stringify({...body, request_id:pending.request_id})});
          pending = null;
          q.toast("บันทึกบัญชี Paper แล้ว");
        } catch (error) {
          // API errors with a response are conclusive; network ambiguity retains ID.
          if (error.definitive) pending = null;
          throw error;
        } finally { await refresh(); }
      });
    });
  }
  bind("growthSetupForm", "/initialize", () => ({capital_thb:Number($("growthCapital").value)}));
  bind("growthFxForm", "/fx", () => ({currency:$("growthFxCurrency").value, rate:Number($("growthFxRate").value)}));
  bind("growthAllocateForm", "/accounts", () => ({account_id:$("growthAccountId").value, engine:$("growthEngine").value, currency:$("growthCurrency").value, amount:Number($("growthAllocation").value)}));
  bind("growthExpenseForm", "/expenses", () => ({amount_thb:Number($("growthExpenseAmount").value), category:$("growthExpenseCategory").value}));
  bind("growthFlowForm", "/cashflow", () => ({amount_thb:Number($("growthFlowAmount").value)}));
  bind("growthResumeForm", "/resume", () => ({note:$("growthReviewNote").value}));
  bind("growthOrderForm", "/paper/order", () => ({account_id:$("growthDeskAccount").value, symbol:$("growthSymbol").value, qty:Number($("growthQty").value), entry:Number($("growthEntry").value), stop:Number($("growthStop").value), target:Number($("growthTarget").value)}));
  bind("growthMarkForm", "/paper/marks", () => ({account_id:$("growthDeskAccount").value, prices:Object.fromEntries([...document.querySelectorAll("[data-growth-price]")].map(el => [el.dataset.growthPrice, Number(el.value)]))}));
  $("growthDeskAccount").addEventListener("change", positions);
  let importPending = null;
  $("growthImportForm").addEventListener("submit", e => {
    e.preventDefault(); q.action(e.submitter, async () => {
      const file = $("growthImportFile").files[0];
      if (!file || file.size > 100000) throw new Error("เลือก orders.json ขนาดไม่เกิน 100 KB");
      if (!$("growthDeskAccount").value) throw new Error("จัดสรรบัญชี day_trader ก่อนนำเข้าแผน");
      const document = JSON.parse(await file.text()), account_id = $("growthDeskAccount").value;
      const signature = JSON.stringify({account_id, document});
      if (importPending && importPending.signature !== signature) throw new Error("ตรวจผลคำขอนำเข้าเดิมก่อนเปลี่ยนไฟล์");
      importPending ||= {signature, id:crypto.randomUUID()};
      try {
        await q.api("/api/growth/paper/import", {method:"POST", body:JSON.stringify({account_id, document, request_id:importPending.id})});
        importPending = null; q.toast("นำเข้าแผนเป็นสถานการณ์จำลองแล้ว");
      } catch (error) {
        if (error.definitive) importPending = null;
        throw error;
      } finally { await refresh(); }
    });
  });
  $("growthEngine").addEventListener("change", () => {
    $("growthAccountId").value = $("growthEngine").value === "alpha" ? "alpha-paper" : "day-trader-paper";
    $("growthCurrency").value = $("growthEngine").value === "alpha" ? "USDT" : "USD";
  });
  $("growthRefresh").addEventListener("click", e => q.action(e.currentTarget, refresh));
  $("growthAccounts").addEventListener("click", e => {
    const button = e.target.closest("[data-growth-close]");
    if (!button) return;
    q.action(button, async () => {
      await q.api("/api/growth/accounts/" + encodeURIComponent(button.dataset.growthClose) + "/close", {method:"POST", body:JSON.stringify({request_id:crypto.randomUUID()})});
      await refresh();
    });
  });
  $("growthPause").addEventListener("click", e => q.action(e.currentTarget, async () => {
    await q.api("/api/growth/pause", {method:"POST", body:JSON.stringify({request_id:crypto.randomUUID()})}); await refresh();
  }));
  window.addEventListener("quant:view", e => { if (e.detail === "growth") refresh().catch(error => q.toast(error.message, true)); });
  window.addEventListener("quant:connected", () => refresh().catch(() => {}));
  window.addEventListener("quant:paper-updated", () => refresh().catch(() => {}));
  window.addEventListener("resize", () => { if (latest?.configured && location.hash === "#growth") chart(latest.history); });
  setInterval(() => { if (!document.hidden && location.hash === "#growth") refresh().catch(() => {}); }, 15000);
  refresh().catch(() => {});
})();
