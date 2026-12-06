/* RemoteLink dashboard logic */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const toastEl = $('toast');
  let toastTimer = null;

  function toast(message, type = '') {
    toastEl.textContent = message;
    toastEl.className = 'toast show ' + type;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = 'toast'; }, 2600);
  }

  async function api(url, options = {}) {
    const opts = Object.assign({ headers: {} }, options);
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(url, opts);
    let data;
    try { data = await res.json(); } catch (e) { data = { ok: false, error: '服务器返回异常' }; }
    if (!res.ok || data.ok === false) throw new Error(data.error || '请求失败');
    return data.data;
  }

  /* ---------- theme ---------- */
  const themeButtons = document.querySelectorAll('[data-theme-value]');
  function applyTheme(value) {
    document.documentElement.setAttribute('data-theme', value);
    themeButtons.forEach(b => b.classList.toggle('active', b.dataset.themeValue === value));
    try { localStorage.setItem('rl-theme', value); } catch (e) {}
  }
  function systemTheme() {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  function initTheme() {
    let saved = 'system';
    try { saved = localStorage.getItem('rl-theme') || 'system'; } catch (e) {}
    if (saved === 'system') document.documentElement.setAttribute('data-theme', systemTheme());
    else document.documentElement.setAttribute('data-theme', saved);
    themeButtons.forEach(b => b.classList.toggle('active', b.dataset.themeValue === saved));
  }
  themeButtons.forEach(b => b.addEventListener('click', () => {
    const v = b.dataset.themeValue;
    applyTheme(v === 'system' ? systemTheme() : v);
    document.querySelectorAll('[data-theme-value]').forEach(x => x.classList.toggle('active', x.dataset.themeValue === v));
  }));
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    let saved = 'system';
    try { saved = localStorage.getItem('rl-theme') || 'system'; } catch (e) {}
    if (saved === 'system') document.documentElement.setAttribute('data-theme', systemTheme());
  });
  initTheme();

  /* ---------- status ---------- */
  function setBadge(id, ok, text) {
    const el = $(id);
    el.textContent = text;
    el.className = 'badge ' + (ok === true ? 'ok' : ok === false ? 'bad' : '');
  }

  async function refreshStatus() {
    try {
      const s = await api('/api/status');
      setBadge('badge-rd', s.rustdesk.ok, s.rustdesk.ok ? '就绪' : '待配置');
      $('rd-id').textContent = s.id || '—';
      $('rd-msg').textContent = s.rustdesk.message || '—';
      setBadge('badge-ts', s.tailscale.ok, s.tailscale.ok ? '已连接' : '未连接');
      $('ts-ip').textContent = s.tailnet_ip || '—';
      $('ts-msg').textContent = s.tailscale.message || '—';
      $('btn-ts-up').textContent = s.tailscale.ok ? '断开 Tailscale' : '连接 Tailscale';
      $('btn-ts-up').dataset.state = s.tailscale.ok ? 'down' : 'up';

      if (s.peers && s.peers.length) {
        $('peers-card').hidden = false;
        $('peers-count').textContent = s.peers.length;
        $('peers-list').innerHTML = s.peers.map(p => `
          <div class="peer">
            <span class="peer-dot ${p.online ? 'online' : ''}"></span>
            <span class="peer-name">${escapeHtml(p.name || '未命名设备')}${p.os ? ' · ' + escapeHtml(p.os) : ''}</span>
            <span class="peer-ip">${escapeHtml(p.ip || '')}</span>
          </div>`).join('');
      } else {
        $('peers-card').hidden = true;
      }
      if (!s.password_set) $('link-hint').textContent = '请先点击「更换密码」生成密钥，再生成链接';
    } catch (err) {
      // Status polling can fail transiently; do not spam the user.
    }
  }

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  /* ---------- links ---------- */
  let qrCache = { direct: '', universal: '' };
  let qrMode = 'direct';

  function applyQrMode() {
    const src = qrMode === 'universal' ? qrCache.universal : qrCache.direct;
    if (!src) return;
    $('qr-img').src = src;
    $('qr-tip').textContent = qrMode === 'universal'
      ? '万能码：先用配套 RemoteLink App 扫码导入连接信息'
      : '手机装好 RustDesk 后，直接扫码即可连接';
    document.querySelectorAll('.qr-switch-btn').forEach(b => {
      const on = b.dataset.qr === qrMode;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', String(on));
    });
  }

  async function generateLink() {
    try {
      const data = await api('/api/link', { method: 'POST', body: {} });
      $('link-direct').value = data.direct;
      $('link-config').value = data.config;
      $('link-password').value = data.password || data.payload.pwd;
      qrCache.direct = data.qr;
      qrCache.universal = data.qr_universal || data.qr;
      applyQrMode();
      $('qr-img').hidden = false;
      $('qr-placeholder').hidden = true;
      $('link-hint').textContent = '密钥已就绪 · 手机扫码或复制链接即可连接';
      toast('密钥链接已生成', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  document.querySelectorAll('.qr-switch-btn').forEach(b => {
    b.addEventListener('click', () => { qrMode = b.dataset.qr; applyQrMode(); });
  });

  async function rotatePassword() {
    try {
      const data = await api('/api/password/rotate', { method: 'POST', body: {} });
      toast('密码已更换，请重新生成链接', 'success');
      await generateLink();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  $('btn-generate').addEventListener('click', generateLink);
  $('btn-rotate').addEventListener('click', rotatePassword);

  document.querySelectorAll('[data-copy]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const input = $(btn.dataset.copy);
      const value = input.value;
      if (!value) { toast('暂无内容可复制'); return; }
      try { await navigator.clipboard.writeText(value); }
      catch (e) { input.select(); document.execCommand('copy'); }
      toast('已复制到剪贴板', 'success');
    });
  });

  $('btn-ts-up').addEventListener('click', async (e) => {
    const action = e.currentTarget.dataset.state === 'down' ? 'down' : 'up';
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = '处理中…';
    try {
      const data = await api('/api/tailscale/' + action, { method: 'POST', body: {} });
      toast(data.message || (action === 'up' ? '已连接 Tailscale' : '已断开'), 'success');
      await refreshStatus();
    } catch (err) { toast(err.message, 'error'); }
    finally { btn.disabled = false; }
  });

  /* ---------- rustdesk detection diagnostics ---------- */
  const detectModal = $('detect-modal');
  async function openDetect() {
    detectModal.hidden = false;
    $('detect-summary').innerHTML = '<div class="detect-summary-ok">检测中…</div>';
    $('detect-candidates').innerHTML = '';
    $('detect-trace').innerHTML = '';
    try {
      const d = await api('/api/detect');
      const found = d.resolved || (d.candidates_found && d.candidates_found[0]);
      if (found) {
        $('detect-summary').innerHTML =
          `<div class="detect-summary-ok">✓ 已找到 RustDesk</div>`;
        $('detect-candidates').innerHTML = (d.candidates_found || [found]).map(p =>
          `<div class="detect-item"><code>${escapeHtml(p)}</code><span class="tag">${escapeHtml(d.found_via || 'found')}</span></div>`
        ).join('');
        $('detect-manual').value = found;
      } else {
        $('detect-summary').innerHTML =
          '<div class="detect-summary-bad">✗ 未找到 RustDesk，请检查是否已安装，或在下方手动指定路径</div>';
        $('detect-candidates').innerHTML = '<div class="detect-empty">没有在任何位置找到 rustdesk 可执行文件</div>';
      }
      const trace = d.checked || [];
      $('detect-count').textContent = trace.length;
      $('detect-trace').innerHTML = trace.map(t =>
        `<div><span class="src">[${escapeHtml(t.source)}]</span> ${escapeHtml(t.path)}</div>`
      ).join('') || '<div>（无记录）</div>';
    } catch (err) {
      $('detect-summary').innerHTML = `<div class="detect-summary-bad">检测失败：${escapeHtml(err.message)}</div>`;
    }
  }
  $('btn-detect').addEventListener('click', openDetect);
  detectModal.querySelectorAll('[data-close]').forEach(el => el.addEventListener('click', () => { detectModal.hidden = true; }));
  $('btn-detect-save').addEventListener('click', async () => {
    const path = $('detect-manual').value.trim();
    if (!path) { toast('请输入路径', 'error'); return; }
    try {
      await api('/api/config', { method: 'POST', body: { rustdesk: { exe_path: path } } });
      toast('路径已保存，正在重新检测…', 'success');
      await api('/api/rustdesk/start', { method: 'POST', body: {} }).catch(() => {});
      await openDetect();
      await refreshStatus();
    } catch (err) { toast(err.message, 'error'); }
  });

  /* ---------- settings ---------- */
  const modal = $('settings-modal');
  $('btn-settings').addEventListener('click', async () => {
    try {
      const cfg = await api('/api/config');
      const t = cfg.tailscale || {}, r = cfg.rustdesk || {};
      $('cfg-authkey').value = '';
      $('cfg-authkey').placeholder = t.auth_key_set ? 'tskey-auth-...（已保存，留空不修改）' : 'tskey-auth-...';
      $('cfg-prefix').value = t.hostname_prefix || 'rl-';
      $('cfg-accept-dns').checked = !!t.accept_dns;
      $('cfg-exe').value = r.exe_path || '';
      $('cfg-mode').value = r.server_mode || 'official';
      $('cfg-host').value = r.id_server || '';
      $('cfg-relay').value = r.relay_server || '';
      $('cfg-api').value = r.api_server || '';
      $('cfg-key').value = r.server_key || '';
      $('custom-server-fields').hidden = $('cfg-mode').value !== 'custom';
      modal.hidden = false;
    } catch (err) { toast(err.message, 'error'); }
  });
  modal.querySelectorAll('[data-close]').forEach(el => el.addEventListener('click', () => { modal.hidden = true; }));
  $('cfg-mode').addEventListener('change', e => { $('custom-server-fields').hidden = e.target.value !== 'custom'; });

  $('btn-save-config').addEventListener('click', async () => {
    const body = {
      tailscale: {
        hostname_prefix: $('cfg-prefix').value.trim() || 'rl-',
        accept_dns: $('cfg-accept-dns').checked,
      },
      rustdesk: {
        exe_path: $('cfg-exe').value.trim(),
        server_mode: $('cfg-mode').value,
        id_server: $('cfg-host').value.trim(),
        relay_server: $('cfg-relay').value.trim(),
        api_server: $('cfg-api').value.trim(),
        server_key: $('cfg-key').value.trim(),
      },
    };
    const key = $('cfg-authkey').value.trim();
    if (key) body.tailscale.auth_key = key;
    try {
      await api('/api/config', { method: 'POST', body });
      modal.hidden = true;
      toast('设置已保存', 'success');
      await refreshStatus();
    } catch (err) { toast(err.message, 'error'); }
  });

  $('btn-apply-config').addEventListener('click', async () => {
    try {
      const data = await api('/api/rustdesk/apply', { method: 'POST', body: {} });
      toast(data.applied ? '服务器配置已写入 RustDesk' : '写入失败，请检查路径与权限', data.applied ? 'success' : 'error');
    } catch (err) { toast(err.message, 'error'); }
  });

  /* ---------- boot ---------- */
  refreshStatus();
  setInterval(refreshStatus, 15000);
})();
