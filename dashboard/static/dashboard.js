(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const preview = new URLSearchParams(location.search).get("preview") === "1";
  const state = {
    overview: null,
    report: null,
    funding: [],
    fixture: null,
    connected: false,
    busy: false,
    dirty: new Set(),
    riskDraft: {},
    view: "overview",
  };
  let accessKey = "";
  try {
    accessKey = sessionStorage.getItem("quant_dashboard_session") || "";
  } catch (_) {
    /* Session-only memory fallback. */
  }
  const money = (value) => number(value, 2, "$");
  function number(value, digits = 2, prefix = "") {
    return value == null || !Number.isFinite(Number(value))
      ? "—"
      : prefix +
          Number(value).toLocaleString("en-US", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
          });
  }
  const signedMoney = (value) =>
    value == null ? "—" : (value < 0 ? "−" : "+") + money(Math.abs(value));
  const pct = (value) => number(value) + (value == null ? "" : "%");
  const escape = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  const icon = (name) =>
    `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const modes = {
    conservative: "ระมัดระวัง",
    balanced: "สมดุล",
    aggressive: "เชิงรุก",
    custom: "กำหนดเอง",
  };
  const views = {
    growth: ["พอร์ตเติบโต", "COMPOUND WITH DISCIPLINE", "ทุน ความเสี่ยง และผลตอบแทนในบัญชีเดียว · Paper only", "พอร์ตเติบโต"],
    overview: [
      "ภาพรวมพอร์ต",
      "YOUR PORTFOLIO, IN FOCUS",
      "มองภาพรวมให้ชัด ก่อนตัดสินใจครั้งต่อไป",
      "ภาพรวม",
    ],
    yield: [
      "Yield Vault",
      "THE CORE OF YOUR PORTFOLIO",
      "ติดตาม Funding และจัดการคำสั่งแบบ Delta neutral",
      "Yield Vault",
    ],
    alpha: [
      "Alpha Rocket",
      "SELECTIVE OPPORTUNITIES",
      "กำหนดทิศทางของกลยุทธ์อย่างเป็นระบบ",
      "Alpha Rocket",
    ],
    etf: [
      "US ETF",
      "A BROADER PERSPECTIVE",
      "ติดตามกองทุน สภาวะตลาด และสัดส่วนการลงทุน",
      "US ETF",
    ],
    hummingbot: [
      "Hummingbot", "TEST FIRST, ALLOCATE DELIBERATELY",
      "ทดลอง Market making, Arbitrage และเชื่อม DeFi โดยแยกทุนทดลองออกจากเงินสำหรับชีวิต",
      "Hummingbot",
    ],
    risk: [
      "ควบคุมความเสี่ยง",
      "DISCIPLINE BEFORE RETURNS",
      "กำหนดขอบเขตให้ชัด แล้วให้ระบบทำตามแผน",
      "ควบคุมความเสี่ยง",
    ],
    activity: [
      "บันทึกการทำงาน",
      "EVERY ACTION, ACCOUNTED FOR",
      "ตรวจสอบสิ่งที่เกิดขึ้นจากบันทึกคำสั่งของระบบ",
      "บันทึกการทำงาน",
    ],
    settings: [
      "การเชื่อมต่อ & กฎ",
      "YOUR WORKSPACE, YOUR RULES",
      "จัดการบัญชีที่เชื่อมต่อและนโยบายการทำงาน",
      "การตั้งค่า",
    ],
  };

  let toastTimer;
  function toast(message, error = false) {
    $("toast").textContent = message;
    $("toast").classList.toggle("is-error", error);
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      $("toast").hidden = true;
    }, 6000);
  }
  function connection(label, mode = "") {
    $("connectionBadge").className = `connection-badge ${mode}`;
    $("connectionBadge").replaceChildren(
      Object.assign(document.createElement("i")),
      document.createTextNode(label),
    );
  }
  function setMutations() {
    document.querySelectorAll("[data-mutation]").forEach((el) => {
      el.disabled =
        preview ||
        !state.connected ||
        el.dataset.liveGated === "true" ||
        (el.id === "haltButton" && Boolean(state.overview?.halted));
      el.title = preview ? "พื้นที่ตัวอย่าง: ไม่บันทึกและไม่ส่งคำสั่ง" : "";
    });
  }
  function setError(message) {
    $("errorBanner").textContent = message;
    $("errorBanner").hidden = !message;
  }
  async function api(path, options = {}) {
    if (preview) {
      if (options.method && options.method !== "GET")
        throw new Error("พื้นที่ตัวอย่างไม่ส่งคำสั่งหรือบันทึกข้อมูล");
      const key = path.split("?")[0];
      if (!state.fixture || !(key in state.fixture))
        throw new Error("ไม่มีข้อมูลตัวอย่างสำหรับรายการนี้");
      return structuredClone(state.fixture[key]);
    }
    if (!accessKey) throw new Error("กรุณาเชื่อมต่อ dashboard ก่อน");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
      const response = await fetch(path, {
        ...options,
        headers: {
          "Content-Type": "application/json",
          "X-Dashboard-Key": accessKey,
        },
        signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) {
        if (response.status === 401 || response.status === 429) {
          state.connected = false;
          setMutations();
          connection(
            response.status === 429 ? "ล็อกชั่วคราว" : "ต้องเชื่อมต่อใหม่",
            "error",
          );
          $("connectNotice").hidden = false;
        }
        const detail =
          typeof data.detail === "string"
            ? data.detail
            : "ข้อมูลไม่ถูกต้อง กรุณาตรวจสอบค่าที่กรอก";
        const error = new Error(detail);
        error.httpStatus = response.status;
        error.definitive = response.status >= 400 && response.status < 500;
        throw error;
      }
      if (data.status === "error")
        throw new Error(
          data.error || data.message || "ระบบไม่สามารถทำรายการได้",
        );
      return data;
    } catch (error) {
      if (error.name === "AbortError")
        throw new Error("ระบบใช้เวลาตอบกลับนาน กรุณาลองรีเฟรชอีกครั้ง");
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }
  async function action(button, work) {
    const disabled = button.disabled;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    try {
      await work();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled =
        disabled ||
        button.dataset.liveGated === "true" ||
        (button.hasAttribute("data-mutation") &&
          (preview || !state.connected)) ||
        (button.id === "haltButton" && Boolean(state.overview?.halted));
      button.removeAttribute("aria-busy");
    }
  }
  async function post(path, payload) {
    return api(path, {
      method: "POST",
      ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
    });
  }
  function confirmAction(title, description, label = "ยืนยันคำสั่ง") {
    $("confirmTitle").textContent = title;
    $("confirmDescription").textContent = description;
    $("confirmAccept").textContent = label;
    const dialog = $("confirmDialog");
    dialog.returnValue = "";
    dialog.showModal();
    $("confirmCancel").focus();
    return new Promise((resolve) =>
      dialog.addEventListener(
        "close",
        () => resolve(dialog.returnValue === "confirm"),
        { once: true },
      ),
    );
  }
  $("confirmAccept").addEventListener("click", () =>
    $("confirmDialog").close("confirm"),
  );
  $("confirmCancel").addEventListener("click", () =>
    $("confirmDialog").close(),
  );
  document
    .querySelectorAll("[data-close-dialog]")
    .forEach((el) =>
      el.addEventListener("click", () => $(el.dataset.closeDialog).close()),
    );

  function navigate() {
    const hash = location.hash.slice(1);
    const name = Object.hasOwn(views, hash) ? hash : "overview";
    const changed = state.view !== name;
    state.view = name;
    document.querySelectorAll(".view").forEach((el) => {
      el.hidden = el.id !== `view-${name}`;
    });
    document.querySelectorAll("[data-view]").forEach((el) => {
      const active = el.dataset.view === name;
      el.classList.toggle("active", active);
      if (active) el.setAttribute("aria-current", "page");
      else el.removeAttribute("aria-current");
    });
    const [title, eyebrow, description, crumb] = views[name];
    $("pageTitle").textContent = title;
    $("pageEyebrow").textContent = eyebrow;
    $("pageDescription").textContent = description;
    $("breadcrumbCurrent").textContent = crumb;
    document.title = `${crumb} — Quant Dream Team`;
    if (name === "overview") void showMarketChart();
    menu(false);
    if (changed) {
      window.scrollTo(0, 0);
      $("main").focus({ preventScroll: true });
    }
    if (preview && name === "etf" && state.fixture)
      renderETF(state.fixture["/api/etf-barbell"].data);
    if (preview && name === "yield" && state.fixture)
      renderGuard(state.fixture["/api/yield-guard"].data);
    window.dispatchEvent(new CustomEvent("quant:view", {detail: name}));
  }
  window.addEventListener("hashchange", navigate);
  function menu(open) {
    $("sidebar").classList.toggle("is-open", open);
    $("sidebarScrim").hidden = !open;
    $("menuButton").setAttribute("aria-expanded", String(open));
    $("sidebar").inert = !open && matchMedia("(max-width:760px)").matches;
  }
  $("menuButton").addEventListener("click", () => {
    const open = !$("sidebar").classList.contains("is-open");
    menu(open);
    if (open) $("sidebar").querySelector(".nav-link").focus();
  });
  window.addEventListener("resize", () => menu(false));
  $("sidebarScrim").addEventListener("click", () => menu(false));
  document.addEventListener("keydown", (event) => {
    if (!$("sidebar").classList.contains("is-open")) return;
    if (event.key === "Escape") {
      menu(false);
      $("menuButton").focus();
    }
    if (event.key === "Tab") {
      const items = Array.from($("sidebar").querySelectorAll("a,button"));
      if (event.shiftKey && document.activeElement === items[0]) {
        event.preventDefault();
        items.at(-1).focus();
      }
      if (!event.shiftKey && document.activeElement === items.at(-1)) {
        event.preventDefault();
        items[0].focus();
      }
    }
  });
  document.querySelectorAll("form:not(#authForm)").forEach((form) =>
    form.addEventListener("input", () => {
      state.dirty.add(form.id);
      if (form.id === "riskForm")
        $("riskDraftBadge").textContent = "มีการแก้ไข · ยังไม่บันทึก";
    }),
  );

  function renderOverview(data) {
    state.overview = data;
    $("haltBanner").hidden = !data.halted;
    $("haltButton").disabled = preview || !state.connected || data.halted;
    const keys = data.keys_status;
    const config = data.yield_config;
    $("memoryCount").textContent = number(
      data.components.memory_files_count,
      0,
    );
    if (!state.dirty.has("keysForm")) {
      $("keyExchange").value = keys.exchange;
      $("alpacaBase").value = keys.alpaca_base_url || "https://paper-api.alpaca.markets";
      $("ntfyTopic").value = keys.ntfy_topic || "";
    }
    for (const port of ["yield", "alpha", "alpaca"])
      $(port + "KeyStatus").textContent = keys["has_" + port + "_key"]
        ? "บันทึกคีย์แล้ว"
        : "ยังไม่มีคีย์";
    if (!state.dirty.has("yieldForm")) {
      $("ySymbol").value = config.symbol_spot;
      $("yNotional").value = config.total_notional_usdt;
      $("ySlices").value = config.twap_slices;
      $("yInterval").value = config.interval_sec;
      $("yDryRun").value = String(config.dry_run);
    }
    if (!state.dirty.has("skillForm"))
      $("skillContent").value = data.skill_content || "";
    if (!state.dirty.has("riskForm")) renderRiskForm(data.risk_governor);
    if (!state.dirty.has("alphaForm")) {
      $("alphaSignals").innerHTML =
        Object.entries(data.alpha_signals || {})
          .map(
            ([pair, info]) =>
              `<div class="signal-row"><div><strong>${escape(pair)}</strong><small>${escape(info.reason)}</small></div><label><span class="sr-only">ทิศทาง ${escape(pair)}</span><select data-pair="${escape(pair)}">${["long", "short", "neutral"].map((bias) => `<option value="${bias}" ${info.bias === bias ? "selected" : ""}>${{ long: "Long", short: "Short", neutral: "Neutral" }[bias]}</option>`).join("")}</select></label></div>`,
          )
          .join("") || '<p class="empty-cell">ยังไม่มีสัญญาณ</p>';
    }
    const risk = data.risk_governor;
    const core = Math.max(0, Math.min(100, Number(risk.port1_ratio_pct)));
    const alpha = Math.max(0, Math.min(100, Number(risk.port2_ratio_pct)));
    $("allocationPrimary").innerHTML = `${number(core, 0)}<small>%</small>`;
    $("allocationMode").innerHTML =
      `${escape(modes[risk.risk_mode] || risk.risk_mode)}<br><small>สัดส่วนตามนโยบาย</small>`;
    $("allocationCore").style.width = core + "%";
    $("allocationAlpha").style.width = alpha + "%";
    $("allocationCoreText").textContent = number(core, 0) + "%";
    $("allocationAlphaText").textContent = number(alpha, 0) + "%";
    $("overviewTarget").textContent = "+" + pct(risk.daily_profit_target_pct);
    $("overviewLoss").textContent = "−" + pct(risk.daily_max_loss_pct);
    const systems = [
      [
        "Vibe Trading",
        "วิจัย & สัญญาณ",
        data.components.vibe_trading_installed,
        "alpha",
      ],
      [
        "Yield Executor",
        config.dry_run ? "ตั้งค่า Dry run" : "ตั้งค่าเงินจริง",
        data.components.yield_executor_installed,
        "yield",
      ],
      [
        "Freqtrade",
        "กลยุทธ์ Alpha Rocket",
        data.components.freqtrade_installed,
        "shield",
      ],
    ];
    $("systemCount").textContent = systems.filter((s) => s[2]).length + " / 3";
    $("systemList").innerHTML = systems
      .map(
        ([name, desc, installed, glyph]) =>
          `<div class="system-item"><span class="system-icon">${icon(glyph)}</span><div><strong>${name}</strong><small>${installed ? "ติดตั้งแล้ว · " + escape(desc) : "ยังไม่พบการติดตั้ง"}</small></div><span class="state-dot ${installed ? "" : "off"}" aria-hidden="true"></span></div>`,
      )
      .join("");
    renderActivity();
  }
  function renderReport(report) {
    state.report = report;
    const total = report.win_count + report.loss_count;
    const available = report.is_demo || report.has_trade_data;
    $("metricNet").textContent = available
      ? signedMoney(report.net_pnl_usd)
      : "—";
    $("metricNet").classList.toggle(
      "negative",
      available && report.net_pnl_usd < 0,
    );
    $("metricProfit").textContent = available
      ? money(report.gross_profit_usd)
      : "—";
    $("metricYield").textContent = money(report.yield_income_usd);
    $("metricYieldNote").textContent = report.yield_income_is_estimate
      ? "ค่าประเมิน · ไม่ใช่ยอดรับจริง"
      : report.is_demo ? "ข้อมูลตัวอย่าง" : "ยังไม่มีรายการรับจริง · ไม่รวมใน P&L";
    $("metricNetNote").textContent = report.is_demo
      ? "ข้อมูลตัวอย่าง · รวม Funding"
      : available
        ? "ผลจากรายการ Alpha ที่ปิดแล้ว"
        : "ยังไม่พบฐานข้อมูลรายการซื้อขาย";
    $("metricWins").textContent = total
      ? `รายการที่มีกำไร ${report.win_count} รายการ`
      : "ยังไม่มีรายการที่ปิด";
    $("metricWinRate").textContent = total
      ? number(report.win_rate_pct, 0) + "%"
      : "—";
    $("metricTrades").textContent = total
      ? `ชนะ ${report.win_count} · แพ้ ${report.loss_count} จาก ${total} รายการ`
      : "คำนวณเมื่อมีรายการที่ปิด";
    const date = new Date(report.date + "T12:00:00Z");
    $("reportDate").textContent = Number.isNaN(date.valueOf())
      ? "วันนี้ · UTC"
      : date.toLocaleDateString("en-GB", {
          day: "numeric",
          month: "short",
          year: "numeric",
          timeZone: "UTC",
        }) + " · UTC";
    const sources = (report.trade_sources || []).map(
      (s) =>
        ({ demo: "ตัวอย่าง", paper: "Paper trading", live: "Live trading" })[
          s
        ] || s,
    );
    $("reportSource").textContent = report.is_demo
      ? "ข้อมูลตัวอย่างเพื่อแสดงรูปแบบรายงาน · ไม่ใช่ผลการเทรดจริง"
      : available
        ? `ข้อมูล ${sources.join(" + ")} · Alpha realized P&L · ${report.reference_capital_usd ? "ทุนอ้างอิง " + money(report.reference_capital_usd) : "ยังไม่มีทุนอ้างอิงสำหรับคำนวณ %"} · ไม่รวม Yield funding`
        : "ยังไม่มีฐานข้อมูลการซื้อขาย · ไม่แสดงผลสุทธิเป็นผลตอบแทนจริง";
    if (report.report_errors?.length)
      $("reportSource").textContent += " · อ่านข้อมูลบางส่วนไม่สำเร็จ";
    $("exportButton").disabled = false;
    if (available) drawWaterfall(report);
    else
      $("performanceChart").innerHTML =
        '<div class="empty-state">ยังไม่มีรายการจากฐานข้อมูลการซื้อขาย<span class="small">กราฟจะปรากฏเมื่อมีข้อมูลรายงาน</span></div>';
  }
  function drawWaterfall(report) {
    const compact = $("performanceChart").clientWidth < 450;
    const chartWidth = compact ? 380 : 575;
    const gridStart = compact ? 34 : 44;
    const gridEnd = chartWidth - 28;
    const profit = Number(report.gross_profit_usd),
      loss = Number(report.gross_loss_usd),
      funding = Number(report.yield_income_usd);
    const values = [0, profit, profit + loss, profit + loss + funding];
    const magnitude =
      10 ** Math.floor(Math.log10(Math.max(...values.map(Math.abs), 1)));
    const maximum =
      Math.ceil((Math.max(...values, 1) * 1.18) / magnitude) * magnitude;
    const minimum = Math.floor(Math.min(...values, 0) / magnitude) * magnitude;
    const y = (value) => 164 - ((value - minimum) / (maximum - minimum)) * 139;
    const columns = [profit, loss, funding, profit + loss + funding];
    const labels = ["กำไรที่ปิดแล้ว", "ขาดทุนที่ปิดแล้ว", report.yield_income_usd == null ? "Funding —" : "Funding", "ผลสุทธิ"];
    const colors = ["#89a18a", "#c78c79", "#b1bea0", "#355e49"];
    const barX = compact ? [51, 134, 217, 300] : [80, 204, 328, 452],
      width = compact ? 43 : 59;
    const ticks = Array.from(
      { length: 4 },
      (_, i) => minimum + ((maximum - minimum) * i) / 3,
    );
    const grid = ticks
      .map(
        (value) =>
          `<line x1="${gridStart}" x2="${gridEnd}" y1="${y(value)}" y2="${y(value)}" stroke="#edf0e8" stroke-width="1"/><text x="${gridStart - 9}" y="${y(value) + 3}" fill="#626e57" font-size="9" text-anchor="end">${number(value, maximum - minimum < 5 ? 1 : 0)}</text>`,
      )
      .join("");
    const bars = columns
      .map((value, i) => {
        const start = i === 3 ? 0 : values[i];
        const end = i === 3 ? value : values[i + 1];
        const top = Math.min(y(start), y(end));
        const height = Math.max(Math.abs(y(start) - y(end)), 1);
        const connector =
          i < 2
            ? `<line x1="${barX[i] + width}" x2="${barX[i + 1]}" y1="${y(end)}" y2="${y(end)}" stroke="#c4cdbb" stroke-width="1" stroke-dasharray="3 3"/>`
            : "";
        return `${connector}<g class="chart-bar" tabindex="0" role="img" aria-label="${labels[i]} ${signedMoney(value)}"><title>${labels[i]}: ${signedMoney(value)} USD</title><rect x="${barX[i]}" y="${top}" width="${width}" height="${height}" rx="2" fill="${colors[i]}"/><text x="${barX[i] + width / 2}" y="${top - 9}" text-anchor="middle" font-size="12" fill="${i === 1 ? "#a4604d" : "#537447"}">${i === 2 && report.yield_income_usd == null ? "—" : signedMoney(value)}</text><text x="${barX[i] + width / 2}" y="193" text-anchor="middle" font-size="12" fill="#626e57">${compact ? ["กำไร", "ขาดทุน", "Funding", "สุทธิ"][i] : labels[i]}</text></g>`;
      })
      .join("");
    $("performanceChart").innerHTML =
      `<svg viewBox="0 0 ${chartWidth} 217" role="group" aria-label="กราฟแสดงที่มาของผลสุทธิ หน่วย USD">${grid}<text x="12" y="15" fill="#626e57" font-size="9">USD</text><line x1="${gridStart}" x2="${gridEnd}" y1="${y(0)}" y2="${y(0)}" stroke="#d7dfcd" stroke-width="1"/>${bars}</svg>`;
  }
  new ResizeObserver(() => {
    if (
      state.report &&
      (state.report.is_demo || state.report.has_trade_data) &&
      state.view === "overview"
    )
      drawWaterfall(state.report);
  }).observe($("performanceChart"));
  function asset(symbol) {
    const code = String(symbol).split("/")[0];
    const names = {
      BTC: "Bitcoin",
      ETH: "Ethereum",
      SOL: "Solana",
      BNB: "BNB",
    };
    const glyphs = { BTC: "₿", ETH: "Ξ", SOL: "◎", BNB: "B" };
    return `<span class="asset-cell"><span class="coin-icon ${escape(code.toLowerCase())}">${escape(glyphs[code] || code.slice(0, 1))}</span><span><strong>${escape(code)}<span class="muted"> / USDT</span></strong><small>${escape(names[code] || symbol)}</small></span></span>`;
  }
  function renderFunding(rates) {
    state.funding = rates || [];
    const rows = (detail) =>
      state.funding
        .map((rate) =>
          rate.error
            ? `<tr><td>${escape(rate.symbol)}</td><td colspan="4" class="negative">โหลดข้อมูลไม่สำเร็จ</td></tr>`
            : `<tr><td>${asset(rate.symbol)}</td><td class="numeric">${money(rate.mark_price)}</td><td class="numeric ${rate.rate_8h_pct >= 0 ? "positive" : "negative"}">${rate.rate_8h_pct == null ? "—" : (rate.rate_8h_pct >= 0 ? "+" : "") + number(rate.rate_8h_pct, 4) + "%"}</td><td class="numeric">${pct(rate.apy_pct)}</td><td class="${detail ? "numeric" : ""}">${detail ? (rate.breakeven_days == null ? "—" : number(rate.breakeven_days, 1) + " วัน") : `<span class="direction ${rate.rate_8h_pct < 0 ? "negative" : ""}">${rate.rate_8h_pct == null ? "ไม่ทราบช่วง" : rate.rate_8h_pct >= 0 ? "บวก" : "ลบ"}</span>`}</td></tr>`,
        )
        .join("") ||
      '<tr><td colspan="5" class="empty-cell">ยังไม่มีข้อมูลตลาด</td></tr>';
    $("watchlistBody").innerHTML = rows(false);
    $("fundingBody").innerHTML = rows(true);
  }
  async function loadFunding() {
    try {
      const out = await api("/api/funding-rates");
      renderFunding(out.rates);
    } catch (error) {
      const message = `<tr><td colspan="5" class="empty-cell negative">${escape(error.message)}</td></tr>`;
      $("watchlistBody").innerHTML = message;
      $("fundingBody").innerHTML = message;
    }
  }
  function renderActivity() {
    const logs = state.overview?.yield_logs || [];
    const errorLog = (log) => /error|fail|block|halt|abort/i.test(log.status);
    const row = (log) => {
      const date = new Date(log.timestamp);
      const time = Number.isNaN(date.valueOf())
        ? "—"
        : date.toLocaleTimeString("en-GB", {
            timeZone: "Asia/Bangkok",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          });
      return `<div class="activity-row"><span class="activity-symbol ${errorLog(log) ? "negative" : ""}">${icon(errorLog(log) ? "stop" : "check")}</span><div><strong>${escape(log.status || "บันทึกการทำงาน")}</strong><p>${escape(log.message || "")}</p></div><time datetime="${escape(log.timestamp)}" title="${escape(log.timestamp)}">${time}</time></div>`;
    };
    $("recentActivity").innerHTML =
      logs.slice(0, 2).map(row).join("") ||
      '<p class="empty-cell">ยังไม่มีบันทึกการทำงาน</p>';
    const filter = $("activityFilter").value;
    $("allActivity").innerHTML =
      logs
        .filter(
          (log) =>
            filter === "all" ||
            (filter === "error" ? errorLog(log) : !errorLog(log)),
        )
        .map(row)
        .join("") || '<p class="empty-cell">ไม่มีบันทึกที่ตรงกับตัวกรอง</p>';
  }
  $("activityFilter").addEventListener("change", renderActivity);
  function renderRiskForm(risk) {
    state.riskDraft = { ...risk };
    $("govTarget").value = risk.daily_profit_target_pct;
    $("govLoss").value = risk.daily_max_loss_pct;
    $("govBreakeven").value = risk.auto_breakeven_trigger_pct;
    $("govOnTarget").value = risk.on_target_reached;
    $("govCore").value = risk.port1_ratio_pct;
    $("govAlpha").value = risk.port2_ratio_pct;
    document
      .querySelectorAll("[data-preset]")
      .forEach((el) =>
        el.setAttribute(
          "aria-pressed",
          String(el.dataset.preset === risk.risk_mode),
        ),
      );
    $("riskDraftBadge").textContent = "ค่าที่บันทึกไว้";
  }
  document.querySelectorAll("[data-preset]").forEach((button) =>
    button.addEventListener("click", () => {
      if (!state.overview)
        return toast("เชื่อมต่อ dashboard หรือเปิดหน้าตัวอย่างก่อน", true);
      const presets = {
        conservative: [0.6, 0.5, 0.8, 95, 1, 0.5, true, "lock_and_rest"],
        balanced: [1.5, 1.5, 1.2, 85, 2, 1, false, "house_money_trailing"],
        aggressive: [3.5, 3, 1.5, 75, 3, 1.5, false, "house_money_trailing"],
      };
      const mode = button.dataset.preset;
      if (presets[mode]) {
        const [
          target,
          loss,
          breakeven,
          core,
          levels,
          multiplier,
          protectedOnly,
          onTarget,
        ] = presets[mode];
        renderRiskForm({
          ...state.riskDraft,
          risk_mode: mode,
          daily_profit_target_pct: target,
          daily_max_loss_pct: loss,
          auto_breakeven_trigger_pct: breakeven,
          port1_ratio_pct: core,
          port2_ratio_pct: 100 - core,
          max_pyramiding_levels: levels,
          stake_multiplier: multiplier,
          principal_protection_house_money_only: protectedOnly,
          on_target_reached: onTarget,
        });
      } else {
        state.riskDraft.risk_mode = mode;
        document
          .querySelectorAll("[data-preset]")
          .forEach((el) =>
            el.setAttribute("aria-pressed", String(el.dataset.preset === mode)),
          );
      }
      state.dirty.add("riskForm");
      $("riskDraftBadge").textContent = "มีการแก้ไข · ยังไม่บันทึก";
    }),
  );
  $("govCore").addEventListener("input", () => {
    $("govAlpha").value = 100 - Number($("govCore").value);
  });
  $("riskForm").addEventListener("input", () => {
    state.riskDraft.risk_mode = "custom";
    document
      .querySelectorAll("[data-preset]")
      .forEach((el) =>
        el.setAttribute("aria-pressed", String(el.dataset.preset === "custom")),
      );
  });
  $("resetRisk").addEventListener("click", () => {
    if (state.overview) {
      state.dirty.delete("riskForm");
      renderRiskForm(state.overview.risk_governor);
    }
  });
  function bindForm(id, handler) {
    $(id).addEventListener("submit", (event) => {
      event.preventDefault();
      const button = event.submitter;
      if (button && !button.disabled) action(button, handler);
    });
  }
  bindForm("riskForm", async () => {
    const out = await post("/api/risk-governor", {
      ...state.riskDraft,
      daily_profit_target_pct: Number($("govTarget").value),
      daily_max_loss_pct: Number($("govLoss").value),
      auto_breakeven_trigger_pct: Number($("govBreakeven").value),
      on_target_reached: $("govOnTarget").value,
      port1_ratio_pct: Number($("govCore").value),
      port2_ratio_pct: Number($("govAlpha").value),
    });
    state.dirty.delete("riskForm");
    toast(out.message || "บันทึกนโยบายแล้ว");
    await refresh();
  });
  async function saveYield(runNow = false, actionType = "open") {
    const dryRun = $("yDryRun").value === "true";
    if (!$("yieldForm").reportValidity()) return;
    if (runNow && !state.overview?.components.yield_executor_installed)
      throw new Error("ยังไม่พบ Yield executor กรุณาติดตั้งก่อนเริ่มคำสั่ง");
    if (
      (runNow || !dryRun) &&
      !(await confirmAction(
        dryRun
          ? "ยืนยันการจำลอง TWAP"
          : "ยืนยันการตั้งค่าหรือส่งคำสั่งเงินจริง",
        `${actionType === "close" ? "ปิด" : "เปิด"} ${$("ySymbol").value} มูลค่า ${$("yNotional").value} USDT · ${$("ySlices").value} ไม้ · ${dryRun ? "Dry run" : "Live"}`,
      ))
    )
      return;
    const symbol = $("ySymbol").value;
    const out = await (runNow ? command : post)("/api/yield-config", {
      exchange: state.overview.keys_status.exchange,
      action: actionType,
      symbol_spot: symbol,
      symbol_perp: symbol + ":USDT",
      total_notional_usdt: Number($("yNotional").value),
      twap_slices: Number($("ySlices").value),
      interval_sec: Number($("yInterval").value),
      dry_run: dryRun,
      run_now: runNow,
    });
    state.dirty.delete("yieldForm");
    toast(out.message);
    await refresh();
  }
  bindForm("yieldForm", () => saveYield());
  $("yieldRun").addEventListener("click", (event) =>
    action(event.currentTarget, () => saveYield(true)),
  );
  $("yieldClose").addEventListener("click", (event) =>
    action(event.currentTarget, () => saveYield(true, "close")),
  );
  bindForm("alphaForm", async () => {
    const signals = structuredClone(state.overview.alpha_signals);
    document.querySelectorAll("#alphaSignals select").forEach((el) => {
      signals[el.dataset.pair] = {
        ...signals[el.dataset.pair],
        bias: el.value,
        reason: "Updated via dashboard",
      };
    });
    const out = await post("/api/alpha-signals", { signals });
    state.dirty.delete("alphaForm");
    toast(out.message);
    await refresh();
  });
  bindForm("keysForm", async () => {
    const payload = {
      exchange: $("keyExchange").value,
      ntfy_topic: $("ntfyTopic").value,
      yield_passphrase: $("yieldPassphrase").value,
      alpha_passphrase: $("alphaPassphrase").value,
      alpaca_base_url: $("alpacaBase").value,
    };
    for (const port of ["yield", "alpha", "alpaca"]) {
      payload[port + "_api_key"] = $(port + "Key").value;
      payload[port + "_api_secret"] = $(port + "Secret").value;
    }
    const out = await post("/api/keys", payload);
    for (const port of ["yield", "alpha", "alpaca"]) {
      $(port + "Key").value = "";
      $(port + "Secret").value = "";
    }
    $("yieldPassphrase").value = ""; $("alphaPassphrase").value = "";
    state.dirty.delete("keysForm");
    toast(out.message);
    await refresh();
  });
  bindForm("skillForm", async () => {
    const out = await post("/api/skill", { content: $("skillContent").value });
    state.dirty.delete("skillForm");
    toast(out.message);
  });
  async function halt(enable) {
    if (
      !enable &&
      !(await confirmAction(
        "ปลดล็อกระบบ",
        "ระบบจะอนุญาตให้เริ่มคำสั่งได้อีกครั้ง ตามการตั้งค่าปัจจุบัน",
        "ปลดล็อก",
      ))
    )
      return;
    const out = await post("/api/halt?enable=" + enable);
    toast(out.message);
    await refresh();
  }
  $("haltButton").addEventListener("click", (event) =>
    action(event.currentTarget, () => halt(true)),
  );
  $("resumeButton").addEventListener("click", (event) =>
    action(event.currentTarget, () => halt(false)),
  );
  function renderETF(data) {
    $("etfLive").textContent = "ส่งไป Alpaca " + (state.overview?.keys_status.alpaca_base_url?.includes("paper") ? "Paper" : "Live");
    $("etfRegime").textContent =
      `${data.macro_regime} · VIX ${number(data.vix)}`;
    $("etfBody").innerHTML =
      (data.core_etfs || [])
        .map((etf) =>
          etf.error
            ? `<tr><td>${escape(etf.symbol)}</td><td colspan="4" class="negative">${escape(etf.error)}</td></tr>`
            : `<tr><td><strong>${escape(etf.symbol)}</strong></td><td class="numeric">${money(etf.price)}</td><td class="numeric">${money(etf.sma200)}</td><td>${escape(etf.trend)}</td><td class="numeric">${etf.safe_call_strike ? money(etf.safe_call_strike) : "—"}</td></tr>`,
        )
        .join("") ||
      '<tr><td colspan="5" class="empty-cell">ยังไม่มีข้อมูล ETF</td></tr>';
    $("etfAlpha").innerHTML = (data.alpha_etfs || [])
      .map(
        (etf) =>
          `<div><strong>${escape(etf.symbol)}</strong><p>${etf.error ? escape(etf.error) : money(etf.price) + " · " + escape(etf.signal)}</p></div>`,
      )
      .join("");
  }
  $("etfRefresh").addEventListener("click", (event) =>
    action(event.currentTarget, async () => {
      const out = await api("/api/etf-barbell");
      renderETF(out.data);
    }),
  );
  async function rebalance(dryRun) {
    if (!$("etfForm").reportValidity()) return;
    const budget = Number($("etfBudget").value);
    if (
      !dryRun &&
      !(await confirmAction(
        "ส่งคำสั่ง ETF ไปบัญชี " + (state.overview.keys_status.alpaca_base_url?.includes("paper") ? "Paper" : "Live"),
        `งบประมาณ ${money(budget)} USD ผ่านบัญชี Alpaca ที่ตั้งค่าไว้`,
      ))
    )
      return;
    const out = await command("/api/etf-rebalance", {
      total_budget_usd: budget,
      dry_run: dryRun,
    });
    toast(out.message || "คำนวณสัดส่วนแล้ว");
    $("etfResult").hidden = false;
    $("etfResult").textContent =
      (out.orders || [])
        .map(
          (order) =>
            `${order.symbol}: ${money(order.usd)}${order.pct != null ? " (" + order.pct + "%)" : ""}`,
        )
        .join("\n") || out.message;
  }
  bindForm("etfForm", () => rebalance(true));
  $("etfLive").addEventListener("click", (event) =>
    action(event.currentTarget, () => rebalance(false)),
  );
  function renderGuard(data) {
    $("guardStatus").textContent =
      `${data.active_pair || ""} · ${data.guard_status || "ไม่มีสถานะ"}`;
    $("guardResults").innerHTML =
      (data.cross_exchange_arb || [])
        .map(
          (item, i) =>
            `<div class="guard-item"><strong>${escape(item.symbol)} · ${pct(item.cross_arb_apy_pct)} ต่อปีโดยประมาณ</strong><p>Long ${escape(item.long_exchange)} / Short ${escape(item.short_exchange)}</p><button class="button" data-arb="${i}" data-mutation ${preview ? "disabled" : ""}>เตรียมคำสั่ง Arbitrage</button></div>`,
        )
        .join("") +
      (data.defi_lp_pools || [])
        .map(
          (pool) =>
            `<div class="guard-item"><strong>${escape(pool.protocol)} · ${escape(pool.pool)}</strong><p>${escape(pool.chain)} · ${pct(pool.net_hedged_apy_pct)} ต่อปีโดยประมาณ</p></div>`,
        )
        .join("");
    $("guardResults")
      .querySelectorAll("[data-arb]")
      .forEach((button) =>
        button.addEventListener("click", () =>
          action(button, async () => {
            if (!$("yieldForm").reportValidity()) return;
            const item = data.cross_exchange_arb[Number(button.dataset.arb)];
            const dryRun = $("yDryRun").value === "true";
            if (
              !(await confirmAction(
                "ยืนยันคำสั่ง Arbitrage",
                `${item.symbol} · Long ${item.long_exchange} / Short ${item.short_exchange} · ${$("yNotional").value} USDT · ${dryRun ? "จำลอง" : "เงินจริง"}`,
              ))
            )
              return;
            const symbol = item.symbol.includes(":")
              ? item.symbol
              : item.symbol + ":USDT";
            const out = await command("/api/cross-exchange-arb", {
              long_exchange_id: item.long_exchange.toLowerCase(),
              short_exchange_id: item.short_exchange.toLowerCase(),
              symbol_perp: symbol,
              total_notional_usdt: Number($("yNotional").value),
              slices: Number($("ySlices").value),
              dry_run: dryRun,
              action: "open",
            });
            toast(out.message || `ผลคำสั่ง: ${out.status}`);
          }),
        ),
      );
    setMutations();
  }
  $("guardRefresh").addEventListener("click", (event) =>
    action(event.currentTarget, async () => {
      const out = await post("/api/yield-guard/refresh");
      renderGuard(out.data);
    }),
  );
  $("fundingRefresh").addEventListener("click", (event) =>
    action(event.currentTarget, loadFunding),
  );

  const terminalJobs = new Set(["completed","dry_run","noop","failed","halted","blocked","partial"]);
  let pendingCommands = {};
  try { pendingCommands = JSON.parse(sessionStorage.getItem("quant_pending_commands") || "{}"); } catch (_) {}
  function savePending() { try { sessionStorage.setItem("quant_pending_commands", JSON.stringify(pendingCommands)); } catch (_) {} }
  async function command(path, payload) {
    const key = path + JSON.stringify(payload);
    const requestId = pendingCommands[key] || (crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join(""));
    pendingCommands[key] = requestId;
    savePending();
    const out = await post(path, {...payload, request_id: requestId});
    if (terminalJobs.has(out.status)) { delete pendingCommands[key]; savePending(); }
    await loadJobs();
    return out;
  }
  async function loadJobs() {
    try {
      const out = await api("/api/jobs");
      state.jobs = out.jobs || [];
      for (const [key,id] of Object.entries(pendingCommands)) {
        if (state.jobs.some(job => job.id === id && terminalJobs.has(job.status))) delete pendingCommands[key];
      }
      savePending();
      $("jobList").innerHTML = state.jobs.map(job => {
        const result = job.result || {};
        const orders = job.orders?.length ? job.orders : result.orders || [];
        const unresolved = !terminalJobs.has(job.status);
        return `<div class="job-row"><strong>${escape(job.kind.toUpperCase())} · ${escape(job.status)}</strong><p>${escape(result.message || "รอผลยืนยันจาก worker / broker")}</p><p class="muted small">${escape(job.updated)} · <code>${escape(job.id)}</code></p>${orders.length ? `<details><summary>รายการคำสั่ง (${orders.length})</summary><ul>${orders.map(order => `<li>${escape(order.symbol)} · ${escape(order.side)} · ${escape(order.data?.status || order.status)} · Filled ${escape(order.data?.filled ?? order.filled_qty ?? "—")}</li>`).join("")}</ul></details>` : ""}${unresolved ? `<button class="button" data-reconcile="${escape(job.id)}" data-mutation>ตรวจสอบกับ broker / ยกเลิกงานที่ยังไม่เริ่ม</button>` : ""}</div>`;
      }).join("") || '<p class="empty-cell">ยังไม่มีคำสั่งที่บันทึก</p>';
      $("jobList").querySelectorAll("[data-reconcile]").forEach(button => button.addEventListener("click", () => action(button, async () => {
        const out = await post(`/api/jobs/${encodeURIComponent(button.dataset.reconcile)}/reconcile`);
        toast(out.message || out.status); await loadJobs();
      })));
      setMutations();
    } catch (error) { $("jobList").textContent = "โหลดทะเบียนไม่ได้: " + error.message; }
  }
  $("jobsRefresh").addEventListener("click", event => action(event.currentTarget, loadJobs));
  setInterval(() => { if (!preview && state.connected && !document.hidden && (Object.keys(pendingCommands).length || state.jobs?.some(job => !terminalJobs.has(job.status)))) loadJobs(); }, 5000);

  async function loadPortfolio() {
    try {
      const data = await api(`/api/portfolio?mode=${$("reportMode").value}&scope=${$("portfolioScope").value}`);
      state.portfolio = data;
      renderPortfolio(data);
    } catch (error) { $("equityChart").textContent = "ข้อมูลพอร์ตไม่พร้อม: " + error.message; $("positionBody").innerHTML = '<tr><td colspan="4" class="empty-cell">ข้อมูลไม่พร้อม</td></tr>'; }
  }
  function renderPortfolio(data) {
      const history = (data.history || []).filter(point => Number.isFinite(point.equity_usd));
      const last = data.latest;
      $("portfolioSource").textContent = `${data.mode || $("reportMode").value} · ${data.data_status || "unavailable"} · ${last?.source || "ยังไม่มีข้อมูล"}${last ? " · " + last.updated_at : ""} · Drawdown คิดเฉพาะช่วงที่บันทึก${last?.net_exposure_usd != null ? " · Net exposure " + signedMoney(last.net_exposure_usd) : ""}`;
      const rows = Array.isArray(last?.positions) ? last.positions : Object.entries(last?.positions || {}).map(([symbol,p]) => ({symbol,side:"long",notional_usd:p.value,unrealized_usd:null}));
      $("positionBody").innerHTML = rows.map(p => `<tr><td>${escape(p.symbol)}</td><td>${escape(p.side)}</td><td class="numeric">${money(p.notional_usd)}</td><td class="numeric">${signedMoney(p.unrealized_usd)}</td></tr>`).join("") || '<tr><td colspan="4" class="empty-cell">ไม่มีสถานะที่บันทึกใน snapshot ล่าสุด</td></tr>';
      if (history.length < 2) { $("equityChart").innerHTML = '<p class="empty-cell">ต้องมี snapshot อย่างน้อย 2 จุดจึงแสดงกราฟได้ · ไม่มีการเติมข้อมูลสมมติ</p>'; return; }
      const values = history.map(p => p.equity_usd), min = Math.min(...values), max = Math.max(...values), span = max-min || 1;
      let peak = values[0];
      const drawdowns = values.map(value => { peak = Math.max(peak,value); return peak > 0 ? (value/peak-1)*100 : 0; });
      const worst = Math.min(...drawdowns);
      const start = Date.parse(history[0].updated_at), end = Date.parse(history.at(-1).updated_at);
      const chartWidth = $("equityChart").clientWidth < 500 ? 380 : 720;
      const right = chartWidth - 30;
      const x = i => 70 + (Date.parse(history[i].updated_at)-start)/(end-start || 1)*(right-70);
      const path = values.map((v,i) => `${i ? "L" : "M"}${x(i).toFixed(2)},${(95-(v-min)/span*65).toFixed(2)}`).join(" ");
      const ddPath = drawdowns.map((v,i) => `${i ? "L" : "M"}${x(i).toFixed(2)},${(145+v/(worst || -1)*40).toFixed(2)}`).join(" ");
      $("equityChart").innerHTML = `<svg viewBox="0 0 ${chartWidth} 220" role="img" aria-label="Equity ล่าสุด ${escape(money(values.at(-1)))} และ drawdown ต่ำสุด ${escape(pct(worst))}"><text x="0" y="35" fill="#355e49" font-size="11">${escape(money(max))}</text><text x="0" y="95" fill="#626e57" font-size="11">${escape(money(min))}</text><path d="${path}" fill="none" stroke="#355e49" stroke-width="2"/><line x1="70" x2="${right}" y1="145" y2="145" stroke="#d7dfcd"/><text x="0" y="148" font-size="11" fill="#626e57">0%</text><text x="0" y="187" font-size="11" fill="#9e5745">${escape(pct(worst))}</text><path d="${ddPath}" fill="none" stroke="#a4604d" stroke-width="2"/><text x="70" y="212" font-size="10" fill="#626e57">${escape(history[0].updated_at.slice(5,16).replace("T"," "))} UTC</text><text x="${right}" y="212" text-anchor="end" font-size="10" fill="#626e57">${escape(history.at(-1).updated_at.slice(5,16).replace("T"," "))} UTC</text></svg>`;
  }
  new ResizeObserver(() => { if (state.portfolio) renderPortfolio(state.portfolio); }).observe($("equityChart"));
  $("portfolioScope").addEventListener("change", loadPortfolio);
  $("reportMode").addEventListener("change", () => refresh());

  let chartLoader;
  let chartSymbol = null;
  let chartRequest = 0;
  function loadChartLibrary() {
    if (window.TradingView?.widget) return Promise.resolve();
    if (chartLoader) return chartLoader;
    chartLoader = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      const fail = () => {
        clearTimeout(timer);
        script.remove();
        reject(
          new Error("เชื่อมต่อ TradingView ไม่สำเร็จ ลองโหลดใหม่อีกครั้ง"),
        );
      };
      const timer = setTimeout(fail, 15000);
      script.src = "https://s3.tradingview.com/tv.js";
      script.onload = () => {
        clearTimeout(timer);
        if (window.TradingView?.widget) resolve();
        else fail();
      };
      script.onerror = fail;
      document.head.appendChild(script);
    }).catch((error) => {
      chartLoader = null;
      throw error;
    });
    return chartLoader;
  }
  async function showMarketChart(force = false) {
    if (state.view !== "overview") return;
    const symbol = $("chartSymbol").value;
    if (!force && chartSymbol === symbol) return;
    const request = ++chartRequest;
    chartSymbol = symbol;
    $("chartLoad").disabled = true;
    $("marketChart").setAttribute("aria-busy", "true");
    $("marketChart").dataset.state = "loading";
    $("marketChart").innerHTML =
      '<div class="empty-state">กำลังโหลดกราฟราคา<span class="small">TradingView · ข้อมูลตลาดสาธารณะ</span></div>';
    try {
      await loadChartLibrary();
      if (request !== chartRequest) return;
      $("marketChart").replaceChildren();
      new window.TradingView.widget({
        autosize: true,
        symbol,
        interval: "15",
        timezone: "Asia/Bangkok",
        theme: "light",
        style: "1",
        locale: "th_TH",
        enable_publishing: false,
        hide_top_toolbar: false,
        save_image: false,
        container_id: "marketChart",
        studies: ["MASimple@tv-basicstudies", "Volume@tv-basicstudies"],
      });
      $("marketChart").dataset.state = "embedded";
    } catch (error) {
      if (request !== chartRequest) return;
      chartSymbol = null;
      $("marketChart").dataset.state = "error";
      $("marketChart").innerHTML =
        `<div class="empty-state" role="status">${escape(error.message)}<a target="_blank" rel="noopener noreferrer" href="https://www.tradingview.com/chart/?symbol=${encodeURIComponent(symbol)}">เปิดกราฟใน TradingView ↗</a></div>`;
    } finally {
      if (request === chartRequest) {
        $("chartLoad").disabled = false;
        $("marketChart").setAttribute("aria-busy", "false");
      }
    }
  }
  $("chartLoad").addEventListener("click", () => showMarketChart(true));
  $("chartSymbol").addEventListener("change", () => showMarketChart(true));
  $("notifyButton").addEventListener("click", (event) =>
    action(event.currentTarget, async () => {
      if (!state.report) throw new Error("ยังไม่มีรายงานสำหรับส่ง");
      if (
        !(await confirmAction(
          "ส่งรายงานเข้ามือถือ",
          "ส่งรายงานประจำวันไปยังหัวข้อ ntfy ที่บันทึกไว้",
          "ส่งรายงาน",
        ))
      )
        return;
      const out = await post("/api/daily-report/notify?demo=false");
      toast(out.message);
    }),
  );

  async function refresh(includeFunding = false) {
    if (state.busy) { state.refreshRequested = true; return; }
    state.busy = true;
    $("refreshButton").setAttribute("aria-busy", "true");
    try {
      const data = await api("/api/overview");
      state.connected = true;
      setError("");
      setMutations();
      renderOverview(data);
      window.dispatchEvent(new CustomEvent("quant:connected"));
      $("connectNotice").hidden = true;
      $("accountState").textContent = preview
        ? "ข้อมูลตัวอย่าง"
        : "เชื่อมต่อ dashboard แล้ว";
      connection(
        preview
          ? "ข้อมูลตัวอย่าง"
          : data.halted
            ? "ระบบหยุดอยู่"
            : data.yield_config.dry_run
              ? "Yield · Dry run"
              : "Yield · Live",
        preview ? "preview" : data.halted ? "error" : "connected",
      );
      try {
        renderReport(await api("/api/daily-report?demo=false&mode=" + $("reportMode").value));
        await Promise.all([loadPortfolio(),loadJobs()]);
      } catch (error) {
        $("metricNetNote").textContent =
          "รายงานโหลดไม่สำเร็จ · ข้อมูลอาจไม่ล่าสุด";
        $("reportSource").textContent = error.message;
        setError(error.message);
      }
      if (includeFunding) await loadFunding();
      $("lastUpdated").textContent = preview
        ? "ข้อมูลสมมติ · ไม่มีการส่งคำสั่ง"
        : "อัปเดต " +
          new Date().toLocaleTimeString("en-GB", {
            hour: "2-digit",
            minute: "2-digit",
            timeZone: "Asia/Bangkok",
          }) +
          " ICT";
    } catch (error) {
      setError(error.message);
      connection("เชื่อมต่อไม่สำเร็จ", "error");
      throw error;
    } finally {
      state.busy = false;
      if (state.refreshRequested) { state.refreshRequested = false; queueMicrotask(() => refresh().catch(() => {})); }
      $("refreshButton").removeAttribute("aria-busy");
    }
  }
  $("refreshButton").addEventListener("click", (event) =>
    action(event.currentTarget, () => refresh(true)),
  );
  function openAuth() {
    if (preview) {
      location.href = "/";
      return;
    }
    $("authError").textContent = "";
    $("pinInput").value = "";
    $("authDialog").showModal();
  }
  $("authOpen").addEventListener("click", openAuth);
  $("connectButton").addEventListener("click", openAuth);
  $("authForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    accessKey = $("pinInput").value.trim();
    try {
      await refresh(false);
      try {
        sessionStorage.setItem("quant_dashboard_session", accessKey);
      } catch (_) {
        /* Keep the key in memory. */
      }
      $("pinInput").value = "";
      $("authDialog").close();
      await loadFunding();
    } catch (error) {
      $("authError").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
  $("exportButton").addEventListener("click", () => {
    if (!state.report) return;
    const r = state.report;
    const rows = [
      [
        "date_utc",
        "source",
        "gross_profit_usd",
        "gross_loss_usd",
        "funding_usd",
        "funding_estimated",
        "net_pnl_usd",
        "win_count",
        "loss_count",
      ],
      [
        r.date,
        r.is_demo
          ? "DEMO"
          : (r.trade_sources || []).join("+") || "NO_TRADE_DATA",
        r.has_trade_data ? r.gross_profit_usd : "",
        r.has_trade_data ? r.gross_loss_usd : "",
        r.yield_income_usd,
        r.yield_income_is_estimate,
        r.has_trade_data ? r.net_pnl_usd : "",
        r.win_count,
        r.loss_count,
      ],
    ];
    const url = URL.createObjectURL(
      new Blob(
        [
          "\uFEFF" +
            rows
              .map((row) =>
                row
                  .map(
                    (value) =>
                      '"' + String(value ?? "").replace(/"/g, '""') + '"',
                  )
                  .join(","),
              )
              .join("\r\n"),
        ],
        { type: "text/csv;charset=utf-8;" },
      ),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = `quant-${r.is_demo ? "demo-" : ""}report-${r.date}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("ส่งออกรายงาน CSV แล้ว");
  });
  async function boot() {
    navigate();
    if (preview) {
      $("previewNotice").hidden = false;
      $("connectNotice").hidden = true;
      const response = await fetch("/static/demo.json");
      if (!response.ok) throw new Error("โหลดข้อมูลตัวอย่างไม่สำเร็จ");
      state.fixture = await response.json();
      await refresh(true);
      navigate();
    } else if (accessKey) await refresh(true);
    setMutations();
  }
  window.quantDashboard = {api, action, toast, preview, connected: () => state.connected, escape};
  boot().catch((error) => setError(error.message));
  // Refresh summaries without overwriting unsaved forms or polling a locked session.
  setInterval(() => {
    if (
      !preview &&
      state.connected &&
      !document.hidden &&
      !$("authDialog").open
    )
      refresh(false).catch(() => {});
  }, 60000);
})();
