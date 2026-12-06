/* RemoteLink Mobile App logic */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const toastEl = $('toast');
  let toastTimer = null;
  let current = null; // parsed payload

  function toast(message, type = '') {
    toastEl.textContent = message;
    toastEl.className = 'toast show ' + type;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = 'toast'; }, 2800);
  }

  function b64urlDecode(text) {
    text = text.replace(/-/g, '+').replace(/_/g, '/');
    const padding = '='.repeat((4 - (text.length % 4)) % 4);
    const raw = atob(text + padding);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  function parseLink(link) {
    link = (link || '').trim();
    if (!link) throw new Error('请输入密钥链接');

    // remotelink://p/<payload>
    if (link.startsWith('remotelink://')) {
      let encoded = link.replace(/^remotelink:\/\//, '');
      if (encoded.startsWith('p/')) encoded = encoded.slice(2);
      const payload = JSON.parse(b64urlDecode(encoded));
      if (!payload.id) throw new Error('链接中缺少设备 ID');
      return payload;
    }
    // rustdesk://<id>?password=<pwd>
    if (link.startsWith('rustdesk://')) {
      const rest = link.replace(/^rustdesk:\/\//, '');
      const [path, query] = rest.split('?');
      const id = decodeURIComponent(path.replace(/^connection\/new\//, '').split('/')[0]);
      const params = new URLSearchParams(query || '');
      return { id, pwd: params.get('password') || '', ts: '', mode: 'official', cfg: '', iat: '' };
    }
    // raw ID
    if (/^\d{6,12}$/.test(link)) {
      return { id: link, pwd: '', ts: '', mode: 'official', cfg: '', iat: '' };
    }
    throw new Error('无法识别的链接格式');
  }

  function renderResult(payload) {
    current = payload;
    $('r-id').textContent = payload.id || '—';
    $('r-pwd').textContent = payload.pwd || '（无）';
    $('r-ip').textContent = payload.ts || '（未记录）';
    $('r-mode').textContent = payload.mode === 'custom' ? '自建服务器' : '官方服务器';
    $('r-time').textContent = payload.iat ? new Date(payload.iat).toLocaleString('zh-CN') : '—';
    $('result-card').hidden = false;
    $('result-note').textContent = payload.mode === 'custom'
      ? '该电脑使用自建服务器，连接前请先点「导入服务器配置」。'
      : '确保手机 Tailscale 与电脑登录同一账号。';
    $('result-card').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function parseAndRender(link) {
    try {
      const payload = parseLink(link);
      renderResult(payload);
      toast('解析成功', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ---------- events ----------
  $('btn-parse').addEventListener('click', () => parseAndRender($('link-input').value));
  $('link-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') parseAndRender($('link-input').value); });

  $('btn-paste').addEventListener('click', async () => {
    try {
      const text = await navigator.clipboard.readText();
      $('link-input').value = text.trim();
      toast('已粘贴');
      parseAndRender(text);
    } catch (e) {
      toast('无法读取剪贴板，请长按输入框手动粘贴', 'error');
    }
  });

  function openDeepLink(url) {
    if (window.AndroidBridge && window.AndroidBridge.openRustDesk) {
      window.AndroidBridge.openRustDesk(url);
    } else {
      window.location.href = url;
    }
  }

  $('btn-connect').addEventListener('click', () => {
    if (!current || !current.id) { toast('请先解析链接', 'error'); return; }
    let url = `rustdesk://${current.id}`;
    if (current.pwd) url += `?password=${encodeURIComponent(current.pwd)}`;
    openDeepLink(url);
    setTimeout(() => toast('若未自动打开，请确认已安装 RustDesk', ''), 1200);
  });

  $('btn-import-config').addEventListener('click', () => {
    if (!current || !current.cfg) { toast('此链接未包含服务器配置', 'error'); return; }
    openDeepLink(`rustdesk://config/${current.cfg}`);
  });

  // help modal
  $('btn-help').addEventListener('click', () => { $('help-modal').hidden = false; });
  document.querySelectorAll('.modal [data-close]').forEach(el => el.addEventListener('click', () => {
    el.closest('.modal').hidden = true;
  }));

  // ---------- scanner ----------
  const scanner = $('scanner');
  const video = $('scanner-video');
  const canvas = $('scanner-canvas');
  let scanStream = null;
  let scanTimer = null;

  async function startScanner() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      toast('当前环境不支持摄像头扫码，请手动粘贴链接', 'error');
      return;
    }
    try {
      scanStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } }
      });
      video.srcObject = scanStream;
      await video.play();
      scanner.hidden = false;
      scanLoop();
    } catch (e) {
      toast('无法访问摄像头，请手动粘贴链接', 'error');
    }
  }

  function stopScanner() {
    scanner.hidden = true;
    clearInterval(scanTimer);
    if (scanStream) { scanStream.getTracks().forEach(t => t.stop()); scanStream = null; }
  }

  function scanLoop() {
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    scanTimer = setInterval(() => {
      if (video.readyState !== video.HAVE_ENOUGH_DATA) return;
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const code = window.jsQR(imageData.data, imageData.width, imageData.height, {
        inversionAttempts: 'dontInvert'
      });
      if (code && code.data) {
        stopScanner();
        parseAndRender(code.data);
      }
    }, 250);
  }

  $('btn-scan').addEventListener('click', startScanner);
  $('btn-close-scanner').addEventListener('click', stopScanner);

  // ---------- service worker (only over http/https, not file://) ----------
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }

  // ---------- auto-detect link in clipboard / hash ----------
  if (location.hash && location.hash.length > 2) {
    try { $('link-input').value = decodeURIComponent(location.hash.slice(1)); }
    catch (e) {}
  }
})();
