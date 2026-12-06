// 用 CDP 驱动真实交互，验证静态版的预测链路与分页
const http = require('http');

function getJSON(path) {
  return new Promise((res, rej) => {
    http.get({ host: '127.0.0.1', port: 9222, path }, r => {
      let d = '';
      r.on('data', c => (d += c));
      r.on('end', () => res(JSON.parse(d)));
    }).on('error', rej);
  });
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const targets = await getJSON('/json');
  const page = targets.find(t => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  await new Promise(r => (ws.onopen = r));
  const send = (method, params = {}) =>
    new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });

  const evaluate = async expr => {
    const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.result && r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails));
    return r.result && r.result.result ? r.result.result.value : null;
  };

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Page.navigate', { url: 'http://127.0.0.1:8099/#predictTab' });
  await sleep(6000);

  // 1. 选择区县 → 小区
  const opts = await evaluate(`(() => {
    const sel = document.getElementById('p_dist');
    const names = [...sel.options].map(o => o.value).filter(Boolean);
    sel.value = '两江新区';
    sel.dispatchEvent(new Event('change'));
    return {districts: names.length, sample: names.slice(0,3)};
  })()`);
  console.log('区县下拉:', JSON.stringify(opts));

  await sleep(600);
  const commInfo = await evaluate(`(() => {
    const c = document.getElementById('p_comm');
    const names = [...c.options].map(o => o.value).filter(Boolean);
    const hit = names.find(n => n.indexOf('御璟湖山') >= 0);
    c.value = hit || names[0];
    return {count: names.length, picked: c.value};
  })()`);
  console.log('小区下拉:', JSON.stringify(commInfo));

  // 2. 输入总价并点击预测
  await evaluate(`(() => {
    document.getElementById('p_total').value = 120;
    document.getElementById('btn_predict').click();
  })()`);
  await sleep(1500);

  const result = await evaluate(`(() => {
    const t = document.getElementById('resultText').innerText.replace(/\\n/g, ' | ');
    const shown = document.getElementById('predictResultBox').style.display;
    return {display: shown, text: t};
  })()`);
  console.log('预测结果:', JSON.stringify(result));

  // 3. 图表实例是否绘制
  const chartOk = await evaluate(`(() => {
    const el = document.getElementById('predictChart');
    return {hasCanvas: !!el.querySelector('canvas'), h: el.clientHeight};
  })()`);
  console.log('结果图表:', JSON.stringify(chartOk));

  // 4. 房源页分页
  await send('Page.navigate', { url: 'http://127.0.0.1:8099/#dataTab' });
  await sleep(7000);
  const pager = await evaluate(`(() => {
    const btns = [...document.querySelectorAll('#house_pager button')].map(b => b.textContent);
    const rows = document.querySelectorAll('#house_table tbody tr').length;
    const title = document.getElementById('house_title').textContent;
    return {pagerButtons: btns, rowsOnPage: rows, title};
  })()`);
  console.log('房源分页:', JSON.stringify(pager));

  // 5. 筛选：只看渝中区
  const filtered = await evaluate(`(() => {
    const s = document.getElementById('f_dist');
    s.value = '渝中区';
    document.getElementById('btn_filter').click();
    const rows = [...document.querySelectorAll('#house_table tbody tr')];
    return {title: document.getElementById('house_title').textContent,
            rows: rows.length,
            allYuzhong: rows.every(r => r.cells[0].textContent === '渝中区')};
  })()`);
  console.log('筛选渝中区:', JSON.stringify(filtered));

  // 截图
  const shot = await send('Page.captureScreenshot', { format: 'png' });
  require('fs').writeFileSync('C:/Users/33181/AppData/Local/Temp/cdp_data.png', Buffer.from(shot.result.data, 'base64'));

  await send('Page.navigate', { url: 'http://127.0.0.1:8099/#predictTab' });
  await sleep(5000);
  await evaluate(`(() => {
    const s=document.getElementById('p_dist'); s.value='两江新区'; s.dispatchEvent(new Event('change'));
  })()`);
  await sleep(600);
  await evaluate(`(() => {
    const c=document.getElementById('p_comm');
    const names=[...c.options].map(o=>o.value).filter(Boolean);
    c.value = names.find(n=>n.indexOf('御璟湖山')>=0) || names[0];
    document.getElementById('p_total').value=120;
    document.getElementById('btn_predict').click();
  })()`);
  await sleep(1800);
  const shot2 = await send('Page.captureScreenshot', { format: 'png' });
  require('fs').writeFileSync('C:/Users/33181/AppData/Local/Temp/cdp_predict.png', Buffer.from(shot2.result.data, 'base64'));

  console.log('截图已保存');
  ws.close();
  process.exit(0);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
