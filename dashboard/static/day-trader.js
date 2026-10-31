(() => {
  "use strict";
  const q = window.quantDashboard, $ = id => document.getElementById(id), esc = q.escape;
  let catalog = null, selected = "scanner", busy = false, pending = null, paperPending = null, shown = null;
  const labels = {completed:"รันเสร็จ", blocked:"ไม่ผ่านเงื่อนไข", failed:"รันไม่สำเร็จ", partial:"ข้อมูลไม่ครบ", timeout:"เกินเวลาที่กำหนด", interrupted:"งานถูกขัดจังหวะ", running:"กำลังรัน"};
  const mode = () => $("dayTraderMode").value;

  function controls() {
    const connected = q.connected() && !q.preview;
    $("dayTraderRun").disabled = busy || !connected || !catalog;
    $("dayTraderPaper").disabled = busy || !connected || !catalog?.artifacts?.some(a => a.name === "orders.json") || !$("dayTraderAccount").value;
    // The shared dashboard also refreshes mutation buttons after reconnecting.
    $("dayTraderRun").dataset.liveGated = String(busy || !catalog);
    $("dayTraderPaper").dataset.liveGated = String(busy || !catalog?.artifacts?.some(a => a.name === "orders.json") || !$("dayTraderAccount").value);
    $("dayTraderMode").disabled = busy || q.preview;
    $("dayTraderSymbol").disabled = busy || mode() === "fixture" || q.preview;
    $("dayTraderModeNote").textContent = mode() === "fixture"
      ? "ชุดทดสอบวันที่ 19 ต.ค. 2026 · TSLA และ AAPL สำหรับ Analyst · แยกไฟล์จากข้อมูลออนไลน์"
      : "อ่านข้อมูลสาธารณะของหุ้นที่เลือก · ราคาอาจล่าช้า · ทุกแผนยังเป็น Paper";
  }
  function render() {
    if (!catalog?.skills) return;
    $("dayTraderTools").innerHTML = catalog.skills.map((s,i) => `<button class="day-tool" type="button" data-day-skill="${esc(s.id)}" aria-pressed="${selected === s.id}"><span>${String(i+1).padStart(2,"0")}</span><span>${esc(s.name)}<small>${esc(labels[s.last_run?.status] || "ยังไม่รัน")}</small></span></button>`).join("");
    const skill = catalog.skills.find(s => s.id === selected);
    $("dayTraderTitle").textContent = skill.name;
    $("dayTraderDescription").textContent = skill.description;
    $("dayTraderInput").textContent = skill.input;
    $("dayTraderOutput").textContent = skill.output;
    $("dayTraderLimit").textContent = skill.limitation;
    $("dayTraderRun").textContent = "รัน " + skill.name;
    $("dayTraderArtifacts").innerHTML = catalog.artifacts.length ? catalog.artifacts.map(a => `<button class="button" type="button" data-day-artifact="${esc(a.name)}">${esc(a.name)}</button>`).join("") : "ยังไม่มีไฟล์ผลลัพธ์ เริ่มจาก Scanner หรือ Entry";
    controls();
  }
  async function refresh() {
    if (!q.preview && !q.connected()) return;
    catalog = await q.api("/api/day-trader?mode=" + mode()); render();
    if (!busy) await loadResult();
  }
  function clearResult() {
    shown = null;
    $("dayTraderStatus").textContent = "ยังไม่มีผลการรันที่เลือก";
    $("dayTraderStatus").removeAttribute("data-status");
    $("dayTraderSummary").textContent = "";
    $("dayTraderResultText").textContent = "ผลลัพธ์จะปรากฏหลังรัน";
    $("dayTraderResult").open = false;
  }
  async function loadResult() {
    const skill = selected, selectedMode = mode();
    const last = catalog?.skills.find(s => s.id === skill)?.last_run;
    if (!last || q.preview || shown === last.id) return;
    const result = await q.api("/api/day-trader/result?mode=" + selectedMode + "&request_id=" + encodeURIComponent(last.id));
    if (selected === skill && mode() === selectedMode && !busy) show(result);
  }
  function show(result) {
    shown = result.id;
    const last = result.outputs?.at(-1), data = last?.data;
    $("dayTraderStatus").dataset.status = result.status;
    $("dayTraderStatus").textContent = (labels[result.status] || result.status) + " · " + result.request.skill + (result.message ? " — " + result.message : "");
    let summary = "ผลนี้เป็นงานวิจัย / Paper ไม่มีการส่งคำสั่งโบรกเกอร์";
    if (data?.hits) summary = `พบ ${data.hits.length} รูปแบบที่เข้าเงื่อนไข จาก ${data.scanned ?? data.universe} หุ้น`;
    else if (data?.items) summary = `ข่าวใหม่ ${data.items.length} รายการ`;
    else if (data?.rings) summary = `แจ้งเตือนครั้งนี้ ${data.rings.length} รายการ · ไม่ได้เปิดเฝ้าราคาเบื้องหลัง`;
    else if (data?.mc) summary = `จำลอง ${data.mc.replays.toLocaleString("th-TH")} เส้นทาง · ดูสมมติฐานและผลทั้งหมดด้านล่าง`;
    else if (data?.results && "pass" in data) {
      summary = `ผ่าน ${data.pass} / ไม่ผ่าน ${data.block} คำสั่ง`;
      const risk = data.results[0];
      if (risk?.max_loss != null) summary += ` · เสี่ยงตาม stop $${Number(risk.max_loss).toFixed(2)} · ${risk.symbol}`;
    }
    else if (data?.orders?.length) {
      const order = data.orders[0];
      summary = `${order.symbol} · ${order.qty} หุ้น · stop ${order.stop_loss_stop_price} · target ${order.take_profit_limit_price}`;
    }
    else if (data?.entry && data?.stop && data?.target) summary = `เข้า ${data.entry} · stop ${data.stop} · target ${data.target}`;
    else if (data?.status) summary = `สถานะจากเครื่องมือ: ${data.status}`;
    else if (Array.isArray(data)) summary = `ผลลัพธ์ ${data.length} รายการ`;
    $("dayTraderSummary").textContent = summary;
    $("dayTraderResultText").textContent = result.message || result.outputs?.map(o => o.text + (o.error ? "\n" + o.error : "")).join("\n\n") || "ไม่มีผลลัพธ์";
    $("dayTraderResult").open = result.status !== "completed";
  }
  $("dayTraderTools").addEventListener("click", e => {
    const button = e.target.closest("[data-day-skill]");
    if (!button || busy) return;
    selected = button.dataset.daySkill;
    clearResult(); render(); loadResult().catch(error => q.toast(error.message,true));
  });
  $("dayTraderRun").addEventListener("click", e => q.action(e.currentTarget, async () => {
    const body = {skill:selected, mode:mode(), symbol:$("dayTraderSymbol").value.toUpperCase().trim()};
    const signature = JSON.stringify(body);
    if (pending && pending.signature !== signature) throw new Error("ตรวจผลคำขอเดิมโดยรันเครื่องมือและหุ้นเดิมอีกครั้งก่อนเปลี่ยนงาน");
    pending ||= {signature, id:crypto.randomUUID()};
    busy = true; controls();
    $("dayTraderStatus").textContent = "กำลังรัน " + selected + " ใน Quant…";
    try {
      show(await q.api("/api/day-trader/run", {method:"POST", body:JSON.stringify({...body, request_id:pending.id})}));
      pending = null; await refresh();
    } catch (error) {
      if (error.definitive) pending = null;
      $("dayTraderStatus").textContent = error.message;
      throw error;
    } finally { busy = false; controls(); }
  }));
  $("dayTraderArtifacts").addEventListener("click", e => {
    const button = e.target.closest("[data-day-artifact]");
    if (!button) return;
    q.action(button, async () => {
      const name = button.dataset.dayArtifact;
      const data = await q.api("/api/day-trader/artifact?mode=" + mode() + "&name=" + encodeURIComponent(name));
      $("dayTraderStatus").textContent = "เปิดไฟล์ " + name;
      $("dayTraderResultText").textContent = JSON.stringify(data, null, 2);
      $("dayTraderResult").open = true;
    });
  });
  $("dayTraderPaperForm").addEventListener("submit", e => {
    e.preventDefault(); q.action(e.submitter, async () => {
      const body = {mode:mode(), account_id:$("dayTraderAccount").value,
                    orders_sha256:catalog.artifacts.find(a => a.name === "orders.json").sha256};
      const signature = JSON.stringify(body);
      if (paperPending && paperPending.signature !== signature) throw new Error("ตรวจผลการจำลองเดิมก่อนเปลี่ยนแผน");
      paperPending ||= {signature, id:crypto.randomUUID()};
      busy = true; controls();
      try {
        await q.api("/api/day-trader/paper", {method:"POST", body:JSON.stringify({...body, request_id:paperPending.id})});
        paperPending = null;
        $("dayTraderStatus").textContent = "บันทึกสถานการณ์จำลองใน Growth แล้ว";
        q.toast("ตรวจ Risk และบันทึกบัญชี Paper แล้ว");
        window.dispatchEvent(new CustomEvent("quant:paper-updated"));
      } catch (error) {
        if (error.definitive) paperPending = null;
        throw error;
      } finally { busy = false; controls(); }
    });
  });
  window.addEventListener("quant:growth", e => {
    const previous = $("dayTraderAccount").value;
    $("dayTraderAccount").innerHTML = '<option value="">เลือกบัญชี Day Trader USD</option>' + (e.detail.accounts || [])
      .filter(a => a.engine === "day_trader" && a.currency === "USD" && !a.closed)
      .map(a => `<option value="${esc(a.id)}">${esc(a.id)}</option>`).join("");
    $("dayTraderAccount").value = previous; controls();
  });
  $("dayTraderAccount").addEventListener("change", controls);
  $("dayTraderMode").addEventListener("change", () => { catalog = null; clearResult(); controls(); refresh().catch(e => q.toast(e.message,true)); });
  $("dayTraderRefresh").addEventListener("click", e => q.action(e.currentTarget, refresh));
  window.addEventListener("quant:view", e => { if (e.detail === "growth") refresh().catch(e => q.toast(e.message,true)); });
  window.addEventListener("quant:connected", () => refresh().catch(() => {}));
  refresh().catch(() => {});
})();
