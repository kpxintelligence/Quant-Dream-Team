(() => {
  "use strict";
  const q = window.quantDashboard;
  const $ = id => document.getElementById(id);
  const esc = q.escape;
  let current = null, quoteToken = null, quoteExpires = 0, pending = null, loading = false;
  const post = (path, body = {}) => q.api('/api/hummingbot' + path, {method: 'POST', body: JSON.stringify(body)});
  const get = path => q.api('/api/hummingbot' + path);
  const show = (id, text) => { $(id).hidden = false; $(id).textContent = text; };
  const num = value => value == null || !Number.isFinite(Number(value)) ? '—' : Number(value).toLocaleString('en-US', {maximumFractionDigits: 6});
  function rows(value, limit = 40) {
    // Render evidence as text, never interpolate upstream HTML or execute it.
    if (value == null) return 'ไม่มีข้อมูล';
    if (Array.isArray(value)) return value.length ? value.slice(0, limit).map(v => rows(v)).join('\n\n') : 'ยังไม่มีรายการ';
    if (typeof value === 'object') return Object.entries(value).slice(0, limit).map(([k,v]) => `${k}: ${rows(v, 15)}`).join('\n');
    return String(value);
  }
  function mode() {
    const live = $('hbMode').value === 'live';
    $('hbArbFields').hidden = $('hbStrategy').value !== 'arbitrage';
    $('hbCreate').textContent = live ? 'สร้าง Live bot · ใช้เงินจริง' : 'สร้างและเริ่ม Paper bot';
    $('hbCreate').dataset.liveGated = String(live && !current?.settings?.live_enabled);
    $('hbCreate').disabled = q.preview || !q.connected() || (live && !current?.settings?.live_enabled);
    $('hbModeNote').textContent = live
      ? 'Live ปิดเป็นค่าเริ่มต้น ต้องทบทวนผลทดลองและกำหนดวงเงินแยกก่อน; ไม่มีการรับประกันขาดทุนสูงสุด'
      : 'วงเงินข้างต้นเป็นทุนจำลอง ตัวเลขเริ่มต้นไม่ได้เป็นคำแนะนำการลงทุน';
    $('hbExecute').dataset.liveGated = String(!current?.settings?.live_enabled || !quoteToken || Date.now() >= quoteExpires);
    $('hbExecute').disabled = q.preview || !q.connected() || $('hbExecute').dataset.liveGated === 'true';
  }
  async function refresh() {
    if (loading || $('view-hummingbot').hidden) return;
    if (q.preview) {
      $('hbStatus').textContent = 'พื้นที่ตัวอย่าง · ไม่ได้เชื่อม Hummingbot หรือ Gateway';
      $('hbBots').innerHTML = '<tr><td colspan="4">ไม่มีสถานะบอทจริงใน Preview</td></tr>';
      mode(); return;
    }
    if (!q.connected()) { $('hbStatus').textContent = 'เชื่อม Dashboard ด้วยรหัสก่อนตรวจ Hummingbot'; return; }
    loading = true;
    try {
      current = await get('/status');
      const labels = [
        ['API', current.connected], ['MQTT', current.mqtt_connected],
        ['Guard', current.guard_fresh && !current.halted], ['Gateway', current.gateway?.running],
      ];
      $('hbStatus').innerHTML = labels.map(([label, ok]) => `<span class="hb-indicator ${ok ? 'is-ready' : ''}">${esc(label)} · ${ok ? 'พร้อม' : 'ไม่พร้อม'}</span>`).join('') +
        `<span class="hb-indicator">Live · ${current.settings.live_enabled ? 'อนุญาตตามวงเงิน' : 'ล็อกอยู่'}</span>` +
        (current.error ? `<p class="error-text">${esc(current.error)}</p>` : '');
      if (!$('hbConnection').contains(document.activeElement)) {
        $('hbURL').value = current.settings.url;
        $('hbUser').value = current.settings.username;
      }
      const bots = new Map(current.bots.map(bot => [bot.name || bot.bot_name, bot]));
      for (const op of current.operations) {
        if (op.operation?.startsWith('deploy_') && op.state !== 'archived') {
          const name = op.bot_name || op.id;
          bots.set(name, {...(bots.get(name) || {}), name, mode: op.mode, operation: op});
        }
      }
      $('hbBots').innerHTML = [...bots.values()].map(bot => {
        const performances = Object.values(bot.performance || {});
        const pnls = performances.map(p => p.performance?.global_pnl_quote ?? p.global_pnl_quote).filter(v => v != null && Number.isFinite(Number(v)));
        const pnl = pnls.length ? num(pnls.reduce((sum, n) => sum + Number(n), 0)) + ' quote' : 'ยังไม่มีผลที่ยืนยัน';
        const known = bot.name.startsWith('qdt-');
        return `<tr><td><strong>${esc(bot.name)}</strong><small>${esc(bot.mode || (bot.name.includes('-paper-') ? 'paper' : 'ตรวจโหมดจาก config'))}</small></td><td>${esc(bot.status || (bot.operation?.state === 'unknown' ? 'ไม่ทราบผล · ตรวจสอบก่อนส่งซ้ำ' : 'ส่งคำขอแล้ว · รอสถานะ'))}</td><td>${esc(pnl)}</td><td><div class="inline-actions">${known ? `<button class="button" data-hb-history="${esc(bot.name)}">ดูผล</button><button class="button" data-hb-stop="${esc(bot.name)}" data-mutation>หยุด</button><button class="button" data-hb-archive="${esc(bot.name)}" data-mutation>เก็บบอท</button>` : ''}</div></td></tr>`;
      }).join('') || '<tr><td colspan="4">ยังไม่มีบอท · สร้าง Paper bot เพื่อเริ่มเก็บหลักฐาน</td></tr>';
      mode();
    } finally { loading = false; }
  }
  $('hbRefresh').addEventListener('click', event => q.action(event.currentTarget, refresh));
  ['hbStrategy', 'hbMode'].forEach(id => $(id).addEventListener('change', mode));
  $('hbConnection').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      const password = $('hbPassword').value; $('hbPassword').value = '';
      await post('/connection', {url: $('hbURL').value, username: $('hbUser').value, password});
      q.toast('บันทึกการเชื่อมต่อแล้ว'); await refresh();
    });
  });
  $('hbBotForm').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      const body = {mode: $('hbMode').value, strategy: $('hbStrategy').value,
        connector: $('hbExchange').value, connector_2: $('hbExchange2').value,
        trading_pair: $('hbPair').value, trading_pair_2: $('hbPair2').value,
        budget_quote: Number($('hbBudget').value), loss_limit_quote: Number($('hbLoss').value), spread_pct: Number($('hbSpread').value)};
      if (body.mode === 'live' && !window.confirm(`เริ่ม Live bot ด้วยเงินจริง วงเงินต่อกลยุทธ์ ${body.budget_quote} quote? ผลขาดทุนอาจเกิน stop ที่ตั้งไว้`)) return;
      const signature = JSON.stringify(body);
      if (pending && pending.signature !== signature) throw new Error('มีคำขอที่ยังไม่ทราบผล ตรวจสถานะก่อนเปลี่ยนคำสั่ง');
      pending ||= {signature, id: crypto.randomUUID()};
      const out = await post('/bots', {...body, request_id: pending.id});
      show('hbCreateResult', out.state === 'submitted'
        ? `สร้างคำขอแล้ว: ${out.bot_name || out.id}\nรอ Hummingbot รายงานสถานะก่อนถือว่าบอททำงาน`
        : `ยังไม่ยืนยันผล: ${out.error || out.state}\nรหัส ${out.id} — อย่าส่งคำสั่งใหม่ซ้ำ`);
      if (out.state === 'submitted') pending = null;
      await refresh();
    });
  });
  $('hbBots').addEventListener('click', event => {
    const button = event.target.closest('button'); if (!button) return;
    q.action(button, async () => {
      if (button.dataset.hbStop) {
        const out = await post('/bots/' + encodeURIComponent(button.dataset.hbStop) + '/stop');
        q.toast(out.message); await refresh();
      } else if (button.dataset.hbHistory) {
        const out = await get('/bots/' + encodeURIComponent(button.dataset.hbHistory) + '/history');
        show('hbHistory', rows(out));
      } else if (button.dataset.hbArchive) {
        const out = await post('/bots/' + encodeURIComponent(button.dataset.hbArchive) + '/archive');
        q.toast(out.message); await refresh();
      }
    });
  });
  $('hbLoadFields').addEventListener('click', event => q.action(event.currentTarget, async () => {
    const fields = await get('/connectors/' + $('hbKeyExchange').value + '/fields');
    $('hbKeyFields').innerHTML = Object.entries(fields).map(([name, spec]) =>
      `<label>${esc(spec.prompt || name)}<input type="password" autocomplete="new-password" data-hb-key="${esc(name)}" required></label>`).join('');
  }));
  $('hbKeyExchange').addEventListener('change', () => $('hbKeyFields').replaceChildren());
  $('hbKeysForm').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      const fields = [...document.querySelectorAll('[data-hb-key]')];
      if (!fields.length) throw new Error('โหลดช่องเชื่อมต่อก่อน');
      const data = Object.fromEntries(fields.map(input => [input.dataset.hbKey, input.value]));
      fields.forEach(input => input.value = '');
      await post('/connectors/' + $('hbKeyExchange').value, data); q.toast('บันทึก key ใน Hummingbot แล้ว ยังไม่เปิด Live');
    });
  });
  for (const [button, path] of [['hbPortfolio', '/portfolio'], ['hbOrders', '/trading/orders'], ['hbTrades', '/trading/trades']]) {
    $(button).addEventListener('click', event => q.action(event.currentTarget, async () => show('hbAccountResult', rows(await get(path)))));
  }
  $('hbGatewayStart').addEventListener('click', event => q.action(event.currentTarget, async () => {
    await post('/gateway/start'); q.toast('ส่งคำขอเปิด Gateway แล้ว'); await refresh();
  }));
  $('hbNetworks').addEventListener('click', event => q.action(event.currentTarget, async () => {
    const [networks, connectors] = await Promise.all([get('/defi/networks'), get('/defi/connectors')]);
    show('hbDefiResult', 'เครือข่าย\n' + rows(networks) + '\n\nDEX\n' + rows(connectors));
  }));
  $('hbWallets').addEventListener('click', event => q.action(event.currentTarget, async () => show('hbDefiResult', rows(await get('/defi/wallets')))));
  $('hbWalletForm').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      const private_key = $('hbWalletKey').value; $('hbWalletKey').value = '';
      const out = await post('/defi/wallet', {chain: $('hbChain').value, private_key, set_default: true});
      show('hbDefiResult', rows(out)); q.toast('บันทึก wallet ใน Gateway แล้ว ไม่มีการส่งเหรียญ');
    });
  });
  $('hbLPForm').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      const data = {connector: $('hbLPConnector').value, network: $('hbLPNetwork').value};
      if ($('hbLPWallet').value) data.wallet_address = $('hbLPWallet').value;
      show('hbDefiResult', rows(await post('/defi/positions', data)));
    });
  });
  $('hbQuoteForm').addEventListener('input', () => { quoteToken = null; mode(); });
  $('hbQuoteForm').addEventListener('submit', event => {
    event.preventDefault(); q.action(event.submitter, async () => {
      quoteToken = null; mode();
      const out = await post('/defi/quote', {connector: $('hbDex').value, network: $('hbNetwork').value,
        trading_pair: $('hbDexPair').value, side: $('hbSide').value, amount: Number($('hbAmount').value), slippage_pct: Number($('hbSlippage').value)});
      quoteToken = out.quote_token; quoteExpires = Date.now() + out.expires_in_seconds * 1000;
      const quote = out.quote;
      show('hbQuoteResult', `ราคา: ${num(quote.price)} ${quote.quote} ต่อ ${quote.base}\nจำนวนเข้า: ${num(quote.amount_in)}\nจำนวนออก: ${num(quote.amount_out)}\n${out.note}\nใช้ยืนยันได้ไม่เกิน 30 วินาที`);
      mode(); setTimeout(mode, 30000);
    });
  });
  $('hbExecute').addEventListener('click', event => q.action(event.currentTarget, async () => {
    if (!quoteToken || Date.now() >= quoteExpires) throw new Error('ขอราคาใหม่ก่อนยืนยัน');
    if (!window.confirm('ยืนยันส่ง Swap ด้วยเงินจริงจาก wallet ทดลอง? ธุรกรรมบนเครือข่ายอาจยกเลิกไม่ได้และยังมีค่า gas')) return;
    const token = quoteToken; quoteToken = null; mode();
    const out = await post('/defi/execute/' + encodeURIComponent(token));
    show('hbQuoteResult', 'สถานะคำขอ: ' + out.state + '\n' + rows(out.result || out.error) + '\nต้องตรวจ transaction บน chain ก่อนถือว่าสำเร็จ');
  }));
  window.addEventListener('quant:view', event => { if (event.detail === 'hummingbot') refresh().catch(error => q.toast(error.message, true)); });
  window.addEventListener('quant:connected', () => refresh().catch(() => {}));
  setInterval(() => { if (!document.hidden) refresh().catch(() => {}); }, 15000);
  mode(); refresh().catch(() => {});
})();
