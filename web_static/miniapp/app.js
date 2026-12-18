/* CiaNet Self Mini App ᵛ¹ˑ⁴ — فرانت‌اند بازنویسی‌شده از صفر (2026-12-11)
   تک‌صفحه‌ای، بدون کتابخانه بیرونی. احراز هویت با initData تلگرام و
   هدر X-Telegram-Init-Data روی همه فراخوانی‌های /api/miniapp/*.
   هیچ داده نمونه‌ای وجود ندارد: خطای احراز هویت یعنی صفحه خطای
   واضح و سلف غیرفعال — هرگز پروفایل نمونه یا «سلف فعال» الکی. */
(function () {
  'use strict';
  var tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
  var INIT = '';
  try { if (tg && tg.initData) INIT = tg.initData; } catch (e) { INIT = ''; }
  /* هویت واقعی تلگرام برای نقاشی فوری هدر (نام/عکس/یوزرنیم/آیدی).
     فقط نمایش است و هیچ اعتمادی به آن نیست: وضعیت سلف/ادمین فقط از
     پاسخ سرور بعد از اعتبارسنجی initData می‌آید و تا آن لحظه سلف
     غیرفعال نشان داده می‌شود. */
  var TG_USER = null;
  try {
    var _u = tg && tg.initDataUnsafe && tg.initDataUnsafe.user;
    if (_u && _u.id) TG_USER = _u;
  } catch (e) { TG_USER = null; }
  function provisionalMe() {
    var u = TG_USER || {};
    return {
      user_id: u.id || 0, first_name: u.first_name || '',
      last_name: u.last_name || '', username: u.username || '',
      photo_url: u.photo_url || '', is_admin: false,
      self_logged_in: false, self_has_account: false,
      self_running: false, connection_mode: 'unofficial',
      subscription: { active: false, days_left: 0, plan: null },
      wallet_balance: 0, _verified: false
    };
  }
  try { if (tg) { tg.ready(); tg.expand(); } } catch (e) {}

  var $ = function (id) { return document.getElementById(id); };
  function enNum(n) {  /* اعداد انگلیسی با جداکننده — قالب ادمین/قیمت */
    if (n == null || n === '' || isNaN(Number(n))) return '—';
    return Number(n).toLocaleString('en-US', { maximumFractionDigits: 0 });
  }
  function enDigits(s) {  /* ارقام فارسی/عربی متن -> انگلیسی */
    return String(s == null ? '' : s)
      .replace(/[۰-۹]/g, function (c) { return '۰۱۲۳۴۵۶۷۸۹'.indexOf(c); })
      .replace(/[٠-٩]/g, function (c) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(c); });
  }
  function errText(e) {
    /* هر خطایی ← متن فارسی خوانا؛ هرگز [object Object].
       detail سرور می‌تواند رشته، آرایه اعتبارسنجی FastAPI
       ([{msg: ...}]) یا آبجکت {detail/message/error} باشد. */
    if (e == null || e === '') return 'خطای سرور؛ دوباره تلاش کن';
    if (typeof e === 'string') return e;
    if (Array.isArray(e)) {
      /* آرایه اعتبارسنجی FastAPI (msg انگلیسی) ← پیام فارسی */
      if (e.some(function (x) { return x && typeof x === 'object' && x.loc; }))
        return 'اطلاعات واردشده درست نیست؛ دوباره چک کن';
      var parts = e.map(errText).filter(function (x) { return x; });
      return parts.length ? parts.join('؛ ')
        : 'اطلاعات واردشده درست نیست؛ دوباره چک کن';
    }
    if (typeof e === 'object') {
      if (e.detail != null) return errText(e.detail);
      if (typeof e.message === 'string' && e.message &&
          e.message !== '[object Object]') return e.message;
      if (typeof e.msg === 'string' && e.msg) return e.msg;
      if (typeof e.error === 'string' && e.error) return e.error;
      if (e.status === 422)
        return 'اطلاعات واردشده درست نیست؛ دوباره چک کن';
      return 'خطای سرور؛ دوباره تلاش کن';
    }
    return String(e);
  }
  function esc(s) {
    if (s != null && typeof s === 'object') s = errText(s);
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function faNum(n, dec) {
    /* ارقام همه‌جا انگلیسی، برچسب‌ها فارسی (خواسته مالک) */
    return enNum(n, dec);
  }
  function enNum(n, dec) {
    if (n == null || n === '' || isNaN(Number(n))) return '—';
    try {
      return Number(n).toLocaleString('en-US', {
        minimumFractionDigits: dec || 0, maximumFractionDigits: dec == null ? 2 : dec
      });
    } catch (e) { return String(n); }
  }
  function plainId(n) {  /* آیدی عددی: فقط رقم انگلیسی، بدون کاما/جداکننده */
    if (n == null || n === '') return '—';
    var v = enDigits(String(n)).replace(/[^0-9-]/g, '');
    return v || '—';
  }
  function copyVal(value, displayHtml, cls) {
    /* ضربه روی نام/یوزرنیم/آیدی/شماره = کپی همان مقدار + «کپی شد» */
    if (value == null || value === '') return displayHtml;
    return '<span class="copy-val' + (cls ? ' ' + cls : '') +
      '" data-copy="' + esc(value) + '" role="button" tabindex="0" ' +
      'title="کپی">' + displayHtml + '</span>';
  }
  function toast(msg) {
    var t = $('toast'); t.textContent = errText(msg);
    t.classList.remove('hidden');
    clearTimeout(t._h); t._h = setTimeout(function () { t.classList.add('hidden'); }, 2800);
  }
  var confirmCb = null;
  function askConfirm(title, text, cb, yesLabel, noLabel) {
    $('modalTitle').textContent = title; $('modalText').textContent = text;
    $('modalYes').textContent = yesLabel || 'تأیید';
    $('modalYes').className = 'btn primary';
    $('modalNo').textContent = noLabel || 'لغو';
    confirmCb = cb; $('modal').classList.remove('hidden');
  }
  $('modalYes').addEventListener('click', function () {
    $('modal').classList.add('hidden'); var cb = confirmCb; confirmCb = null; if (cb) cb();
  });
  $('modalNo').addEventListener('click', function () {
    $('modal').classList.add('hidden'); confirmCb = null;
  });

  function api(path, opts) {
    opts = opts || {};
    var headers = { 'Content-Type': 'application/json' };
    if (INIT) headers['X-Telegram-Init-Data'] = INIT;
    return fetch(path, {
      method: opts.method || 'GET', headers: headers,
      body: opts.body != null ? JSON.stringify(opts.body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var e = new Error(errText(j));
          e.status = r.status; e.body = j; e.code = j && j.error; throw e;
        }
        return j;
      });
    });
  }
  function apiSoft(path, fallback) {
    return api(path).catch(function (e) {
      /* 401 یعنی initData پذیرفته نشد: خطای واضح، نه داده نمونه. */
      if (e && e.status === 401) { showAuthError(e); throw e; }
      return fallback;
    });
  }

  /* ── قالب‌بندی پیام همگانی/اعلان + عکس محافظت‌شده با هدر احراز هویت ── */
  var FMT_DEFS = [['quote', 'نقل‌قول'], ['spoiler', 'اسپویلر'],
    ['italic', 'کج'], ['bold', 'پررنگ'], ['underline', 'زیرخط'],
    ['strikethrough', 'خط‌خورده'], ['monospace', 'تک‌فاصله']];
  function fmtList(formats) {
    var valid = FMT_DEFS.map(function (f) { return f[0]; });
    return (Array.isArray(formats) ? formats : []).filter(function (f) {
      return valid.indexOf(f) >= 0;
    });
  }
  function fmtLabel(key) {
    var hit = FMT_DEFS.filter(function (f) { return f[0] === key; })[0];
    return hit ? hit[1] : key;
  }
  function textHtml(text) {
    return esc(text || '').replace(/\n/g, '<br>');
  }
  function fmtHtml(text, formats) {
    var fmts = fmtList(formats);
    var html = textHtml(text);
    if (!html) return '';
    if (fmts.indexOf('monospace') >= 0)
      html = '<code class="fmt-mono">' + html + '</code>';
    if (fmts.indexOf('bold') >= 0) html = '<strong>' + html + '</strong>';
    if (fmts.indexOf('italic') >= 0) html = '<em>' + html + '</em>';
    if (fmts.indexOf('underline') >= 0) html = '<u>' + html + '</u>';
    if (fmts.indexOf('strikethrough') >= 0) html = '<s>' + html + '</s>';
    if (fmts.indexOf('spoiler') >= 0)
      html = '<span class="fmt-spoiler" role="button" tabindex="0" ' +
        'title="برای دیدن بزن">' + html + '</span>';
    if (fmts.indexOf('quote') >= 0)
      html = '<div class="fmt-quote">' + html + '</div>';
    return '<div class="fmt-text">' + html + '</div>';
  }
  function wireSpoilers(root) {
    Array.prototype.forEach.call(
      (root || view).querySelectorAll('.fmt-spoiler:not([data-wired])'),
      function (el) {
        el.dataset.wired = '1';
        function reveal(e) {
          e.stopPropagation();
          el.classList.toggle('revealed');
        }
        el.addEventListener('click', reveal);
        el.addEventListener('keydown', function (e) {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); reveal(e); }
        });
      });
  }
  /* عکس‌های photo_url پشت هدر X-Telegram-Init-Data هستند؛ با fetch
     و همان هدر api() خوانده و به‌صورت blob/objectURL نشان داده می‌شوند. */
  var authPhotoCache = {};
  function authPhotoHtml(url, cls) {
    if (!url) return '';
    return '<img class="auth-photo ' + (cls || '') + '" data-auth-photo="' +
      esc(url) + '" alt="عکس" loading="lazy">';
  }
  function wireAuthPhotos(root) {
    Array.prototype.forEach.call(
      (root || view).querySelectorAll('[data-auth-photo]:not([data-wired])'),
      function (img) {
        img.dataset.wired = '1';
        var url = img.dataset.authPhoto;
        if (/^(data:|blob:)/.test(url)) { img.src = url; return; }
        if (!authPhotoCache[url]) {
          var headers = {};
          if (INIT) headers['X-Telegram-Init-Data'] = INIT;
          authPhotoCache[url] = fetch(url, { headers: headers })
            .then(function (r) {
              if (!r.ok) throw new Error('photo ' + r.status);
              return r.blob();
            })
            .then(function (b) { return URL.createObjectURL(b); });
        }
        authPhotoCache[url].then(function (objUrl) {
          img.src = objUrl;
          img.classList.add('loaded');
        }).catch(function () {
          delete authPhotoCache[url];
          img.classList.add('auth-photo-failed');
          img.alt = 'عکس در دسترس نیست';
          img.removeAttribute('src');
        });
      });
  }
  function fmtDateEn(v) {  /* تاریخ با ارقام انگلیسی */
    if (!v) return '';
    return enDigits(String(v)).replace('T', ' ').replace(/\.\d+.*$/, '')
      .replace(/Z$/, '').slice(0, 16);
  }
  /* فیلد عکس با پیش‌نمایش و دکمه حذف (تیکت و پیام همگانی) */
  function photoFieldHtml(id, label) {
    return '<div class="field"><label>' + esc(label || 'عکس (اختیاری)') +
      '</label><input class="input" id="' + id +
      '" type="file" accept="image/*">' +
      '<div class="photo-preview hidden" id="' + id + 'Preview"></div></div>';
  }
  function hasPhoto(id) {
    var input = $(id);
    return !!(input && input.files && input.files[0]);
  }
  function wirePhotoField(id, onChange) {
    var input = $(id), box = $(id + 'Preview');
    if (!input || !box) return;
    input.addEventListener('change', function () {
      var f = input.files && input.files[0];
      if (!f) {
        box.className = 'photo-preview hidden'; box.innerHTML = '';
        if (onChange) onChange();
        return;
      }
      var r = new FileReader();
      r.onload = function () {
        box.className = 'photo-preview';
        box.innerHTML = '<img src="' + r.result + '" alt="پیش‌نمایش عکس">' +
          '<span class="grow">' + esc(f.name) + '</span>' +
          '<button class="btn danger small" type="button" data-photo-remove>' +
          'حذف عکس</button>';
        box.querySelector('[data-photo-remove]')
          .addEventListener('click', function () {
            input.value = '';
            box.className = 'photo-preview hidden'; box.innerHTML = '';
            if (onChange) onChange();
          });
        if (onChange) onChange();
      };
      r.onerror = function () { toast('عکس خوانده نشد'); };
      r.readAsDataURL(f);
    });
  }

  function showAuthError(e) {
    state.authError = true;
    if (!state.me || !state.me._verified) state.me = provisionalMe();
    paintHeader();
    renderNav();
    view.innerHTML = '<div class="card center auth-error">' + ICON.lock +
      '<h2 class="sec">ورود به مینی‌اپ تایید نشد</h2>' +
      '<p class="muted">' + esc((e && e.message) ||
        'مینی‌اپ را از داخل ربات تلگرام باز کن تا هویت واقعی‌ات خوانده شود.') +
      '</p><p class="muted">سلف تا تایید هویت غیرفعال است.</p>' +
      '<button class="btn primary block" type="button" id="authRetry">تلاش دوباره</button></div>' +
      providerFooter();
    var b = $('authRetry');
    if (b) b.addEventListener('click', function () { window.location.reload(); });
  }

  /* آیکون‌های خطی تک‌رنگ */
  function ic(p) {
    return '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + p + '</svg>';
  }
  var ICON = {
    home: ic('<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>'),
    chart: ic('<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>'),
    tools: ic('<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>'),
    book: ic('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V2H6.5A2.5 2.5 0 0 0 4 4.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
    user: ic('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    wallet: ic('<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2"/>'),
    bolt: ic('<path d="M13 2 4 14h6l-1 8 9-12h-6z"/>'),
    clock: ic('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'),
    globe: ic('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14 0 18M12 3c-3 3.5-3 14 0 18"/>'),
    chat: ic('<path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.5L3 21l2-5.6A8.5 8.5 0 1 1 21 11.5z"/>'),
    users: ic('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M17.5 14.5a6.5 6.5 0 0 1 4 5.5"/>'),
    ticket: ic('<path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4z"/><path d="M13 6v2M13 11v2M13 16v2"/>'),
    crown: ic('<path d="M4 20h16M4 20v-9l4 3 4-6 4 6 4-3v9"/>'),
    gift: ic('<rect x="3" y="8" width="18" height="4"/><path d="M5 12v9h14v-9M12 8v13M12 8s-4 0-4-2.5S12 4 12 8zm0 0s4 0 4-2.5S12 4 12 8z"/>'),
    shield: ic('<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M9 12l2 2 4-4"/>'),
    copy: ic('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'),
    trash: ic('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>'),
    eye: ic('<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),
    eyeOff: ic('<path d="M3 3l18 18"/><path d="M10.6 6.2A9.8 9.8 0 0 1 12 6c6.5 0 10 6 10 6a17 17 0 0 1-3.3 3.7M6.6 6.9A16.6 16.6 0 0 0 2 12s3.5 6 10 6c1.5 0 2.9-.3 4.1-.9"/>'),
    calc: ic('<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 19h.01M12 19h.01M16 19h.01"/>'),
    cloud: ic('<path d="M6 18a4 4 0 1 1 .6-7.96A5.5 5.5 0 0 1 17.3 8.6 4.5 4.5 0 0 1 17.5 18z"/>'),
    pin: ic('<path d="M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11z"/><circle cx="12" cy="10" r="2.6"/>'),
    swap: ic('<path d="M7 4L3 8l4 4M3 8h14M17 12l4 4-4 4M21 16H7"/>'),
    bell: ic('<path d="M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6"/><path d="M10 20a2 2 0 0 0 4 0"/>'),
    gear: ic('<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/>'),
    star: ic('<path d="M12 3l2.7 5.6 6.1.8-4.5 4.3 1.1 6-5.4-2.9L6.6 19.7l1.1-6L3.2 9.4l6.1-.8z"/>'),
    send: ic('<path d="M22 2L11 13M22 2l-7 20-4-9-9-4z"/>'),
    calendar: ic('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
    download: ic('<path d="M12 3v12M6 11l6 6 6-6M4 21h16"/>'),
    refresh: ic('<path d="M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5"/>'),
    lock: ic('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>')
  };

  var state = {
    me: null, page: 'home', stack: [], clockTimer: null,
    market: null, help: null, calcHist: []
  };
  var view = $('view');

  /* ── ناوبری ── */
  var NAV = [
    ['home', 'خانه', ICON.home], ['market', 'بازار', ICON.chart],
    ['tools', 'ابزارها', ICON.tools], ['help', 'راهنما', ICON.book],
    ['profile', 'پروفایل', ICON.user]
  ];
  function renderNav() {
    $('nav').innerHTML = NAV.map(function (n) {
      return '<button type="button" data-nav="' + n[0] + '"' +
        (state.page === n[0] ? ' class="active"' : '') + '>' + n[2] + esc(n[1]) + '</button>';
    }).join('');
    Array.prototype.forEach.call($('nav').querySelectorAll('[data-nav]'), function (b) {
      b.addEventListener('click', function () { go(b.dataset.nav); });
    });
  }
  /* دکمه بازگشت فقط روی زیرصفحه‌ها؛ تب‌های اصلی ناوبری پایین هرگز بازگشت ندارند */
  function isMainTab(page) {
    return NAV.some(function (n) { return n[0] === page; });
  }
  function showBack() {
    return state.stack.length > 0 && !isMainTab(state.page);
  }
  function syncTelegramBack() {
    try {
      if (tg && tg.BackButton) {
        if (showBack()) { tg.BackButton.show(); } else { tg.BackButton.hide(); }
      }
    } catch (e) {}
  }
  var SELF_PAGES = { self: 1, selfToggle: 1, format: 1, presence: 1,
    translate: 1, clock: 1, copy: 1, deleteMy: 1, tracker: 1,
    replyTexts: 1, enemyTexts: 1, friendTexts: 1, offline: 1,
    kwReply: 1, secretary: 1, scheduled: 1,
    storySave: 1, groupStats: 1, groupAdmins: 1, chatId: 1, deletedCleanup: 1, voice: 1, downloader: 1,
    autoReply: 1, groupManage: 1, autoForward: 1, reminders: 1,
    keywordAlert: 1, friendEnemy: 1, statsTags: 1, profileCard: 1,
    selfFeatures: 1,
    convertPhoto: 1, tabchi: 1, sessions: 1, connectionMode: 1, twoFa: 1,
    inactiveChannels: 1, inactiveGroups: 1, backup: 1,
    lottery: 1, wheelXp: 1, reseller: 1, weeklyReport: 1,
    games: 1, userBroadcast: 1, selfStatus: 1,
    reporter: 1, dedicatedBot: 1, resellerDash: 1 };
  function needsActivation() {
    return !!(state.me && state.me._verified &&
      !state.me.self_logged_in && !state.me.is_admin);
  }
  function isAdminPage(page) { return /^admin/.test(page || ''); }
  function go(page, push) {
    /* کاربر عادی هیچ صفحه‌ی ادمینی نمی‌بیند — حتی با استک کهنه */
    if (isAdminPage(page) && !(state.me && state.me.is_admin)) page = 'home';
    if (needsActivation() && SELF_PAGES[page]) page = 'login';
    if (isMainTab(page)) {
      /* ورود به تب اصلی (از ناوبری پایین یا ردیف خانه) یعنی تعویض تب، نه زیرصفحه */
      state.stack = [];
    } else if (push && state.page !== page) {
      state.stack.push(state.page);
    } else if (!push) {
      state.stack = [];
    }
    state.page = page;
    view.classList.toggle('admin-view', isAdminPage(page));
    clearInterval(state.clockTimer); state.clockTimer = null;
    clearInterval(state.reporterTimer); state.reporterTimer = null;
    renderNav();
    window.scrollTo(0, 0);
    syncTelegramBack();
    var fn = PAGES[page] || PAGES.home;
    try { fn(); } catch (e) { view.innerHTML = errBox(e); }
    syncTelegramBack();
  }
  function back() {
    var prev = state.stack.pop() || 'home';
    if (isAdminPage(prev) && !(state.me && state.me.is_admin)) prev = 'home';
    if (needsActivation() && SELF_PAGES[prev]) prev = 'login';
    if (isMainTab(prev)) state.stack = [];
    state.page = prev;
    view.classList.toggle('admin-view', isAdminPage(prev));
    clearInterval(state.clockTimer); state.clockTimer = null;
    clearInterval(state.reporterTimer); state.reporterTimer = null;
    renderNav(); window.scrollTo(0, 0);
    syncTelegramBack();
    (PAGES[prev] || PAGES.home)();
    syncTelegramBack();
  }
  try {
    if (tg && tg.BackButton) tg.BackButton.onClick(back);
  } catch (e) {}
  function sub(page) { go(page, true); }
  function head(title) {
    syncTelegramBack();
    return (showBack()
      ? '<button class="back-btn" type="button" id="backBtn">‹ بازگشت</button>' : '') +
      '<h1 class="page-title">' + esc(title) + '</h1>';
  }
  function wireBack() {
    var b = $('backBtn'); if (b) b.addEventListener('click', back);
  }
  function loading() { view.innerHTML = '<div class="loading"><div class="spin"></div>در حال بارگذاری…</div>'; }
  function progHtml(pct, label, done, total) {
    var p = Math.max(0, Math.min(100, Number(pct) || 0));
    var blocks = '';
    for (var i = 0; i < 10; i++) blocks += i < Math.round(p / 10) ? '▰' : '▱';
    return '<div class="prog-wrap"><div class="prog-meta"><span>' +
      esc(label || 'در حال انجام…') + '</span><b dir="ltr">' +
      p.toFixed(0) + '%' +
      (total ? ' (' + Number(done || 0) + '/' + Number(total) + ')' : '') +
      '</b></div><div class="prog-track"><span style="width:' + p +
      '%"></span></div><div class="prog-blocks" dir="ltr">' + blocks +
      '</div></div>';
  }
  function errBox(e) {
    return '<div class="card center"><b>خطا</b><p class="muted">' +
      esc(errText(e)) + '</p></div>';
  }
  function row(icon, color, title, subText, page) {
    return '<button class="row" type="button" data-go="' + page + '">' +
      '<span class="tile ' + (color || '') + '">' + icon + '</span>' +
      '<span class="grow"><b>' + esc(title) + '</b>' +
      (subText ? '<small>' + esc(subText) + '</small>' : '') + '</span>' +
      '<span class="chev">‹</span></button>';
  }
  /* فعال‌سازی فقط از ربات اصلی: دکمه مستقیم /start ربات را باز
     می‌کند — در مینی‌اپ شماره و کد خواسته نمی‌شود. */
  function openMainBotStart() {
    var url = 'https://t.me/' + 'CiaNet' + '_Self' + '_bot?start';
    try { if (tg && tg.openTelegramLink) { tg.openTelegramLink(url); return; } } catch (e) {}
    window.open(url, '_blank');
  }
  function wireActivate(root) {
    Array.prototype.forEach.call((root || view).querySelectorAll('[data-activate]'),
      function (b) { b.addEventListener('click', openMainBotStart); });
  }
  function wireRows(root) {
    Array.prototype.forEach.call((root || view).querySelectorAll('[data-go]'), function (b) {
      b.addEventListener('click', function () { sub(b.dataset.go); });
    });
  }
  /* فوتر ارائه‌دهنده — پایین خانه و پروفایل */
  function avatarInner(me, name) {
    var url = me && (me.photo_url || (me.profile && me.profile.photo_url));
    if (url) return '<img class="ava-img" src="' + esc(url) + '" alt="" ' +
      'onerror="this.remove()">' + esc((name || '؟').charAt(0));
    return esc((name || '؟').charAt(0));
  }
  function providerFooter() {
    return '<div class="provider-footer">ارائه‌دهنده محمدصادق افغان' +
      '<span class="styled">MuhammadSadiq</span></div>';
  }
  function switchRow(id, title, subText, on, subId, cls) {
    return '<div class="card switch-row' + (cls ? ' ' + cls : '') +
      (on ? ' is-on' : ' is-off') + '"><span class="grow"><b>' + esc(title) + '</b>' +
      (subText ? '<small class="muted"' + (subId ? ' id="' + subId + '"' : '') + ' style="display:block;margin-top:2px">' + esc(subText) + '</small>' : '') +
      '</span><span class="switch' + (cls && cls.indexOf('self-switch-row') >= 0 ? ' small' : '') +
      '"><input type="checkbox" id="' + id + '"' + (on ? ' checked' : '') +
      ' aria-label="' + esc(title) + '"><span class="track"></span><span class="knob"></span></span></div>';
  }
  function arr(j, keys) {
    if (Array.isArray(j)) return j;
    if (!j) return [];
    for (var i = 0; i < keys.length; i++) if (Array.isArray(j[keys[i]])) return j[keys[i]];
    return [];
  }
  function clockText(tz, hour12) {
    try {
      var p = new Intl.DateTimeFormat('en-GB', {
        timeZone: tz, hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
      }).formatToParts(new Date());
      var o = {}; p.forEach(function (x) { o[x.type] = Number(x.value); });
      var h = hour12 ? (o.hour % 12 || 12) : o.hour;
      var pad = '0';
      return faNum(h, 0).padStart(2, pad) + ':' + faNum(o.minute, 0).padStart(2, pad);
    } catch (e) { return '--:--'; }
  }

  /* جایگزین خالیِ امن قبل از پاسخ سرور: هویت واقعی تلگرام (اگر باشد)
     با سلف غیرفعال. هرگز نام/یوزرنیم نمونه و هرگز «فعال» الکی نیست. */
  var EMPTY_ME = provisionalMe();
  var EMPTY_MARKET = { ok: false, items: [] }; /* بدون قیمت نمونه */

  /* سلف روشن/خاموش: خاموش‌کردن اول تأیید/لغو شیشه‌ای می‌خواهد و تا
     تأیید نشود سوییچ برنمی‌گردد؛ روشن‌کردن مستقیم است. */
  function wireSelfToggle(inputId, stateId, onText, offText) {
    var input = $(inputId); if (!input) return;
    function paint(want) {
      var st = $(stateId); if (st) st.textContent = want ? onText : offText;
      var card = input.closest ? input.closest('.switch-row') : null;
      if (card) { card.classList.toggle('is-on', want); card.classList.toggle('is-off', !want); }
    }
    function apply(want) {
      input.disabled = true;
      api('/api/miniapp/self-toggle', { method: 'POST', body: { enabled: want } })
        .then(function () {
          input.disabled = false; input.checked = want;
          if (state.me) { state.me.self_enabled = want; state.me.self_running = want; }
          paint(want);
          toast(want ? 'سلف روشن شد' : 'سلف خاموش شد');
        })
        .catch(function (err) {
          input.disabled = false; input.checked = !want; paint(!want);
          toast(err.message);
        });
    }
    input.addEventListener('change', function () {
      var want = input.checked;
      if (!want) {
        input.checked = true; /* تا تأیید، خاموش نمی‌شود */
        askConfirm('خاموش کردن سلف',
          'سلف خاموش شود؟ تا وقتی دوباره روشنش نکنی هیچ قابلیت سلفی کار نمی‌کند.',
          function () { apply(false); }, 'تأیید', 'لغو');
        $('modalYes').className = 'btn danger';
        return;
      }
      apply(true);
    });
  }

  /* ══════════ صفحه‌ها ══════════ */
  var PAGES = {};

  PAGES.home = function () {
    var me = state.me || EMPTY_ME;
    var name = [me.first_name, me.last_name].filter(Boolean).join(' ') || 'کاربر';
    var sub = me.subscription || {};
    var html = '';
    /* سلف غیرفعال: دعوت به فعال‌سازی برای همه — ادمین هم؛ ولی
       «پنل ادمین» زیرش برای ادمین همیشه هست، فعال یا غیرفعال. */
    if (!me.self_logged_in) {
      html += '<div class="card center">' + ICON.lock +
        '<h2 class="sec">سلف فعال نیست</h2>' +
        '<p class="muted">از ربات اصلی فعالش کن.</p>' +
        '<button class="btn primary block" type="button" data-activate>فعال‌سازی در ربات اصلی</button></div>';
    }
    /* ورود ادمین فقط دکمه «پنل ادمین» کنار روشن/تاریک است (بدون تکراری) */
    html += '<button class="clock-strip" type="button" data-go="clock">' +
      '<span>کابل <b id="ckKabul">' + clockText('Asia/Kabul') + '</b></span>' +
      '<span>تهران <b id="ckTehran">' + clockText('Asia/Tehran') + '</b></span>' +
      '<span class="fmt">24 ساعته</span></button>';
    html += '<div class="panel-card"><div class="shade"></div>' +
      '<div class="ava" id="cardAva">' + avatarInner(me, name) + '</div>' +
      '<div class="plate"><b>' + copyVal(name, esc(name)) + '</b><span>' +
      (me.username ? copyVal('@' + me.username, '@' + esc(me.username), 'nowrap') + ' • ' : '') +
      'آیدی: ' + (me.user_id ? copyVal(plainId(me.user_id), plainId(me.user_id), 'nowrap') : '—') +
      '</span></div></div>';
    html += '<div class="stat-grid">' +
      '<div class="stat"><b>' + (me.self_logged_in ? 'فعال' : 'غیرفعال') + '</b><small>وضعیت سلف</small></div>' +
      '<div class="stat"><b>' + (sub.active ? faNum(sub.days_left, 0) + ' روز' : '—') + '</b><small>اشتراک</small></div>' +
      '<div class="stat"><b>' + faNum(me.wallet_balance, 0) + '</b><small>موجودی کیف پول</small></div></div>';
    if (me.self_logged_in) {
      var selfOn = !!(me.self_enabled != null ? me.self_enabled : me.self_running);
      html += switchRow('homeSelfOn', 'سلف', selfOn ? 'روشن است — دستورها و قابلیت‌ها کار می‌کنند' : 'خاموش است — هیچ قابلیت سلفی کار نمی‌کند', selfOn, 'homeSelfState', 'self-switch-row');
    }
    /* کانفینگ رایگان در خانه برجسته است (نه فقط داخل ابزارها) */
    html += '<button class="row free-sub-home-entry" type="button" data-go="freeSub">' +
      '<span class="tile green">' + ICON.globe + '</span>' +
      '<span class="grow"><b>کانفینگ رایگان</b>' +
      '<small>ساب رایگان و بدون محدودیت — روی لینک بزن تا کپی شود</small></span>' +
      '<span class="free-sub-badge">رایگان</span><span class="chev">‹</span></button>';
    html += row(ICON.wallet, 'gold', 'موجودی من', 'کیف پول، خرید اشتراک و کد هدیه', 'wallet');
    html += row(ICON.bolt, 'green', 'سلف', 'روشن/خاموش، قالب پیام، حضور و ترجمه', 'self');
    html += row(ICON.clock, 'purple', 'ساعت سلف', 'تایم کابل/تهران، فونت ساعت و ترجمه', 'clock');
    html += row(ICON.tools, '', 'ابزارها', 'همه قابلیت‌ها در یک جا', 'tools');
    html += row(ICON.ticket, 'blue', 'پشتیبانی و تیکت', 'ارسال تیکت با عکس و پیگیری', 'tickets');
    html += row(ICON.shield, 'red', 'نوع اتصال تلگرام',
      me.connection_mode === 'official' ? 'API رسمی — فقط ربات رسمی' :
      'API غیررسمی — سلف با Telethon وصل است', 'connectionMode');
    html += providerFooter();
    view.innerHTML = html;
    wireRows(); wireActivate();
    wireCopy();
    wireSelfToggle('homeSelfOn', 'homeSelfState',
      'روشن است — دستورها و قابلیت‌ها کار می‌کنند',
      'خاموش است — هیچ قابلیت سلفی کار نمی‌کند');
    state.clockTimer = setInterval(function () {
      var k = $('ckKabul'), t = $('ckTehran');
      if (k) k.textContent = clockText('Asia/Kabul');
      if (t) t.textContent = clockText('Asia/Tehran');
    }, 20000);
  };

  PAGES.self = function () {
    view.innerHTML = head('سلف') +
      row(ICON.bolt, 'green', 'کنترل سلف', 'روشن و خاموش کردن سلف', 'selfToggle') +
      row(ICON.chat, '', 'قالب پیام', 'نقل‌قول، بولد و بقیه — در همه چت‌ها', 'format') +
      row(ICON.eye, 'blue', 'حضور آنلاین/آفلاین', 'همیشه آنلاین، همیشه آفلاین یا عادی', 'presence') +
      row(ICON.globe, 'purple', 'ترجمه خودکار', 'انتخاب زبان ارسال و ریپلای', 'translate') +
      row(ICON.users, '', 'دوست و دشمن', 'متن‌های پاسخ قابل ویرایش', 'replyTexts') +
      row(ICON.clock, '', 'پاسخ آفلاین', 'وقتی آفلاینی خودکار جواب بدهد', 'offline') +
      row(ICON.copy, 'blue', 'کپی محتوا', 'کپی از لینک به پیوی ربات', 'copy') +
      row(ICON.trash, 'red', 'حذف پیام‌هام', 'حذف پیام‌های خودت از هر چت', 'deleteMy') +
      row(ICON.eyeOff, '', 'ضدحذف و ضدویرایش', 'نسخه قبلی پیام‌های پیوی و گروه', 'tracker') +
      row(ICON.bolt, '', 'تیک خودکار، سکوت و محافظت ورود', 'روشن و خاموش کردن هر قابلیت', 'selfFeatures') +
      row(ICON.shield, 'red', 'نوع اتصال: رسمی / غیررسمی',
        'غیررسمی = هشدار تلگرام؛ رسمی = قطع سشن سلف', 'connectionMode');
    wireBack(); wireRows();
  };

  PAGES.selfToggle = function () {
    loading();
    apiSoft('/api/miniapp/me', state.me || EMPTY_ME).then(function (me) {
      if (me && me.user_id) me._verified = true;
      state.me = me;
      view.innerHTML = head('کنترل سلف') +
        switchRow('selfOn', 'سلف', !me.self_logged_in ? 'سلف هنوز فعال نشده — اول از ربات اصلی فعالش کن'
            : ((me.self_enabled != null ? me.self_enabled : me.self_running)
              ? 'روشن است — دستورها و قابلیت‌ها کار می‌کنند'
              : 'خاموش است — هیچ قابلیت سلفی کار نمی‌کند'),
          !!(me.self_enabled != null ? me.self_enabled : me.self_running), 'selfOnState',
          'self-switch-row') +
        (me.self_logged_in ? '' :
          '<button class="btn primary block" type="button" data-go="login">فعال‌سازی سلف</button>');
      wireBack(); wireRows();
      if (!me.self_logged_in) $('selfOn').disabled = true;
      wireSelfToggle('selfOn', 'selfOnState',
        'روشن است — دستورها و قابلیت‌ها کار می‌کنند',
        'خاموش است — هیچ قابلیت سلفی کار نمی‌کند');
    });
  };

  PAGES.format = function () {
    loading();
    var modes = [['quote', 'نقل‌قول'], ['spoiler', 'اسپویلر'], ['mono', 'مونواسپیس'],
      ['italic', 'ایتالیک'], ['bold', 'بولد'], ['underline', 'زیرخط'], ['strike', 'خط‌خورده']];
    apiSoft('/api/miniapp/format-mode', { modes: [] }).then(function (j) {
      var cur = (j && j.modes) || (j && j.mode ? [j.mode] : []);
      view.innerHTML = head('قالب پیام') +
        '<p class="muted">هر قالب سوییچ مستقل خودش را دارد؛ هرکدام روشن باشد، پیامت در گروه و کانال و پیوی همان‌طور ارسال می‌شود تا خاموشش کنی. روشن‌کردن یکی، بقیه را خاموش نمی‌کند.</p>' +
        modes.map(function (m) {
          return switchRow('fmt_' + m[0], m[1], '', cur.indexOf(m[0]) >= 0);
        }).join('') +
        '<p class="muted center">دستور: <span class="cmd" data-copy=".قالب بولد">.قالب بولد</span> · خاموش‌کردن یکی: <span class="cmd" data-copy=".بولد خاموش">.بولد خاموش</span></p>';
      wireBack(); wireCopy();
      modes.forEach(function (m) {
        $('fmt_' + m[0]).addEventListener('change', function (e) {
          api('/api/miniapp/format-mode', { method: 'POST', body: { toggle: m[0] } })
            .then(function () { toast(e.target.checked ? 'قالب روشن شد' : 'قالب خاموش شد'); })
            .catch(function (err) { e.target.checked = !e.target.checked; toast(err.message); });
        });
      });
    });
  };

  PAGES.presence = function () {
    loading();
    apiSoft('/api/miniapp/presence', { mode: 'normal' }).then(function (j) {
      var cur = (j && j.mode) || 'normal';
      var opts = [['online', 'همیشه آنلاین', 'آفلاین هم باشی آنلاین دیده می‌شوی'],
        ['offline', 'همیشه آفلاین', 'آنلاین هم باشی آفلاین دیده می‌شوی'],
        ['normal', 'عادی', 'وضعیت واقعی تلگرام']];
      view.innerHTML = head('حضور آنلاین/آفلاین') + opts.map(function (o) {
        return '<button class="row" type="button" data-mode="' + o[0] + '">' +
          '<span class="tile ' + (cur === o[0] ? 'green' : '') + '">' + ICON.eye + '</span>' +
          '<span class="grow"><b>' + o[1] + '</b><small>' + o[2] + '</small></span>' +
          (cur === o[0] ? '<span class="pill green">فعال</span>' : '') + '</button>';
      }).join('');
      wireBack();
      Array.prototype.forEach.call(view.querySelectorAll('[data-mode]'), function (b) {
        b.addEventListener('click', function () {
          api('/api/miniapp/presence', { method: 'POST', body: { mode: b.dataset.mode } })
            .then(function () { toast('حالت حضور ذخیره شد'); PAGES.presence(); })
            .catch(function (e) { toast(e); });
        });
      });
    });
  };

  PAGES.translate = function () {
    loading();
    apiSoft('/api/miniapp/translate-settings', {
      enabled: false, out_lang: 'en', reply_lang: 'fa',
      out_lang_fa: 'انگلیسی', reply_lang_fa: 'فارسی', languages: []
    }).then(function (j) {
      var langs = arr(j, ['languages']);
      function langOpts(sel) {
        return langs.map(function (l) {
          var code = l.code || l[0], name = l.name_fa || l.name || l[1] || code;
          return '<option value="' + esc(code) + '"' + (code === sel ? ' selected' : '') + '>' + esc(name) + '</option>';
        }).join('');
      }
      view.innerHTML = head('ترجمه خودکار') +
        switchRow('trOn', 'ترجمه خودکار پیام‌ها', 'هرجا پیام بفرستی ترجمه‌شده ارسال می‌شود', !!j.enabled) +
        '<div class="field"><label>زبان پیام‌های ارسالی</label>' +
        '<select class="input" id="trOut">' + langOpts(j.out_lang) + '</select></div>' +
        '<div class="field"><label>زبان ترجمه ریپلای</label>' +
        '<select class="input" id="trReply">' + langOpts(j.reply_lang) + '</select></div>' +
        '<button class="btn primary block" type="button" id="trSave">ذخیره</button>';
      wireBack();
      $('trSave').addEventListener('click', function () {
        api('/api/miniapp/translate-settings', {
          method: 'POST',
          body: { enabled: $('trOn').checked, out_lang: $('trOut').value, reply_lang: $('trReply').value }
        }).then(function () { toast('تنظیمات ترجمه ذخیره شد'); })
          .catch(function (e) { toast(e.message); });
      });
    });
  };

  PAGES.clock = function () {
    loading();
    apiSoft('/api/miniapp/clock', {
      clock_on: false, bio_clock_on: false, base: 'tehran', hour12: false,
      font: 'bold', separator: ':', show_date: false, fonts: [], separators: [':', '·', '-']
    }).then(function (j) {
      var fonts = arr(j, ['fonts']);
      view.innerHTML = head('ساعت سلف') +
        '<div class="card center"><b>تایم</b><p class="muted">ساعت کابل و تهران، فونت ساعت و قالب 12/24 همین‌جا داخل ساعت سلف است.</p></div>' +
        '<div class="stat-grid" style="grid-template-columns:1fr 1fr">' +
        '<div class="stat"><b id="bigKabul">' + clockText('Asia/Kabul', j.hour12) + '</b><small>افغانستان — کابل</small></div>' +
        '<div class="stat"><b id="bigTehran">' + clockText('Asia/Tehran', j.hour12) + '</b><small>ایران — تهران</small></div></div>' +
        switchRow('ckName', 'ساعت روی نام', 'ساعت کنار اسم سلف', !!j.clock_on) +
        switchRow('ckBio', 'ساعت روی بیو', 'ساعت داخل بیوی سلف', !!j.bio_clock_on) +
        switchRow('ckDate', 'تاریخ شمسی کنار ساعت بیو', '', !!j.show_date) +
        '<h2 class="sec">مبنای ساعت</h2><div class="seg" id="ckBase">' +
        '<button type="button" data-v="kabul" class="' + (j.base === 'kabul' ? 'active' : '') + '">افغانستان — کابل</button>' +
        '<button type="button" data-v="tehran" class="' + (j.base !== 'kabul' ? 'active' : '') + '">ایران — تهران</button></div>' +
        '<h2 class="sec">قالب ساعت</h2><div class="seg" id="ckHour">' +
        '<button type="button" data-v="0" class="' + (!j.hour12 ? 'active' : '') + '">24 ساعته</button>' +
        '<button type="button" data-v="1" class="' + (j.hour12 ? 'active' : '') + '">12 ساعته</button></div>' +
        (fonts.length
          ? '<h2 class="sec">فونت رقم‌های ساعت</h2><div class="font-grid" id="ckFonts">' +
            fonts.map(function (f) {
              return '<button type="button" class="font-chip' +
                (f.key === j.font ? ' active' : '') + '" data-font="' + esc(f.key) + '">' +
                '<b dir="ltr">' + esc(f.sample || '') + '</b><small>' + esc(f.label) +
                (f.key === j.font ? ' ✓ انتخاب‌شده' : '') + '</small></button>';
            }).join('') + '</div>' : '') +
        '<button class="btn primary block" type="button" id="ckSave">ذخیره ساعت</button>' +
        row(ICON.globe, 'purple', 'ترجمه خودکار', 'انتخاب زبان ارسال و ریپلای', 'translate');
      wireBack(); wireRows();
      var base = j.base === 'kabul' ? 'kabul' : 'tehran', hour12 = !!j.hour12, font = j.font || 'bold';
      function segWire(id, cb) {
        Array.prototype.forEach.call($(id).querySelectorAll('button'), function (b) {
          b.addEventListener('click', function () {
            Array.prototype.forEach.call($(id).querySelectorAll('button'), function (x) {
              x.classList.toggle('active', x === b);
            });
            cb(b.dataset.v);
          });
        });
      }
      if ($('ckFonts')) Array.prototype.forEach.call($('ckFonts').querySelectorAll('[data-font]'), function (b) {
        b.addEventListener('click', function () {
          font = b.dataset.font;
          Array.prototype.forEach.call($('ckFonts').querySelectorAll('[data-font]'), function (x) {
            x.classList.toggle('active', x === b);
          });
          api('/api/miniapp/clock', { method: 'POST', body: { font: font } })
            .then(function () { toast('فونت ساعت عوض شد'); })
            .catch(function (e) { toast(e.message); });
        });
      });
      segWire('ckBase', function (v) { base = v; });
      segWire('ckHour', function (v) { hour12 = v === '1'; });
      $('ckSave').addEventListener('click', function () {
        api('/api/miniapp/clock', {
          method: 'POST',
          body: {
            enabled: $('ckName').checked, bio_enabled: $('ckBio').checked,
            show_date: $('ckDate').checked, base: base, hour12: hour12,
            font: font
          }
        }).then(function () { toast('تنظیمات ساعت ذخیره شد'); })
          .catch(function (e) { toast(e.message); });
      });
      state.clockTimer = setInterval(function () {
        var k = $('bigKabul'), t = $('bigTehran');
        if (k) k.textContent = clockText('Asia/Kabul', hour12);
        if (t) t.textContent = clockText('Asia/Tehran', hour12);
      }, 20000);
    });
  };

  /* ── بازار و مبدل ──
     چیدمان تمیز: لوگو | نام و نماد و قیمت دلار/افغانی | قیمت تومان و
     تغییر 24 ساعته | ستاره علاقه‌مندی. یوزرنیم ربات داخل مینی‌اپ
     هیچ‌جا نشان داده نمی‌شود. */
  var COIN_FA = {
    BTC: 'بیت‌کوین', ETH: 'اتریوم', USDT: 'تتر', TON: 'تون‌کوین', TRX: 'ترون',
    SOL: 'سولانا', BNB: 'بایننس‌کوین', DOGE: 'دوج‌کوین', XRP: 'ریپل',
    LTC: 'لایت‌کوین', NOT: 'نات‌کوین', PAXG: 'طلای دیجیتال', ADA: 'کاردانو',
    DOT: 'پولکادات', LINK: 'چین‌لینک', AVAX: 'آوالانچ', SHIB: 'شیبا'
  };
  var COIN_EN = {
    BTC: 'Bitcoin', ETH: 'Ethereum', USDT: 'Tether', TON: 'Toncoin',
    TRX: 'Tron', SOL: 'Solana', BNB: 'BNB Chain', DOGE: 'Dogecoin',
    XRP: 'Ripple', LTC: 'Litecoin', NOT: 'Notcoin', PAXG: 'PAX Gold',
    ADA: 'Cardano', DOT: 'Polkadot', LINK: 'Chainlink', AVAX: 'Avalanche',
    SHIB: 'Shiba Inu', GRAM: 'Gram'
  };
  PAGES.market = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/market', EMPTY_MARKET),
      apiSoft('/api/miniapp/favorites', { favorites: [] })
    ]).then(function (res) {
      var j = res[0] || {};
      state.market = j;
      var favs = {};
      arr(res[1], ['favorites', 'items', 'symbols']).forEach(function (x) {
        var sym = typeof x === 'string' ? x : (x && x.symbol);
        if (sym) favs[String(sym).toUpperCase()] = true;
      });
      var favOnly = false, prev = {}, series = {}, inFlight = false;
      function items() {
        return arr(j, ['items', 'coins']).slice().sort(function (a, b) {
          return (String(a.symbol || '').toUpperCase() === 'USDT' ? 1 : 0) -
                 (String(b.symbol || '').toUpperCase() === 'USDT' ? 1 : 0);
        });
      }
      function sparkData(c) {
        /* اسپارک‌لاین از سرور اگر باشد؛ نبود، از قیمت‌های لحظه‌ای
           همین صفحه ساخته می‌شود و اولش خط صاف است. */
        var raw = c.sparkline || c.sparkline_7d || c.spark || c.history ||
          c.prices || c.chart || null;
        var pts = [];
        if (Array.isArray(raw)) {
          raw.forEach(function (v) {
            var n = (v != null && typeof v === 'object')
              ? Number(v.price != null ? v.price : (v.close != null ? v.close : v.value))
              : Number(v);
            if (isFinite(n) && n > 0) pts.push(n);
          });
        }
        if (pts.length >= 2) return pts.slice(-48);
        var sym = String(c.symbol || '').toUpperCase();
        if (series[sym] && series[sym].length >= 2) return series[sym].slice();
        return null;
      }
      function sparkSvg(c) {
        var ch = c.change_24h;
        var pts = sparkData(c);
        var up = ch != null ? ch >= 0
          : (pts ? pts[pts.length - 1] >= pts[0] : true);
        var cls = up ? 'up' : 'down';
        if (!pts) {
          return '<svg class="spark ' + cls + '" viewBox="0 0 100 32" ' +
            'preserveAspectRatio="none" aria-hidden="true">' +
            '<polyline points="0,16 100,16" fill="none"/></svg>';
        }
        var min = Math.min.apply(null, pts), max = Math.max.apply(null, pts);
        var span = (max - min) || (max * 0.01) || 1;
        var coords = pts.map(function (v, i) {
          var x = pts.length === 1 ? 50 : i * 100 / (pts.length - 1);
          var y = 28 - ((v - min) / span) * 24;
          return x.toFixed(1) + ',' + y.toFixed(1);
        });
        return '<svg class="spark ' + cls + '" viewBox="0 0 100 32" ' +
          'preserveAspectRatio="none" aria-hidden="true">' +
          '<polygon points="0,32 ' + coords.join(' ') + ' 100,32"/>' +
          '<polyline points="' + coords.join(' ') + '" fill="none"/></svg>';
      }
      function convOptions(sel) {
        var opts = [['USD', 'دلار'], ['AFN', 'افغانی'], ['IRT', 'تومان']];
        items().forEach(function (c) {
          var sym = String(c.symbol || '').toUpperCase();
          if (sym && c.price_usd && ['USD', 'AFN', 'IRT'].indexOf(sym) < 0) {
            opts.push([sym, (COIN_FA[sym] || c.name || sym) + ' (' + sym + ')']);
          }
        });
        return opts.map(function (o) {
          return '<option value="' + esc(o[0]) + '"' + (o[0] === sel ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
        }).join('');
      }
      view.innerHTML = head('بازار') +
        '<div class="market-head"><div class="market-title">' +
        '<h2 class="sec">قیمت لحظه‌ای ارز دیجیتال ' +
        '<span class="live-dot"></span><span class="live-txt">زنده</span></h2></div>' +
        '<button class="chip fav-only" type="button" id="favOnly" aria-pressed="false">' +
        ICON.star + ' علاقه‌مندی‌ها</button></div>' +
        '<div class="field"><label>مبدل ارز — دلار، افغانی، تومان و کریپتو</label><div class="conv-row">' +
        '<input class="input" id="cvAmt" inputmode="decimal" value="100" aria-label="مبلغ">' +
        '<select class="input" id="cvFrom" aria-label="از ارز">' + convOptions('USD') + '</select>' +
        '<button class="btn ghost small conv-swap" type="button" id="cvSwap" aria-label="جابه‌جایی جهت تبدیل">' + ICON.swap + '</button>' +
        '<select class="input" id="cvTo" aria-label="به ارز">' + convOptions('AFN') + '</select>' +
        '</div><div class="card center conv-out" id="cvOut" style="margin-top:9px"><b>—</b></div></div>' +
        '<div id="coinList"></div>' +
        '<p class="muted center" id="mktUpdated"></p>';
      wireBack();
      function prices(c, src) {
        var usd = c.price_usd;
        return {
          usd: usd,
          toman: c.price_toman != null ? c.price_toman
            : (usd != null && src.usd_to_toman ? Math.round(usd * src.usd_to_toman) : null),
          afn: c.price_afn != null ? c.price_afn
            : (usd != null && src.usd_to_afn ? usd * src.usd_to_afn : null)
        };
      }
      function chgPill(ch) {
        if (ch == null) return '<span class="chg js-chg">—</span>';
        return '<span class="chg js-chg ' + (ch >= 0 ? 'up' : 'down') + '" dir="ltr">' +
          (ch >= 0 ? '▲ +' : '▼ −') + enNum(Math.abs(ch), 2) + '%</span>';
      }
      function coinRow(c) {
        var sym = String(c.symbol || '').toUpperCase();
        var pr = prices(c, j), on = !!favs[sym];
        var faName = COIN_FA[sym] || c.name_fa || c.name || sym;
        var enName = c.name_en || c.english_name || COIN_EN[sym] ||
          (c.name && c.name !== faName ? c.name : sym);
        return '<div class="coin mkt-card" data-sym="' + esc(sym) + '">' +
          '<div class="mkt-top">' +
          (c.image ? '<img class="coin-logo" src="' + esc(c.image) + '" alt="" loading="lazy" onerror="this.outerHTML=\'<span class=coin-fallback>' + esc(sym || '?') + '</span>\'">'
                   : '<span class="coin-fallback">' + esc(sym || '?') + '</span>') +
          '<span class="mkt-id"><span class="coin-name"><b>' + esc(faName) + '</b>' +
          '<span class="coin-sym">' + esc(sym) + '</span></span>' +
          '<small class="mkt-en" dir="ltr">' + esc(enName) + '</small></span>' +
          '<button class="fav-star' + (on ? ' on' : '') + '" type="button" data-fav="' +
          esc(sym) + '" aria-label="علاقه‌مندی" aria-pressed="' + on + '">' +
          ICON.star + '</button></div>' +
          '<div class="mkt-mid">' +
          '<span class="mkt-usd"><b class="js-usd-big" dir="ltr">' +
          '<span class="tick-arrow"></span><span class="js-usd">$' +
          enNum(pr.usd, pr.usd != null && pr.usd < 1 ? 4 : 2) +
          '</span></b><small>دلار</small></span>' +
          '<span class="mkt-spark js-spark">' + sparkSvg(c) + '</span>' +
          chgPill(c.change_24h) +
          '</div>' +
          '<div class="mkt-boxes">' +
          '<span class="mkt-box"><small>تومان</small><b dir="ltr" class="js-toman-num">' +
          enNum(pr.toman, 0) + '</b></span>' +
          '<span class="mkt-box"><small>افغانی</small><b dir="ltr">' +
          '<span class="js-afn">' + enNum(pr.afn, pr.afn != null && pr.afn < 100 ? 2 : 0) +
          '</span> <small>AFN</small></b></span>' +
          '</div></div>';
      }
      function renderCoins() {
        var list = favOnly
          ? items().filter(function (c) { return favs[String(c.symbol || '').toUpperCase()]; })
          : items();
        var el = $('coinList'); if (!el) return;
        el.innerHTML = list.length ? list.map(coinRow).join('')
          : '<div class="empty">' + (items().length
              ? 'کوین ستاره‌داری نیست.'
              : 'قیمت‌ها فعلا در دسترس نیست.<br><button class="btn ghost small" type="button" id="mktRetry">تلاش دوباره</button>') + '</div>';
        var mr = $('mktRetry');
        if (mr) mr.addEventListener('click', function () { PAGES.market(); });
        Array.prototype.forEach.call(el.querySelectorAll('[data-fav]'), function (b) {
          b.addEventListener('click', function () {
            var sym = b.dataset.fav, was = !!favs[sym];
            if (was) delete favs[sym]; else favs[sym] = true;
            b.classList.toggle('on', !was);
            b.setAttribute('aria-pressed', !was);
            if (favOnly && was) renderCoins();
            api('/api/miniapp/favorites', { method: 'POST', body: { symbol: sym } })
              .then(function (r) {
                favs = {};
                arr(r, ['favorites', 'items', 'symbols']).forEach(function (x) {
                  var v = typeof x === 'string' ? x : (x && x.symbol);
                  if (v) favs[String(v).toUpperCase()] = true;
                });
                if (favOnly) renderCoins();
                else Array.prototype.forEach.call(
                  el.querySelectorAll('[data-fav]'), function (x) {
                    var on2 = !!favs[x.dataset.fav];
                    x.classList.toggle('on', on2);
                    x.setAttribute('aria-pressed', on2);
                  });
              }).catch(function (e) {
                if (was) favs[sym] = true; else delete favs[sym];
                renderCoins(); toast(e.message);
              });
          });
        });
        paintUpdated();
      }
      function paintUpdated() {
        var upd = $('mktUpdated');
        if (upd) upd.textContent = 'به‌روزرسانی زنده هر 1 ثانیه' +
          (j.updated_at ? ' • آخرین قیمت: ' +
            new Date(j.updated_at * 1000).toLocaleTimeString('en-GB') : '');
      }
      function convert() {
        if (!$('cvAmt')) return;
        var amt = parseFloat(enDigits(String($('cvAmt').value))
          .replace(/,/g, '').replace(/[^\d.]/g, '')) || 0;
        /* ارزش هر واحد به دلار: فیات از نرخ دلار، کریپتو از قیمت دلاری کوین */
        var val = { USD: 1,
          AFN: j.usd_to_afn ? 1 / j.usd_to_afn : 0,
          IRT: j.usd_to_toman ? 1 / j.usd_to_toman : 0 };
        var names = { USD: 'دلار', AFN: 'افغانی', IRT: 'تومان' };
        items().forEach(function (c) {
          var sym = String(c.symbol || '').toUpperCase();
          /* فیات‌ها اسم فارسی خودشان را نگه می‌دارند؛ «US Dollar» نه */
          if (sym && c.price_usd && ['USD', 'AFN', 'IRT'].indexOf(sym) < 0) {
            val[sym] = c.price_usd; names[sym] = COIN_FA[sym] || c.name || sym;
          }
        });
        var from = $('cvFrom').value, to = $('cvTo').value;
        var out = (val[from] && val[to]) ? amt * val[from] / val[to] : null;
        var dec = out == null ? 0
          : (out !== 0 && Math.abs(out) < 0.01 ? 8
            : Math.abs(out) < 1 ? 6 : Math.abs(out) < 100 ? 2 : 0);
        $('cvOut').innerHTML = out == null ? '<b>نرخ در دسترس نیست</b>'
          : '<b><span dir="ltr">' + enNum(amt, amt % 1 ? 2 : 0) + '</span> ' + esc(names[from] || from) +
            ' = <span dir="ltr">' + enNum(out, dec) +
            '</span> ' + esc(names[to] || to) + '</b>';
      }
      function paint() { renderCoins(); convert(); }
      items().forEach(function (c) {
        var sym = String(c.symbol).toUpperCase();
        prev[sym] = c.price_usd;
        var pts = sparkData(c);
        series[sym] = pts ? pts.slice() : (c.price_usd ? [c.price_usd] : []);
      });
      paint();
      $('favOnly').addEventListener('click', function () {
        favOnly = !favOnly;
        this.classList.toggle('active', favOnly);
        this.setAttribute('aria-pressed', favOnly);
        renderCoins();
      });
      ['cvAmt', 'cvFrom', 'cvTo'].forEach(function (id) {
        $(id).addEventListener('input', convert);
        $(id).addEventListener('change', convert);
      });
      $('cvSwap').addEventListener('click', function () {
        var f = $('cvFrom').value; $('cvFrom').value = $('cvTo').value; $('cvTo').value = f;
        convert();
      });
      /* بازار زنده هر 1 ثانیه، سر جا و بدون رفرش/پرش: فقط عددها،
         قرص درصد و اسپارک‌لاین همان کارت عوض می‌شود؛ بالا سبز و
         پایین قرمز چشمک می‌زند. وقتی صفحه مخفی است یا روی تب بازار
         نیستیم، پولینگ می‌ایستد. */
      function tickInPlace(fresh) {
        arr(fresh, ['items', 'coins']).forEach(function (c) {
          var sym = String(c.symbol || '').toUpperCase();
          if (c.price_usd != null) {
            if (!series[sym]) series[sym] = [];
            var srv = sparkData(c);
            if (srv && srv.length >= 2 &&
                (c.sparkline || c.sparkline_7d || c.spark || c.history)) {
              series[sym] = srv.slice();
            } else if (series[sym][series[sym].length - 1] !== c.price_usd) {
              series[sym].push(c.price_usd);
              if (series[sym].length > 48) series[sym] = series[sym].slice(-48);
            }
          }
          var row = document.querySelector('.coin[data-sym="' + sym + '"]');
          if (!row || c.price_usd == null) { prev[sym] = c.price_usd; return; }
          var dir = (prev[sym] != null && c.price_usd !== prev[sym])
            ? (c.price_usd > prev[sym] ? 'up' : 'down') : null;
          prev[sym] = c.price_usd;
          var pr = prices(c, fresh);
          var u = row.querySelector('.js-usd'), a = row.querySelector('.js-afn'),
              t = row.querySelector('.js-toman-num'), b = row.querySelector('.js-usd-big'),
              arrow = row.querySelector('.tick-arrow'),
              pill = row.querySelector('.js-chg'),
              spark = row.querySelector('.js-spark');
          if (u) u.textContent = '$' + enNum(pr.usd, pr.usd < 1 ? 4 : 2);
          if (a) a.textContent = enNum(pr.afn, pr.afn != null && pr.afn < 100 ? 2 : 0);
          if (t) t.textContent = enNum(pr.toman, 0);
          if (pill && c.change_24h != null) {
            pill.className = 'chg js-chg ' + (c.change_24h >= 0 ? 'up' : 'down');
            pill.setAttribute('dir', 'ltr');
            pill.textContent = (c.change_24h >= 0 ? '▲ +' : '▼ −') +
              enNum(Math.abs(c.change_24h), 2) + '%';
          }
          if (spark) spark.innerHTML = sparkSvg(c);
          if (dir) {
            row.classList.remove('tick-up', 'tick-down');
            void row.offsetWidth;
            row.classList.add('tick-' + dir);
            if (b) { b.classList.remove('up', 'down'); b.classList.add(dir); }
            if (arrow) arrow.textContent = dir === 'up' ? '▲' : '▼';
          }
        });
        paintUpdated();
      }
      if (state.marketTimer) clearInterval(state.marketTimer);
      state.marketTimer = setInterval(function () {
        if (state.page !== 'market' || !$('coinList')) {
          clearInterval(state.marketTimer); state.marketTimer = null; return;
        }
        if (document.hidden || inFlight) return; /* مخفی/در حال گرفتن: صبر */
        inFlight = true;
        apiSoft('/api/miniapp/market', null).then(function (fresh) {
          inFlight = false;
          if (!fresh || !arr(fresh, ['items', 'coins']).length) return;
          if (state.page !== 'market' || !$('coinList')) return;
          j = fresh; state.market = j;
          if ($('cvFrom') && $('cvFrom').options.length <= 3 && items().length) {
            var fv = $('cvFrom').value, tv = $('cvTo').value;
            $('cvFrom').innerHTML = convOptions(fv);
            $('cvTo').innerHTML = convOptions(tv);
          }
          if (!document.querySelector('.coin[data-sym]')) { paint(); return; }
          tickInPlace(fresh);
          convert();
        }).catch(function () { inFlight = false; });
      }, 1000);
    }).catch(function (e) { if (!state.authError) { view.innerHTML = head('بازار') + errBox(e); wireBack(); } });
  };

  /* ── ابزارها ── */
  PAGES.tools = function () {
    view.innerHTML = head('ابزارها') +
      row(ICON.clock, 'purple', 'ساعت و زمان', 'ساعت کابل و تهران، فونت ساعت و قالب 12/24', 'clock') +
      row(ICON.cloud, 'blue', 'آب‌وهوا', 'جستجوی شهر و موقعیت من', 'weather') +
      row(ICON.star, 'gold', 'فال حافظ', 'غزل و تعبیر فال', 'hafez') +
      row(ICON.bolt, 'green', 'تست سرعت اینترنت', 'پینگ، دانلود، آپلود و امنیت آی‌پی', 'speedTest') +
      row(ICON.calc, 'purple', 'ماشین‌حساب', 'مثل آیفون، با تاریخچه', 'calc') +
      row(ICON.swap, 'gold', 'مبدل ارز', 'دلار، افغانی، تومان و کریپتو', 'market') +
      row(ICON.copy, 'blue', 'کپی محتوا', 'لینک را بده، کپی به پیوی ربات', 'copy') +
      row(ICON.trash, 'red', 'حذف پیام‌هام', 'حذف پیام‌های خودت از هر چت', 'deleteMy') +
      row(ICON.trash, 'red', 'پاکسازی حذف‌شده‌ها', 'حذف چت‌ها و مخاطب‌های حساب حذف‌شده', 'deletedCleanup') +
      row(ICON.send, 'red', 'حذف کانال‌های بی‌فعالیت', 'بازه دلخواه 1 ماه تا 2 سال؛ انتخاب و خروج', 'inactiveChannels') +
      row(ICON.users, 'red', 'حذف گروه‌های بی‌فعالیت', 'بازه دلخواه 1 ماه تا 2 سال؛ انتخاب و خروج', 'inactiveGroups') +
      row(ICON.eyeOff, '', 'ضدحذف و ضدویرایش', 'نگهبان پیام‌های پیوی و گروه', 'tracker') +
      row(ICON.users, '', 'دوست و دشمن', 'متن‌های پاسخ قابل ویرایش', 'replyTexts') +
      row(ICON.clock, '', 'پاسخ آفلاین', 'متن‌های پاسخ وقتی آفلاینی', 'offline') +
      row(ICON.chat, 'green', 'پاسخ کلمه‌ای', 'کلمه کلیدی و پاسخ خودکار', 'kwReply') +
      row(ICON.users, '', 'منشی خودکار', 'متن خوش‌آمد و پاسخ منشی را خودت بنویس', 'secretary') +
      row(ICON.calendar, 'purple', 'پیام زمان‌بندی', 'ارسال در زمان انتخابی', 'scheduled') +
      row(ICON.download, 'blue', 'کپی استوری/وضعیت', 'استوری فعلی کاربر به پیوی ربات', 'storySave') +
      row(ICON.chart, 'gold', 'آمار گروه', 'اعضای فعال و تعداد پیام‌ها', 'groupStats') +
      row(ICON.users, 'gold', 'ادمین‌های گروه', 'مالک و ادمین‌ها با نام و آیدی عددی', 'groupAdmins') +
      row(ICON.users, 'blue', 'آیدی عددی گروه/کانال', 'لینک را بده، آیدی عددی کامل و مالک', 'chatId') +
      row(ICON.refresh, 'green', 'پشتیبان تنظیمات', 'بکاپ خودکار و بازیابی', 'backup') +
      row(ICON.bell, '', 'هشدار قیمت', 'وقتی قیمت رسید خبرت می‌کنیم', 'priceAlerts') +
      row(ICON.star, 'gold', 'علاقه‌مندی‌ها', 'کوین‌های ستاره‌دار بازار', 'favorites') +
      row(ICON.shield, 'red', 'نوع اتصال رسمی/غیررسمی', 'API رسمی یا غیررسمی تلگرام', 'connectionMode') +
      row(ICON.chat, '', 'ویس به متن و متن به ویس', 'تبدیل پیام صوتی و ساخت ویس', 'voice') +
      row(ICON.download, 'blue', 'دانلودر', 'اینستاگرام، یوتیوب و تیک‌تاک', 'downloader') +
      row(ICON.chat, 'green', 'پاسخ خودکار ساده', 'کلمه ← پاسخ، بدون هوش مصنوعی', 'autoReply') +
      row(ICON.users, '', 'مدیریت گروه و ضداسپم', 'ضداسپم، ضدلینک، اخطار و سکوت', 'groupManage') +
      row(ICON.send, '', 'فوروارد خودکار', 'از یک چت به چت دیگر', 'autoForward') +
      row(ICON.bell, '', 'یادآور', 'یادآوری در زمان انتخابی', 'reminders') +
      row(ICON.gift, 'gold', 'قرعه‌کشی', 'ساخت، شرکت و قرعه', 'lottery') +
      row(ICON.star, 'gold', 'چرخ شانس و امتیاز', 'جایزه روزانه، XP و جدول امتیاز', 'wheelXp') +
      row(ICON.gift, '', 'کد تخفیف', 'بررسی اعتبار کد تخفیف', 'discount') +
      row(ICON.shield, 'red', 'ریپورتر', 'گزارش کانال، گروه یا اکانت جعلی و کلاهبردار', 'reporter') +
      row(ICON.users, 'gold', 'نمایندگی', 'سطح و زیردست‌های نمایندگی', 'reseller') +
      row(ICON.chart, 'gold', 'داشبورد نمایندگی', 'مشتری‌ها، وضعیت اشتراک و ساخت لایسنس', 'resellerDash') +
      row(ICON.bolt, 'blue', 'ربات اختصاصی من', 'ساخت و مدیریت ربات اختصاصی خودت', 'dedicatedBot') +
      row(ICON.users, 'green', 'اشتراک گروهی', 'خرید چندنفره با تخفیف برای گروه', 'groupSub') +
      row(ICON.chart, '', 'گزارش هفتگی', 'خلاصه استفاده و فروش', 'weeklyReport') +
      row(ICON.lock, 'green', 'ورود دومرحله‌ای', 'امنیت بیشتر اکانت با کد تایید', 'twoFa') +
      row(ICON.eye, '', 'سشن‌های فعال', 'دستگاه‌ها و سشن‌های سلف', 'sessions') +
      row(ICON.bell, 'red', 'هشدار کلمه کلیدی', 'وقتی کلمه‌ات در گروه گفته شد خبرت می‌کنیم', 'keywordAlert') +
      row(ICON.users, '', 'لیست دوست و دشمن', 'افزودن و حذف با آیدی عددی', 'friendEnemy') +
      row(ICON.chart, 'gold', 'آمار و تگ', 'آمار استفاده و تگ کاربران', 'statsTags') +
      row(ICON.user, 'blue', 'کارت اطلاعات کاربر', 'پروفایل با آیدی عددی', 'profileCard') +
      row(ICON.refresh, '', 'تبدیل عکس', 'دایره، استیکر و گیف با ریپلای', 'convertPhoto') +
      row(ICON.star, 'gold', 'آهنگ', 'جستجوی آهنگ و پیشنهاد آهنگ', 'music') +
      row(ICON.refresh, '', 'تبچی', 'ارسال تکراری کنترل‌شده با محدودیت', 'tabchi') +
      row(ICON.star, 'gold', 'بازی‌ها', 'تاس، دارت، بسکتبال، فوتبال و اسلات تضمینی', 'games') +
      row(ICON.send, 'blue', 'ارسال دسته‌جمعی', 'فوروارد به همه پیوی‌ها یا گروه‌های خودت', 'userBroadcast') +
      row(ICON.chart, '', 'وضعیت سلف', 'همه تنظیمات فعلی در یک نگاه', 'selfStatus') +
      row(ICON.ticket, 'blue', 'ارتباط با پشتیبانی', 'تیکت با عکس و پیگیری', 'tickets');
    wireBack(); wireRows();
  };

  /* ── فال حافظ: عکس کارت + شعر + خلاصه ── */
  PAGES.hafez = function () {
    var seq = 0;
    function banner(fal) {
      var img = fal && (fal.image_url || fal.image || '');
      var b64 = fal && fal.image_base64;
      if (b64) img = /^data:/.test(b64) ? b64 : 'data:image/png;base64,' + b64;
      if (img) return '<img class="fal-img" alt="فال حافظ" src="' + esc(img) + '">';
      /* بدون عکس واقعی بنر جدا نمی‌آید؛ کارت فال خودش لوگو دارد و
         دو کارت «فال حافظ» روی هم نمی‌افتد. */
      return '';
    }
    function versesOf(fal) {
      var v = fal.verses || fal.poem || fal.text || fal.ghazal || [];
      if (typeof v === 'string') v = v.split(/\n+/);
      return (Array.isArray(v) ? v : []).map(function (x) {
        return String(x == null ? '' : x).trim();
      }).filter(Boolean);
    }
    function render(fal, taken, errText) {
      var verses = taken ? versesOf(fal) : [];
      var interp = taken ? (fal.interpretation || fal.tafsir || '') : '';
      var summary = taken ? (fal.summary || '') : '';
      view.innerHTML = head('فال حافظ') +
        banner(taken ? fal : null) +
        (taken
          ? '<div class="card fal-card">' +
            '<h2>فال حافظ</h2><div class="fal-title">' +
            esc(fal.title || 'غزل حافظ') + '</div>' +
            '<div class="fal-rule"></div>' +
            verses.map(function (v) {
              return '<p class="fal-verse">' + esc(v) + '</p>';
            }).join('') +
            (summary ? '<div class="fal-interp"><b>خلاصه فال</b><br>' +
              esc(summary) + '</div>' : '') +
            (interp && interp !== summary
              ? '<div class="fal-interp"><b>تعبیر فال</b><br>' +
                esc(interp) + '</div>' : '') +
            '</div>'
          : '<div class="card fal-card"><div class="fal-orb">' + WX_ICON.moon + '</div>' +
            '<h2>فال حافظ</h2><p class="muted">' +
            esc(errText || 'نیت کن و فال بگیر') + '</p></div>') +
        '<button class="btn primary block" type="button" id="falGo">' +
        (taken ? 'فال دیگر' : (errText ? 'تلاش دوباره' : 'گرفتن فال')) + '</button>' +
        '<p class="muted center">دستور در هر چت: <span class="cmd" data-copy=".فال حافظ">.فال حافظ</span></p>' +
        providerFooter();
      wireBack(); wireCopy();
      $('falGo').addEventListener('click', take);
    }
    function renderLoading(my) {
      view.innerHTML = head('فال حافظ') + banner(null) +
        '<div class="card fal-card fal-loading"><div class="spin"></div>' +
        '<h2>در حال گرفتن فال…</h2>' +
        '<p class="muted" id="falWait">نیتت را نگه دار؛ غزل و تعبیرش دارد می‌آید.</p></div>' +
        '<button class="btn primary block" type="button" disabled>در حال گرفتن فال…</button>' +
        providerFooter();
      wireBack();
      /* بیدار شدن سرور فال (cold start) ممکن است طول بکشد */
      setTimeout(function () {
        var w = $('falWait');
        if (w && my === seq && state.page === 'hafez') {
          w.textContent = 'کمی صبر کن؛ سرور فال در حال بیدار شدن است و اولین فال دیرتر می‌آید.';
        }
      }, 6000);
    }
    function take() {
      var my = ++seq;
      renderLoading(my);
      Promise.race([apiSoft('/api/miniapp/hafez', null),
        new Promise(function (res) {
          setTimeout(function () { res(null); }, 60000);
        })]).then(function (j) {
        if (my !== seq || state.page !== 'hafez') return;
        var fal = (j && (j.fal || j.data)) || j;
        if (fal && (versesOf(fal).length || fal.interpretation || fal.summary)) {
          render(fal, true);
        } else {
          var msg = (j && j.error) ||
            'فال حافظ فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.';
          toast(msg); render(null, false, msg);
        }
      }).catch(function () {
        if (my !== seq || state.page !== 'hafez' || state.authError) return;
        var msg2 = 'فال حافظ فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.';
        toast(msg2); render(null, false, msg2);
      });
    }
    render(null, false);
  };

  /* لوگوی پلتفرم‌ها برای دانلود برنامه‌ها (خطی، تک‌رنگ) */
  var PLAT_ICON = {
    android: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7.2 16.5v-5.6a4.8 4.8 0 0 1 9.6 0v5.6a1 1 0 0 1-1 1h-.9v2.4a1.6 1.6 0 0 1-3.2 0v-2.4h-.9v2.4a1.6 1.6 0 0 1-3.2 0v-2.4h-.9a1 1 0 0 1-.5-1Zm2-6.9a.9.9 0 1 0 0-1.8.9.9 0 0 0 0 1.8Zm5.6 0a.9.9 0 1 0 0-1.8.9.9 0 0 0 0 1.8ZM6.4 4.6 8 7.3a6.2 6.2 0 0 1 8 0l1.6-2.7a.7.7 0 0 0-1.2-.7L14.9 6a7.6 7.6 0 0 0-5.8 0L7.6 3.9a.7.7 0 0 0-1.2.7ZM4.5 10.9a1.6 1.6 0 0 0-1.6 1.6v3.9a1.6 1.6 0 0 0 3.2 0v-3.9a1.6 1.6 0 0 0-1.6-1.6Zm15 0a1.6 1.6 0 0 0-1.6 1.6v3.9a1.6 1.6 0 0 0 3.2 0v-3.9a1.6 1.6 0 0 0-1.6-1.6Z"/></svg>',
    ios: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M16.7 12.9c0-2.4 2-3.6 2.1-3.7-1.1-1.7-2.9-1.9-3.5-1.9-1.5-.2-2.9.9-3.7.9-.8 0-1.9-.9-3.2-.9-1.6 0-3.1 1-4 2.4-1.7 2.9-.4 7.3 1.2 9.7.8 1.2 1.8 2.5 3 2.4 1.2 0 1.7-.8 3.1-.8s1.9.8 3.2.8c1.3 0 2.2-1.2 3-2.4.9-1.4 1.3-2.7 1.3-2.8-.1 0-2.5-1-2.5-3.7ZM14.2 5.6c.6-.8 1.1-1.9 1-3-.9 0-2 .6-2.6 1.4-.6.7-1.1 1.8-1 2.9 1 .1 2-.5 2.6-1.3Z"/></svg>',
    windows: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M3 5.6 10.8 4.5v7H3Zm0 7.4h7.8v7L3 18.9Zm9.3-8.6L21 3v8.5h-8.7Zm0 9.1H21V21l-8.7-1.2Z"/></svg>'
  };

  /* ── کانفینگ ساب رایگان: دو ساب، ضربه = کپی ── */
  PAGES.freeSub = function () {
    loading();
    apiSoft('/api/miniapp/free-sub', null).then(function (j) {
      var links = (j && j.links) || [];
      if (!links.length) {
        view.innerHTML = head('کانفینگ ساب رایگان') +
          '<div class="empty">لینک ساب فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.</div>';
        wireBack(); return;
      }
      view.innerHTML = head('کانفینگ ساب رایگان') +
        '<div class="card free-sub-hero"><div class="free-sub-orb">' +
        ICON.globe + '</div><h2>کانفینگ ساب رایگان</h2>' +
        '<p class="muted">رایگان و بدون محدودیت ✨</p></div>' +
        links.map(function (l, i) {
          return '<div class="card free-sub-card">' +
            '<div class="free-sub-head"><b>' + esc(l.title || ('ساب ' + (i + 1))) +
            '</b><span class="free-sub-badge">رایگان</span></div>' +
            '<div class="free-sub-link" data-copy="' + esc(l.url) +
            '" role="button" tabindex="0" dir="ltr">' +
            esc(l.url) + '</div>' +
            '<div class="free-sub-actions">' +
            '<button class="btn primary" type="button" data-copy="' +
            esc(l.url) + '">کپی لینک</button></div></div>';
        }).join('') +
        '<div class="card free-sub-compat"><b>سازگار با برنامه</b>' +
        /* بخش جدا برای هر پلتفرم: اندروید/آیفون هر دو برنامه،
           ویندوز فقط Hiddify (V2Box نسخه رسمی ویندوز ندارد) */
        [{ id: 'android', label: 'اندروید' },
         { id: 'ios', label: 'آیفون' },
         { id: 'windows', label: 'ویندوز' }].map(function (plat) {
          var cards = ((j && j.compat_apps) || []).map(function (a) {
            var dl = (a.downloads || []).filter(function (d) {
              return d.platform === plat.id;
            })[0];
            if (!dl) return '';
            return '<a class="free-sub-app" href="' + esc(dl.url) +
              '" target="_blank" rel="noopener">' +
              '<img src="' + esc(a.icon) + '" alt="' + esc(a.name) +
              '" width="38" height="38" loading="lazy">' +
              '<b dir="ltr">' + esc(a.name) + '</b>' +
              '<small>دانلود ' + plat.label + '</small></a>';
          }).join('');
          if (!cards) return '';
          return '<div class="free-sub-platform" data-platform="' +
            plat.id + '"><div class="free-sub-platform-head">' +
            (PLAT_ICON[plat.id] || '') + '<span>' + plat.label +
            '</span></div><div class="free-sub-app-row">' + cards +
            '</div></div>';
        }).join('') + '</div>' +
        '<p class="muted center">دستور در هر چت: ' +
        '<span class="cmd" data-copy=".کانفینگ">.کانفینگ</span></p>' +
        providerFooter();
      wireBack(); wireCopy();
    }).catch(function (e) {
      view.innerHTML = head('کانفینگ ساب رایگان') + errBox(e); wireBack();
    });
  };

  function genericList(page, title, path, keys, renderItem, emptyText) {
    PAGES[page] = function () {
      loading();
      apiSoft(path, { items: [] }).then(function (j) {
        var items = arr(j, keys);
        view.innerHTML = head(title) + (items.length
          ? items.map(renderItem).join('')
          : '<div class="empty">' + esc(emptyText || 'چیزی اینجا نیست.') + '</div>');
        wireBack(); wireRows();
      }).catch(function (e) { view.innerHTML = head(title) + errBox(e); wireBack(); });
    };
  }
  function kvCard(obj, labels) {
    return '<div class="card">' + Object.keys(labels).map(function (k) {
      var v = obj ? obj[k] : null;
      return '<div class="kv"><span>' + esc(labels[k]) + '</span><b>' +
        esc(v == null || v === '' ? '—' : v) + '</b></div>';
    }).join('') + '</div>';
  }


  /* آیکون‌های آب‌وهوا: خطی نازک تک‌رنگ، بدون ایموجی رنگی. */
  function wxSvg(paths) {
    return '<svg class="wx-svg" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' + paths + '</svg>';
  }
  var WX_CLOUD = '<path d="M6.5 18a4 4 0 1 1 .6-7.96A5.5 5.5 0 0 1 17.8 8.6 4.5 4.5 0 0 1 18 18z"/>';
  var WX_ICON = {
    sun: wxSvg('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M5 5l1.7 1.7M17.3 17.3L19 19M19 5l-1.7 1.7M6.7 17.3L5 19"/>'),
    moon: wxSvg('<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>'),
    partly: wxSvg('<circle cx="8" cy="8" r="3.2"/><path d="M8 2.2v1.8M2.2 8h1.8M4 4l1.3 1.3M12 4l-1.3 1.3"/><path d="M10 20.5a3.6 3.6 0 1 1 .5-7.16A5 5 0 0 1 20.2 15 4 4 0 0 1 19.5 20.5z"/>'),
    cloud: wxSvg(WX_CLOUD),
    fog: wxSvg(WX_CLOUD + '<path d="M5 20.6h14M8 22.8h8"/>'),
    rain: wxSvg(WX_CLOUD + '<path d="M8.5 20.5l-.8 2M12.5 20.5l-.8 2M16.5 20.5l-.8 2"/>'),
    snow: wxSvg(WX_CLOUD + '<path d="M8.5 20.8h.01M12.5 20.8h.01M16.5 20.8h.01M10.5 23h.01M14.5 23h.01"/>'),
    thunder: wxSvg(WX_CLOUD + '<path d="M12.5 17.5 10 21h3l-1.5 2.5"/>')
  };
  function wxIconFor(cond, isDay) {
    cond = String(cond || '');
    if (cond === 'clear-night') return WX_ICON.moon;
    if (cond === 'clear') return isDay === 0 ? WX_ICON.moon : WX_ICON.sun;
    if (cond === 'mainly-clear' || cond === 'partly-cloudy')
      return isDay === 0 ? WX_ICON.moon : WX_ICON.partly;
    if (cond === 'fog') return WX_ICON.fog;
    if (/thunder/.test(cond)) return WX_ICON.thunder;
    if (/snow/.test(cond)) return WX_ICON.snow;
    if (/rain|drizzle|shower/.test(cond)) return WX_ICON.rain;
    return WX_ICON.cloud;
  }

  PAGES.weather = function () {
    view.innerHTML = head('آب‌وهوا') +
      '<div class="flex search"><input class="input" id="wQ" placeholder="جستجوی شهر… مثلا هرات">' +
      '<button class="btn primary" type="button" id="wGo">جستجو</button></div>' +
       '<div class="wx-loc-row"><button class="btn ghost small" type="button" id="wLoc">' + ICON.pin + ' موقعیت من</button></div>' +
      '<div id="wOut"><div class="loading"><div class="spin"></div></div></div>';
    wireBack();
    function placeCard(p) {
      var cur = p.current || p;
      var temp = cur.temp_c != null ? cur.temp_c
        : (cur.temp != null ? cur.temp : cur.temperature);
      var feels = p.feels_c != null ? p.feels_c : cur.feels_c;
      var hum = p.humidity != null ? p.humidity : cur.humidity;
      var wind = p.wind_kmh != null ? p.wind_kmh : cur.wind;
      var city = p.name_fa || p.city_fa || p.city_name || p.name || p.city || p.locality || '';
      var where = [p.region_fa || p.region_name || p.region || p.admin1,
        p.country_fa || p.country].filter(function (x) { return x && x !== city; }).join('، ');
      var desc = p.desc_fa || cur.desc_fa || cur.condition_fa || '';
      if (p.is_day === 0 && /آفتابی/.test(desc)) desc = 'آسمان صاف (شب)';
      var WD = ['یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه', 'شنبه'];
      var fc = (p.forecast || []).map(function (f) {
        var wd = f.weekday_fa || (f.date ? WD[new Date(String(f.date).slice(0, 10) + 'T12:00:00').getDay()] : '');
        return '<div class="wx-day"><b>' + esc(wd || '') +
          '</b><span class="wx-day-icon">' + wxIconFor(f.condition, 1) +
          '</span><small>' + esc(f.desc_fa || '') + '</small>' +
          '<span class="wx-hilo">بیشینه <b dir="ltr">' + enNum(f.max_c, 0) +
          '°</b></span><span class="wx-hilo">کمینه <b dir="ltr">' +
          enNum(f.min_c, 0) + '°</b></span></div>';
      }).join('');
      function stat(label, val) {
        return '<span class="wx-stat"><small>' + label + '</small><b>' +
          val + '</b></span>';
      }
      return '<div class="card wx-card">' +
        '<div class="wx-head"><span class="wx-place">' +
        (city ? '<b class="wx-city">' + esc(city) + '</b>' +
          (where ? '<small>' + esc(where) + '</small>' : '')
          : '<b class="wx-city">نام منطقه پیدا نشد</b>' +
            '<small>شهر را جستجو کن تا دقیق نشان داده شود</small>') +
        '</span><span class="wx-icon">' +
        wxIconFor(p.condition || cur.condition, p.is_day) + '</span></div>' +
        '<div class="wx-temp" dir="ltr">' + enNum(temp, 0) +
        '<small>°C</small></div>' +
        '<div class="wx-cond">' + esc(desc) + '</div>' +
        '<div class="wx-stats">' +
        ((p.forecast || [])[0] ? stat('بیشینه / کمینه امروز',
          '<span dir="ltr">' + enNum(p.forecast[0].max_c, 0) + '° / ' +
          enNum(p.forecast[0].min_c, 0) + '°</span>') : '') +
        (feels != null ? stat('حس واقعی', '<span dir="ltr">' +
          enNum(feels, 0) + '°</span>') : '') +
        (hum != null ? stat('رطوبت', '<span dir="ltr">' +
          enNum(hum, 0) + '%</span>') : '') +
        (wind != null ? stat('سرعت باد', '<span dir="ltr">' +
          enNum(wind, 0) + '</span> کیلومتر بر ساعت') : '') +
        '</div>' +
        (fc ? '<div class="wx-fc-title">پیش‌بینی روزهای آینده</div>' +
          '<div class="wx-days">' + fc + '</div>' : '') + '</div>';
    }
    function show(j, retryFn) {
      var places = arr(j, ['cities', 'places', 'items']);
      if (!places.length && j && j.city) places = [j.city];
      if (!places.length && j && (j.current || j.temp_c != null || j.temp != null)) places = [j];
      var out = $('wOut'); if (!out) return;
      out.innerHTML = places.length ? places.map(placeCard).join('')
        : '<div class="empty">آب‌وهوا در دسترس نیست. شهر را جستجو کن یا دوباره تلاش کن.' +
          '<br><button class="btn ghost small" type="button" id="wRetry">تلاش دوباره</button></div>';
      var r = $('wRetry');
      if (r) r.addEventListener('click', retryFn || loadDefault);
    }
    function loadDefault() {
      var out = $('wOut');
      if (out) out.innerHTML = '<div class="loading"><div class="spin"></div></div>';
      apiSoft('/api/miniapp/weather', { cities: [] }).then(show)
        .catch(function () { show(null); });
    }
    loadDefault();
    function loadPlace(r, q) {
      $('wOut').innerHTML = '<div class="loading"><div class="spin"></div>در حال گرفتن آب‌وهوای ' +
        esc(r.name_fa || r.name || q) + '…</div>';
      return api('/api/miniapp/weather?lat=' + r.lat + '&lon=' + r.lon +
        '&name=' + encodeURIComponent(r.name_fa || r.name || q) +
        '&region=' + encodeURIComponent(r.admin1 || r.region || '') +
        '&country=' + encodeURIComponent(r.country || ''))
        .then(function (j) { show(j, function () { loadPlace(r, q); }); })
        .catch(function (e) {
          $('wOut').innerHTML = '<div class="empty">' + esc(e.message || 'آب‌وهوا گرفته نشد') +
            '<br><button class="btn ghost small" type="button" id="wRetry2">تلاش دوباره</button></div>';
          $('wRetry2').addEventListener('click', function () { loadPlace(r, q); });
        });
    }
    function search() {
      var q = $('wQ').value.trim(); if (!q) return;
      $('wOut').innerHTML = '<div class="loading"><div class="spin"></div>در حال جستجوی شهر…</div>';
      api('/api/miniapp/weather/search?q=' + encodeURIComponent(q)).then(function (j) {
        var results = arr(j, ['results']);
        if (!results.length) {
          $('wOut').innerHTML = '<div class="empty">شهری با این نام پیدا نشد؛ اسم شهر را دقیق‌تر بنویس.' +
            '<br><button class="btn ghost small" type="button" id="wRetry3">نمایش کابل و تهران</button></div>';
          $('wRetry3').addEventListener('click', loadDefault);
          return;
        }
        if (results.length === 1) { loadPlace(results[0], q); return; }
        $('wOut').innerHTML = '<h2 class="sec">شهر موردنظر را انتخاب کن</h2>' +
          results.slice(0, 8).map(function (r, i) {
            return '<button class="row" type="button" data-wx="' + i + '">' +
              '<span class="tile">' + ICON.pin + '</span><span class="grow"><b>' +
              esc(r.name_fa || r.name || q) + '</b><small>' +
              esc([r.admin1 || r.region, r.country].filter(Boolean).join('، ')) +
              '</small></span><span class="chev">‹</span></button>';
          }).join('');
        Array.prototype.forEach.call($('wOut').querySelectorAll('[data-wx]'), function (b) {
          b.addEventListener('click', function () { loadPlace(results[Number(b.dataset.wx)], q); });
        });
      }).catch(function (e) {
        $('wOut').innerHTML = '<div class="empty">' + esc(e.message || 'جستجو انجام نشد') +
          '<br><button class="btn ghost small" type="button" id="wRetry4">تلاش دوباره</button></div>';
        $('wRetry4').addEventListener('click', search);
      });
    }
    $('wGo').addEventListener('click', search);
    $('wQ').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') search();
    });
    $('wLoc').addEventListener('click', function () {
      var btn = $('wLoc'), out = $('wOut');
      var old = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spin wx-spin"></span> در حال جستجوی موقعیت شما';
      if (out) out.innerHTML = '<div class="loading"><div class="spin"></div>' +
        'در حال جستجوی موقعیت شما…</div>';
      var settled = false;
      var timer = setTimeout(function () {
        fail('موقعیت پیدا نشد؛ اجازه موقعیت را بررسی کن و دوباره تلاش کن.', true);
      }, 20000);
      function finish() {
        clearTimeout(timer);
        btn.disabled = false; btn.innerHTML = old;
      }
      function openSettings() {
        var lm = tg && tg.LocationManager;
        try {
          if (lm && lm.openSettings) { lm.openSettings(); return; }
        } catch (e) {}
        toast('از تنظیمات تلگرام/گوشی، اجازه موقعیت را برای این مینی‌اپ روشن کن.');
      }
      function fail(msg, canSettings) {
        if (settled) return; settled = true;
        finish();
        if (out) out.innerHTML = '<div class="empty wx-denied">' + esc(msg) +
          '<div class="wx-denied-btns">' +
          (canSettings
            ? '<button class="btn primary small" type="button" id="wLocSettings">باز کردن تنظیمات</button>'
            : '') +
          '<button class="btn ghost small" type="button" id="wLocRetry">تلاش دوباره</button>' +
          '<button class="btn ghost small" type="button" id="wLocDefault">نمایش کابل و تهران</button>' +
          '</div></div>';
        var st = $('wLocSettings');
        if (st) st.addEventListener('click', openSettings);
        var r = $('wLocRetry');
        if (r) r.addEventListener('click', function () { btn.click(); });
        var d = $('wLocDefault');
        if (d) d.addEventListener('click', loadDefault);
        toast(msg);
      }
      function denied() {
        fail('اجازه موقعیت داده نشد؛ برای دیدن آب‌وهوای شهر خودت، اجازه موقعیت را روشن کن.', true);
      }
      function got(lat, lon) {
        if (settled) return; settled = true;
        clearTimeout(timer);
        if (out) out.innerHTML = '<div class="loading"><div class="spin"></div>' +
          'موقعیت پیدا شد؛ در حال گرفتن آب‌وهوای شهر شما…</div>';
        api('/api/miniapp/weather?lat=' + Number(lat).toFixed(4) +
            '&lon=' + Number(lon).toFixed(4))
          .then(function (j) { finish(); show(j, function () { btn.click(); }); })
          .catch(function (e) {
            settled = false;
            fail(e.message || 'آب‌وهوا گرفته نشد', false);
          });
      }
      function geoFallback() {
        if (!navigator.geolocation) {
          fail('موقعیت در این دستگاه در دسترس نیست؛ شهر را جستجو کن.', false);
          return;
        }
        navigator.geolocation.getCurrentPosition(function (pos) {
          got(pos.coords.latitude, pos.coords.longitude);
        }, function (err) {
          if (err && err.code === 1) denied();
          else fail('موقعیت پیدا نشد؛ دوباره تلاش کن یا شهر را جستجو کن.', false);
        }, { timeout: 15000, maximumAge: 300000 });
      }
      var lm = tg && tg.LocationManager;
      if (lm && lm.getLocation) {
        try {
          var ask = function () {
            /* قبلاً رد شده: مستقیم پیام + تنظیمات، بدون گیر کردن */
            if (lm.isAccessRequested && lm.isAccessGranted === false) {
              denied(); return;
            }
            if (lm.isLocationAvailable === false && lm.isAccessGranted) {
              geoFallback(); return;
            }
            lm.getLocation(function (loc) {
              if (loc && loc.latitude != null) got(loc.latitude, loc.longitude);
              else if (lm.isAccessGranted === false) denied();
              else geoFallback();
            });
          };
          if (lm.init) lm.init(ask); else ask();
        } catch (e) { geoFallback(); }
        return;
      }
      geoFallback();
    });
  };

  /* ── تست سرعت اینترنت + امنیت آی‌پی ──
     فقط سرعت اینترنت خود کاربر (گوشی/اتصال خودش) سنجیده می‌شود، نه سرعت سرور CiaNet: مستقیم از مرورگر گوشی به نقطه تست عمومی Cloudflare؛ پینگ با چند
     درخواست کوچک، دانلود با خواندن جریانی پاسخ و گیج زنده، آپلود
     با XHR و پیشرفت واقعی. پایین صفحه: آی‌پی، کشور/شهر/منطقه،
     زیپ‌کد، آدرس، ISP/ASN، منطقه زمانی و امنیت/تمیزی آی‌پی. */
  PAGES.speedTest = function () {
    /* گیج دایره‌ای مثل نمونه Ookla کاربر: مقیاس داخلی، قوس آبی
       از ابتدا، عقربه مخروطی بدون نقطه مرکزی، عدد درشت زیر مرکز */
    var SCALE = [0, 5, 10, 50, 100, 250, 500, 750, 1000];
    var scaleLabels = '';
    SCALE.forEach(function (v, i) {
      var a = (135 + i * 33.75) * Math.PI / 180;
      scaleLabels += '<text class="gauge-scale-num" x="' +
        (100 + 62 * Math.cos(a)).toFixed(1) + '" y="' +
        (102 + 62 * Math.sin(a)).toFixed(1) + '">' + v + '</text>';
    });
    view.innerHTML = head('تست سرعت اینترنت') +
      '<div class="card center speed-card">' +
      '<div class="speed-metrics">' +
      '<div class="speed-metric ping" id="spCardPing"><span class="speed-metric-label">پینگ</span>' +
      '<b id="spPing" dir="ltr">—</b><small>جیتر <span id="spJitter" dir="ltr">—</span></small></div>' +
      '<div class="speed-metric down" id="spCardDown"><span class="speed-metric-label">↓ دانلود</span>' +
      '<b id="spDown" dir="ltr">—</b><small>Mbps</small></div>' +
      '<div class="speed-metric up" id="spCardUp"><span class="speed-metric-label">↑ آپلود</span>' +
      '<b id="spUp" dir="ltr">—</b><small>Mbps</small></div></div>' +
      '<div class="speed-gauge"><svg viewBox="0 0 200 190" aria-hidden="true">' +
      '<defs>' +
      '<linearGradient id="spArcGrad" x1="0" y1="1" x2="1" y2="0">' +
      '<stop offset="0" stop-color="#00e5ff"/><stop offset=".55" stop-color="#0091ff"/>' +
      '<stop offset="1" stop-color="#7c4dff"/></linearGradient>' +
      '<linearGradient id="spNeedleGrad" x1="0" y1="0" x2="1" y2="0">' +
      '<stop offset="0" stop-color="#ffffff"/><stop offset=".7" stop-color="#bfe9ff"/>' +
      '<stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>' +
      '<filter id="spGlow" x="-60%" y="-60%" width="220%" height="220%">' +
      '<feGaussianBlur stdDeviation="3.2" result="b"/>' +
      '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' +
      '</defs>' +
      '<path class="gauge-bg" d="M42 158 A82 82 0 1 1 158 158"/>' +
      '<path class="gauge-fg" id="spArc" d="M42 158 A82 82 0 1 1 158 158"/>' +
      scaleLabels +
      '<g id="spNeedle" transform="rotate(-45 100 100)">' +
      '<polygon class="gauge-needle-shape" points="31,98.4 31,101.6 84,100.4 84,99.6"/></g>' +
      '</svg>' +
      '<div class="speed-num" id="spNum" dir="ltr">0.00</div>' +
      '<div class="speed-unit" id="spUnit" dir="ltr">↓ Mbps</div></div>' +
      '<div class="speed-phase-wrap"><div class="pill green" id="spPhase">آماده تست</div></div>' +
      '<div class="speed-progress"><div class="speed-segs" dir="ltr">' +
      '<div class="speed-seg seg-ping"><span id="spSegPing"></span></div>' +
      '<div class="speed-seg seg-down"><span id="spSegDown"></span></div>' +
      '<div class="speed-seg seg-up"><span id="spSegUp"></span></div></div>' +
      '<div class="speed-prog-meta"><span id="spProgStage">آماده تست</span>' +
      '<b id="spProgPct" dir="ltr">0%</b></div></div>' +
      '<div class="speed-bottom" dir="ltr">' +
      '<div class="speed-isp"><b id="spIsp">—</b><span id="spMyIp">—</span></div>' +
      '<div class="speed-server"><b id="spServerName">Cloudflare</b><span id="spServer">نزدیک‌ترین سرور</span></div></div>' +
      '<div class="speed-summary hidden" id="spSummary"></div>' +
      '<button class="speed-start" type="button" id="spGo">' +
      '<span id="spGoSub">شروع تست اینترنت</span></button>' +
      '<button class="btn danger block hidden" type="button" id="spStop">توقف تست</button>' +
      '<div class="muted speed-note">فقط سرعت اینترنت گوشی/اتصال خودت سنجیده می‌شود؛ سرعت سرور نیست.</div></div>' +
      '<div id="spIp"><div class="loading"><div class="spin"></div>در حال بررسی آی‌پی…</div></div>';
    wireBack();
    var ARC = 386;
    var run = null;
    /* گیج مثل Ookla: بدون عقربه و نقطه مرکزی؛ فقط قوس پرشونده.
       یک مقدار نمایشی واحد با requestAnimationFrame هم عدد و هم
       قوس را می‌راند، پس هرگز از هم عقب نمی‌افتند. */
    var gTarget = { frac: 0 }, gCur = { frac: 0 };
    var gDec = 1, gLast = 0, gRaf = null;
    function gFrame(now) {
      gRaf = null;
      if (!$('spArc')) return;
      var dt = gLast ? Math.min(100, now - gLast) : 16;
      gLast = now;
      var k = 1 - Math.exp(-dt / 110);
      gCur.frac += (gTarget.frac - gCur.frac) * k;
      if (Math.abs(gTarget.frac - gCur.frac) < 0.0005) gCur.frac = gTarget.frac;
      var needle = $('spNeedle');
      if (needle) needle.setAttribute('transform',
        'rotate(' + (-45 + gCur.frac * 270).toFixed(2) + ' 100 100)');
      var arc = $('spArc');
      arc.style.strokeDasharray = ARC;
      arc.style.strokeDashoffset = ARC * (1 - Math.max(0, Math.min(1, gCur.frac)));
      /* عدد از همان قوس ساخته می‌شود: وارون مقیاس لگاریتمی گیج */
      var shown = fracToValue(gCur.frac);
      if ($('spNum')) $('spNum').textContent =
        enNum(shown, gDec == null ? (shown < 10 ? 2 : shown < 100 ? 1 : 0) : gDec);
      if (gCur.frac !== gTarget.frac)
        gRaf = requestAnimationFrame(gFrame);
      else gLast = 0;
    }
    function valueToFrac(v) {
      v = Math.max(0, Math.min(1000, v));
      for (var i = 1; i < SCALE.length; i++) {
        if (v <= SCALE[i]) {
          var lo = SCALE[i - 1], hi = SCALE[i];
          var t = (Math.log1p(v) - Math.log1p(lo)) /
                  (Math.log1p(hi) - Math.log1p(lo) || 1);
          return (i - 1 + t) / (SCALE.length - 1);
        }
      }
      return 1;
    }
    function fracToValue(f) {
      var pos = Math.max(0, Math.min(1, f)) * (SCALE.length - 1);
      var i = Math.min(SCALE.length - 2, Math.floor(pos));
      var t = pos - i;
      return Math.expm1(Math.log1p(SCALE[i]) +
        t * (Math.log1p(SCALE[i + 1]) - Math.log1p(SCALE[i])));
    }
    function gaugeFrac(frac, num, dec) {
      gTarget.frac = Math.max(0, Math.min(1, frac));
      gDec = dec;
      if (!gRaf) gRaf = requestAnimationFrame(gFrame);
    }
    function gauge(mbps) {
      gaugeFrac(valueToFrac(mbps), mbps, null);
    }
    function gaugeReset() {
      gCur.frac = gTarget.frac = 0; gDec = 2; gLast = 0;
      var needle = $('spNeedle');
      if (needle) needle.setAttribute('transform', 'rotate(-45 100 100)');
      var arc = $('spArc');
      if (arc) { arc.style.strokeDasharray = ARC; arc.style.strokeDashoffset = ARC; }
      if ($('spNum')) $('spNum').textContent = '0.00';
    }
    gauge(0);
    function sweep(done) {
      var t0 = performance.now(), DUR = 900;
      function frame(now) {
        if (!$('spArc')) return;
        var k = Math.min(1, (now - t0) / DUR);
        var frac = Math.sin(k * Math.PI) * 0.92;
        gCur.frac = gTarget.frac = frac;
        gDec = 0;
        if (!gRaf) gRaf = requestAnimationFrame(gFrame);
        if (k < 1) requestAnimationFrame(frame);
        else { gaugeReset(); if (done) done(); }
      }
      requestAnimationFrame(frame);
    }
    gaugeReset();
    function setStep(active) {
      ['Ping', 'Down', 'Up'].forEach(function (name, idx) {
        var el = $('spStep' + name);
        if (!el) return;
        el.classList.toggle('active', idx === active);
        el.classList.toggle('done', active > idx || active === 3);
      });
    }
    function phase(t) {
      if ($('spPhase')) $('spPhase').textContent = t;
      [['spCardPing', 'پینگ'], ['spCardDown', 'دانلود'],
       ['spCardUp', 'آپلود']].forEach(function (pair) {
        var el = $(pair[0]);
        if (el) el.classList.toggle('active', t.indexOf(pair[1]) >= 0);
      });
      if (t.indexOf('پینگ') >= 0) setStep(0);
      else if (t.indexOf('دانلود') >= 0) setStep(1);
      else if (t.indexOf('آپلود') >= 0) setStep(2);
      else if (t.indexOf('تمام') >= 0) setStep(3);
      else if (t.indexOf('متوقف') >= 0 || t.indexOf('خطا') >= 0) setStep(-1);
      var unit = $('spUnit');
      if (unit) {
        unit.textContent = t.indexOf('پینگ') >= 0
          ? 'Ping ms' : (t.indexOf('آپلود') >= 0 ? '↑ Mbps' : '↓ Mbps');
      }
    }
    function bar(frac) {
      /* نوار پیشرفت پرمیوم سه‌بخشی: پینگ/دانلود/آپلود با درصد */
      frac = Math.max(0, Math.min(1, frac));
      var W = [0.12, 0.48, 0.40], ids = ['spSegPing', 'spSegDown', 'spSegUp'];
      var names = ['پینگ', 'دانلود', 'آپلود'], acc = 0, stage = 'تمام شد ✓';
      for (var i = 0; i < 3; i++) {
        var f = Math.max(0, Math.min(1, (frac - acc) / W[i]));
        var el = $(ids[i]);
        if (el) el.style.width = (f * 100).toFixed(1) + '%';
        if (frac < acc + W[i] && stage === 'تمام شد ✓') stage = names[i];
        acc += W[i];
      }
      if (frac <= 0) stage = 'آماده تست';
      var pct = $('spProgPct');
      if (pct) pct.textContent = Math.round(frac * 100) + '%';
      var st = $('spProgStage');
      if (st) st.textContent = stage;
    }
    function authHeaders() {
      var h = {};
      if (INIT) h['X-Telegram-Init-Data'] = INIT;
      return h;
    }
    function abortErr() {
      var e = new Error('تست متوقف شد'); e.name = 'AbortError'; return e;
    }
    function checkAlive() {
      if (!run || run.stopped || (run.ctrl && run.ctrl.signal.aborted)) throw abortErr();
      if (!$('spGo')) { stopRun(true); throw abortErr(); } /* از صفحه رفت */
    }
    /* سنجش دقیق: چند اتصال موازی، گرم‌کردن حذف‌شده از حساب،
       بار تطبیقی، پینگ میانه چند نمونه — عدد واقعی، بدون باد کردن */
    function mbps(bytes, sec) { return sec > 0 ? bytes * 8 / sec / 1e6 : 0; }
    function median(a) {
      var b = a.slice().sort(function (x, y) { return x - y; });
      return b.length ? b[Math.floor(b.length / 2)] : 0;
    }
    function pingTest() {
      /* پینگ درست مثل Ookla: اول سرور تست انتخاب و اتصال گرم می‌شود
         (گرم‌کردن حساب نمی‌شود)، بعد ۱۰ نمونه فقط روی همان سرور،
         هر نمونه جدا زمان‌گیری با تایم‌اوت؛ تلاش ناموفق هرگز با
         تلاش بعدی جمع نمی‌شود. نتیجه میانه نمونه‌های سالم است و
         اسپایک‌های غیرعادی حذف می‌شوند. */
      var SAMPLES = 15, TIMEOUT = 2500;
      function timed(url, headers) {
        return new Promise(function (resolve, reject) {
          var ctrl = window.AbortController ? new AbortController() : null;
          var to = setTimeout(function () { if (ctrl) ctrl.abort(); }, TIMEOUT);
          var t0 = performance.now();
          fetch(url, { cache: 'no-store', headers: headers || {},
                       signal: ctrl ? ctrl.signal : run.ctrl.signal })
            .then(function (r) {
              try {
                var city = r.headers.get('cf-meta-city');
                var colo = r.headers.get('cf-meta-colo');
                var country = r.headers.get('cf-meta-country');
                var el = $('spServer');
                if (el && (city || colo)) el.textContent =
                  (city || '') + (colo ? ' (' + colo + ')' : '') +
                  (country ? ' • ' + country : '');
              } catch (e) {}
              return r.text();
            })
            .then(function () { clearTimeout(to); resolve(performance.now() - t0); })
            .catch(function (e) { clearTimeout(to); reject(e); });
        });
      }
      var candidates = [
        { name: 'Cloudflare', url: function (i) { return 'https://speed.cloudflare.com/__down?bytes=0&r=' + Date.now() + '-' + i; } },
        { name: 'Google', url: function (i) { return 'https://www.google.com/generate_204?r=' + Date.now() + '-' + i; }, noCors: true },
        { name: 'Cloudflare DNS', url: function (i) { return 'https://1.1.1.1/cdn-cgi/trace?r=' + Date.now() + '-' + i; }, noCors: true },
        { name: 'jsDelivr', url: function (i) { return 'https://cdn.jsdelivr.net/npm/jquery@3.7.1/dist/jquery.min.js?r=' + Date.now() + '-' + i; }, noCors: true }
      ];
      function timedCand(c, i) {
        return new Promise(function (resolve, reject) {
          var ctrl = window.AbortController ? new AbortController() : null;
          var to = setTimeout(function () { if (ctrl) ctrl.abort(); }, TIMEOUT);
          var t0 = performance.now();
          fetch(c.url(i), { cache: 'no-store', mode: c.noCors ? 'no-cors' : 'cors',
            signal: ctrl ? ctrl.signal : run.ctrl.signal })
            .then(function (r) { return c.noCors ? null : r.text(); })
            .then(function () { clearTimeout(to); resolve(performance.now() - t0); })
            .catch(function (e) { clearTimeout(to); reject(e); });
        });
      }
      /* نزدیک‌ترین سرور: هر کاندید ۲ بار گرم، کمترین زمان انتخاب */
      return Promise.all(candidates.map(function (c) {
        return timedCand(c, 'w1').then(function () {
          return timedCand(c, 'w2');
        }).then(function (ms) { return { c: c, ms: ms }; })
          .catch(function () { return null; });
      })).then(function (res) {
        if (run.stopped) throw abortErr();
        var ok = res.filter(Boolean).sort(function (a, b) { return a.ms - b.ms; });
        if (!ok.length) throw new Error('پینگ گرفته نشد');
        var best = ok[0].c;
        var nameEl = $('spServerName'); if (nameEl) nameEl.textContent = best.name;
        return { url: best.url, cand: best };
      }).then(function (srv) {
        var warm = Promise.resolve();
        [1, 2].forEach(function (w) {
          warm = warm.then(function () {
            return timedCand(srv.cand, 'warm' + w).catch(function () {});
          });
        });
        return warm.then(function () { return srv; });
      }).then(function (srv) {
        var times = [], i = 0;
        function once() {
          checkAlive();
          if (i >= SAMPLES) {
            var ok = times.filter(function (t) { return t > 0 && t < TIMEOUT; });
            if (!ok.length) throw new Error('پینگ گرفته نشد');
            var mn = Math.min.apply(null, ok);
            var clean = ok.filter(function (t) {
              return t <= Math.max(mn * 3, mn + 150);
            });
            var sorted = clean.slice().sort(function (a, b) { return a - b; });
            var low = sorted.slice(0, Math.max(3, Math.ceil(sorted.length * 0.5)));
            var med = median(low);
            var diffs = [];
            for (var k = 1; k < clean.length; k++)
              diffs.push(Math.abs(clean[k] - clean[k - 1]));
            return { ping: med, jitter: diffs.length ? median(diffs) : 0 };
          }
          i++; bar(i / SAMPLES * 0.12);
          return timedCand(srv.cand, i).then(function (ms) {
            times.push(ms);
            var live = median(times);
            gaugeFrac(valueToFrac(live), live, 0);
            if ($('spPing')) $('spPing').textContent = enNum(live, 0) + ' ms';
            return once();
          }).catch(function (e) {
            if (run.stopped) throw abortErr();
            return once(); /* نمونه خراب دور انداخته می‌شود، جمع نمی‌شود */
          });
        }
        return once();
      });
    }
    function downloadTest() {
      /* دانلود واقعی: ۶ جریان موازی، تکه‌های پی‌درپی، ۱۲ ثانیه؛
         ۲٫۵ ثانیه اول (رمپ) حذف، نرخ نهایی میانگین پیراسته
         پنجره‌های ۲۵۰ میلی‌ثانیه‌ای بعد از رمپ است. */
      var STREAMS = 4, RAMP_MS = 1500, RUN_MS = 8000, CHUNK = 5000000;
      var got = 0, t0 = performance.now(), stopAt = t0 + RUN_MS;
      var windows = [], lastBytes = 0, lastT = t0, ema = 0;
      var sampler = setInterval(function () {
        var now = performance.now();
        var rate = mbps(got - lastBytes, (now - lastT) / 1000);
        lastBytes = got; lastT = now;
        if (now - t0 >= RAMP_MS) windows.push(rate);
        ema = ema ? ema * 0.55 + rate * 0.45 : rate;
        if (now - t0 > 600) {
          gauge(ema);
          if ($('spDown')) $('spDown').textContent =
            enNum(ema, ema < 1 ? 2 : 1) + ' Mbps';
        }
        bar(0.12 + Math.min(1, (now - t0) / RUN_MS) * 0.48);
      }, 250);
      function stream(n) {
        if (performance.now() >= stopAt || run.stopped) return Promise.resolve();
        return fetch('https://speed.cloudflare.com/__down?bytes=' + CHUNK +
                     '&r=' + Date.now() + '-' + n + '-' + got,
          { cache: 'no-store', signal: run.ctrl.signal })
          .then(function (r) {
            if (!r.body || !r.body.getReader)
              return r.arrayBuffer().then(function (b) { got += b.byteLength; });
            var reader = r.body.getReader();
            (run.readers = run.readers || []).push(reader);
            function pump() {
              return reader.read().then(function (res) {
                if (res.done) return null;
                got += res.value.length;
                if (performance.now() >= stopAt) {
                  try { reader.cancel(); } catch (e) {}
                  return null;
                }
                return pump();
              });
            }
            return pump();
          })
          .then(function () { return stream(n); })
          .catch(function (e) {
            if (run.stopped) throw abortErr();
            if (performance.now() < stopAt - 500)
              return new Promise(function (r) { setTimeout(r, 300); })
                .then(function () { return stream(n); });
            return null;
          });
      }
      var jobs = [];
      for (var n = 0; n < STREAMS; n++) jobs.push(stream(n));
      var deadline = new Promise(function (r) { setTimeout(r, RUN_MS + 1500); });
      return Promise.race([Promise.all(jobs), deadline]).then(function () {
        clearInterval(sampler);
        checkAlive();
        if (windows.length >= 4) {
          var sorted = windows.slice().sort(function (a, b) { return a - b; });
          var cut = Math.floor(sorted.length * 0.2);
          var core = sorted.slice(cut, sorted.length - cut || undefined);
          return core.reduce(function (a, b) { return a + b; }, 0) / core.length;
        }
        return mbps(got, (performance.now() - t0) / 1000);
      }, function (e) { clearInterval(sampler); throw e; });
    }
    function uploadTest() {
      /* آپلود واقعی (اصلاح 2026-12-17: آپلود 0.0 می‌شد):
         علت: تکه ۲۵۶KB × ۳ جریان و شمردن فقط تکه کامل‌شده؛ روی
         آپلود ضعیف (<۱Mbps) هیچ تکه‌ای در ۶ ثانیه کامل نمی‌شد.
         حالا: تکه تطبیقی از ۳۲KB شروع می‌شود (نت ضعیف = تکه کوچک،
         نت قوی = تا ۱MB)، پیشرفت واقعی هر جریان (e.loaded، سقف
         اندازه همان تکه) شمرده می‌شود، ۱٫۵ ثانیه گرم‌کردن از حساب
         حذف است و نرخ نهایی میانگین پیراسته پنجره‌های بعد از گرم‌کردن
         است؛ پس بافر سوکت عدد را باد نمی‌کند. اگر Cloudflare جواب
         نداد/خطا داد، همان جریان با تکه کوچک به نقطه خودمان می‌رود. */
      return new Promise(function (resolve, reject) {
        var STREAMS = 3, RAMP_MS = 1500, RUN_MS = 8000;
        var SIZES = [16384, 32768, 65536, 131072, 262144, 524288, 1048576];
        var buf = new Uint8Array(SIZES[SIZES.length - 1]);
        for (var i = 0; i < buf.length; i += 65536) {
          var part = new Uint8Array(Math.min(65536, buf.length - i));
          if (window.crypto && crypto.getRandomValues) crypto.getRandomValues(part);
          buf.set(part, i);
        }
        var completed = 0, inflight = [0, 0, 0], sizeIdx = [1, 1, 1];
        var useOwn = [false, false, false], gen = 0, finished = false;
        var t0 = performance.now(), stopAt = t0 + RUN_MS, fellBack = false;
        var windows = [], samples = [], lastBytes = 0, lastT = t0;
        var rampBytes = null;
        function effective() {
          return completed + inflight[0] + inflight[1] + inflight[2];
        }
        function finish() {
          if (finished) return; finished = true; gen++;
          clearInterval(sampler);
          (run.xhrs || []).forEach(function (x) { try { x.abort(); } catch (e) {} });
          var val = 0;
          if (windows.length >= 6) {
            var sorted = windows.slice().sort(function (a, b) { return a - b; });
            var cut = Math.floor(sorted.length * 0.2);
            var core = sorted.slice(cut, sorted.length - cut || undefined);
            val = core.reduce(function (a, b) { return a + b; }, 0) / core.length;
          } else if (rampBytes != null && effective() > rampBytes) {
            val = mbps(effective() - rampBytes,
                       (performance.now() - t0 - RAMP_MS) / 1000);
          } else if (effective() > 0) {
            val = mbps(effective(), (performance.now() - t0) / 1000);
          }
          resolve(val > 0 ? val : null);
        }
        var sampler = setInterval(function () {
          var now = performance.now(), eff = effective();
          if (rampBytes == null && now - t0 >= RAMP_MS) rampBytes = eff;
          var rate = mbps(eff - lastBytes, (now - lastT) / 1000);
          lastBytes = eff; lastT = now;
          if (now - t0 >= RAMP_MS) windows.push(rate);
          samples.push({ t: now, b: eff });
          while (samples.length > 2 && now - samples[0].t > 1100) samples.shift();
          var live = samples.length > 1
            ? mbps(eff - samples[0].b, (now - samples[0].t) / 1000) : rate;
          if (now - t0 > 500) {
            gauge(live);
            if ($('spUp')) $('spUp').textContent =
              enNum(live, live < 1 ? 2 : 1) + ' Mbps';
          }
          bar(0.6 + Math.min(1, (now - t0) / RUN_MS) * 0.4);
          /* هیچ بایتی نرفت: Cloudflare بسته است؛ با تکه ریز به
             نقطه خودمان برو و زمان اندازه‌گیری از نو شروع شود */
          if (!fellBack && now - t0 > 3500 && eff === 0) {
            fellBack = true; gen++;
            (run.xhrs || []).forEach(function (x) { try { x.abort(); } catch (e) {} });
            useOwn = [true, true, true]; sizeIdx = [0, 0, 0];
            inflight = [0, 0, 0]; windows = []; samples = [];
            rampBytes = null; t0 = now; stopAt = now + 6000;
            lastBytes = 0; lastT = now;
            for (var k = 0; k < STREAMS; k++) stream(k);
            return;
          }
          if (now >= stopAt) finish();
        }, 200);
        function stream(idx) {
          if (finished || run.stopped) return;
          if (performance.now() >= stopAt) { finish(); return; }
          var myGen = gen, size = SIZES[sizeIdx[idx]], started = performance.now();
          var xhr = new XMLHttpRequest();
          run.xhrs.push(xhr);
          xhr.open('POST', useOwn[idx] ? '/api/miniapp/speedtest/upload'
                                       : 'https://speed.cloudflare.com/__up');
          if (useOwn[idx] && INIT) xhr.setRequestHeader('X-Telegram-Init-Data', INIT);
          xhr.setRequestHeader('Content-Type', 'application/octet-stream');
          xhr.timeout = 15000;
          if (xhr.upload) xhr.upload.onprogress = function (e) {
            if (myGen !== gen || finished) return;
            inflight[idx] = Math.min(size, e.loaded || 0);
          };
          xhr.onload = function () {
            if (myGen !== gen || finished) return;
            inflight[idx] = 0;
            if (xhr.status >= 200 && xhr.status < 300) {
              completed += size;
              var dur = performance.now() - started;
              if (dur < 350 && sizeIdx[idx] < SIZES.length - 1) sizeIdx[idx]++;
              else if (dur > 1800 && sizeIdx[idx] > 0) sizeIdx[idx]--;
              stream(idx);
            } else fail(idx);
          };
          function fail(i2) {
            inflight[i2] = 0;
            if (run.stopped) { clearInterval(sampler); reject(abortErr()); return; }
            if (!useOwn[i2]) { useOwn[i2] = true; sizeIdx[i2] = 0; stream(i2); }
            else if (sizeIdx[i2] > 0) { sizeIdx[i2]--; stream(i2); }
            else setTimeout(function () { if (myGen === gen) stream(i2); }, 400);
          }
          xhr.onerror = function () { if (myGen === gen && !finished) fail(idx); };
          xhr.ontimeout = function () { if (myGen === gen && !finished) fail(idx); };
          xhr.onabort = function () {
            if (run.stopped && !finished) {
              clearInterval(sampler); reject(abortErr());
            }
          };
          xhr.send(buf.subarray(0, size));
        }
        for (var k = 0; k < STREAMS; k++) stream(k);
      });
    }
    function setRunning(on) {
      var go = $('spGo'), stop = $('spStop');
      if (go) { go.disabled = on; go.classList.toggle('hidden', on); }
      if (stop) stop.classList.toggle('hidden', !on);
    }
    function stopRun(silent) {
      if (!run) return;
      run.stopped = true;
      try { if (run.ctrl) run.ctrl.abort(); } catch (e) {}
      (run.xhrs || []).forEach(function (x) { try { x.abort(); } catch (e) {} });
      (run.readers || []).forEach(function (r) { try { r.cancel(); } catch (e) {} });
      if (!silent) {
        phase('تست متوقف شد');
        bar(0); gaugeReset();
        setRunning(false);
        var sub = $('spGoSub'); if (sub) sub.textContent = 'شروع تست اینترنت';
      }
    }
    $('spStop').addEventListener('click', function () { stopRun(false); });
    $('spGo').addEventListener('click', function () {
      var btn = $('spGo');
      run = { ctrl: (window.AbortController ? new AbortController() : { signal: null }),
              xhrs: [], reader: null, stopped: false };
      var myRun = run;
      setRunning(true);
      $('spPing').textContent = '…'; $('spDown').textContent = '…';
      $('spUp').textContent = '…'; $('spJitter').textContent = '…';
      var summary = $('spSummary');
      if (summary) { summary.classList.add('hidden'); summary.textContent = ''; }
      var result = {};
      gauge(0); bar(0);
      phase('در حال پینگ…');
      fetch('https://speed.cloudflare.com/meta', { cache: 'no-store' })
        .then(function (r) { return r.json(); })
        .then(function (m) {
          var el = $('spServer');
          if (el && m) el.textContent =
            (m.city || '') + (m.colo ? ' (' + m.colo + ')' : '') +
            (m.country ? ' • ' + m.country : '');
        }).catch(function () {});
      pingTest().then(function (p) {
        checkAlive();
        result.ping = p.ping; result.jitter = p.jitter;
        $('spPing').textContent = enNum(p.ping, 0) + ' ms';
        $('spJitter').textContent = enNum(p.jitter, 0) + ' ms';
        gaugeReset();
        phase('در حال دانلود…');
        return downloadTest();
      }).then(function (down) {
        checkAlive();
        result.down = down;
        $('spDown').textContent = enNum(down, 1) + ' Mbps';
        gauge(0);
        phase('در حال آپلود…');
        return uploadTest();
      }).then(function (up) {
        checkAlive();
        result.up = up;
        $('spUp').textContent = up == null ? '—'
          : enNum(up, up < 1 ? 2 : 1) + ' Mbps';
        gauge(up == null ? result.down : up); bar(1);
        phase('تست تمام شد ✓');
        var quality = result.down >= 100 ? 'عالی 🚀' :
          result.down >= 50 ? 'خیلی خوب' : result.down >= 25 ? 'خوب' :
          result.down >= 10 ? 'متوسط' : 'ضعیف';
        var sum = $('spSummary');
        if (sum) {
          sum.textContent = 'کیفیت اتصال: ' + quality +
            ' • دانلود ' + enNum(result.down, 1) + ' Mbps' +
            ' • آپلود ' + (result.up == null ? 'سنجیده نشد'
              : enNum(result.up, result.up < 1 ? 2 : 1) + ' Mbps') +
            ' • پینگ ' + enNum(result.ping, 0) + ' ms' +
            ' • جیتر ' + enNum(result.jitter, 0) + ' ms';
          sum.classList.remove('hidden');
        }
        setRunning(false);
        var sub2 = $('spGoSub'); if (sub2) sub2.textContent = 'تست دوباره';
        if (run === myRun) run = null;
      }).catch(function (e) {
        gaugeReset();
        if (myRun.stopped || (e && e.name === 'AbortError')) {
          if ($('spGo')) { phase('تست متوقف شد'); setRunning(false); }
        } else {
          phase('خطا در تست سرعت');
          toast(e.message || 'تست سرعت ناموفق بود');
          setRunning(false);
        }
        if (run === myRun) run = null;
      });
    });
    /* اطلاعات و امنیت آی‌پی */
    apiSoft('/api/miniapp/ip-test', {}).then(function (j) {
      var d = (j && (j.data || j.info)) || j || {};
      var score = d.security_score;
      var pillCls = score == null ? 'gold' : (score >= 90 ? 'green' :
        (score >= 60 ? 'gold' : 'red'));
      var yn = function (v) { return v == null ? 'نامشخص' : (v ? 'بله' : 'خیر'); };
      if ($('spIsp')) $('spIsp').textContent = d.isp || d.org || '—';
      if ($('spMyIp')) $('spMyIp').textContent = d.ip || '—';
      var el = $('spIp'); if (!el) return;
      el.innerHTML =
        '<h2 class="sec">اطلاعات کامل آی‌پی</h2>' +
        '<div class="card center"><div class="muted">آی‌پی تو</div>' +
        '<div style="font-size:24px;font-weight:900;direction:ltr">' +
        esc((d.flag ? d.flag + ' ' : '') + (d.ip || '—')) + '</div>' +
        '<span class="pill ' + pillCls + '">' +
        esc(d.security_level_fa || d.verdict_fa || '—') +
        (score == null ? '' : ' • امتیاز امنیت ' + enNum(score, 0) + '/100') +
        '</span>' +
        ((d.security_risks_fa || []).length
          ? '<div class="muted" style="margin-top:8px">' +
            esc(d.security_risks_fa.join(' • ')) + '</div>' : '') +
        '</div>' +
        kvCard({
          ip: d.ip, ip_type: d.ip_type,
          country: (d.flag ? d.flag + ' ' : '') + (d.country || ''),
          continent: d.continent, province: d.province || d.region,
          region: d.region, city: d.city,
          line1: d.address_line1 || '—', line2: d.address_line2 || '—',
          postal: d.postal || d.zip, address: d.address,
          capital: d.capital, calling: d.calling_code ? '+' + d.calling_code : null,
          currency: d.currency, isp: d.isp, org: d.org,
          asn: d.asn ? ('AS' + d.asn + (d.asn_name ? ' • ' + d.asn_name : '')) : null,
          domain: d.domain, usage: d.usage_type_fa,
          timezone: d.timezone, coords: (d.lat != null && d.lon != null)
            ? enNum(d.lat, 4) + ', ' + enNum(d.lon, 4) : null,
          proxy: yn(d.vpn_proxy != null ? d.vpn_proxy : d.proxy),
          tor: d.tor == null ? 'نامشخص' : yn(d.tor),
          hosting: yn(d.hosting), mobile: yn(d.mobile),
          native_ip: d.native_ip_fa,
          score: score == null ? null : enNum(score, 0) + '/100'
        }, { ip: 'آی‌پی', ip_type: 'نوع آی‌پی', country: 'کشور',
          continent: 'قاره', province: 'استان', region: 'منطقه', city: 'شهر',
          line1: 'آدرس خط اول (تقریبی)', line2: 'آدرس خط دوم (تقریبی)',
          postal: 'کد پستی (ZIP)', address: 'آدرس / موقعیت',
          capital: 'پایتخت', calling: 'کد تماس کشور', currency: 'واحد پول',
          isp: 'ارائه‌دهنده اینترنت (ISP)', org: 'سازمان', asn: 'ASN',
          domain: 'دامنه', usage: 'نوع کاربری', timezone: 'منطقه زمانی',
          coords: 'مختصات', proxy: 'VPN / پروکسی', tor: 'Tor',
          hosting: 'دیتاسنتر / سرور', mobile: 'اتصال موبایل',
          native_ip: 'آی‌پی بومی', score: 'امتیاز تمیزی' }) +
        '<p class="muted" style="margin-top:8px">' +
        esc(d.location_note_fa || 'موقعیت تقریبی است.') + '</p>';
    });
  };
  PAGES.ipTest = PAGES.speedTest;

  PAGES.calc = function () {
    var expr = '', val = '0', fresh = true, awaiting = false;
    try {
      if (!state.calcHist.length) {
        var saved = JSON.parse(localStorage.getItem('cianet_calc_hist') || '[]');
        if (Array.isArray(saved)) state.calcHist = saved.slice(0, 30);
      }
    } catch (e) {}
    function histHtml() {
      return state.calcHist.length ? state.calcHist.map(function (h, i) {
        return '<button class="kv calc-hist-row" type="button" data-hist="' + i + '">' +
          '<span dir="ltr">' + esc(h) + '</span></button>';
      }).join('') : '<div class="empty">هنوز محاسبه‌ای نیست.</div>';
    }
    view.innerHTML = head('ماشین‌حساب') +
      '<div class="calc-page"><div class="calc-wrap" dir="ltr">' +
      '<div class="calc-display">' +
      '<div class="expr" id="calcExpr" dir="ltr"></div>' +
      '<div class="val" id="calcVal" dir="ltr">0</div></div>' +
      '<div class="calc-grid" id="calcGrid"></div></div>' +
      '<div class="calc-hist-head"><h2 class="sec">تاریخچه</h2>' +
      '<button class="btn ghost small" type="button" id="calcClearHist">پاک کردن</button></div>' +
      '<div id="calcHist">' + histHtml() + '</div></div>';
    wireBack();
    /* چیدمان نمونه: C ⌫ % ÷ / 7 8 9 × / 4 5 6 − / 1 2 3 + /
       مبدل 0 . = — کلید مبدل (پایین-چپ) مبدل ارز صفحه بازار را باز می‌کند. */
    var keys = ['C', '⌫', '%', '÷', '7', '8', '9', '×', '4', '5', '6', '−',
      '1', '2', '3', '+', 'conv', '0', '.', '='];
    $('calcGrid').innerHTML = keys.map(function (k) {
      if (k === 'conv') {
        return '<button type="button" class="conv" data-k="conv" ' +
          'aria-label="مبدل ارز" title="مبدل ارز">' + ICON.swap + '</button>';
      }
      var cls = k === '=' ? 'eq'
        : ('÷×−+'.indexOf(k) >= 0 ? 'op'
          : ('C⌫%'.indexOf(k) >= 0 ? 'fn' : 'num'));
      return '<button type="button" class="' + cls + '" data-k="' + k +
        '" aria-label="' + k + '">' + k + '</button>';
    }).join('');
    function fmtVal(v) {
      if (v === 'خطا' || v === '-' || v === '') return v;
      var neg = v.charAt(0) === '-';
      var body = neg ? v.slice(1) : v;
      var parts = body.split('.');
      var int = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      return (neg ? '−' : '') + int +
        (parts.length > 1 ? '.' + parts[1] : '');
    }
    function compute(s) {
      var js = s.replace(/×/g, '*').replace(/÷/g, '/').replace(/−/g, '-')
        .replace(/,/g, '');
      if (!/^[\d+\-*/.() ]+$/.test(js)) throw new Error('bad');
      var r = Function('"use strict";return(' + js + ')')();
      if (!isFinite(r)) throw new Error('bad');
      return Math.round(r * 1e10) / 1e10;
    }
    function draw() {
      var preview = '';
      if (expr && !awaiting && val !== 'خطا') {
        try { preview = ' = ' + fmtVal(String(compute(expr + val))); } catch (e) {}
      }
      $('calcExpr').textContent = expr + (awaiting ? '' : preview);
      var el = $('calcVal');
      el.textContent = fmtVal(val);
      el.classList.toggle('small', fmtVal(val).length > 9);
      el.classList.toggle('tiny', fmtVal(val).length > 13);
    }
    function saveHist() {
      try { localStorage.setItem('cianet_calc_hist', JSON.stringify(state.calcHist)); }
      catch (e) {}
      $('calcHist').innerHTML = histHtml();
      wireHist();
    }
    function wireHist() {
      Array.prototype.forEach.call($('calcHist').querySelectorAll('[data-hist]'),
        function (b) {
          b.addEventListener('click', function () {
            var h = state.calcHist[Number(b.dataset.hist)] || '';
            var r = h.split(' = ').pop();
            if (r && r !== h) { expr = ''; val = r.replace(/,/g, ''); fresh = true; awaiting = false; draw(); }
          });
        });
    }
    wireHist();
    $('calcClearHist').addEventListener('click', function () {
      state.calcHist = []; saveHist();
    });
    /* مثبت/منفی روی صفحه نیست (مزاحم بود)؛ نگه‌داشتن کلید «−» علامت را عوض می‌کند. */
    var minusBtn = $('calcGrid').querySelector('[data-k="−"]');
    var signTimer = null, signFired = false;
    if (minusBtn) {
      minusBtn.title = 'نگه دار: مثبت / منفی';
      minusBtn.addEventListener('pointerdown', function () {
        signFired = false;
        signTimer = setTimeout(function () {
          signFired = true;
          if (val !== '0' && val !== 'خطا') {
            val = val.charAt(0) === '-' ? val.slice(1) : '-' + val;
          }
          try {
            if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred('medium');
          } catch (e) {}
          draw();
        }, 500);
      });
      ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (ev) {
        minusBtn.addEventListener(ev, function () {
          if (signTimer) { clearTimeout(signTimer); signTimer = null; }
        });
      });
      minusBtn.addEventListener('click', function (e) {
        if (signFired) { e.stopImmediatePropagation(); e.preventDefault(); signFired = false; }
      }, true);
    }
    Array.prototype.forEach.call($('calcGrid').querySelectorAll('[data-k]'), function (b) {
      b.addEventListener('click', function () {
        var k = b.dataset.k;
        try {
          if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred('light');
        } catch (e) {}
        if (k === 'conv') { sub('market'); return; }
        else if (k === 'C') { expr = ''; val = '0'; fresh = true; awaiting = false; }
        else if (k === '⌫') {
          if (!fresh && val !== 'خطا') {
            val = val.length > 1 ? val.slice(0, -1) : '0';
            if (val === '-') val = '0';
          }
        } else if (k === '%') {
          if (val !== 'خطا') val = String(Math.round((parseFloat(val) / 100) * 1e12) / 1e12);
          fresh = true;
        } else if (k === '=') {
          if (!expr || awaiting) { draw(); return; }
          try {
            var full = (expr + val).trim();
            var r = compute(full);
            state.calcHist.unshift(full + ' = ' + fmtVal(String(r)));
            state.calcHist = state.calcHist.slice(0, 30);
            expr = full + ' ='; val = String(r); fresh = true; awaiting = false;
            saveHist();
          } catch (e) { val = 'خطا'; fresh = true; awaiting = false; }
        } else if ('÷×−+'.indexOf(k) >= 0) {
          if (awaiting && expr) {
            expr = expr.replace(/[÷×−+]\s*$/, k + ' ');
          } else {
            expr = (fresh && expr.indexOf('=') >= 0 ? val : expr + val) +
              ' ' + k + ' ';
          }
          val = '0'; fresh = true; awaiting = true;
        } else {
          if (fresh || val === '0' || val === 'خطا') {
            val = k === '.' ? '0.' : k;
          } else if (k === '.') {
            if (val.indexOf('.') < 0) val += '.';
          } else if (val.replace('-', '').replace('.', '').length < 15) {
            val += k;
          }
          fresh = false; awaiting = false;
        }
        draw();
      });
    });
    draw();
  };

  /* صفحات فرم‌محور ابزارها */
  function formPage(page, title, fields, submitLabel, onSubmit, extra) {
    PAGES[page] = function () {
      view.innerHTML = head(title) + fields +
        '<button class="btn primary block" type="button" id="formGo">' + esc(submitLabel) + '</button>' +
        (extra || '') + '<div id="formOut"></div>';
      wireBack(); wireRows();
      $('formGo').addEventListener('click', function () { onSubmit(); });
    };
  }
  function postForm(path, body, okMsg, after) {
    api(path, { method: 'POST', body: body })
      .then(function (j) { toast(okMsg); if (after) after(j); })
      .catch(function (e) { toast(e.message); });
  }
  formPage('copy', 'کپی محتوا',
    '<p class="muted">لینک پیام کانال یا چت خصوصی را بگذار؛ کپی آن به پیوی ربات ارسال می‌شود.</p>' +
    '<div class="field"><label>لینک پیام</label><input class="input" id="cpLink" dir="ltr" placeholder="https://t.me/..."></div>',
    'تایید و کپی', function () {
      var link = $('cpLink').value.trim();
      if (!link) { toast('لینک را وارد کن'); return; }
      askConfirm('کپی محتوا', 'این محتوا کپی و به پیوی ربات ارسال شود؟', function () {
        postForm('/api/miniapp/copy', { link: link }, 'درخواست کپی ثبت شد');
      });
    });
  formPage('deleteMy', 'حذف پیام‌هام',
    '<p class="muted">آیدی عددی یا یوزرنیم گروه/چت خصوصی را بگذار. پیش‌فرض همه پیام‌های خودت حذف می‌شود.</p>' +
    '<div class="field"><label>آیدی عددی یا @یوزرنیم</label><input class="input" id="dmChat" dir="ltr"></div>' +
    '<div class="field"><label>تعداد</label><select class="input" id="dmCount">' +
    '<option value="">همه پیام‌هام</option><option>10</option><option>50</option>' +
    '<option>100</option><option>500</option><option>1000</option></select></div>',
    'حذف پیام‌هام', function () {
      var chat = $('dmChat').value.trim();
      if (!chat) { toast('چت را وارد کن'); return; }
      askConfirm('حذف پیام‌ها', 'پیام‌های خودت در این چت حذف شود؟ برگشت ندارد.', function () {
        postForm('/api/miniapp/delete-my',
          { chat: chat, count: $('dmCount').value ? Number($('dmCount').value) : null },
          'درخواست حذف ثبت شد');
      });
    });
  formPage('storySave', 'کپی استوری/وضعیت',
    '<p class="muted">یوزرنیم یا آیدی عددی کاربر را بگذار؛ استوری‌های فعلی‌ای که اکانت خودت می‌بیند دانلود و داخل پیوی ربات ارسال می‌شود. در پیوی کاربر هم .کپی استوری یا .کپی وضعیت بدون یوزرنیم کار می‌کند.</p>' +
    '<div class="field"><label>یوزرنیم یا آیدی عددی</label><input class="input" id="stUser" dir="ltr" placeholder="@user یا 123456789"></div>' +
    '<div class="field"><label>نوع کپی</label><select class="input" id="stWant">' +
    '<option value="story">فقط استوری/وضعیت</option>' +
    '<option value="both">استوری + عکس پروفایل</option>' +
    '<option value="profile">فقط عکس پروفایل</option></select></div>',
    'کپی کن', function () {
      var u = $('stUser').value.trim();
      if (!u) { toast('یوزرنیم یا آیدی عددی را وارد کن'); return; }
      postForm('/api/miniapp/story-save',
        { target_ref: u, want: $('stWant').value },
        'درخواست کپی استوری ثبت شد');
    });
  /* آمار گروه: لینک/@یوزرنیم/آیدی + بازه روز ← نتیجه همین‌جا
     (اعضا، پیام‌ها، اعضای فعال، فعال‌ترین‌ها، ادمین‌ها) با پولینگ
     تا وقتی سلف کاربر شمردن را تمام کند؛ خطا فارسی و واضح. */
  PAGES.groupStats = function () {
    view.innerHTML = head('آمار گروه') +
      '<p class="muted">لینک گروه، @یوزرنیم یا آیدی عددی گروه را بگذار؛ سلف خودت پیام‌های بازه را می‌شمارد و نتیجه همین‌جا می‌آید. فقط گروهی که اکانتت عضو آن است یا به آن دسترسی دارد.</p>' +
      '<div class="field"><label>لینک یا @یوزرنیم یا آیدی عددی گروه</label>' +
      '<input class="input" id="gsChat" dir="ltr" placeholder="https://t.me/group یا @group"></div>' +
      '<div class="field"><label>بازه (روز)</label><select class="input" id="gsDays">' +
      '<option>7</option><option>30</option><option>90</option></select></div>' +
      '<button class="btn primary block" type="button" id="gsGo">گرفتن آمار</button>' +
      '<div id="gsOut"></div>';
    wireBack(); wireRows();
    var pollTimer = null, pollLeft = 0;
    function personName(p) {
      if (!p || typeof p !== 'object') return '';
      return p.name || (p.username ? '@' + p.username : plainId(p.id));
    }
    function renderItem(it) {
      if (!it) return '';
      if (it.status === 'pending' || it.status === 'running') {
        return '<div class="card"><div class="loading"><div class="spin"></div>' +
          'در حال شمردن پیام‌های گروه…</div></div>';
      }
      if (it.status === 'failed') {
        return '<div class="card"><b>آمار گرفته نشد</b><p class="muted">' +
          esc(it.result || 'گروه پیدا نشد یا اکانتت عضو آن نیست/به آن دسترسی ندارد.') +
          '</p></div>';
      }
      var st = (it.stats && typeof it.stats === 'object') ? it.stats : null;
      if (!st) {
        return '<div class="card">' +
          esc(it.result || 'آمار آماده است.') + '</div>';
      }
      var html = '<div class="card"><b>📊 آمار گروه' +
        (st.chat_title ? ' — ' + esc(st.chat_title) : '') + '</b>' +
        (st.chat_username
          ? '<p class="muted" dir="ltr">@' + esc(st.chat_username) + '</p>' : '') +
        '<div class="kv"><span>بازه</span><b>' + faNum(st.days, 0) +
        ' روز اخیر</b></div>' +
        (st.members_count != null
          ? '<div class="kv"><span>تعداد اعضا</span><b>' +
            faNum(st.members_count, 0) + '</b></div>' : '') +
        '<div class="kv"><span>مجموع پیام‌ها</span><b>' +
        faNum(st.total_messages, 0) + '</b></div>' +
        '<div class="kv"><span>اعضای فعال</span><b>' +
        faNum(st.active_members, 0) + '</b></div>';
      var ranking = Array.isArray(st.ranking) ? st.ranking : [];
      if (ranking.length) {
        html += '<h2 class="sec">🏆 فعال‌ترین اعضا</h2>' +
          ranking.map(function (r, i) {
            return '<div class="kv"><span>' + faNum(i + 1, 0) + '. ' +
              esc(r.name || plainId(r.sender_id)) + '</span><b>' +
              faNum(r.count, 0) + ' پیام (' + faNum(r.percent, 1) +
              '٪)</b></div>';
          }).join('');
      } else {
        html += '<p class="muted">در این بازه پیامی در گروه نبوده است.</p>';
      }
      var adm = (st.admins && typeof st.admins === 'object') ? st.admins : null;
      if (adm && (adm.owner || (adm.admins || []).length)) {
        var names = [];
        if (adm.owner) names.push('👑 ' + personName(adm.owner));
        (adm.admins || []).forEach(function (a) { names.push(personName(a)); });
        html += '<h2 class="sec">🛡 ادمین‌ها</h2><p class="muted">' +
          esc(names.join('، ')) + '</p>';
      }
      return html + '</div>';
    }
    function load(wantId) {
      return apiSoft('/api/miniapp/group-stats', { items: [] })
        .then(function (j) {
          var out = $('gsOut'); if (!out) return null;
          var items = (j && j.items) || [];
          var it = null;
          for (var i = 0; i < items.length; i++) {
            if (!wantId || String(items[i].id) === String(wantId)) {
              it = items[i]; break;
            }
          }
          out.innerHTML = it ? renderItem(it) : '';
          return it;
        })
        .catch(function (e) {
          var out = $('gsOut'); if (out) out.innerHTML = errBox(e);
          return null;
        });
    }
    function poll(wantId) {
      clearTimeout(pollTimer); pollLeft = 40;
      (function step() {
        if (!$('gsOut')) return;
        load(wantId).then(function (it) {
          if (it && (it.status === 'pending' || it.status === 'running') &&
              pollLeft-- > 0 && $('gsOut')) {
            pollTimer = setTimeout(step, 2000);
          }
        });
      })();
    }
    $('gsGo').addEventListener('click', function () {
      var c = $('gsChat').value.trim();
      if (!c) { toast('لینک، @یوزرنیم یا آیدی گروه را وارد کن'); return; }
      $('gsOut').innerHTML =
        '<div class="card"><div class="loading"><div class="spin"></div>' +
        'درخواست آمار ثبت می‌شود…</div></div>';
      api('/api/miniapp/group-stats', {
        method: 'POST',
        body: { chat_ref: c, days: Number($('gsDays').value) }
      }).then(function (j) {
        toast('درخواست آمار ثبت شد');
        poll(j && j.item && j.item.id);
      }).catch(function (e) {
        toast(e);
        var out = $('gsOut'); if (out) out.innerHTML = errBox(e);
      });
    });
    load(null);
  };
  formPage('groupAdmins', 'ادمین‌های گروه',
    '<p class="muted">لینک عمومی، @یوزرنیم یا آیدی عددی گروه را بگذار؛ مالک اول و بعد ادمین‌ها (نام، یوزرنیم و آیدی عددی) داخل پیوی ربات ارسال می‌شود. در همان گروه هم .ادمین گروه یا .ادمین های گروه همان‌جا نشان می‌دهد. فقط گروهی که اکانت خودت به آن دسترسی دارد.</p>' +
    '<div class="field"><label>لینک یا @یوزرنیم یا آیدی عددی گروه</label><input class="input" id="gaChat" dir="ltr" placeholder="https://t.me/group یا @group"></div>',
    'گرفتن ادمین‌ها', function () {
      var c = $('gaChat').value.trim();
      if (!c) { toast('گروه را وارد کن'); return; }
      postForm('/api/miniapp/group-admins', { chat_ref: c },
        'درخواست ادمین‌های گروه ثبت شد', function (j) {
          $('formOut').innerHTML = '<div class="card">' + esc(j.note_fa || 'نتیجه داخل پیوی ربات ارسال می‌شود.') + '</div>';
        });
    });
  formPage('scheduled', 'پیام زمان‌بندی',
    '<div class="field"><label>چت مقصد (آیدی یا یوزرنیم)</label><input class="input" id="scChat" dir="ltr"></div>' +
    '<div class="field"><label>متن پیام</label><textarea class="input" id="scText"></textarea></div>' +
    '<div class="field"><label>زمان ارسال</label><input class="input" id="scWhen" type="datetime-local"></div>',
    'زمان‌بندی کن', function () {
      if (!$('scChat').value.trim() || !$('scText').value.trim() || !$('scWhen').value) {
        toast('همه فیلدها را پر کن'); return;
      }
      postForm('/api/miniapp/scheduled', {
        chat: $('scChat').value.trim(), text: $('scText').value.trim(),
        send_at: $('scWhen').value
      }, 'پیام زمان‌بندی شد');
    });
  PAGES.kwReply = function () {
    loading();
    apiSoft('/api/miniapp/kw-reply', { enabled: true, items: [] }).then(function (j) {
      var list = arr(j, ['items', 'rules']);
      view.innerHTML = head('پاسخ کلمه‌ای') +
        switchRow('kwOn', 'پاسخ خودکار کلمه‌ای', 'هر پیام دارای کلمه، همین پاسخ را می‌گیرد', !!j.enabled) +
        (list.length ? list.map(function (r) {
          return '<div class="card"><b>«' + esc(r.keyword) + '»</b>' +
            '<p class="muted">' + esc(r.reply) + '</p>' +
            '<div class="flex" style="gap:8px">' +
            '<button class="btn ghost small" type="button" data-kwedit="' + esc(r.id) + '">ویرایش</button>' +
            '<button class="btn ghost small" type="button" data-kwtgl="' + esc(r.id) + '">' +
            (r.is_active ? 'خاموش کن' : 'روشن کن') + '</button>' +
            '<button class="btn danger small" type="button" data-kwdel="' + esc(r.id) + '">حذف</button></div></div>';
        }).join('') : '<div class="empty">هنوز قانونی اضافه نشده.</div>') +
        '<div class="field"><label>کلمه کلیدی</label><input class="input" id="kwWord"></div>' +
        '<div class="field"><label>متن پاسخ</label><textarea class="input" id="kwText"></textarea></div>' +
        '<button class="btn primary block" type="button" id="kwAdd">افزودن قانون</button>';
      wireBack();
      $('kwOn').addEventListener('change', function (e) {
        postForm('/api/miniapp/kw-reply/toggle', { enabled: e.target.checked },
          e.target.checked ? 'پاسخ کلمه‌ای روشن شد' : 'پاسخ کلمه‌ای خاموش شد');
      });
      $('kwAdd').addEventListener('click', function () {
        if (!$('kwWord').value.trim() || !$('kwText').value.trim()) { toast('کلمه و پاسخ را وارد کن'); return; }
        postForm('/api/miniapp/kw-reply',
          { keyword: $('kwWord').value.trim(), reply: $('kwText').value.trim() },
          'قانون اضافه شد', function () { PAGES.kwReply(); });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-kwdel]'), function (b) {
        b.addEventListener('click', function () {
          postForm('/api/miniapp/kw-reply/delete', { id: Number(b.dataset.kwdel) },
            'قانون حذف شد', function () { PAGES.kwReply(); });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-kwtgl]'), function (b) {
        b.addEventListener('click', function () {
          var r = list.filter(function (x) { return String(x.id) === b.dataset.kwtgl; })[0];
          postForm('/api/miniapp/kw-reply/toggle',
            { rule_id: Number(b.dataset.kwtgl), active: !(r && r.is_active) },
            'وضعیت قانون عوض شد', function () { PAGES.kwReply(); });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-kwedit]'), function (b) {
        b.addEventListener('click', function () {
          var r = list.filter(function (x) { return String(x.id) === b.dataset.kwedit; })[0];
          if (!r) return;
          $('kwWord').value = r.keyword; $('kwText').value = r.reply;
          $('kwAdd').textContent = 'ذخیره ویرایش';
          $('kwAdd').onclick = function () {
            postForm('/api/miniapp/kw-reply/edit',
              { id: Number(r.id), keyword: $('kwWord').value.trim(), reply: $('kwText').value.trim() },
              'قانون ویرایش شد', function () { PAGES.kwReply(); });
          };
          $('kwText').focus();
        });
      });
    });
  };
  formPage('priceAlerts', 'هشدار قیمت',
    '<div class="field"><label>نماد کوین</label><input class="input" id="paSym" dir="ltr" placeholder="BTC"></div>' +
    '<div class="field"><label>قیمت هدف (دلار)</label><input class="input" id="paPrice" inputmode="decimal" dir="ltr"></div>',
    'ساخت هشدار', function () {
      if (!$('paSym').value.trim() || !$('paPrice').value.trim()) { toast('نماد و قیمت را وارد کن'); return; }
      postForm('/api/miniapp/price-alerts',
        { symbol: $('paSym').value.trim().toUpperCase(), target: Number($('paPrice').value) },
        'هشدار قیمت ساخته شد');
    });


  /* آیدی عددی گروه/کانال: لینک/@یوزرنیم ← کارت نتیجه همین‌جا */
  PAGES.chatId = function () {
    view.innerHTML = head('آیدی عددی گروه/کانال') +
      '<p class="muted">لینک عمومی، @یوزرنیم یا آیدی عددی گروه/کانال را بگذار؛ آیدی عددی کامل و خام و مالک (اگر تلگرام نشان بدهد) همین‌جا می‌آید. مالک پنهان، پنهان می‌ماند. داخل همان گروه هم می‌توانی بنویسی: .آیدی عددی گروه</p>' +
      '<div class="field"><label>لینک یا @یوزرنیم یا آیدی عددی</label>' +
      '<input class="input" id="ciChat" dir="ltr" placeholder="https://t.me/channel یا @group"></div>' +
      '<button class="btn primary block" type="button" id="ciGo">گرفتن آیدی عددی</button>' +
      '<div id="ciOut"></div>';
    wireBack(); wireRows();
    var pollTimer = null, pollLeft = 0;
    function kv(label, value, copyVal) {
      return '<div class="kv"><span>' + esc(label) + '</span><b' +
        (copyVal ? ' class="copyable" data-copy="' + esc(copyVal) + '"' : '') +
        ' dir="ltr">' + esc(value) + '</b></div>';
    }
    function renderItem(it) {
      if (!it) return '';
      if (it.status === 'pending' || it.status === 'running') {
        return '<div class="card">' +
          progHtml(45, '🪪 در حال گرفتن آیدی عددی گروه/کانال…') + '</div>';
      }
      if (it.status === 'failed') {
        return '<div class="card"><b>آیدی عددی گرفته نشد</b>' +
          '<p class="muted">' + esc(it.result || '') + '</p></div>';
      }
      var d = (it.data && typeof it.data === 'object') ? it.data : null;
      if (!d) return '<div class="card">' + esc(it.result || '') + '</div>';
      var html = '<div class="card"><b>🪪 آیدی عددی ' +
        esc(d.kind_fa || '') + (d.title ? ' — ' + esc(d.title) : '') +
        '</b>';
      if (d.username) html += kv('یوزرنیم', '@' + d.username, '@' + d.username);
      html += kv('آیدی عددی کامل', plainId(d.marked_id), plainId(d.marked_id));
      html += kv('آیدی خام', plainId(d.raw_id), plainId(d.raw_id));
      if (d.members_count != null) {
        html += '<div class="kv"><span>اعضا/مشترک‌ها</span><b>' +
          faNum(d.members_count, 0) + '</b></div>';
      }
      if (d.owner) {
        html += '<div class="kv"><span>👑 مالک</span><b>' +
          esc(d.owner.name || '') +
          (d.owner.username ? ' (@' + esc(d.owner.username) + ')' : '') +
          '</b></div>' + kv('آیدی عددی مالک', plainId(d.owner.id),
                             plainId(d.owner.id));
      } else if (d.kind !== 'user') {
        html += '<p class="muted">👑 مالک: تلگرام مالک این گروه/کانال را نشان نمی‌دهد؛ پنهان است و نمی‌شود پیدایش کرد.</p>';
      }
      html += '<p class="muted">روی آیدی عددی بزن تا کپی شود.</p></div>';
      return html;
    }
    function load() {
      return apiSoft('/api/miniapp/chat-id', { items: [] })
        .then(function (j) {
          var items = (j && j.items) || [];
          $('ciOut').innerHTML = items.length
            ? items.slice(0, 5).map(renderItem).join('')
            : '<div class="empty">هنوز درخواستی ثبت نشده.</div>';
          return items.some(function (it) {
            return it.status === 'pending' || it.status === 'running';
          });
        })
        .catch(function (e) { $('ciOut').innerHTML = errBox(e); return false; });
    }
    function poll() {
      clearTimeout(pollTimer); pollLeft = 30;
      (function step() {
        if (!$('ciOut')) return;
        load().then(function (busy) {
          if (busy && pollLeft-- > 0 && $('ciOut')) {
            pollTimer = setTimeout(step, 2000);
          }
        });
      })();
    }
    $('ciGo').addEventListener('click', function () {
      var ref = $('ciChat').value.trim();
      if (!ref) { toast('لینک، @یوزرنیم یا آیدی عددی را وارد کن'); return; }
      postForm('/api/miniapp/chat-id', { chat_ref: ref },
        'درخواست آیدی عددی ثبت شد', function () { poll(); });
    });
    load();
  };

  /* پاکسازی حساب‌های حذف‌شده: اسکن → پیش‌نمایش → تایید → حذف */
  PAGES.deletedCleanup = function () {
    view.innerHTML = head('پاکسازی حذف‌شده‌ها') +
      '<p class="muted">چت‌ها و مخاطب‌هایی که حسابشان حذف شده (Deleted Account) پیدا می‌شوند؛ اول اسکن و فهرست را می‌بینی و فقط بعد از تایید تو پاک می‌شوند. حذف برگشت ندارد.</p>' +
      '<button class="btn primary block" type="button" id="dcScan">اسکن کن</button>' +
      '<div id="dcOut"><div class="loading"><div class="spin"></div></div></div>';
    wireBack();
    var kindFa = { dialog: 'گفتگو', contact: 'مخاطب', both: 'گفتگو و مخاطب' };
    var stFa = { pending: 'در صف', running: 'در حال انجام', done: 'انجام شد', failed: 'ناموفق' };
    function render(j) {
      var items = (j && j.items) || [];
      var scan = null;
      for (var i = 0; i < items.length; i++) {
        if (items[i].action === 'scan' && items[i].status === 'done') { scan = items[i]; break; }
      }
      var html = '';
      var busyItem = items.filter(function (it) {
        return it.status === 'pending' || it.status === 'running';
      })[0];
      if (busyItem) {
        html += '<div class="card">' + progHtml(
          busyItem.progress_pct,
          busyItem.action === 'scan'
            ? '⏳ در حال اسکن حساب‌های حذف‌شده…'
            : '⏳ در حال حذف حساب‌های حذف‌شده…',
          busyItem.progress_done, busyItem.progress_total) + '</div>';
      }
      if (scan) {
        html += '<div class="card"><b>' + faNum(scan.found_count, 0) +
          ' حساب حذف‌شده پیدا شد</b>';
        (scan.preview || []).slice(0, 50).forEach(function (it) {
          html += '<div class="ic-row"><span class="ic-main">' +
            '<span class="ic-name">' + esc(it.name || 'حساب حذف‌شده') +
            '</span><span class="ic-meta">' +
            esc(kindFa[it.kind] || it.kind || '') + '</span></span>' +
            '<b class="ic-id" dir="ltr">' + esc(it.id) + '</b></div>';
        });
        if ((scan.preview || []).length > 50) {
          html += '<p class="muted">و ' + faNum(scan.preview.length - 50, 0) + ' مورد دیگر…</p>';
        }
        html += '</div>';
        if (scan.found_count > 0) {
          html += '<button class="btn danger block" type="button" id="dcRun">تایید و حذف همه</button>';
        }
      }
      if (items.length) {
        html += '<h2 class="sec">درخواست‌های اخیر</h2><div class="card">' +
          items.slice(0, 5).map(function (it) {
            return '<div class="kv"><span>' +
              esc(it.action === 'scan' ? 'اسکن' : 'حذف') + ' — ' +
              esc(stFa[it.status] || it.status) + '</span><b>' +
              esc(it.action === 'scan'
                ? faNum(it.found_count, 0) + ' پیدا شد'
                : faNum(it.deleted_count, 0) + ' حذف شد') + '</b></div>' +
              (it.result ? '<p class="muted">' + esc(it.result) + '</p>' : '');
          }).join('') + '</div>';
      } else {
        html += '<div class="empty">هنوز اسکنی انجام نشده.</div>';
      }
      $('dcOut').innerHTML = html;
      var run = $('dcRun');
      if (run && scan) run.addEventListener('click', function () {
        askConfirm('پاکسازی حذف‌شده‌ها',
          faNum(scan.found_count, 0) + ' گفتگو/مخاطب حذف‌شده از اکانتت پاک شود؟ برگشت ندارد.',
          function () {
            postForm('/api/miniapp/deleted-cleanup',
              { action: 'run', scan_id: scan.id },
              'حذف ثبت شد', function () { poll(); });
          });
      });
    }
    var pollTimer = null, pollLeft = 0;
    function load() {
      return apiSoft('/api/miniapp/deleted-cleanup', { items: [] })
        .then(function (j) {
          render(j);
          return ((j && j.items) || []).some(function (it) {
            return it.status === 'pending' || it.status === 'running';
          });
        })
        .catch(function (e) { $('dcOut').innerHTML = errBox(e); return false; });
    }
    function poll() {
      clearTimeout(pollTimer); pollLeft = 40;
      (function step() {
        if (!$('dcOut')) return;
        load().then(function (busy) {
          if (busy && pollLeft-- > 0 && $('dcOut')) {
            pollTimer = setTimeout(step, 2000);
          }
        });
      })();
    }
    $('dcScan').addEventListener('click', function () {
      postForm('/api/miniapp/deleted-cleanup', { action: 'scan' },
        'اسکن ثبت شد', function () { poll(); });
    });
    load();
  };

  /* حذف گروه/کانال بی‌فعالیت: بازه دلخواه ۱ تا ۲۴ ماه ← اسکن ←
     پیش‌نمایش (نام، نوع، آخرین فعالیت، اعضا) ← انتخاب موردها ←
     تایید با هشدار برگشت‌ناپذیر ← خروج فقط از انتخاب‌شده‌ها */
  function inactivePage(page, kind, title, noun) {
    PAGES[page] = function () {
      var monthOpts = '';
      for (var m = 1; m <= 24; m++) {
        monthOpts += '<option value="' + m + '"' +
          (m === 2 ? ' selected' : '') + '>' + m + ' ماه' +
          (m === 12 ? ' (1 سال)' : m === 24 ? ' (2 سال)' : '') +
          '</option>';
      }
      view.innerHTML = head(title) +
        '<p class="muted">بازه بی‌فعالیتی را انتخاب کن (1 ماه تا 2 سال)؛ ' +
        noun + 'هایی که در آن بازه هیچ فعالیتی نداشتند پیدا می‌شوند. ' +
        'اول فهرست را می‌بینی، موردها را خودت انتخاب می‌کنی و فقط ' +
        'بعد از تایید از همان‌ها خارج می‌شوی. خروج برگشت ندارد.</p>' +
        '<div class="field"><label>بازه بی‌فعالیتی</label>' +
        '<select class="input" id="icMonths">' + monthOpts + '</select></div>' +
        '<button class="btn primary block" type="button" id="icScan">اسکن کن</button>' +
        '<div id="icOut"><div class="loading"><div class="spin"></div></div></div>';
      wireBack();
      var stFa = { pending: 'در صف', running: 'در حال انجام', done: 'انجام شد', failed: 'ناموفق' };
      var pollTimer = null, pollLeft = 0;
      function render(j) {
        var out = $('icOut'); if (!out) return;
        var items = ((j && j.items) || []).filter(function (it) { return it.kind === kind; });
        var scan = null;
        for (var i = 0; i < items.length; i++) {
          if (items[i].action === 'scan' && items[i].status === 'done') { scan = items[i]; break; }
        }
        var busy = items.some(function (it) {
          return it.status === 'pending' || it.status === 'running';
        });
        var html = '';
        if (busy) {
          var busyItem = items.filter(function (it) {
            return it.status === 'pending' || it.status === 'running';
          })[0] || {};
          html += '<div class="card">' + progHtml(
            busyItem.progress_pct,
            busyItem.action === 'run'
              ? '⏳ در حال خروج از ' + noun + '‌های بی‌فعالیت…'
              : '⏳ در حال اسکن ' + noun + '‌های بی‌فعالیت…',
            busyItem.progress_done, busyItem.progress_total) + '</div>';
        }
        if (scan) {
          var preview = scan.preview || [];
          html += '<div class="card"><b>' + faNum(scan.found_count, 0) + ' ' + noun +
            ' بی‌فعالیت پیدا شد</b>' +
            (scan.months ? '<p class="muted">بازه: ' + faNum(scan.months, 0) +
              ' ماه بدون فعالیت</p>' : '') +
            (preview.length
              ? '<p class="muted">موردهایی که می‌خواهی از آن‌ها خارج شوی را انتخاب کن:</p>'
              : '');
          preview.forEach(function (it) {
            var last = it.last_activity ? String(it.last_activity).slice(0, 10) : '—';
            var typeFa = it.kind === 'channel' ? 'کانال' : 'گروه';
            html += '<label class="ic-row">' +
              '<input class="ic-check" type="checkbox" value="' +
              esc(it.id) + '">' +
              '<span class="ic-main"><span class="ic-name">' +
              esc(it.name || noun) + '</span>' +
              '<span class="ic-meta">' + typeFa +
              (it.username
                ? ' · <span dir="ltr">@' + esc(it.username) + '</span>' : '') +
              (it.members_count != null
                ? ' · ' + faNum(it.members_count, 0) + ' عضو' : '') +
              '</span>' +
              '<span class="ic-meta">آخرین فعالیت: ' +
              '<span dir="ltr">' + esc(last) + '</span> · ' +
              faNum(it.days_inactive, 0) + ' روز بی‌فعالیت</span>' +
              '</span></label>';
          });
          html += '</div>';
          if (preview.length) {
            html += '<div class="ic-actions">' +
              '<button class="btn ghost block" type="button" id="icAll">انتخاب همه</button>' +
              '<button class="btn danger block" type="button" id="icRun">تایید و خروج از انتخاب‌شده‌ها</button></div>';
          }
        }
        if (items.length) {
          html += '<h2 class="sec">درخواست‌های اخیر</h2><div class="card">' +
            items.slice(0, 5).map(function (it) {
              return '<div class="kv"><span>' +
                esc(it.action === 'scan' ? 'اسکن' : 'خروج') + ' — ' +
                esc(stFa[it.status] || it.status) + '</span><b>' +
                esc(it.action === 'scan'
                  ? faNum(it.found_count, 0) + ' پیدا شد'
                  : faNum(it.deleted_count, 0) + ' خارج شد') + '</b></div>' +
                (it.result ? '<p class="muted">' + esc(it.result) + '</p>' : '');
            }).join('') + '</div>';
        } else if (!busy) {
          html += '<div class="empty">هنوز اسکنی انجام نشده.</div>';
        }
        out.innerHTML = html;
        var all = $('icAll');
        if (all) all.addEventListener('click', function () {
          var boxes = out.querySelectorAll('.ic-check');
          var anyOff = Array.prototype.some.call(boxes, function (b) {
            return !b.checked;
          });
          Array.prototype.forEach.call(boxes, function (b) {
            b.checked = anyOff;
          });
          all.textContent = anyOff ? 'لغو انتخاب همه' : 'انتخاب همه';
        });
        var run = $('icRun');
        if (run && scan) run.addEventListener('click', function () {
          var selected = Array.prototype.map.call(
            out.querySelectorAll('.ic-check:checked'),
            function (b) { return Number(b.value); });
          if (!selected.length) {
            toast('اول موردها را انتخاب کن'); return;
          }
          askConfirm(title,
            'از ' + faNum(selected.length, 0) + ' ' + noun +
            ' انتخاب‌شده خارج شوی؟ ⚠️ این کار برگشت ندارد؛ برای ' +
            'برگشت باید دوباره عضو شوی.',
            function () {
              postForm('/api/miniapp/inactive-cleanup',
                { kind: kind, action: 'run', scan_id: scan.id,
                  selected_ids: selected },
                'خروج ثبت شد', function () { poll(); });
            }, 'بله، خارج شو');
        });
        return busy;
      }
      function load() {
        return apiSoft('/api/miniapp/inactive-cleanup?kind=' + kind,
          { items: [] })
          .then(render)
          .catch(function (e) {
            var out = $('icOut'); if (out) out.innerHTML = errBox(e);
            return false;
          });
      }
      function poll() {
        clearTimeout(pollTimer); pollLeft = 30;
        (function step() {
          if (!$('icOut')) return;
          load().then(function (busy) {
            if (busy && pollLeft-- > 0 && $('icOut')) {
              pollTimer = setTimeout(step, 2000);
            }
          });
        })();
      }
      $('icScan').addEventListener('click', function () {
        postForm('/api/miniapp/inactive-cleanup',
          { kind: kind, action: 'scan',
            months: Number($('icMonths').value) },
          'اسکن ثبت شد', function () { poll(); });
      });
      load();
    };
  }
  inactivePage('inactiveChannels', 'channel', 'حذف کانال‌های بی‌فعالیت', 'کانال');
  inactivePage('inactiveGroups', 'group', 'حذف گروه‌های بی‌فعالیت', 'گروه');

  function textsPage(page, title, kind) {
    PAGES[page] = function () {
      loading();
      apiSoft('/api/miniapp/reply-texts', { enemy: [], friend: [] }).then(function (j) {
        var list = arr(j, [kind, 'items', 'texts']);
        view.innerHTML = head(title) +
          '<p class="muted">متن‌ها را خودت اضافه و حذف می‌کنی؛ هر پیام یکی از همین‌ها جواب می‌گیرد.</p>' +
          (list.length ? list.map(function (t, i) {
            var text = typeof t === 'string' ? t : (t.text || '');
            return '<div class="card flex" style="align-items:center"><span style="flex:1">' + esc(text) + '</span>' +
              '<button class="btn ghost small" type="button" data-edit="' + i + '">ویرایش</button>' +
              '<button class="btn danger small" type="button" data-del="' + i + '">حذف</button></div>';
          }).join('') : '<div class="empty">هنوز متنی اضافه نشده.</div>') +
          '<div class="field"><label>متن تازه</label><textarea class="input" id="rtText"></textarea></div>' +
          '<button class="btn primary block" type="button" id="rtAdd">افزودن متن</button>';
        wireBack();
        $('rtAdd').addEventListener('click', function () {
          var text = $('rtText').value.trim();
          if (!text) { toast('متن را وارد کن'); return; }
          postForm('/api/miniapp/reply-texts', { kind: kind, text: text }, 'متن اضافه شد',
            function () { PAGES[page](); });
        });
        Array.prototype.forEach.call(view.querySelectorAll('[data-edit]'), function (b) {
          b.addEventListener('click', function () {
            var t = list[Number(b.dataset.edit)] || {};
            $('rtText').value = typeof t === 'string' ? t : (t.text || '');
            $('rtAdd').textContent = 'ذخیره ویرایش';
            $('rtAdd').onclick = function () {
              var text = $('rtText').value.trim();
              if (!text) { toast('متن را وارد کن'); return; }
              postForm('/api/miniapp/reply-texts/edit',
                { kind: kind, id: Number(t.id), text: text }, 'متن ویرایش شد',
                function () { PAGES[page](); });
            };
            $('rtText').focus();
          });
        });
        Array.prototype.forEach.call(view.querySelectorAll('[data-del]'), function (b) {
          b.addEventListener('click', function () {
            postForm('/api/miniapp/reply-texts/delete',
              { kind: kind, id: Number((list[Number(b.dataset.del)] || {}).id) }, 'متن حذف شد',
              function () { PAGES[page](); });
          });
        });
      });
    };
  }
  PAGES.replyTexts = function () {
    view.innerHTML = head('دوست و دشمن') +
      row(ICON.users, 'red', 'متن‌های دشمن', 'افزودن و حذف متن پاسخ دشمن', 'enemyTexts') +
      row(ICON.users, 'green', 'متن‌های دوست', 'افزودن و حذف متن پاسخ دوست', 'friendTexts');
    wireBack(); wireRows();
  };
  textsPage('enemyTexts', 'متن‌های دشمن', 'enemy');
  textsPage('friendTexts', 'متن‌های دوست', 'friend');

  PAGES.offline = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/offline-reply', { enabled: false, texts: [] }),
      apiSoft('/api/miniapp/p2/afk', { afk: { enabled: false, message: '' } })
    ]).then(function (res) {
      var j = res[0], afk = (res[1] && res[1].afk) || {};
      var list = arr(j, ['items', 'texts']);
      var enabled = j.enabled != null ? j.enabled : (j.settings || {}).enabled;
      view.innerHTML = head('پاسخ آفلاین') +
        switchRow('offOn', 'پاسخ خودکار آفلاین', 'وقتی آفلاینی به پیام پیوی جواب می‌دهد', !!enabled) +
        (list.length ? list.map(function (t, i) {
          var text = typeof t === 'string' ? t : t.text || '';
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' + esc(text) + '</span>' +
            '<button class="btn ghost small" type="button" data-offedit="' + i + '">ویرایش</button>' +
            '<button class="btn danger small" type="button" data-offdel="' + i + '">حذف</button></div>';
        }).join('') : '<div class="empty">هنوز متنی اضافه نشده.</div>') +
        '<div class="field"><label>متن تازه</label><textarea class="input" id="offText"></textarea></div>' +
        '<button class="btn primary block" type="button" id="offAdd">افزودن متن</button>' +
        '<h2 class="sec">حالت غایب (AFK)</h2>' +
        switchRow('afkOn', 'حالت غایب', 'متن AFK را خودت بنویس و ویرایش کن', !!afk.enabled) +
        '<div class="field"><label>متن AFK</label><textarea class="input" id="afkText">' +
        esc(afk.message || '') + '</textarea></div>' +
        '<button class="btn primary block" type="button" id="afkSave">ذخیره متن AFK</button>';
      wireBack();
      $('offOn').addEventListener('change', function (e) {
        postForm('/api/miniapp/offline-reply/settings', { enabled: e.target.checked },
          e.target.checked ? 'پاسخ آفلاین روشن شد' : 'پاسخ آفلاین خاموش شد');
      });
      $('offAdd').addEventListener('click', function () {
        var text = $('offText').value.trim();
        if (!text) { toast('متن را وارد کن'); return; }
        postForm('/api/miniapp/offline-reply/texts', { text: text }, 'متن اضافه شد',
          function () { PAGES.offline(); });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-offdel]'), function (b) {
        b.addEventListener('click', function () {
          postForm('/api/miniapp/offline-reply/texts/delete',
            { id: Number((list[Number(b.dataset.offdel)] || {}).id) }, 'متن حذف شد',
            function () { PAGES.offline(); });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-offedit]'), function (b) {
        b.addEventListener('click', function () {
          var t = list[Number(b.dataset.offedit)] || {};
          $('offText').value = typeof t === 'string' ? t : (t.text || '');
          $('offAdd').textContent = 'ذخیره ویرایش';
          $('offAdd').onclick = function () {
            var text = $('offText').value.trim();
            if (!text) { toast('متن را وارد کن'); return; }
            postForm('/api/miniapp/offline-reply/texts/edit',
              { id: Number(t.id), text: text }, 'متن ویرایش شد',
              function () { PAGES.offline(); });
          };
          $('offText').focus();
        });
      });
      function saveAfk() {
        postForm('/api/miniapp/p2/afk',
          { enabled: $('afkOn').checked, message: $('afkText').value.trim() },
          'متن AFK ذخیره شد', function () { PAGES.offline(); });
      }
      $('afkSave').addEventListener('click', saveAfk);
      $('afkOn').addEventListener('change', saveAfk);
    });
  };

  /* منشی خودکار: متن خوش‌آمد و پاسخ را خود کاربر می‌نویسد/ویرایش/حذف می‌کند */
  PAGES.secretary = function () {
    loading();
    apiSoft('/api/miniapp/p2/secretary', { secretary: {} }).then(function (j) {
      var sec = j.secretary || {};
      view.innerHTML = head('منشی خودکار') +
        '<p class="muted">خارج از ساعت کاری، اول متن خوش‌آمد و بعد متن پاسخ تو ارسال می‌شود. {name} یعنی نام فرستنده.</p>' +
        switchRow('secOn', 'منشی خودکار', 'پاسخ به پیام‌ها وقتی در دسترس نیستی', !!sec.enabled) +
        '<div class="field"><label>متن خوش‌آمد</label><textarea class="input" id="secWelcome">' +
        esc(sec.welcome_message || '') + '</textarea></div>' +
        '<div class="field"><label>متن پاسخ منشی</label><textarea class="input" id="secAway">' +
        esc(sec.away_message || '') + '</textarea></div>' +
        '<div class="field"><label>شروع ساعت کاری</label><input class="input" id="secStart" type="time" value="' +
        esc(sec.work_start || '09:00') + '"></div>' +
        '<div class="field"><label>پایان ساعت کاری</label><input class="input" id="secEnd" type="time" value="' +
        esc(sec.work_end || '18:00') + '"></div>' +
        '<div class="field"><label>مدت روشن ماندن منشی (1 تا 12 ساعت، بعد خودش خاموش می‌شود)</label>' +
        '<div class="chips" id="secDur">' +
        [1,2,3,4,5,6,7,8,9,10,11,12].map(function (h) {
          return '<button class="chip" type="button" data-h="' + h + '">' + h + ' ساعت</button>';
        }).join('') +
        '<button class="chip" type="button" data-h="0">بدون محدودیت</button></div>' +
        (sec.remaining_seconds ? '<p class="muted">⏱ حدود ' + Math.max(1, Math.round(sec.remaining_seconds / 3600)) + ' ساعت دیگر خودش خاموش می‌شود.</p>' : '') +
        '</div>' +
        '<button class="btn primary block" type="button" id="secSave">ذخیره منشی</button>' +
        '<button class="btn danger block" type="button" id="secClear">حذف متن‌های منشی</button>';
      wireBack();
      var secDur = null;
      Array.prototype.forEach.call(document.querySelectorAll('#secDur .chip'), function (c) {
        c.addEventListener('click', function () {
          secDur = parseInt(c.getAttribute('data-h'), 10);
          Array.prototype.forEach.call(document.querySelectorAll('#secDur .chip'), function (x) { x.classList.remove('active'); });
          c.classList.add('active');
          $('secOn').checked = true;
        });
      });
      function save(welcome, away) {
        var body = {
          enabled: $('secOn').checked,
          welcome_message: welcome, away_message: away,
          work_start: $('secStart').value || '09:00',
          work_end: $('secEnd').value || '18:00'
        };
        if (secDur !== null) body.duration_hours = secDur;
        postForm('/api/miniapp/p2/secretary', body,
          'منشی ذخیره شد', function () { PAGES.secretary(); });
      }
      $('secSave').addEventListener('click', function () {
        save($('secWelcome').value.trim(), $('secAway').value.trim());
      });
      $('secClear').addEventListener('click', function () { save('', ''); });
    });
  };

  PAGES.tracker = function () {
    loading();
    apiSoft('/api/miniapp/tracker', { enabled: false, log: [] }).then(function (j) {
      var items = arr(j, ['log', 'items', 'events', 'logs']).filter(function (it) { return (it.old_text || '').trim() || (it.new_text || '').trim() || it.media_type; });
      view.innerHTML = head('ضدحذف و ضدویرایش') +
        switchRow('trackerOn', 'ضدحذف و ضدویرایش (پیوی و گروه)',
          'فقط ریپلای به پیام خودت که حذف یا ویرایش شده اینجا می‌آید؛ با .پیام حذف کرده هم دیده می‌شود', !!j.enabled) +
        (items.length ? '<p class="notif-hint">برای انتخاب و حذف، روی کارت نگه دار</p>' + selBarHtml() + items.map(function (it) {
          return '<div class="card tracker-card" data-id="' + esc(it.id) + '">' +
            '<div class="notif-top"><input class="sel-check" type="checkbox" aria-label="انتخاب"><b>' +
            esc(it.kind_fa || (it.kind === 'edited' ? 'ویرایش شد' : 'حذف شد')) + '</b></div>' +
            ((it.old_text || it.new_text) ? '<p class="muted">' + esc(it.old_text || '') +
              (it.new_text ? '<br>⬇️ ' + esc(it.new_text) : '') + '</p>' : '') +
            '<small class="muted">' + esc(it.sender_name || it.from_name || '') + '</small></div>';
        }).join('') : '<div class="empty">هنوز چیزی ثبت نشده؛ فقط ریپلای به پیام خودت که حذف یا ویرایش شود اینجا می‌آید.</div>') +
        (items.length
          ? '<button class="btn danger block" type="button" id="trackerClear">پاک کردن لاگ</button>' : '');
      wireBack();
      var _tbar = view.querySelector('.sel-bar');
      if (_tbar) wireLongPressSelect(view, '.tracker-card', _tbar, function (sel) {
        askConfirm('مطمئنی؟', faNum(sel.length, 0) + ' مورد حذف شود؟', function () {
          api('/api/miniapp/tracker/delete',
            { method: 'POST', body: { ids: sel.map(function (c) { return Number(c.dataset.id); }) } })
            .then(function () { toast('حذف شد'); PAGES.tracker(); })
            .catch(function (err) { toast(err.message); });
        }, 'تأیید', 'لغو');
      });
      $('trackerOn').addEventListener('change', function (e) {
        api('/api/miniapp/tracker', { method: 'POST', body: { enabled: e.target.checked } })
          .then(function () { toast(e.target.checked ? 'ضدحذف روشن شد' : 'ضدحذف خاموش شد'); })
          .catch(function (err) { e.target.checked = !e.target.checked; toast(err.message); });
      });
      var clr = $('trackerClear');
      if (clr) clr.addEventListener('click', function () {
        askConfirm('پاک کردن لاگ', 'لاگ ضدحذف پاک شود؟', function () {
          postForm('/api/miniapp/tracker/clear', {}, 'لاگ پاک شد',
            function () { PAGES.tracker(); });
        });
      });
    });
  };
  PAGES.selfFeatures = function () {
    loading();
    apiSoft('/api/miniapp/self-features', {}).then(function (j) {
      var defs = [
        ['auto_read_pv', 'تیک خودکار پیوی', 'پیام‌های پیوی خودکار خوانده می‌شوند'],
        ['auto_read_group', 'تیک خودکار گروه', 'پیام‌های گروه خودکار خوانده می‌شوند'],
        ['auto_read_channel', 'تیک خودکار کانال', 'پست‌های کانال خودکار خوانده می‌شوند'],
        ['silence_all', 'سکوت همه پیوی‌ها', 'پیام‌های پیوی بی‌صدا حذف می‌شوند'],
        ['login_code_guard', 'محافظت ورود', 'کد ورود تازه خودکار منقضی می‌شود']
      ];
      view.innerHTML = head('قابلیت‌های سلف') + defs.map(function (d) {
        return switchRow('sf_' + d[0], d[1], d[2], !!j[d[0]]);
      }).join('') +
        '<p class="muted">همین وضعیت از دکمه‌ی پنل ربات و دستور نقطه‌دار هم عوض می‌شود.</p>';
      wireBack();
      defs.forEach(function (d) {
        $('sf_' + d[0]).addEventListener('change', function (e) {
          var body = {}; body[d[0]] = e.target.checked;
          api('/api/miniapp/self-features', { method: 'POST', body: body })
            .then(function () { toast('ذخیره شد'); })
            .catch(function (err) { e.target.checked = !e.target.checked; toast(err.message); });
        });
      });
    });
  };
  genericList('favorites', 'علاقه‌مندی‌ها', '/api/miniapp/favorites',
    ['items', 'favorites', 'symbols'], function (it) {
      return '<div class="card"><b>' + esc(typeof it === 'string' ? it : (it.symbol || it.name || '')) + '</b></div>';
    }, 'کوین ستاره‌داری نیست.');
  PAGES.backup = function () {
    loading();
    apiSoft('/api/miniapp/settings-backup', { items: [], settings: { enabled: false } }).then(function (j) {
      var list = arr(j, ['items', 'backups']);
      var bkEnabled = j.enabled != null ? j.enabled
        : ((j.settings || {}).enabled != null ? j.settings.enabled : j.auto);
      view.innerHTML = head('پشتیبان تنظیمات') +
        switchRow('bkAuto', 'بکاپ خودکار تنظیمات', '', !!bkEnabled) +
        (list.length ? list.map(function (b) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' +
            esc(b.created_at || b.name || 'بکاپ') + '</span>' +
            '<button class="btn ghost small" type="button" data-restore="' + esc(b.id || '') + '">بازیابی</button></div>';
        }).join('') : '<div class="empty">بکاپی نیست.</div>') +
        '<button class="btn primary block" type="button" id="bkNow">بکاپ بگیر</button>';
      wireBack();
      $('bkNow').addEventListener('click', function () {
        postForm('/api/miniapp/settings-backup', {}, 'بکاپ گرفته شد', function () { PAGES.backup(); });
      });
      $('bkAuto').addEventListener('change', function (e) {
        postForm('/api/miniapp/settings-backup/settings', { enabled: e.target.checked }, 'ذخیره شد');
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-restore]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('بازیابی بکاپ', 'تنظیمات این بکاپ برگردد؟', function () {
            postForm('/api/miniapp/settings-backup/restore', { id: b.dataset.restore }, 'بازیابی شد');
          });
        });
      });
    });
  };

  /* ── برابری مینی‌اپ با پنل/دستور: صفحات فاز2 روی بک‌اند مشترک ──
     هر صفحه به همان /api/miniapp/p2/* وصل است که دستور نقطه‌دار و
     دکمه پنل هم از همان جدول‌ها می‌خوانند؛ هیچ state جدا ساخته نمی‌شود. */
  function cmdHint(cmd) {
    return '<p class="muted center">دستور در چت: <span class="cmd" data-copy="' +
      esc(cmd) + '">' + esc(cmd) + '</span></p>';
  }
  function delBtn(attr, id) {
    return '<button class="btn danger small" type="button" ' + attr + '="' +
      esc(id) + '">حذف</button>';
  }
  function wireDel(attr, path, reload) {
    Array.prototype.forEach.call(view.querySelectorAll('[' + attr + ']'), function (b) {
      b.addEventListener('click', function () {
        postForm(path, { id: Number(b.getAttribute(attr)) }, 'حذف شد', reload);
      });
    });
  }
  function listCards(items, render, empty) {
    return items.length ? items.map(render).join('')
      : '<div class="empty">' + esc(empty) + '</div>';
  }

  PAGES.voice = function () {
    loading();
    apiSoft('/api/miniapp/p2/voice/status', { jobs: [] }).then(function (j) {
      var jobs = arr(j, ['jobs', 'items']);
      view.innerHTML = head('ویس به متن و متن به ویس') +
        '<p class="muted">برای ویس به متن، روی ویس در تلگرام ریپلای بزن و بنویس <b>.ویس به متن</b>؛ متن اینجا هم می‌آید. متن به ویس را همین‌جا بساز.</p>' +
        '<div class="field"><label>متن برای ساخت ویس</label><textarea class="input" id="vcText"></textarea></div>' +
        '<button class="btn primary block" type="button" id="vcGo">ساخت ویس</button>' +
        '<h2 class="sec">کارهای اخیر</h2>' +
        listCards(jobs, function (it) {
          return '<div class="card"><b>' + esc(it.kind === 'tts' ? 'متن به ویس' : 'ویس به متن') +
            '</b><p class="muted">' + esc(it.result || it.status || '') + '</p></div>';
        }, 'هنوز کاری ثبت نشده.') + cmdHint('.ویس به متن');
      wireBack(); wireCopy();
      $('vcGo').addEventListener('click', function () {
        var text = $('vcText').value.trim();
        if (!text) { toast('متن را وارد کن'); return; }
        postForm('/api/miniapp/p2/voice/tts', { text: text }, 'در صف ساخت ویس قرار گرفت',
          function () { PAGES.voice(); });
      });
    });
  };

  PAGES.downloader = function () {
    loading();
    apiSoft('/api/miniapp/p2/download/list', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('دانلودر') +
        '<p class="muted">لینک اینستاگرام، یوتیوب یا تیک‌تاک را بگذار؛ ویدیو دانلود و داخل ربات برایت ارسال می‌شود.</p>' +
        '<div class="field"><label>لینک</label><input class="input" id="dlUrl" dir="ltr" placeholder="https://…"></div>' +
        '<button class="btn primary block" type="button" id="dlGo">دانلود کن</button>' +
        '<h2 class="sec">دانلودهای من</h2>' +
        listCards(items, function (it) {
          return '<div class="card"><b>' + esc(it.platform || 'لینک') + '</b>' +
            '<p class="muted" dir="ltr">' + esc(it.url || '') + '</p>' +
            '<small class="muted">' + esc(it.status || '') + ' ' + esc(it.note || '') + '</small></div>';
        }, 'دانلودی نیست.') + cmdHint('.دانلود');
      wireBack(); wireCopy();
      $('dlGo').addEventListener('click', function () {
        var url = $('dlUrl').value.trim();
        if (!url) { toast('لینک را وارد کن'); return; }
        postForm('/api/miniapp/p2/download', { url: url }, 'دانلود شروع شد؛ ویدیو داخل ربات ارسال می‌شود',
          function () { PAGES.downloader(); });
      });
    });
  };

  PAGES.autoReply = function () {
    loading();
    apiSoft('/api/miniapp/p2/auto-replies', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('پاسخ خودکار ساده') +
        listCards(items, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>«' +
            esc(it.keyword || it.trigger || '') + '»</b><br><small class="muted">' +
            esc(it.reply || '') + '</small></span>' + delBtn('data-ardel', it.id) + '</div>';
        }, 'پاسخ خودکاری نیست.') +
        '<div class="field"><label>کلمه</label><input class="input" id="arKw"></div>' +
        '<div class="field"><label>پاسخ</label><textarea class="input" id="arRep"></textarea></div>' +
        '<button class="btn primary block" type="button" id="arAdd">افزودن پاسخ</button>' +
        cmdHint('.پاسخ خودکار');
      wireBack(); wireCopy();
      wireDel('data-ardel', '/api/miniapp/p2/auto-replies/delete', function () { PAGES.autoReply(); });
      $('arAdd').addEventListener('click', function () {
        if (!$('arKw').value.trim() || !$('arRep').value.trim()) { toast('کلمه و پاسخ را وارد کن'); return; }
        postForm('/api/miniapp/p2/auto-replies',
          { trigger: $('arKw').value.trim(), reply: $('arRep').value.trim() },
          'پاسخ خودکار ثبت شد', function () { PAGES.autoReply(); });
      });
    });
  };

  PAGES.groupManage = function () {
    view.innerHTML = head('مدیریت گروه و ضداسپم') +
      '<p class="muted">آیدی عددی گروه را بده و ضداسپم/ضدلینک را روشن یا خاموش کن؛ همین تنظیم با دستور نقطه‌دار هم یکی است.</p>' +
      '<div class="field"><label>آیدی عددی گروه</label><input class="input" id="gmChat" dir="ltr" placeholder="-100…"></div>' +
      '<button class="btn ghost block" type="button" id="gmLoad">خواندن تنظیمات ذخیره‌شده گروه</button>' +
      switchRow('gmSpam', 'ضداسپم', 'حذف خودکار پیام اسپم و لینک‌های زیاد', false) +
      switchRow('gmLink', 'ضدلینک', 'جلوگیری از لینک در گروه', false) +
      '<div class="field"><label>متن خوش‌آمد</label><textarea class="input" id="gmWelcome"></textarea></div>' +
      '<div class="field"><label>سقف اخطار</label><input class="input" id="gmWarn" type="number" value="3" min="1" max="10"></div>' +
      '<div class="field"><label>سکوت موقت (دقیقه)</label><input class="input" id="gmMute" type="number" value="10" min="1" max="1440"></div>' +
      '<button class="btn primary block" type="button" id="gmSave">ذخیره تنظیمات گروه</button>' +
      cmdHint('.ضداسپم');
    wireBack(); wireCopy();
    function gmLoad() {
      var chat = $('gmChat').value.trim();
      if (!chat) { toast('آیدی گروه را وارد کن'); return; }
      api('/api/miniapp/p2/group-settings?chat_id=' +
        encodeURIComponent(chat)).then(function (j) {
        var g = (j && j.settings) || {};
        $('gmSpam').checked = !!g.anti_spam;
        $('gmLink').checked = !!g.anti_link;
        $('gmWelcome').value = g.welcome_text || '';
        $('gmWarn').value = g.warn_limit || 3;
        $('gmMute').value = g.mute_minutes || 10;
        toast('تنظیمات ذخیره‌شده گروه خوانده شد');
      }).catch(function (e) { toast(e.message); });
    }
    $('gmLoad').addEventListener('click', gmLoad);
    $('gmChat').addEventListener('change', gmLoad);
    $('gmSave').addEventListener('click', function () {
      if (!$('gmChat').value.trim()) { toast('آیدی گروه را وارد کن'); return; }
      postForm('/api/miniapp/p2/group-settings', {
        chat_id: $('gmChat').value.trim(), anti_spam: $('gmSpam').checked,
        anti_link: $('gmLink').checked, welcome_text: $('gmWelcome').value.trim(),
        warn_limit: Number($('gmWarn').value) || 3,
        mute_minutes: Number($('gmMute').value) || 10
      }, 'تنظیمات گروه ذخیره شد');
    });
  };

  PAGES.autoForward = function () {
    loading();
    apiSoft('/api/miniapp/p2/auto-forward', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('فوروارد خودکار') +
        listCards(items, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1" dir="ltr">' +
            esc(it.from_chat || it.source_chat || '') + ' ← ' + esc(it.to_chat || it.target_chat || '') +
            '</span>' + delBtn('data-afdel', it.id) + '</div>';
        }, 'قانون فورواردی نیست.') +
        '<div class="field"><label>چت مبدا (آیدی عددی)</label><input class="input" id="afFrom" dir="ltr"></div>' +
        '<div class="field"><label>چت مقصد (آیدی عددی)</label><input class="input" id="afTo" dir="ltr"></div>' +
        '<button class="btn primary block" type="button" id="afAdd">افزودن قانون</button>' +
        cmdHint('.فوروارد خودکار');
      wireBack(); wireCopy();
      wireDel('data-afdel', '/api/miniapp/p2/auto-forward/delete', function () { PAGES.autoForward(); });
      $('afAdd').addEventListener('click', function () {
        if (!$('afFrom').value.trim() || !$('afTo').value.trim()) { toast('مبدا و مقصد را وارد کن'); return; }
        postForm('/api/miniapp/p2/auto-forward',
          { source_chat: $('afFrom').value.trim(), target_chat: $('afTo').value.trim() },
          'قانون فوروارد ثبت شد', function () { PAGES.autoForward(); });
      });
    });
  };

  PAGES.reminders = function () {
    loading();
    apiSoft('/api/miniapp/p2/reminders', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('یادآور') +
        listCards(items, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
            esc(it.text || '') + '</b><br><small class="muted">' +
            esc(it.remind_at || it.remind_ts || '') + '</small></span>' +
            delBtn('data-rmdel', it.id) + '</div>';
        }, 'یادآوری نیست.') +
        '<div class="field"><label>متن یادآور</label><input class="input" id="rmText"></div>' +
        '<div class="field"><label>زمان</label><input class="input" id="rmWhen" type="datetime-local"></div>' +
        '<button class="btn primary block" type="button" id="rmAdd">ثبت یادآور</button>' +
        cmdHint('.یادآور');
      wireBack(); wireCopy();
      wireDel('data-rmdel', '/api/miniapp/p2/reminders/delete', function () { PAGES.reminders(); });
      $('rmAdd').addEventListener('click', function () {
        if (!$('rmText').value.trim() || !$('rmWhen').value) { toast('متن و زمان را وارد کن'); return; }
        postForm('/api/miniapp/p2/reminders',
          { text: $('rmText').value.trim(), remind_at: $('rmWhen').value },
          'یادآور ثبت شد', function () { PAGES.reminders(); });
      });
    });
  };

  PAGES.lottery = function () {
    loading();
    apiSoft('/api/miniapp/p2/giveaway/list', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('قرعه‌کشی') +
        listCards(items, function (it) {
          return '<div class="card"><b>' + esc(it.title || 'قرعه‌کشی') + '</b>' +
            '<p class="muted">جایزه: ' + esc(it.prize || '—') + ' · شرکت‌کننده: ' +
            faNum(it.entries || it.entries_count || 0, 0) +
            (it.winner_id || it.winner ? ' · برنده: ' + esc(it.winner_id || it.winner) : '') + '</p>' +
            '<div class="flex" style="gap:8px">' +
            '<button class="btn ghost small" type="button" data-gwenter="' + esc(it.id) + '">شرکت کن</button>' +
            '<button class="btn primary small" type="button" data-gwdraw="' + esc(it.id) + '">قرعه بکش</button></div></div>';
        }, 'قرعه‌کشی‌ای نیست.') +
        '<div class="field"><label>عنوان</label><input class="input" id="gwTitle"></div>' +
        '<div class="field"><label>جایزه</label><input class="input" id="gwPrize"></div>' +
        '<button class="btn primary block" type="button" id="gwAdd">ساخت قرعه‌کشی</button>' +
        cmdHint('.قرعه کشی');
      wireBack(); wireCopy();
      Array.prototype.forEach.call(view.querySelectorAll('[data-gwenter]'), function (b) {
        b.addEventListener('click', function () {
          postForm('/api/miniapp/p2/giveaway/enter',
            { giveaway_id: Number(b.dataset.gwenter) }, 'در قرعه‌کشی ثبت شدی',
            function () { PAGES.lottery(); });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-gwdraw]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('قرعه‌کشی', 'برنده همین حالا انتخاب شود؟', function () {
            postForm('/api/miniapp/p2/giveaway/draw',
              { giveaway_id: Number(b.dataset.gwdraw) }, 'قرعه‌کشی انجام شد',
              function () { PAGES.lottery(); });
          });
        });
      });
      $('gwAdd').addEventListener('click', function () {
        if (!$('gwTitle').value.trim()) { toast('عنوان را وارد کن'); return; }
        postForm('/api/miniapp/p2/giveaway/create',
          { title: $('gwTitle').value.trim(), prize: $('gwPrize').value.trim() },
          'قرعه‌کشی ساخته شد', function () { PAGES.lottery(); });
      });
    });
  };

  /* ── چرخ شانس ᵛ¹ˑ⁴: چرخ چرخان، جایزه ۱ تا ۳۰ روز اشتراک ── */
  PAGES.wheelXp = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/p2/wheel/status', {}),
      apiSoft('/api/miniapp/p2/xp', {}),
      apiSoft('/api/miniapp/p2/leaderboard', { board: [] })
    ]).then(function (res) {
      var wheel = res[0] || {}, xp = res[1] || {},
        board = arr(res[2], ['board', 'items']);
      var prizes = arr(wheel, ['prizes']);
      if (!prizes.length) {
        prizes = [1, 2, 3, 5, 7, 10, 15, 30].map(function (d) {
          return { days: d };
        });
      }
      var seg = 360 / prizes.length;
      var colors = ['#2b2f36', '#1d2126', '#33302a', '#20262b',
        '#2e2a33', '#1f2a24', '#33272e', '#8a6d1f'];
      var grad = prizes.map(function (pz, i) {
        return colors[i % colors.length] + ' ' + (i * seg) + 'deg ' +
          ((i + 1) * seg) + 'deg';
      }).join(',');
      var labels = prizes.map(function (pz, i) {
        var a = i * seg + seg / 2;
        return '<span class="wheel-label" style="transform:rotate(' + a +
          'deg) translateY(-92px)">' + faNum(pz.days, 0) + ' روز</span>';
      }).join('');
      view.innerHTML = head('چرخ شانس') +
        '<div class="card center wheel-card">' +
        '<div class="wheel-wrap"><div class="wheel-pointer"></div>' +
        '<div class="wheel" id="wheelDisc" style="background:conic-gradient(' +
        grad + ')">' + labels +
        '<span class="wheel-hub">🎡</span></div></div>' +
        '<b id="wheelMsg">' +
        (wheel.spun_today
          ? 'امروز چرخاندی؛ جایزه‌ات: ' + esc(wheel.today_prize || '')
          : 'روزی یک بار بچرخان و ۱ تا ۳۰ روز اشتراک ببر') +
        '</b><p class="muted">بیشتر وقت‌ها ۱ تا ۳ روز می‌بری؛ ' +
        '۳۰ روز خیلی خیلی نادر است. اشتراک همان لحظه تمدید می‌شود.</p>' +
        '<button class="btn primary block" type="button" id="whSpin"' +
        (wheel.spun_today ? ' disabled' : '') + '>🎡 چرخاندن چرخ شانس</button></div>' +
        '<div class="stat-grid">' +
        '<div class="stat"><b>' + faNum(xp.xp, 0) + '</b><small>امتیاز XP</small></div>' +
        '<div class="stat"><b>' + faNum(xp.level, 0) + '</b><small>سطح</small></div>' +
        '<div class="stat"><b>' + (xp.rank ? faNum(xp.rank, 0) : '—') +
        '</b><small>رتبه</small></div></div>' +
        '<h2 class="sec">جدول امتیاز</h2>' +
        listCards(board, function (it) {
          return '<div class="kv"><span>' + faNum(it.rank, 0) + '. کاربر ' +
            plainId(it.user_id) + (it.is_me ? ' (تو)' : '') + '</span><b>' +
            faNum(it.xp, 0) + ' XP · سطح ' + faNum(it.level, 0) + '</b></div>';
        }, 'هنوز کسی امتیاز نگرفته.') + cmdHint('.چرخ شانس');
      wireBack(); wireCopy();
      var disc = $('wheelDisc'), spinning = false;
      $('whSpin').addEventListener('click', function () {
        if (spinning) return;
        spinning = true;
        this.disabled = true;
        $('wheelMsg').textContent = 'چرخ می‌چرخد… 🍀';
        disc.classList.add('wheel-spinning');
        api('/api/miniapp/p2/wheel/spin', { method: 'POST', body: {} })
          .then(function (j) {
            var idx = 0;
            prizes.forEach(function (pz, i) {
              if (Number(pz.days) === Number(j.days)) idx = i;
            });
            /* اشاره‌گر بالا (۰ درجه) روی مرکز قطاع جایزه بایستد */
            var target = 360 * 6 - (idx * seg + seg / 2);
            disc.classList.remove('wheel-spinning');
            disc.style.transform = 'rotate(' + target + 'deg)';
            setTimeout(function () {
              spinning = false;
              $('wheelMsg').innerHTML = '🎉 <b>' + faNum(j.days, 0) +
                ' روز اشتراک بردی!</b>' +
                (j.expire_date
                  ? '<br><small class="muted">اشتراکت تا ' +
                    esc(j.expire_date) + ' فعال است.</small>' : '');
              toast(j.message || 'جایزه اشتراک فعال شد');
              if (window.Telegram && Telegram.WebApp &&
                  Telegram.WebApp.HapticFeedback) {
                Telegram.WebApp.HapticFeedback.notificationOccurred('success');
              }
            }, 3800);
          }).catch(function (e) {
            spinning = false;
            disc.classList.remove('wheel-spinning');
            $('wheelMsg').textContent = e.message;
            toast(e.message);
          });
      });
    });
  };

  PAGES.discount = function () {
    view.innerHTML = head('کد تخفیف') +
      '<div class="field"><label>کد تخفیف</label><input class="input" id="dcCode" dir="ltr"></div>' +
      '<button class="btn primary block" type="button" id="dcGo">بررسی کد</button>' +
      '<div id="dcOut"></div>' + cmdHint('.کد تخفیف');
    wireBack(); wireCopy();
    $('dcGo').addEventListener('click', function () {
      var code = $('dcCode').value.trim();
      if (!code) { toast('کد را وارد کن'); return; }
      api('/api/miniapp/p2/discounts/validate', { method: 'POST', body: { code: code } })
        .then(function (j) {
          $('dcOut').innerHTML = '<div class="card">' + (j.valid
            ? 'کد معتبر است: ' + faNum(j.percent, 0) + '% تخفیف'
            : '' + esc(j.error || 'کد معتبر نیست')) + '</div>';
        }).catch(function (e) { toast(e.message); });
    });
  };

  PAGES.reseller = function () {
    loading();
    apiSoft('/api/miniapp/p2/reseller/tree', {}).then(function (j) {
      var down = arr(j, ['downline', 'items', 'children']);
      view.innerHTML = head('نمایندگی') +
        kvCard({ level: faNum(j.level, 0), code: j.code || '—',
          downline: faNum(down.length, 0) + ' نفر' },
          { level: 'سطح نمایندگی', code: 'کد نماینده', downline: 'زیردست‌ها' }) +
        listCards(down, function (it) {
          return '<div class="kv"><span>کاربر ' + plainId(it.user_id) +
            '</span><b>سطح ' + faNum(it.level, 0) + '</b></div>';
        }, 'زیردستی نداری.') +
        '<div class="field"><label>آیدی بالادستی</label><input class="input" id="rsParent" dir="ltr"></div>' +
        '<button class="btn primary block" type="button" id="rsJoin">ثبت بالادستی</button>' +
        row(ICON.chart, 'gold', 'داشبورد نمایندگی', 'مشتری‌ها، وضعیت اشتراک و ساخت لایسنس', 'resellerDash') +
        row(ICON.bolt, 'blue', 'ربات اختصاصی من', 'ساخت و مدیریت ربات اختصاصی خودت', 'dedicatedBot') +
        cmdHint('.نمایندگی');
      wireBack(); wireCopy(); wireRows();
      $('rsJoin').addEventListener('click', function () {
        var v = Number($('rsParent').value);
        if (!v) { toast('آیدی بالادستی را وارد کن'); return; }
        postForm('/api/miniapp/p2/reseller/join', { parent_id: v },
          'بالادستی ثبت شد', function () { PAGES.reseller(); });
      });
    });
  };

  PAGES.weeklyReport = function () {
    loading();
    apiSoft('/api/miniapp/p2/weekly-report', { report: {} }).then(function (j) {
      var r = j.report || j || {};
      view.innerHTML = head('گزارش هفتگی') + kvCard({
        days: faNum(r.window_days, 0) + ' روز', users: faNum(r.users_total, 0),
        fresh: faNum(r.new_users, 0), accounts: faNum(r.accounts_total, 0),
        orders: faNum(r.orders_total, 0), paid: faNum(r.orders_paid, 0),
        revenue: faNum(r.revenue_toman, 0) + ' تومان'
      }, { days: 'بازه', users: 'کاربران', fresh: 'کاربر جدید',
        accounts: 'اکانت سلف', orders: 'سفارش‌ها', paid: 'پرداخت‌شده',
        revenue: 'درآمد' }) + cmdHint('.گزارش هفتگی');
      wireBack(); wireCopy();
    });
  };

  PAGES.twoFa = function () {
    loading();
    apiSoft('/api/miniapp/p2/2fa/status', { enabled: false }).then(function (j) {
      view.innerHTML = head('ورود دومرحله‌ای') +
        '<div class="card center"><b>' + (j.enabled ? 'فعال است' : 'غیرفعال است') +
        '</b><p class="muted">با اپ Authenticator کد تایید بگیر.</p></div>' +
        '<button class="btn primary block" type="button" id="tfSetup">فعال‌سازی / ساخت کلید</button>' +
        '<div id="tfOut"></div>' +
        '<div class="field"><label>کد تایید</label><input class="input" id="tfCode" dir="ltr" inputmode="numeric"></div>' +
        '<button class="btn ghost block" type="button" id="tfVerify">بررسی کد</button>' +
        cmdHint('.2fa');
      wireBack(); wireCopy();
      $('tfSetup').addEventListener('click', function () {
        api('/api/miniapp/p2/2fa/setup', { method: 'POST', body: {} }).then(function (r) {
          $('tfOut').innerHTML = '<div class="card"><b>کلید را در اپ ثبت کن</b>' +
            '<p class="muted" dir="ltr" style="word-break:break-all">' +
            esc(r.uri || r.secret || r.otpauth_uri || '') + '</p></div>';
        }).catch(function (e) { toast(e.message); });
      });
      $('tfVerify').addEventListener('click', function () {
        postForm('/api/miniapp/p2/2fa/verify', { code: $('tfCode').value.trim() },
          'کد تایید درست است', function () { PAGES.twoFa(); });
      });
    });
  };

  PAGES.sessions = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/sessions', { items: [] }),
      apiSoft('/api/miniapp/p2/sessions', { items: [], live_sessions: [] })
    ]).then(function (res) {
      var items = arr(res[0], ['items', 'sessions'])
        .concat(arr(res[1], ['live_sessions', 'items']));
      view.innerHTML = head('سشن‌های فعال') +
        listCards(items, function (it) {
          return '<div class="card"><b>' + esc(it.tag || it.device || 'سشن سلف') +
            '</b><p class="muted">' + esc(it.phone || it.platform || '') +
            (it.expiry ? ' · انقضا: ' + esc(it.expiry) : '') + '</p></div>';
        }, 'سشن فعالی ثبت نشده؛ سلف را فعال کن.') +
        '<p class="muted">قطع سشن از صفحه «نوع اتصال» با انتخاب API رسمی انجام می‌شود.</p>' +
        row(ICON.shield, 'red', 'نوع اتصال رسمی/غیررسمی', 'قطع سشن سلف', 'connectionMode') +
        cmdHint('.سشن ها');
      wireBack(); wireRows(); wireCopy();
    });
  };

  PAGES.keywordAlert = function () {
    loading();
    apiSoft('/api/miniapp/p2/keyword-alerts', { keywords: [] }).then(function (j) {
      var items = arr(j, ['keywords', 'items']);
      view.innerHTML = head('هشدار کلمه کلیدی') +
        '<p class="muted">وقتی این کلمه‌ها در گروه‌ها گفته شوند، خبرت می‌کنیم.</p>' +
        listCards(items, function (kw) {
          var word = typeof kw === 'string' ? kw : (kw.keyword || '');
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' +
            esc(word) + '</span><button class="btn danger small" type="button" data-kadel="' +
            esc(word) + '">حذف</button></div>';
        }, 'کلمه هشداری نیست.') +
        '<div class="field"><label>کلمه کلیدی</label><input class="input" id="kaWord"></div>' +
        '<button class="btn primary block" type="button" id="kaAdd">افزودن کلمه</button>' +
        cmdHint('.هشدار کلمه');
      wireBack(); wireCopy();
      Array.prototype.forEach.call(view.querySelectorAll('[data-kadel]'), function (b) {
        b.addEventListener('click', function () {
          postForm('/api/miniapp/p2/keyword-alerts/delete',
            { keyword: b.dataset.kadel }, 'کلمه حذف شد', function () { PAGES.keywordAlert(); });
        });
      });
      $('kaAdd').addEventListener('click', function () {
        if (!$('kaWord').value.trim()) { toast('کلمه را وارد کن'); return; }
        postForm('/api/miniapp/p2/keyword-alerts', { keyword: $('kaWord').value.trim() },
          'کلمه هشدار ثبت شد', function () { PAGES.keywordAlert(); });
      });
    });
  };

  PAGES.friendEnemy = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/p2/friends', { items: [] }),
      apiSoft('/api/miniapp/p2/enemies', { items: [] })
    ]).then(function (res) {
      var friends = arr(res[0], ['items']), enemies = arr(res[1], ['items']);
      view.innerHTML = head('لیست دوست و دشمن') +
        '<h2 class="sec">دوست‌ها</h2>' +
        listCards(friends, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' +
            esc(it.friend_name || it.name || '') + ' · ' + plainId(it.friend_id) +
            '</span>' + delBtn('data-frdel', it.id) + '</div>';
        }, 'دوستی نیست.') +
        '<div class="field"><label>آیدی عددی دوست</label><input class="input" id="frId" dir="ltr"></div>' +
        '<button class="btn primary block" type="button" id="frAdd">افزودن دوست</button>' +
        '<h2 class="sec">دشمن‌ها</h2>' +
        listCards(enemies, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' +
            esc(it.target_name || '') + ' · ' + plainId(it.target_id || it.enemy_id) +
            '</span>' + delBtn('data-endel', it.id) + '</div>';
        }, 'دشمنی نیست.') +
        '<div class="field"><label>آیدی عددی دشمن</label><input class="input" id="enId" dir="ltr"></div>' +
        '<button class="btn danger block" type="button" id="enAdd">افزودن دشمن</button>' +
        row(ICON.users, '', 'متن‌های پاسخ دوست و دشمن', 'متن‌ها را خودت بنویس', 'replyTexts') +
        cmdHint('.دوست لیست');
      wireBack(); wireRows(); wireCopy();
      wireDel('data-frdel', '/api/miniapp/p2/friends/delete', function () { PAGES.friendEnemy(); });
      wireDel('data-endel', '/api/miniapp/p2/enemies/delete', function () { PAGES.friendEnemy(); });
      $('frAdd').addEventListener('click', function () {
        var v = Number($('frId').value);
        if (!v) { toast('آیدی دوست را وارد کن'); return; }
        postForm('/api/miniapp/p2/friends', { friend_id: v }, 'دوست اضافه شد',
          function () { PAGES.friendEnemy(); });
      });
      $('enAdd').addEventListener('click', function () {
        var v = Number($('enId').value);
        if (!v) { toast('آیدی دشمن را وارد کن'); return; }
        postForm('/api/miniapp/p2/enemies', { target_id: v }, 'دشمن اضافه شد',
          function () { PAGES.friendEnemy(); });
      });
    });
  };

  PAGES.statsTags = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/p2/stats', { stats: {} }),
      apiSoft('/api/miniapp/p2/tags', { items: [] })
    ]).then(function (res) {
      var s = (res[0] && res[0].stats) || {}, tags = arr(res[1], ['items']);
      view.innerHTML = head('آمار و تگ') + kvCard({
        xp: faNum(s.xp, 0), level: faNum(s.level, 0),
        friends: faNum(s.friends, 0), enemies: faNum(s.enemies, 0),
        reminders: faNum(s.reminders, 0), downloads: faNum(s.downloads, 0)
      }, { xp: 'امتیاز XP', level: 'سطح', friends: 'دوست‌ها',
        enemies: 'دشمن‌ها', reminders: 'یادآورها', downloads: 'دانلودها' }) +
        '<h2 class="sec">تگ‌ها</h2>' +
        listCards(tags, function (it) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1">' +
            esc(it.ref_id || it.target_id || '') + ' · ' + esc(it.tag || '') +
            '</span>' + delBtn('data-tgdel', it.id) + '</div>';
        }, 'تگی نیست.') +
        '<div class="field"><label>آیدی عددی کاربر</label><input class="input" id="tgRef" dir="ltr"></div>' +
        '<div class="field"><label>تگ</label><input class="input" id="tgTag"></div>' +
        '<button class="btn primary block" type="button" id="tgAdd">افزودن تگ</button>' +
        cmdHint('.آمار');
      wireBack(); wireCopy();
      wireDel('data-tgdel', '/api/miniapp/p2/tags/delete', function () { PAGES.statsTags(); });
      $('tgAdd').addEventListener('click', function () {
        if (!$('tgRef').value.trim() || !$('tgTag').value.trim()) { toast('آیدی و تگ را وارد کن'); return; }
        postForm('/api/miniapp/p2/tags',
          { ref_id: $('tgRef').value.trim(), tag: $('tgTag').value.trim() },
          'تگ ثبت شد', function () { PAGES.statsTags(); });
      });
    });
  };

  PAGES.profileCard = function () {
    view.innerHTML = head('کارت اطلاعات کاربر') +
      '<p class="muted">آیدی عددی را بده؛ شماره فقط وقتی نشان داده می‌شود که خود تلگرام آن را بدهد و شماره مخفی قابل دریافت نیست.</p>' +
      '<div class="field"><label>آیدی عددی</label><input class="input" id="pcId" dir="ltr" inputmode="numeric"></div>' +
      '<button class="btn primary block" type="button" id="pcGo">نمایش کارت</button>' +
      '<div id="pcOut"></div>' + cmdHint('.مشخصات');
    wireBack(); wireCopy();
    $('pcGo').addEventListener('click', function () {
      var id = $('pcId').value.trim();
      if (!/^\d+$/.test(id)) { toast('آیدی عددی را وارد کن'); return; }
      api('/api/miniapp/profile/' + id).then(function (j) {
        var pr = j.profile || j || {};
        var name = [pr.first_name, pr.last_name].filter(Boolean).join(' ') || '—';
        var pcId = plainId(pr.user_id || pr.id || id);
        $('pcOut').innerHTML = '<div class="card center"><b>' + copyVal(name, esc(name)) + '</b>' +
          '<p class="muted">' + (pr.username ? copyVal('@' + pr.username, '@' + esc(pr.username), 'nowrap') + ' · ' : '') +
          'آیدی: ' + copyVal(pcId, pcId, 'nowrap') + '</p>' +
          (pr.bio ? '<p class="muted">' + esc(pr.bio) + '</p>' : '') +
          '<p class="muted">شماره: ' + (pr.phone ? copyVal(enDigits(pr.phone), '<span dir="ltr">' + esc(enDigits(pr.phone)) + '</span>', 'nowrap') : 'مخفی') + '</p></div>';
      }).catch(function (e) { toast(e.message); });
    });
  };

  PAGES.convertPhoto = function () {
    view.innerHTML = head('تبدیل عکس') +
      '<p class="muted">در تلگرام روی عکس ریپلای بزن و یکی از این دستورها را بفرست؛ خروجی در همان چت می‌آید.</p>' +
      [['.تبدیل به دایره', 'ویدیوی دایره‌ای 3 ثانیه‌ای'],
       ['.تبدیل به استیکر', 'استیکر WEBP سایز 512'],
       ['.تبدیل به گیف', 'گیف متحرک با زوم آرام']].map(function (c) {
        return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
          esc(c[1]) + '</b></span><span class="cmd" data-copy="' + esc(c[0]) + '">' +
          esc(c[0]) + '</span></div>';
      }).join('');
    wireBack(); wireCopy();
  };

  PAGES.music = function () {
    view.innerHTML = head('آهنگ') +
      '<p class="muted">در هر چت دستور را بفرست؛ آهنگ صوتی در همان چت با نوار پیشرفت می‌آید.</p>' +
      [['.جستجو آهنگ دلبر', 'جستجوی آهنگ از یوتیوب (صوتی)'],
       ['.پیشنهاد آهنگ', 'آهنگ رندوم بالای 3 دقیقه از کانال‌های عمومی']].map(function (c) {
        return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
          esc(c[1]) + '</b></span><span class="cmd" data-copy="' + esc(c[0]) + '">' +
          esc(c[0]) + '</span></div>';
      }).join('');
    wireBack(); wireCopy();
  };

  PAGES.tabchi = function () {
    loading();
    apiSoft('/api/miniapp/tabchi', { enabled: false, interval: 5 }).then(function (j) {
      view.innerHTML = head('تبچی') +
        '<p class="muted">ارسال تکراری کنترل‌شده با فاصله مجاز 5 تا 1440 دقیقه. اول روی پیام موردنظر ریپلای بزن و «.انتخاب تبچی 10» را بفرست؛ بعد همین‌جا روشن/خاموشش کن — وضعیت با پنل و دستور نقطه‌دار یکی است.</p>' +
        switchRow('tbOn', 'تبچی روشن باشد',
          j.has_message ? 'پیام انتخاب شده است' : 'هنوز پیامی انتخاب نشده',
          !!j.enabled) +
        '<div class="field"><label>فاصله ارسال (دقیقه)</label>' +
        '<input class="input" id="tbInt" inputmode="numeric" value="' +
        esc(j.interval || 5) + '"></div>' +
        '<button class="btn primary block" type="button" id="tbSave">ذخیره فاصله</button>' +
        [['.تبچی روشن', 'آماده‌سازی تبچی'],
         ['.انتخاب تبچی 10', 'انتخاب پیام ریپلای‌شده و فاصله (دقیقه)'],
         ['.تبچی وضعیت', 'دیدن وضعیت'],
         ['.تبچی خاموش', 'توقف تبچی']].map(function (c) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
            esc(c[1]) + '</b></span><span class="cmd" data-copy="' + esc(c[0]) + '">' +
            esc(c[0]) + '</span></div>';
        }).join('');
      wireBack(); wireCopy();
      $('tbOn').addEventListener('change', function (e) {
        api('/api/miniapp/tabchi', { method: 'POST',
          body: { enabled: e.target.checked } })
          .then(function () { toast(e.target.checked ? 'تبچی روشن شد' : 'تبچی خاموش شد'); })
          .catch(function (err) { e.target.checked = !e.target.checked; toast(err.message); });
      });
      $('tbSave').addEventListener('click', function () {
        api('/api/miniapp/tabchi', { method: 'POST',
          body: { interval: Number($('tbInt').value) || 0 } })
          .then(function () { toast('فاصله تبچی ذخیره شد'); })
          .catch(function (err) { toast(err.message); });
      });
    });
  };

  /* بازی‌ها / ارسال دسته‌جمعی / وضعیت — همان صفحه‌های پنل ربات */
  function cmdCards(cmds) {
    return cmds.map(function (c) {
      return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
        esc(c[1]) + '</b></span><span class="cmd" data-copy="' + esc(c[0]) + '">' +
        esc(c[0]) + '</span></div>';
    }).join('');
  }
  PAGES.games = function () {
    view.innerHTML = head('بازی‌ها') +
      '<p class="muted">بازی‌های تضمینی؛ دستور را در چت خودت بفرست، روی هر دستور بزنی کپی می‌شود.</p>' +
      cmdCards([['.تاس', 'تاس — همیشه 6'], ['.دارت', 'دارت — وسط هدف'],
        ['.بسکتبال', 'بسکتبال — سه امتیازی'], ['.فوتبال', 'فوتبال — گل'],
        ['.اسلات', 'اسلات — 777']]);
    wireBack(); wireCopy();
  };
  PAGES.userBroadcast = function () {
    view.innerHTML = head('ارسال دسته‌جمعی') +
      '<p class="muted">روی پیام موردنظر ریپلای بزن و دستور را بفرست؛ فقط در Saved Messages یا پیوی خودت کار می‌کند، بین هر ارسال وقفه ضدبن هست و سقف هر بار 1000 چت است.</p>' +
      cmdCards([['.ارسال به پیوی', 'فوروارد به همه پیوی‌های خودت'],
        ['.ارسال به گروه', 'فوروارد به همه گروه‌های خودت']]);
    wireBack(); wireCopy();
  };
  PAGES.selfStatus = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/self-features', {}),
      apiSoft('/api/miniapp/presence', {}),
      apiSoft('/api/miniapp/tracker', {}),
      apiSoft('/api/miniapp/clock', {}),
      apiSoft('/api/miniapp/tabchi', {})
    ]).then(function (res) {
      var f = res[0] || {}, pr = res[1] || {}, tr = res[2] || {},
        ck = res[3] || {}, tb = res[4] || {};
      function st(label, on) {
        return '<div class="kv"><span>' + esc(label) + '</span><b>' +
          (on ? 'روشن' : 'خاموش') + '</b></div>';
      }
      view.innerHTML = head('وضعیت سلف') +
        '<p class="muted">همان وضعیت مشترک مینی‌اپ، پنل ربات و دستور «.وضعیت».</p>' +
        st('خود سلف', f.enabled) + st('ساعت روی نام', ck.clock_on) +
        st('ساعت روی بیو', ck.bio_clock_on) +
        '<div class="kv"><span>حضور</span><b>' + esc(pr.mode_fa || pr.mode || 'عادی') + '</b></div>' +
        st('تیک پیوی', f.auto_read_pv) + st('تیک گروه', f.auto_read_group) +
        st('تیک کانال', f.auto_read_channel) + st('سکوت همه', f.silence_all) +
        st('محافظت ورود', f.login_code_guard) +
        st('ردیاب حذف/ادیت', tr.enabled) + st('تبچی', tb.enabled);
      wireBack();
    });
  };


  /* ── کیف پول، خرید، ردیم ── */
  PAGES.wallet = function () {
    loading();
    Promise.all([
      apiSoft('/api/miniapp/wallet', { balance: 0, transactions: [] }),
      apiSoft('/api/miniapp/plans', { plans: [], wallets: [] }),
      apiSoft('/api/miniapp/orders', { orders: [] }),
      apiSoft('/api/miniapp/p2/wallet/items', { items: [] })
    ]).then(function (res) {
      var w = res[0] || {}, p = res[1] || {};
      var plans = arr(p, ['plans', 'items']);
      var allWItems = arr(res[3] || {}, ['items']);
      var wItems = allWItems.filter(function (it) { return it.kind !== 'license'; });
      var licItems = allWItems.filter(function (it) { return it.kind === 'license'; });
      var wBuyCard = function (it) {
        var afford = it.can_afford !== false;
        return '<div class="card flex wallet-buy-card" style="align-items:center">' +
          '<span class="tile ' + (it.kind === 'agency' ? 'gold' : 'green') + '">' +
          (it.kind === 'agency' ? ICON.users : it.kind === 'license' ? ICON.lock : ICON.wallet) + '</span>' +
          '<span style="flex:1"><b>' + esc(it.label_fa || it.plan || 'خرید') +
          '</b><br><small class="muted">' + faNum(it.price_toman, 0) + ' تومان' +
          (it.duration_days ? ' • ' + faNum(it.duration_days, 0) + ' روز' : '') +
          (it.kind === 'license' ? ' • یک‌بارمصرف' : '') +
          (afford ? '' : ' • موجودی کافی نیست') + '</small></span>' +
          '<button class="btn ' + (afford ? 'green' : 'ghost') +
          ' small" type="button" data-wbuy="' + esc(it.key) +
          '" data-wlabel="' + esc(it.label_fa || it.plan || '') +
          '" data-wprice="' + esc(it.price_toman) + '">خرید با کیف پول</button></div>';
      };
      var txs = arr(w, ['transactions', 'items']);
      view.innerHTML = head('موجودی من') +
        '<div class="card center"><div class="muted">موجودی کیف پول</div>' +
        '<div style="font-size:30px;font-weight:900;color:var(--gold)">' +
        faNum(w.balance != null ? w.balance : (state.me || {}).wallet_balance, 0) + '</div></div>' +
        '<h2 class="sec">خرید با موجودی کیف پول</h2>' +
        (wItems.length ? wItems.map(wBuyCard).join('')
          : '<div class="empty">آیتمی برای خرید با کیف پول نیست.</div>') +
        '<h2 class="sec">خرید کد لایسنس</h2>' +
        '<p class="muted">کد لایسنس همان لحظه‌ی پرداخت خودکار ساخته می‌شود؛ ' +
        'یک‌بارمصرف است و با «فعال‌سازی با لایسنس» فعال می‌شود — برای خودت یا هر کس دیگری.</p>' +
        (licItems.length ? licItems.map(wBuyCard).join('')
          : '<div class="empty">پلنی برای خرید کد لایسنس نیست.</div>') +
        '<h2 class="sec">خرید اشتراک با تتر</h2>' +
        (plans.length ? plans.map(function (pl) {
          return '<div class="card flex" style="align-items:center"><span style="flex:1"><b>' +
            esc(pl.title || pl.name || pl.plan || 'پلن') + '</b><br><small class="muted">' +
            faNum(pl.price_usdt != null ? pl.price_usdt : pl.price, 2) + ' USDT' +
            (pl.duration_days ? ' • ' + faNum(pl.duration_days, 0) + ' روز' : '') + '</small></span>' +
            '<button class="btn green small" type="button" data-buy="' + esc(pl.id || pl.plan || '') + '">خرید</button></div>';
        }).join('') : '<div class="empty">پلنی برای خرید نیست.</div>') +
        row(ICON.users, 'green', 'اشتراک گروهی', 'خرید چندنفره با تخفیف برای گروه', 'groupSub') +
        row(ICON.bolt, 'blue', 'ربات اختصاصی من', 'ساخت و مدیریت ربات اختصاصی خودت', 'dedicatedBot') +
        row(ICON.chart, 'gold', 'داشبورد نمایندگی', 'مشتری‌ها، وضعیت اشتراک و ساخت لایسنس', 'resellerDash') +
        '<h2 class="sec">فعال‌سازی با لایسنس</h2>' +
        '<div class="flex"><input class="input" id="lcCode" dir="ltr" placeholder="کد لایسنس">' +
        '<button class="btn primary" type="button" id="lcGo">فعال کن</button></div>' +
        '<h2 class="sec">سفارش‌های من</h2>' +
        (arr(res[2], ['orders']).length ? arr(res[2], ['orders']).slice(0, 10).map(function (o) {
          return '<div class="kv"><span>' + esc(o.plan || ('#' + o.id)) +
            (o.order_no ? ' • ' + esc(o.order_no) : '') + '</span><b>' +
            esc(o.status_fa || o.status || '') + '</b></div>';
        }).join('') : '<div class="empty">سفارشی نیست.</div>') +
        '<h2 class="sec">کد هدیه / ردیم</h2>' +
        '<div class="flex"><input class="input" id="rdCode" dir="ltr" placeholder="GIFT-XXXX-XXXX">' +
        '<button class="btn primary" type="button" id="rdGo">فعال کن</button></div>' +
        '<h2 class="sec">گزارش حساب (شارژ و کسر)</h2>' +
        (txs.length ? txs.map(function (t) {
          var amt = Number(t.amount) || 0;
          var label = amt > 0 ? '➕ شارژ شد' : '➖ کسر شد';
          return '<div class="card"><div class="kv"><span><b>' +
            label + '</b>' +
            (t.reason ? '<br><small class="muted">' + esc(t.reason) +
              '</small>' : '') +
            (t.created_at ? '<br><small class="muted" dir="ltr">' +
              esc(t.created_at) + '</small>' : '') +
            '</span><b style="color:' +
            (amt > 0 ? 'var(--green,#22c55e)' : 'var(--red,#ef4444)') +
            '">' + (amt > 0 ? '+' : '') + faNum(amt, 0) +
            ' تومان</b></div>' +
            '<div class="kv"><span>موجودی بعد از تراکنش</span><b>' +
            faNum(t.balance_after, 0) + ' تومان</b></div></div>';
        }).join('') : '<div class="empty">تراکنشی نیست.</div>');
      wireBack(); wireRows();
      $('lcGo').addEventListener('click', function () {
        var code = $('lcCode').value.trim();
        if (!code) { toast('کد لایسنس را وارد کن'); return; }
        postForm('/api/miniapp/license/activate', { code: code },
          'لایسنس فعال شد');
      });
      $('rdGo').addEventListener('click', function () {
        var code = $('rdCode').value.trim();
        if (!code) { toast('کد را وارد کن'); return; }
        postForm('/api/miniapp/redeem', { code: code }, 'کد فعال شد و اشتراک آمد');
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-wbuy]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('خرید با کیف پول',
            '«' + b.dataset.wlabel + '» با ' + faNum(b.dataset.wprice, 0) +
            ' تومان از موجودی کیف پولت خریده شود؟', function () {
              api('/api/miniapp/p2/wallet/purchase',
                { method: 'POST', body: { item: b.dataset.wbuy } })
                .then(function (j) {
                  view.innerHTML = head('خرید انجام شد') +
                    '<div class="card center wallet-done"><b>' +
                    esc(j.message || 'خرید انجام شد.') + '</b>' +
                    (j.agency_code
                      ? '<p>کد نمایندگی تو:</p><p><span class="cmd" data-copy="' +
                        esc(j.agency_code) + '" dir="ltr">' + esc(j.agency_code) +
                        '</span></p><p class="muted">برای کپی روی کد بزن؛ ' +
                        'کد در پیوی ربات هم فرستاده شد.</p>' : '') +
                    (j.license_code
                      ? '<p>کد لایسنس تو:</p><p><span class="cmd" data-copy="' +
                        esc(j.license_code) + '" dir="ltr">' + esc(j.license_code) +
                        '</span></p><p class="muted">برای کپی روی کد بزن؛ ' +
                        'کد در پیوی ربات هم فرستاده شد و با «فعال‌سازی با لایسنس» فعال می‌شود.</p>' : '') +
                    '<p class="muted">مبلغ: ' + faNum(j.amount, 0) +
                    ' تومان • موجودی جدید: ' + faNum(j.balance, 0) + ' تومان</p>' +
                    '<button class="btn primary block" type="button" id="wbBack">' +
                    'برگرد به کیف پول</button></div>';
                  wireBack(); wireCopy();
                  $('wbBack').addEventListener('click', function () { PAGES.wallet(); });
                }).catch(function (e) { toast(e.message); });
            }, 'خرید', 'لغو');
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-buy]'), function (b) {
        b.addEventListener('click', function () {
          api('/api/miniapp/crypto/invoice', { method: 'POST', body: { plan_id: b.dataset.buy } })
            .then(function (j) {
              var inv = j.invoice || j;
              view.innerHTML = head('پرداخت تتر') +
                '<div class="card"><p class="muted">مبلغ دقیق را به این آدرس بفرست؛ ' +
                'بعد از تایید شبکه اشتراک خودکار فعال می‌شود.</p>' +
                kvCard({ amount: (inv.amount_usdt || inv.amount || '') + ' USDT',
                  network: inv.network || '', address: inv.address || inv.wallet || '' },
                  { amount: 'مبلغ دقیق', network: 'شبکه', address: 'آدرس کیف پول' }) +
                '<button class="btn primary block" type="button" id="invCheck">پرداخت کردم، بررسی کن</button></div>';
              wireBack();
              $('invCheck').addEventListener('click', function () {
                api('/api/miniapp/crypto/invoices/' + (inv.id || '') + '/check', { method: 'POST', body: {} })
                  .then(function () { toast('در حال بررسی پرداخت…'); })
                  .catch(function (e) { toast(e.message); });
              });
            }).catch(function (e) { toast(e.message); });
        });
      });
    });
  };

  /* ── سلف فعال نیست: قفل کوتاه ──
     فعال‌سازی فقط با /start ربات اصلی؛ مینی‌اپ شماره و کد نمی‌خواهد.
     وقتی از ربات فعال شد، وضعیت مشترک است و اینجا خودش باز می‌شود. */
  PAGES.login = function () {
    view.innerHTML = head('سلف فعال نیست') +
      '<div class="card center">' + ICON.lock +
      '<h2 class="sec">سلف فعال نیست</h2>' +
      '<p class="muted">از ربات اصلی فعالش کن.</p>' +
      '<button class="btn primary block" type="button" data-activate>فعال‌سازی در ربات اصلی</button>' +
      '<button class="btn ghost small" type="button" id="lgRecheck">فعال کردم، دوباره چک کن</button></div>';
    wireBack(); wireActivate();
    $('lgRecheck').addEventListener('click', function () {
      api('/api/miniapp/me').then(function (me) {
        if (me && me.user_id) me._verified = true;
        state.me = me; paintHeader();
        if (me && me.self_logged_in) { toast('سلف فعال شد'); go('home'); }
        else toast('هنوز فعال نیست — اول از ربات فعال کن');
      }).catch(function (e) { toast(e.message); });
    });
  };

  /* ── زنگوله اعلان‌ها: پیام همگانی با عکس و قالب، خوانده/ناخوانده،
     حذف تکی/همه؛ بازکردن صفحه اعلان‌های دیده‌شده را seen می‌کند ── */
  /* نگه‌داشتن کارت (~0.55 ثانیه) = انتخاب چندتایی؛ لمس عادی = باز/خوانده */
  function wireLongPressSelect(container, cardSel, bar, onDelete) {
    var selecting = false;
    function cards() { return Array.prototype.slice.call(container.querySelectorAll(cardSel)); }
    function selected() { return cards().filter(function (c) { return c.classList.contains('selected'); }); }
    function paint() {
      bar.querySelector('.sel-count').textContent = faNum(selected().length, 0) + ' انتخاب شده';
      bar.querySelector('.sel-trash').disabled = !selected().length;
      cards().forEach(function (c) {
        var cb = c.querySelector('.sel-check');
        if (cb) cb.checked = c.classList.contains('selected');
      });
    }
    function setSelecting(on, first) {
      selecting = on;
      container.classList.toggle('selecting', on);
      bar.classList.toggle('on', on);
      if (!on) cards().forEach(function (c) { c.classList.remove('selected'); });
      if (on && first) first.classList.add('selected');
      paint();
      if (on && navigator.vibrate) navigator.vibrate(15);
    }
    cards().forEach(function (c) {
      var timer = null, longFired = false;
      c.addEventListener('pointerdown', function (e) {
        if (e.target.closest('button,input,a,[data-copy]')) return;
        longFired = false;
        timer = setTimeout(function () { longFired = true; setSelecting(true, c); }, 550);
      });
      ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (ev) {
        c.addEventListener(ev, function () { clearTimeout(timer); });
      });
      c.addEventListener('contextmenu', function (e) { e.preventDefault(); });
      c.addEventListener('click', function (e) {
        if (longFired) { e.preventDefault(); e.stopPropagation(); longFired = false; return; }
        if (selecting && !e.target.closest('button,a,[data-copy]')) {
          e.preventDefault(); e.stopPropagation();
          c.classList.toggle('selected'); paint();
        }
      }, true);
    });
    bar.querySelector('.sel-all').addEventListener('click', function () {
      cards().forEach(function (c) { c.classList.add('selected'); }); paint();
    });
    bar.querySelector('.sel-cancel').addEventListener('click', function () { setSelecting(false); });
    bar.querySelector('.sel-trash').addEventListener('click', function () {
      var sel = selected();
      if (sel.length) onDelete(sel);
    });
  }
  function selBarHtml() {
    return '<div class="sel-bar"><span class="grow sel-count">0 انتخاب شده</span>' +
      '<button class="btn ghost small sel-all" type="button">انتخاب همه</button>' +
      '<button class="btn ghost small sel-cancel" type="button">لغو</button>' +
      '<button class="sel-trash" type="button" disabled aria-label="حذف انتخاب‌شده‌ها">' +
      ICON.trash + 'حذف</button></div>';
  }
  PAGES.notifications = function () {
    loading();
    /* اول اعلان‌های منقضی خودکار حذف شوند (پیش‌فرض ۲ روز؛ همگانی با
       مدت ادمین)، بعد لیست خوانده شود. دیده‌شده‌ها دیگر نشان داده
       نمی‌شوند. */
    api('/api/miniapp/p2/notifications/cleanup',
      { method: 'POST', body: {} }).catch(function () { return {}; })
      .then(function (clean) {
        var expiresMap = (clean && clean.broadcast_expires_at) || {};
        return apiSoft('/api/miniapp/notifications',
          { items: [], unread: 0 }).then(function (j) {
          var items = arr(j, ['items', 'notifications', 'codes'])
            .filter(function (n) { return n.read !== true; });
          function keyOf(n) {
            return n.key || ((n.kind || 'n') + ':' + (n.id || n.code || ''));
          }
          function iconOf(n) {
            if (n.kind === 'broadcast') return ICON.send;
            if (n.kind === 'redeem') return ICON.gift;
            if (n.kind === 'ticket_reply') return ICON.ticket;
            if (n.kind === 'wallet') return ICON.wallet;
            if (n.kind === 'subscription') return ICON.calendar;
            return ICON.bell;
          }
          view.innerHTML = head('اعلان‌ها') +
            (items.length
              ? '<p class="notif-hint">برای انتخاب و حذف، روی اعلان نگه دار؛ ' +
                'اعلان دیده‌شده دیگر نشان داده نمی‌شود و بعد از ۲ روز ' +
                'خودکار حذف می‌شود.</p>' + selBarHtml() +
                items.map(function (n) {
                  var isTicket = n.kind === 'ticket_reply' && n.ticket_id;
                  var isBroadcast = n.kind === 'broadcast';
                  var title = n.title ||
                    (isBroadcast ? 'پیام همگانی'
                      : (n.kind === 'redeem' ? 'کد هدیه' : 'اعلان'));
                  var body = n.text || n.message ||
                    (n.duration_days
                      ? 'اشتراک ' + faNum(n.duration_days, 0) + ' روزه' : '');
                  var expires = isBroadcast ? expiresMap[String(n.id)] : null;
                  return '<div class="card notif-card unread' +
                    (isTicket ? ' tappable' : '') +
                    '" data-key="' + esc(keyOf(n)) + '"' +
                    (isTicket ? ' data-ticket="' + esc(n.ticket_id) + '"' : '') + '>' +
                    '<div class="notif-top"><input class="sel-check" type="checkbox" aria-label="انتخاب اعلان">' +
                    '<span class="notif-ico">' + iconOf(n) + '</span><b>' +
                    '<span class="notif-dot" aria-label="ناخوانده"></span>' +
                    esc(title) + '</b></div>' +
                    (n.has_photo || n.photo_url
                      ? authPhotoHtml(n.photo_url, 'notif-photo') : '') +
                    (n.code ? '<p><span class="cmd" data-copy="' + esc(n.code) + '">' +
                      esc(n.code) + '</span></p>' : '') +
                    (body
                      ? (isBroadcast || (n.formats && n.formats.length)
                          ? fmtHtml(body, n.formats)
                          : '<p class="muted">' + textHtml(body) + '</p>')
                      : '') +
                    (n.created_at
                      ? '<p class="muted notif-date" dir="ltr">' +
                        esc(fmtDateEn(n.created_at)) + '</p>' : '') +
                    (expires
                      ? '<p class="muted notif-expiry">⏳ تا ' +
                        esc(fmtDateEn(expires)) + ' می‌ماند، بعد خودکار حذف می‌شود</p>'
                      : '') +
                    (n.code && n.can_redeem !== false
                      ? '<button class="btn green small" type="button" data-redeem="' +
                        esc(n.code) + '">فعال کن</button>'
                      : (n.used_recently
                        ? '<span class="pill green">استفاده شد ✓</span>' : '')) +
                    (isTicket ? '<p class="muted">برای پاسخ، روی اعلان بزن ‹</p>' : '') +
                    '</div>';
                }).join('')
              : '<div class="empty">اعلان تازه‌ای نیست.</div>');
          wireBack(); wireCopy(); wireAuthPhotos(view); wireSpoilers(view);
          Array.prototype.forEach.call(view.querySelectorAll('[data-ticket]'), function (c) {
            c.addEventListener('click', function (e) {
              if (e.target.closest('[data-copy],.fmt-spoiler,input')) return;
              state.ticketId = c.dataset.ticket;
              sub('ticketDetail');
            });
          });
          var _bar = view.querySelector('.sel-bar');
          if (_bar) wireLongPressSelect(view, '.notif-card', _bar, function (sel) {
            askConfirm('مطمئنی؟', faNum(sel.length, 0) + ' اعلان حذف شود؟', function () {
              api('/api/miniapp/notifications/delete',
                { method: 'POST', body: { keys: sel.map(function (c) { return c.dataset.key; }) } })
                .then(function () { toast('اعلان‌ها حذف شد'); PAGES.notifications(); })
                .catch(function (err) { toast(err.message); });
            }, 'تأیید', 'لغو');
          });
          Array.prototype.forEach.call(view.querySelectorAll('[data-redeem]'), function (b) {
            b.addEventListener('click', function () {
              postForm('/api/miniapp/redeem', { code: b.dataset.redeem },
                'کد فعال شد و اشتراک آمد', function () { PAGES.notifications(); });
            });
          });
          /* دیده‌شدن: همین اعلان‌ها خوانده+حذف از لیست می‌شوند؛ دفعه
             بعد دیگر نشان داده نمی‌شوند و نشان زنگوله پاک می‌شود. */
          if (items.length) {
            api('/api/miniapp/p2/notifications/seen',
              { method: 'POST', body: { keys: items.map(keyOf) } })
              .then(function () { paintBell(0); }).catch(function () {});
          } else {
            paintBell(0);
          }
        });
      });
  };
  function paintBell(n) {
    var b = $('bellBadge');
    if (n > 0) { b.textContent = faNum(n, 0); b.classList.remove('hidden'); }
    else b.classList.add('hidden');
  }
  var copyWired = false;
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    ta.style.pointerEvents = 'none';
    document.body.appendChild(ta);
    try {
      ta.focus({ preventScroll: true });
      ta.select();
      ta.setSelectionRange(0, ta.value.length);
      return !!document.execCommand('copy');
    } catch (e) {
      return false;
    } finally {
      document.body.removeChild(ta);
    }
  }
  function copyText(text) {
    text = String(text);
    if (navigator.clipboard && navigator.clipboard.writeText &&
        window.isSecureContext !== false) {
      return navigator.clipboard.writeText(text)
        .then(function () { return true; })
        .catch(function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function wireCopy() {
    if (copyWired) return;
    copyWired = true;
    view.addEventListener('keydown', function (e) {
      var el = e.target && e.target.closest ? e.target.closest('.copy-val') : null;
      if (el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); el.click(); }
    });
    /* Delegation: chips rendered later (help search/API refresh) also work,
       and re-rendering can never attach duplicate handlers. */
    view.addEventListener('click', function (e) {
      var el = e.target && e.target.closest ? e.target.closest('[data-copy]') : null;
      if (!el || !view.contains(el) || el.dataset.copy == null) return;
      var text = el.dataset.copy;
      e.stopPropagation();
      copyText(text).then(function (ok) {
        if (!ok) {
          toast('کپی نشد؛ دستور را دستی کپی کن');
          return;
        }
        el.classList.add('copied');
        setTimeout(function () { el.classList.remove('copied'); }, 1200);
        try {
          if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred('success');
        } catch (err) {}
        toast('کپی شد');
      });
    }, true); /* capture: کپی داخل دکمه کارت، ناوبری کارت را فعال نمی‌کند */
  }

  /* ── تیکت ── */
  PAGES.tickets = function () {
    loading();
    apiSoft('/api/miniapp/tickets', { items: [] }).then(function (j) {
      var items = arr(j, ['items', 'tickets']);
      view.innerHTML = head('پشتیبانی و تیکت') +
        '<div class="field"><label>موضوع</label><input class="input" id="tkSubject"></div>' +
        '<div class="field"><label>متن پیام</label><textarea class="input" id="tkText"></textarea></div>' +
        photoFieldHtml('tkPhoto', 'عکس (اختیاری — متن یا عکس، یکی کافی است)') +
        '<button class="btn primary block" type="button" id="tkSend">ارسال تیکت</button>' +
        '<h2 class="sec">تیکت‌های من</h2>' +
        (items.length ? items.map(function (t) {
          return '<button class="row" type="button" data-ticket="' + esc(t.id) + '">' +
            '<span class="tile blue">' + ICON.ticket + '</span><span class="grow"><b>' +
            esc(t.subject || 'تیکت') + '</b><small>' + esc(t.status_fa || t.status || '') +
            '</small></span><span class="chev">‹</span></button>';
        }).join('') : '<div class="empty">تیکتی نیست.</div>');
      wireBack(); wirePhotoField('tkPhoto');
      Array.prototype.forEach.call(view.querySelectorAll('[data-ticket]'), function (b) {
        b.addEventListener('click', function () { state.ticketId = b.dataset.ticket; sub('ticketDetail'); });
      });
      $('tkSend').addEventListener('click', function () {
        var subject = $('tkSubject').value.trim(), text = $('tkText').value.trim();
        if (!text && !hasPhoto('tkPhoto')) {
          toast('متن تیکت یا عکس را وارد کن'); return;
        }
        readPhoto($('tkPhoto'), function (b64, name) {
          postForm('/api/miniapp/tickets',
            { subject: subject, message: text, photo_base64: b64 || '', photo_name: name || '' },
            'تیکت ارسال شد', function () { PAGES.tickets(); });
        });
      });
    });
  };
  function readPhoto(input, cb) {
    var f = input && input.files && input.files[0];
    if (!f) { cb('', ''); return; }
    var r = new FileReader();
    r.onload = function () { cb(String(r.result).split(',')[1] || '', f.name); };
    r.onerror = function () { cb('', ''); };
    r.readAsDataURL(f);
  }
  PAGES.ticketDetail = function () {
    var id = state.ticketId;
    loading();
    apiSoft('/api/miniapp/tickets/' + id, { messages: [] }).then(function (j) {
      var msgs = arr(j, ['messages', 'items']);
      view.innerHTML = head('تیکت') +
        (msgs.length ? msgs.map(function (m) {
          var admin = m.from_admin || m.sender_role === 'admin' ||
            m.role === 'admin';
          return '<div class="msg' + (admin ? '' : ' mine') + '">' +
            ((m.has_photo || m.photo_url)
              ? authPhotoHtml(m.photo_url, 'msg-photo') : '') +
            textHtml(m.text || m.message || m.body || '') +
            '<br><small>' + esc(admin ? 'پشتیبانی' : 'تو') +
            (m.created_at ? ' • ' + esc(fmtDateEn(m.created_at)) : '') +
            '</small></div>';
        }).join('') : '<div class="empty">پیامی نیست.</div>') +
        '<div class="field"><label>پاسخ</label><textarea class="input" id="tkReply"></textarea></div>' +
        photoFieldHtml('tkReplyPhoto',
          'عکس (اختیاری — متن یا عکس، یکی کافی است)') +
        '<button class="btn primary block" type="button" id="tkReplyGo">ارسال پاسخ</button>';
      wireBack(); wireAuthPhotos(view); wirePhotoField('tkReplyPhoto');
      $('tkReplyGo').addEventListener('click', function () {
        var text = $('tkReply').value.trim();
        if (!text && !hasPhoto('tkReplyPhoto')) {
          toast('متن پاسخ یا عکس را وارد کن'); return;
        }
        readPhoto($('tkReplyPhoto'), function (b64, name) {
          postForm('/api/miniapp/tickets/' + id + '/reply',
            { text: text, photo_base64: b64 || '', photo_name: name || '' },
            'پاسخ ارسال شد', function () { PAGES.ticketDetail(); });
        });
      });
    });
  };

  /* ── راهنما: بخش جدا، کوتاه، دستور با زدن کپی می‌شود ── */
  function helpCommands(it) {
    var out = [], seen = {};
    function add(cmd) {
      cmd = String(cmd || '').trim();
      if (!cmd || seen[cmd]) return;
      seen[cmd] = true;
      out.push(cmd);
    }
    add(it.dot_command);
    var example = String(it.example || '').trim();
    if (example) {
      /* Examples may list several commands (، or / separated) or carry a
         short prefix such as «در گروه:». Split them so each chip copies
         only its own exact command. URLs are never split on slashes. */
      var parts = [];
      example.split(/\s*،\s*/).forEach(function (chunk) {
        if (/https?:\/\//.test(chunk)) parts.push(chunk);
        else chunk.split(/\s*\/\s*/).forEach(function (p) { parts.push(p); });
      });
      parts.forEach(function (part) {
        var m = part.trim().match(/(?:^|:\s*|\+\s*)(\..+|\/start)$/);
        if (m) add(m[1]);
      });
    }
    return out;
  }
  function helpSections(data) {
    /* یک دستور = یک ردیف: ردیف‌های تکراری (مثل .کپی لینک/ریپلای) ادغام
       می‌شوند و کاربرد هر دو می‌ماند؛ ریپورتر اگر در داده سرور نبود
       همین‌جا اضافه می‌شود تا راهنما کامل باشد. */
    var sections = JSON.parse(JSON.stringify(data.sections || []));
    var hasReporter = sections.some(function (sec) {
      return (sec.items || []).some(function (it) {
        return it.key === 'reporter' || /ریپورتر/.test(it.title_fa || '');
      });
    });
    if (!hasReporter) {
      var tools = sections.filter(function (sec) { return sec.category === 'ابزارها'; })[0];
      if (!tools) { tools = { category: 'ابزارها', items: [] }; sections.push(tools); }
      tools.items.push({ key: 'reporter', category: 'ابزارها',
        title_fa: 'ریپورتر — گزارش اکانت جعلی و کلاهبردار',
        dot_command: '.ریپورتر',
        usage_fa: 'کانال، گروه یا اکانت جعلی و کلاهبردار را گزارش می‌کند؛ هدف و دلیل (کلاهبرداری یا جعلی) را انتخاب کن و وضعیت گزارش را همین‌جا ببین. در مینی‌اپ از ابزارها ← ریپورتر و در پنل ربات هم هست.',
        example: '.ریپورتر @username' });
    }
    sections.forEach(function (sec) {
      var byCmd = {}, merged = [];
      (sec.items || []).forEach(function (it) {
        if (!it.dot_command) return;
        var prev = byCmd[it.dot_command];
        if (!prev) { byCmd[it.dot_command] = it; merged.push(it); return; }
        if (it.usage_fa && prev.usage_fa.indexOf(it.usage_fa) < 0)
          prev.usage_fa = prev.usage_fa + ' ' + it.usage_fa;
        if (it.example && prev.example !== it.example)
          prev.example = (prev.example ? prev.example + '، ' : '') + it.example;
      });
      sec.items = merged;
    });
    return sections;
  }
  PAGES.help = function () {
    var raw = state.help || window.CIANET_HELP || { sections: [], total: 0 };
    var data = { sections: helpSections(raw) };
    data.total = data.sections.reduce(function (n, sec) { return n + sec.items.length; }, 0);
    view.innerHTML = head('راهنما') +
      '<p class="muted">' + enNum(data.total, 0) +
      ' دستور. زیر هر دستور نوشته شده به چه کاری می‌آید؛ روی دستور بزن تا فقط خودش کپی شود.</p>' +
      '<div class="field search"><input class="input" id="helpQ" placeholder="جستجو در راهنما…"></div>' +
      '<div id="helpList"></div>';
    wireBack();
    function render(q) {
      q = (q || '').trim();
      var html = '';
      (data.sections || []).forEach(function (sec) {
        var en = window.CiaUI && window.CiaUI.lang === 'en';
        var items = (sec.items || []).filter(function (it) {
          if (!it.dot_command) return false;
          var he = en && window.CiaUI.helpEn[it.key];
          return !q || (it.title_fa + ' ' + (it.dot_command || '') + ' ' +
            (it.usage_fa || '') + ' ' + (it.example || '') + ' ' +
            (he ? he[0] : '')).toLowerCase()
            .indexOf(q.toLowerCase()) >= 0;
        });
        if (!items.length) return;
        html += '<h2 class="sec">' + esc(en && window.CiaUI.catEn[sec.category]
          ? window.CiaUI.catEn[sec.category] : sec.category) + '</h2><div class="card">' +
          items.map(function (it) {
            var he = en && window.CiaUI.helpEn[it.key];
            var cmds = helpCommands(it);
            var where = /ریپلای/.test(it.usage_fa || '') ? 'روی پیام ریپلای بزن'
              : /در گروه/.test(it.usage_fa || '') ? 'در گروه'
              : /پیوی/.test(it.usage_fa || '') ? 'در پیوی' : '';
            return '<div class="help-item"><div class="help-head"><b>' +
              esc(he ? he[0] : it.title_fa) + '</b>' +
              (where ? '<span class="help-where">' + where + '</span>' : '') + '</div>' +
              (it.usage_fa ? '<p class="help-usage"><span class="help-do">چی کار می‌کند؟</span> ' +
                esc(it.usage_fa) + '</p>' : '') +
              (cmds.length
                ? '<div class="help-cmds">' + cmds.map(function (cmd, ci) {
                    return (ci === 1 ? '<span class="help-ex-label">مثال:</span>' : '') +
                      '<button class="cmd help-cmd" type="button" data-copy="' +
                      esc(cmd) + '" title="کپی دستور">' + esc(enDigits(cmd)) + '</button>';
                  }).join('') + '</div>'
                : '') + '</div>';
          }).join('') + '</div>';
      });
      $('helpList').innerHTML = html || '<div class="empty">چیزی پیدا نشد.</div>';
      wireCopy();
    }
    $('helpQ').addEventListener('input', function (e) { render(e.target.value); });
    render('');
    if (!state.help) {
      api('/api/miniapp/help').then(function (j) {
        if (j && j.sections) { state.help = j; if (state.page === 'help') PAGES.help(); }
      }).catch(function () {});
    }
  };

  /* ── نوع اتصال: API رسمی / غیررسمی (§14) ── */
  PAGES.connectionMode = function () {
    loading();
    apiSoft('/api/miniapp/connection-mode',
      { mode: (state.me && state.me.connection_mode) || 'unofficial',
        self_logged_in: !!(state.me && state.me.self_logged_in) })
    .then(function (j) {
      var mode = j.mode === 'official' ? 'official' : 'unofficial';
      if (state.me) state.me.connection_mode = mode;
      function opt(m, title, desc) {
        return '<button class="card conn-opt' + (mode === m ? ' active' : '') +
          '" type="button" data-conn="' + m + '"><b>' + title +
          (mode === m ? ' <span class="pill green">فعال</span>' : '') +
          '</b><p class="muted">' + desc + '</p></button>';
      }
      view.innerHTML = head('نوع اتصال تلگرام') +
        opt('unofficial', 'API غیررسمی تلگرام',
          'سلف‌بات با Telethon وصل می‌ماند و کنترل کامل سلف فعال است؛ ' +
          'تلگرام خودش هشدار کلاینت غیررسمی را به مخاطبین نشان می‌دهد.') +
        opt('official', 'API رسمی تلگرام',
          'سشن سلف قطع/پایان داده می‌شود و فقط ربات رسمی با Bot API ' +
          'می‌ماند؛ کنترل سلف خاموش می‌شود. زمان پاک شدن هشدار دست ' +
          'تلگرام است و فوری تضمین نمی‌شود. api_id رسمی جعل نمی‌شود.') +
        '<p class="muted center">دستور: <span class="cmd">.اتصال رسمی</span> / ' +
        '<span class="cmd">.اتصال غیررسمی</span> — دکمه پنل ربات هم همین ' +
        'وضعیت را عوض می‌کند؛ هر سه جا یکی‌اند.</p>';
      wireBack();
      Array.prototype.forEach.call(view.querySelectorAll('[data-conn]'), function (b) {
        b.addEventListener('click', function () {
          var want = b.dataset.conn;
          if (want === mode) { toast('همین حالت فعال است'); return; }
          var apply = function () {
            api('/api/miniapp/connection-mode',
              { method: 'POST', body: { mode: want } }).then(function (r) {
              if (state.me) { state.me.connection_mode = want;
                if (want === 'official') state.me.self_logged_in = false; }
              toast(r.note || 'نوع اتصال ذخیره شد');
              PAGES.connectionMode();
            }).catch(function (e) { toast(e.message); });
          };
          if (want === 'official') {
            askConfirm('API رسمی تلگرام',
              'سشن سلف قطع می‌شود و کنترل سلف خاموش می‌شود؛ فقط ربات ' +
              'رسمی می‌ماند. زمان پاک شدن هشدار دست تلگرام است. ادامه می‌دهی؟',
              apply);
          } else { apply(); }
        });
      });
    });
  };

  /* ── پروفایل ── */
  PAGES.profile = function () {
    var me = state.me || EMPTY_ME;
    var name = [me.first_name, me.last_name].filter(Boolean).join(' ') || 'کاربر';
    var sub = me.subscription || {};
    view.innerHTML = head('پروفایل') +
      '<div class="card center"><div class="ava" style="width:76px;height:76px;border-radius:50%;' +
      'margin:0 auto 8px;display:grid;place-items:center;background:var(--surface);font-size:28px;font-weight:900;overflow:hidden">' +
      avatarInner(me, name) + '</div><b>' + copyVal(name, esc(name)) + '</b>' +
      '<p class="muted">' + (me.username ? copyVal('@' + me.username, '@' + esc(me.username), 'nowrap') + ' • ' : '') +
      'آیدی: ' + (me.user_id ? copyVal(plainId(me.user_id), plainId(me.user_id), 'nowrap') : '—') + '</p>' +
      (me.bio ? '<p class="muted">' + esc(me.bio) + '</p>' : '') +
      '<p class="muted">شماره: ' + (me.phone ? copyVal(enDigits(me.phone), '<span dir="ltr">' + esc(enDigits(me.phone)) + '</span>', 'nowrap') : 'مخفی') + '</p>' +
      '<span class="pill ' + (me.self_logged_in ? 'green' : 'red') + '">' +
      (me.self_logged_in ? 'سلف فعال است' : 'سلف فعال نیست') + '</span></div>' +
      kvCard({
        plan: sub.active ? (sub.plan || 'فعال') : 'ندارد',
        days: sub.active ? faNum(sub.days_left, 0) + ' روز' : '—',
        balance: faNum(me.wallet_balance, 0),
        role: me.is_admin ? 'ادمین' : 'کاربر'
      }, { plan: 'اشتراک', days: 'روز باقی‌مانده', balance: 'موجودی کیف پول', role: 'نقش' }) +
      (me.self_logged_in
        ? '<h2 class="sec">ویرایش اطلاعات سلف</h2>' +
          '<div class="field"><label>نام</label><input class="input" id="pfName" value="' +
          esc(me.first_name || '') + '"></div>' +
          '<div class="field"><label>بیو <small class="muted" id="pfBioCount" dir="ltr">' +
          enNum((me.bio || '').length, 0) + '/70</small></label>' +
          '<input class="input" id="pfBio" maxlength="70" value="' +
          esc(me.bio || '') + '"></div>' +
          '<button class="btn primary block" type="button" id="pfSave">ذخیره اطلاعات</button>'
        : '') +
      row(ICON.wallet, 'gold', 'موجودی من', 'کیف پول و خرید اشتراک', 'wallet') +
      row(ICON.clock, 'purple', 'ساعت و ترجمه', 'تنظیمات ساعت و زبان', 'clock') +
      row(ICON.ticket, 'blue', 'پشتیبانی و تیکت', '', 'tickets') +
      row(ICON.shield, 'red', 'نوع اتصال تلگرام',
        me.connection_mode === 'official' ? 'API رسمی' : 'API غیررسمی',
        'connectionMode') +
      (!me.self_logged_in
        ? '<button class="btn primary block" type="button" data-activate>فعال‌سازی در ربات اصلی</button>'
        : '') +
      '<p class="muted center">CiaNet Self ᵛ¹ˑ⁴ — مینی‌اپ شیشه‌ای</p>' + providerFooter();
    wireBack(); wireRows(); wireActivate(); wireCopy();
    var pfBio = $('pfBio');
    if (pfBio) pfBio.addEventListener('input', function () {
      var c = $('pfBioCount');
      if (c) c.textContent = enNum(pfBio.value.length, 0) + '/70';
    });
    var pfSave = $('pfSave');
    if (pfSave) pfSave.addEventListener('click', function () {
      postForm('/api/miniapp/profile',
        { first_name: $('pfName').value.trim(), bio: $('pfBio').value.trim() },
        'اطلاعات سلف ذخیره شد', function () {
          if (state.me) {
            state.me.first_name = $('pfName').value.trim();
            state.me.bio = $('pfBio').value.trim();
          }
          paintHeader();
        });
    });
  };

  /* ── ادمین: فقط وقتی ادمین وارد شود — کنترل کامل، هم‌تراز پنل ربات ── */
  function adminGuard() {
    if (state.me && state.me.is_admin) return true;
    view.innerHTML = head('پنل ادمین') +
      '<div class="empty">این بخش فقط برای ادمین است.</div>';
    wireBack(); return false;
  }
  function ownerGuard() {
    if (state.me && state.me.is_owner) return true;
    view.innerHTML = head('پنل ادمین') +
      '<div class="empty">این بخش فقط برای مالک سیستم (OWNER) است.</div>';
    wireBack(); return false;
  }
  function admPost(path, body, okMsg, reload) {
    postForm(path, body, okMsg, reload || null);
  }
  PAGES.admin = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/stats', {}).then(function (j) {
      view.innerHTML = head('پنل ادمین') +
        '<div class="stat-grid admin-stats">' +
        '<div class="stat"><b>' + enNum(j.users, 0) + '</b><small>کاربران</small></div>' +
        '<div class="stat"><b>' + enNum(j.accounts, 0) + '</b><small>سلف‌ها</small></div>' +
        '<div class="stat"><b>' + enNum(j.revenue, 0) + '</b><small>درآمد</small></div>' +
        '<div class="stat"><b>' + enNum(j.open_tickets, 0) + '</b><small>تیکت باز</small></div></div>' +
        '<h2 class="sec admin-sec">کاربران و پشتیبانی</h2><div class="admin-grid">' +
        row(ICON.users, 'blue', 'کاربران ثبت‌شده', 'مشخصات، بن/رفع بن، اشتراک و کیف پول', 'adminUsers') +
        '<button class="row" type="button" data-go="adminUsers">' +
        '<span class="tile gold">' + ICON.crown + '</span>' +
        '<span class="grow"><b>اشتراک‌های مستقیم</b>' +
        '<small>کنترل کامل هر کاربر: اشتراک، کیف پول، بن و پیام</small></span>' +
        '<span class="chev">‹</span></button>' +
        row(ICON.ticket, '', 'تیکت‌ها', 'انتخاب کاربر، پاسخ و بستن تیکت', 'adminTickets') +
        row(ICON.send, 'green', 'پیام همگانی', 'ارسال به همه کاربران و تاریخچه', 'adminBroadcast') +
        '</div><h2 class="sec admin-sec">مالی و فروش</h2><div class="admin-grid">' +
        row(ICON.wallet, 'gold', 'قیمت‌ها، کیف پول و مالی', 'قیمت پلن‌ها، کیف پول تتر، فاکتور و سفارش', 'adminPricing') +
        row(ICON.gift, 'gold', 'کدهای ردیم', 'ساخت، فعال/غیرفعال، زنگوله، ارسال و حذف', 'adminRedeem') +
        row(ICON.shield, '', 'لایسنس و کد تخفیف', 'ساخت لایسنس و کد تخفیف', 'adminLicenses') +
        row(ICON.users, 'gold', 'نمایندگی', 'درخت و سطح نماینده‌ها', 'reseller') +
        row(ICON.chart, '', 'گزارش هفتگی', 'استفاده و فروش هفته', 'weeklyReport') +
        '</div><h2 class="sec admin-sec">سلف‌ها و ربات‌ها</h2><div class="admin-grid">' +
        row(ICON.bolt, 'green', 'سلف‌ها / اکانت‌ها', 'همه اکانت‌های سلف و وضعیتشان', 'adminAccounts') +
        row(ICON.bolt, 'blue', 'ربات‌های اختصاصی', 'فهرست، اجرا/توقف، تمدید و لغو ربات‌ها', 'adminBots') +
        '</div><h2 class="sec admin-sec">تنظیمات و ظاهر</h2><div class="admin-grid">' +
        row(ICON.gear, 'purple', 'تنظیمات و دکمه‌ها', 'تم و دکمه‌های ربات، آزمایشی و عضویت اجباری', 'adminTheme') +
        row(ICON.star, 'gold', 'ایموجی پرمیوم دکمه‌ها', 'آیدی ایموجی پرمیوم هر دکمه ربات', 'adminPremiumEmoji') +
        row(ICON.globe, 'green', 'کانفینگ ساب رایگان', 'ویرایش لینک ساب اول و دوم برای همه کاربران', 'adminFreeSub') +
        '</div>' +
        (state.me.is_owner ?
          '<h2 class="sec admin-sec">امنیت و سیستم</h2><div class="admin-grid">' +
          row(ICON.refresh, 'green', 'بکاپ و بازیابی', 'بکاپ خودکار و بازیابی از فایل بکاپ', 'adminBackup') +
          row(ICON.clock, 'green', 'بکاپ ساعتی سلف', 'گروه مقصد بکاپ ساعتی سشن‌های سلف', 'adminSelfBackup') +
          row(ICON.refresh, '', 'آپدیت و ورژن', 'نسخه نصب‌شده، چک آپدیت و آپدیت خودکار', 'adminUpdate') +
          row(ICON.lock, 'red', 'مجوزهای حساس', 'اعطا و سلب مجوز امنیت اکانت', 'adminCaps') +
          row(ICON.users, 'red', 'نقش‌ها و نمایندگی', 'ادمین‌ها، نماینده‌ها و درخواست‌های نمایندگی', 'adminRoles') +
          row(ICON.shield, 'red', 'تنظیمات ریپورتر', 'سوییچ، سقف روزانه و آمار ریپورتر', 'adminReporter') +
          '</div>'
          : '');
      wireBack(); wireRows();
    });
  };

  /* ادمین: ویرایش لینک‌های کانفینگ ساب رایگان */
  PAGES.adminFreeSub = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/free-sub', null).then(function (j) {
      var links = (j && j.links) || [];
      view.innerHTML = head('کانفینگ ساب رایگان') +
        '<div class="card"><p class="muted">این دو لینک برای همه کاربران در مینی‌اپ، پنل ربات و دستور .کانفینگ نشان داده می‌شود و عوضشان کنی همان لحظه برای همه عوض می‌شود.</p>' +
        '<div class="field"><label>لینک ساب اول</label>' +
        '<input class="input" id="fsLink1" dir="ltr" value="' +
        esc((links[0] || {}).url || '') + '"></div>' +
        '<div class="field"><label>لینک ساب دوم</label>' +
        '<input class="input" id="fsLink2" dir="ltr" value="' +
        esc((links[1] || {}).url || '') + '"></div>' +
        '<button class="btn primary block" type="button" id="fsSave">ذخیره لینک‌ها</button></div>';
      wireBack();
      $('fsSave').addEventListener('click', function () {
        api('/api/miniapp/admin/free-sub', { method: 'POST', body: {
          link1: $('fsLink1').value.trim(),
          link2: $('fsLink2').value.trim()
        } }).then(function () {
          toast('ذخیره شد؛ لینک‌های ساب برای همه عوض شد');
        }).catch(function (e) { toast(e.message || 'ذخیره نشد'); });
      });
    }).catch(function (e) {
      view.innerHTML = head('کانفینگ ساب رایگان') + errBox(e); wireBack();
    });
  };

  /* کاربران: لیست + جستجو + جزئیات با همه کنترل‌ها */
  PAGES.adminUsers = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/users', { users: [] }).then(function (j) {
      var users = arr(j, ['users', 'items']);
      view.innerHTML = head('کاربران ثبت‌شده') +
        '<div class="field"><input class="input" id="auQ" placeholder="جستجو: نام، یوزرنیم، آیدی عددی یا شماره…"></div>' +
        '<div id="auList"></div>';
      wireBack(); wireCopy();
      function paint(q) {
        var list = users.filter(function (u) {
          if (!q) return true;
          return ((u.first_name || '') + ' ' + (u.last_name || '') + ' ' +
            (u.username || '') + ' ' + (u.user_id || '') + ' ' + (u.phone || '') + ' ' + (u.login_phone || '')).toLowerCase()
            .indexOf(q.toLowerCase()) >= 0;
        });
        $('auList').innerHTML = list.length ? list.map(function (u) {
          return '<button class="card" type="button" data-au="' + esc(u.user_id) +
            '" style="display:block;width:100%;text-align:right">' +
            (u.photo_url ? '<img src="' + esc(u.photo_url) + '" alt="" style="width:44px;height:44px;border-radius:50%;object-fit:cover;float:right;margin-left:10px">' : '') + '<b>' +
            copyVal([u.first_name, u.last_name].filter(Boolean).join(' ') || 'کاربر',
              esc([u.first_name, u.last_name].filter(Boolean).join(' ') || 'کاربر')) + '</b>' +
            '<p class="muted">' + (u.username ? copyVal('@' + u.username, '@' + esc(u.username), 'nowrap') + ' • ' : '') +
            'آیدی عددی: ' + copyVal(plainId(u.user_id), '<span dir="ltr">' + plainId(u.user_id) + '</span>', 'nowrap') +
            ' • شماره لاگین: ' + ((u.login_phone || u.phone)
              ? copyVal(enDigits(u.login_phone || u.phone),
                  '<span dir="ltr">' + esc(enDigits(u.login_phone || u.phone)) + '</span>', 'nowrap')
              : '<span dir="ltr">' + esc(enDigits(u.phone_missing_reason || 'ثبت نشده')) + '</span>') + '</p>' +
            (u.login_at_text ? '<p class="muted">تاریخ لاگین سلف: ' + esc(enDigits(u.login_at_text)) + '</p>' : '') +
            '<p class="muted">اشتراک: ' + esc(enDigits(u.subscription || '—')) +
            ' • موجودی: ' + enNum(u.wallet_balance) + ' تومان' +
            (u.session_status ? ' • سلف: ' + esc(u.session_status) : '') + '</p>' +
            (u.bio ? '<p class="muted">' + esc(u.bio) + '</p>' : '') + '</button>';
        }).join('') : '<div class="empty">کاربری پیدا نشد.</div>';
        Array.prototype.forEach.call($('auList').querySelectorAll('[data-au]'), function (b) {
          b.addEventListener('click', function () {
            state.adminUserId = Number(b.dataset.au); sub('adminUser');
          });
        });
      }
      paint('');
      $('auQ').addEventListener('input', function () { paint($('auQ').value.trim()); });
    });
  };
  PAGES.adminUser = function () {
    if (!adminGuard()) return;
    var uid = state.adminUserId;
    if (!uid) { view.innerHTML = head('کاربر') + '<div class="empty">کاربری انتخاب نشده.</div>'; wireBack(); return; }
    loading();
    apiSoft('/api/miniapp/admin/users/' + uid, {}).then(function (j) {
      var u = j.user || {}, p = j.profile || {}, subInfo = j.subscription || {};
      var name = [u.first_name || p.first_name, u.last_name || p.last_name]
        .filter(Boolean).join(' ') || 'کاربر';
      var uname = u.username || p.username || '';
      var photo = p.photo_url || u.photo_url || '';
      function kv(label, val) {
        return '<div class="kv"><span>' + label + '</span><b>' + val + '</b></div>';
      }
      view.innerHTML = head(name) +
        '<div class="card admin-user-card">' +
        (photo
          ? '<img src="' + esc(photo) + '" alt="" style="width:72px;height:72px;border-radius:50%;object-fit:cover;display:block;margin:0 auto 8px">'
          : '<div class="admin-user-ava">' + esc((name || '؟').slice(0, 1)) + '</div>') +
        kv('نام', copyVal(name, esc(name))) +
        kv('یوزرنیم', uname ? copyVal('@' + uname, '<span dir="ltr">@' + esc(uname) + '</span>', 'nowrap') : 'ندارد') +
        kv('آیدی عددی', copyVal(plainId(uid), '<span dir="ltr">' + plainId(uid) + '</span>', 'nowrap')) +
        kv('بیو', (p.bio || u.bio) ? esc(p.bio || u.bio) : 'ندارد') +
        kv('شماره لاگین', (j.login_phone || u.login_phone || p.phone || u.phone)
          ? copyVal(enDigits(j.login_phone || u.login_phone || p.phone || u.phone),
              '<span dir="ltr">' + esc(enDigits(j.login_phone || u.login_phone || p.phone || u.phone)) + '</span>', 'nowrap')
          : '<span dir="ltr">' + esc(enDigits(j.phone_missing_reason || 'ثبت نشده')) + '</span>') +
        kv('تاریخ لاگین سلف', j.login_at_text ? esc(enDigits(j.login_at_text)) : 'ثبت نشده') +
        kv('نقش', esc(j.role_fa || 'کاربر')) +
        kv('اشتراک', esc(enDigits(subInfo.plan || 'ندارد')) +
          (subInfo.expires_at ? ' • تا ' + esc(enDigits(subInfo.expires_at)) : '')) +
        kv('موجودی کیف پول', enNum(j.wallet_balance) + ' تومان') +
        kv('وضعیت سلف', esc(j.session_status || 'فعال نشده')) +
        '<span class="pill ' + (j.blocked ? 'red' : 'green') + '">' +
        (j.blocked ? 'مسدود' : 'فعال') + '</span> ' +
        '<span class="pill ' + (j.self_active && !j.self_disabled ? 'green' : 'red') + '">' +
        'سلف: ' + esc(j.session_status || 'فعال نشده') + '</span></div>' +
        (j.blocked
          ? '<button class="btn green block" type="button" id="auUnban">رفع بن کاربر</button>'
          : '<button class="btn danger block" type="button" id="auBan">بن کاربر</button>') +
        '<h2 class="sec">اشتراک</h2>' +
        '<div class="field"><label>تعداد روز</label><input class="input" id="auDays" inputmode="numeric" value="30"></div>' +
        '<button class="btn primary block" type="button" id="auGrant">دادن / تمدید اشتراک</button>' +
        '<button class="btn ghost block" type="button" id="auRevoke">لغو اشتراک</button>' +
        '<h2 class="sec">کیف پول (تومان)</h2>' +
        '<div class="field"><label>مبلغ</label><input class="input" id="auAmount" inputmode="numeric"></div>' +
        '<button class="btn green block" type="button" id="auCredit">شارژ کیف پول</button>' +
        '<button class="btn ghost block" type="button" id="auDebit">کم کردن از کیف پول</button>' +
        '<h2 class="sec">کنترل سلف و پیام</h2>' +
        '<div class="field"><label>پیام مستقیم به کاربر</label>' +
        '<input class="input" id="auMsg" placeholder="متن پیام…"></div>' +
        '<button class="btn primary block" type="button" id="auSend">ارسال پیام به کاربر</button>' +
        '<button class="btn ghost block" type="button" id="auRelogin">درخواست ورود دوباره سلف</button>' +
        '<button class="btn danger block" type="button" id="auForceOff">قطع اجباری سلف و سشن</button>' +
        '<h2 class="sec">تیکت‌های کاربر</h2>' +
        (arr(j, ['tickets']).length ? arr(j, ['tickets']).map(function (t) {
          return '<button class="card" type="button" data-aut="' + esc(t.id) +
            '" style="display:block;width:100%;text-align:right">' + 'تیکت #' +
            plainId(t.id) + ' • ' + esc(t.unit || '') + ' • ' +
            esc(t.status === 'open' ? 'باز' : 'بسته') + '</button>';
        }).join('') : '<div class="empty">تیکتی ندارد.</div>') +
        '<h2 class="sec">سفارش‌ها</h2>' +
        (arr(j, ['orders']).length ? arr(j, ['orders']).map(function (o) {
          return '<div class="kv"><span>' + esc(o.plan || o.id || '') + '</span><b>' +
            esc(o.status_fa || o.status || '') + '</b></div>';
        }).join('') : '<div class="empty">سفارشی نیست.</div>');
      wireBack(); wireCopy();
      function reload() { PAGES.adminUser(); }
      var ban = $('auBan'), unban = $('auUnban');
      if (ban) ban.addEventListener('click', function () {
        askConfirm('بن کاربر', 'این کاربر مسدود و سلف‌هایش متوقف شود؟', function () {
          admPost('/api/miniapp/admin/users/' + uid + '/ban', {}, 'کاربر بن شد', reload);
        });
      });
      if (unban) unban.addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/unban', {}, 'رفع بن شد', reload);
      });
      $('auGrant').addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/subscription',
          { action: 'extend', days: Number($('auDays').value) || 30 },
          'اشتراک داده شد', reload);
      });
      $('auRevoke').addEventListener('click', function () {
        askConfirm('لغو اشتراک', 'اشتراک این کاربر لغو شود؟', function () {
          admPost('/api/miniapp/admin/users/' + uid + '/subscription',
            { action: 'revoke' }, 'اشتراک لغو شد', reload);
        });
      });
      $('auCredit').addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/wallet',
          { action: 'credit', amount: Number($('auAmount').value) || 0 },
          'کیف پول شارژ شد', reload);
      });
      $('auDebit').addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/wallet',
          { action: 'debit', amount: Number($('auAmount').value) || 0 },
          'از کیف پول کم شد', reload);
      });
      $('auSend').addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/message',
          { text: $('auMsg').value }, 'پیام در صف ارسال قرار گرفت', reload);
      });
      var relogin = $('auRelogin');
      if (relogin) relogin.addEventListener('click', function () {
        admPost('/api/miniapp/admin/users/' + uid + '/request-relogin',
          {}, 'درخواست ورود دوباره ارسال شد', reload);
      });
      $('auForceOff').addEventListener('click', function () {
        askConfirm('قطع اجباری سلف',
          'سلف و سشن این کاربر قطع شود؟ برای فعال‌سازی دوباره باید از ربات اصلی وارد شود.',
          function () {
            admPost('/api/miniapp/admin/users/' + uid + '/force-deactivate',
              {}, 'سلف کاربر قطع شد', reload);
          });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-aut]'),
        function (b) {
          b.addEventListener('click', function () {
            state.adminTicketId = Number(b.dataset.aut);
            sub('adminTicket');
          });
        });
    });
  };

  /* تیکت‌ها: انتخاب هر کاربر (اسم + آیدی عددی) + پاسخ به همان کاربر */
  PAGES.adminTickets = function () {
    if (!adminGuard()) return;
    var filter = state.adminTicketFilter || 'open';
    loading();
    apiSoft('/api/miniapp/admin/tickets?status=' + filter,
      { tickets: [] }).then(function (j) {
      var items = arr(j, ['tickets', 'items']);
      function chip(key, label) {
        return '<button class="chip' + (filter === key ? ' active' : '') +
          '" type="button" data-tf="' + key + '">' + label + '</button>';
      }
      view.innerHTML = head('تیکت‌ها') +
        '<div class="chips">' + chip('open', 'باز') + chip('closed', 'بسته') +
        chip('all', 'همه') + '</div>' +
        '<div class="field"><input class="input" id="atQ" ' +
        'placeholder="جستجو: اسم، یوزرنیم یا آیدی عددی…"></div>' +
        '<div id="atList"></div>';
      wireBack();
      Array.prototype.forEach.call(view.querySelectorAll('[data-tf]'),
        function (b) {
          b.addEventListener('click', function () {
            state.adminTicketFilter = b.dataset.tf; PAGES.adminTickets();
          });
        });
      function paint(q) {
        var list = items.filter(function (t) {
          if (!q) return true;
          return ((t.name || '') + ' ' + (t.username || '') + ' ' +
            (t.user_id || t.user || '') + ' ' + (t.title || ''))
            .toLowerCase().indexOf(q.toLowerCase()) >= 0;
        });
        $('atList').innerHTML = list.length ? list.map(function (t) {
          var uid = t.user_id || t.user;
          return '<button class="card ticket-card" type="button" data-at="' +
            esc(t.id) + '"><span class="ticket-ava">' +
            (t.photo_url ? '<img src="' + esc(t.photo_url) + '" alt="" ' +
              'onerror="this.remove()">' : '') +
            esc((t.name || '؟').charAt(0)) + '</span>' +
            '<span class="grow"><b>' + copyVal(t.name || 'کاربر', esc(t.name || 'کاربر')) + '</b>' +
            '<small class="muted">' +
            (t.username ? copyVal('@' + t.username, '@' + esc(t.username), 'nowrap') + ' • ' : '') +
            'آیدی عددی: ' + copyVal(plainId(uid), plainId(uid), 'nowrap') + ' • تیکت #' + plainId(t.id) +
            '</small>' +
            (t.last ? '<small class="ticket-last">' +
              (t.last_role === 'admin' ? 'پشتیبانی: ' : 'کاربر: ') + esc(t.last) +
              '</small>' : '') + '</span>' +
            (t.needs_reply ? '<span class="pill pink">منتظر پاسخ</span>'
              : '<span class="pill ' +
                (t.status === 'open' ? 'green' : 'red') + '">' +
                (t.status === 'open' ? 'باز' : 'بسته') + '</span>') +
            '</button>';
        }).join('') : '<div class="empty">تیکتی نیست.</div>';
        Array.prototype.forEach.call(
          $('atList').querySelectorAll('[data-at]'), function (b) {
            b.addEventListener('click', function () {
              state.adminTicketId = Number(b.dataset.at);
              sub('adminTicket');
            });
          });
      }
      paint('');
      $('atQ').addEventListener('input', function () {
        paint($('atQ').value.trim());
      });
    });
  };
  PAGES.adminTicket = function () {
    if (!adminGuard()) return;
    var tid = state.adminTicketId;
    if (!tid) { view.innerHTML = head('تیکت') + '<div class="empty">تیکتی انتخاب نشده.</div>'; wireBack(); return; }
    loading();
    apiSoft('/api/miniapp/tickets/' + tid, {}).then(function (j) {
      var t = j.ticket || {}, msgs = arr(j, ['messages']), u = j.user || {};
      var byId = {};
      msgs.forEach(function (m) { byId[m.id] = m; });
      var replyTo = null;
      view.innerHTML = head(t.subject || t.unit || ('تیکت #' + tid)) +
        '<div class="card ticket-who"><span class="ticket-ava">' +
        (u.photo_url ? '<img src="' + esc(u.photo_url) + '" alt="" ' +
          'onerror="this.remove()">' : '') +
        esc((u.name || '؟').charAt(0)) + '</span><span class="grow"><b>' +
        esc(u.name || 'کاربر') + '</b><small class="muted">' +
        (u.username ? '@' + esc(u.username) + ' • ' : '') +
        'آیدی عددی: ' + plainId(u.user_id || t.user_id) + '</small></span>' +
        '<span class="pill ' + (t.status === 'open' ? 'green' : 'red') +
        '">' + (t.status === 'open' ? 'باز' : 'بسته') + '</span></div>' +
        (msgs.length ? msgs.map(function (m) {
          var admin = m.sender_role === 'admin' || m.role === 'admin' || m.from_admin;
          var q = m.reply_to_message_id && byId[m.reply_to_message_id];
          return '<div class="msg' + (admin ? ' mine' : '') + '">' +
            (q ? '<div class="msg-quote">↩ ' +
              esc((q.text || 'عکس').slice(0, 160)) + '</div>' : '') +
            ((m.has_photo || m.photo_url)
              ? authPhotoHtml(m.photo_url, 'msg-photo') : '') +
            textHtml(m.text || m.body || m.message || '') +
            '<br><small>' + esc(m.sender_name || (admin ? 'پشتیبانی' : 'کاربر')) +
            (m.created_at ? ' • ' + esc(fmtDateEn(m.created_at)) : '') + '</small>' +
            (!admin && t.status === 'open'
              ? '<br><button class="btn ghost small" type="button" ' +
                'data-reply-to="' + esc(m.id) + '">↩ پاسخ به این پیام</button>'
              : '') + '</div>';
        }).join('') : '<div class="empty">پیامی نیست.</div>') +
        (t.status === 'open'
          ? '<div id="atQuote" class="hidden"></div>' +
            '<div class="field"><label>پاسخ به ' + esc(u.name || 'کاربر') +
            ' (آیدی ' + plainId(u.user_id || t.user_id) + ')</label>' +
            '<textarea class="input" id="atText"></textarea></div>' +
            photoFieldHtml('atPhoto',
              'عکس (اختیاری — متن یا عکس، یکی کافی است)') +
            '<div class="admin-actions">' +
            '<button class="btn primary" type="button" id="atReply">ارسال پاسخ</button>' +
            '<button class="btn danger" type="button" id="atClose">بستن تیکت</button></div>'
          : '<div class="empty">این تیکت بسته شده است.</div>');
      wireBack(); wireAuthPhotos(view); wirePhotoField('atPhoto');
      function paintQuote() {
        var box = $('atQuote');
        if (!box) return;
        if (!replyTo) { box.className = 'hidden'; box.innerHTML = ''; return; }
        var q = byId[replyTo] || {};
        box.className = 'msg-quote replying';
        box.innerHTML = '↩ در پاسخ به: ' + esc((q.text || 'عکس').slice(0, 160)) +
          ' <button class="btn ghost small" type="button" id="atQuoteX">لغو</button>';
        $('atQuoteX').addEventListener('click', function () {
          replyTo = null; paintQuote();
        });
      }
      Array.prototype.forEach.call(view.querySelectorAll('[data-reply-to]'),
        function (b) {
          b.addEventListener('click', function () {
            replyTo = Number(b.dataset.replyTo); paintQuote();
            $('atText').focus();
          });
        });
      var replyBtn = $('atReply'), closeBtn = $('atClose');
      if (replyBtn) replyBtn.addEventListener('click', function () {
        var text = $('atText').value.trim();
        if (!text && !hasPhoto('atPhoto')) {
          toast('متن پاسخ یا عکس را وارد کن'); return;
        }
        readPhoto($('atPhoto'), function (b64, name) {
          admPost('/api/miniapp/tickets/' + tid + '/reply',
            { text: text, reply_to_message_id: replyTo,
              photo_base64: b64 || '', photo_name: name || '' },
            'پاسخ به ' + (u.name || 'کاربر') + ' ارسال شد',
            function () { PAGES.adminTicket(); });
        });
      });
      if (closeBtn) closeBtn.addEventListener('click', function () {
        askConfirm('بستن تیکت', 'تیکت ' + (u.name || 'کاربر') + ' بسته شود؟',
          function () {
            admPost('/api/miniapp/tickets/' + tid + '/close', {},
              'تیکت بسته شد', function () { back(); });
          });
      });
    });
  };

  /* ردیم: ساخت کامل + فعال/غیرفعال هر کد + فیلتر و جستجو */
  PAGES.adminRedeem = function () {
    if (!adminGuard()) return;
    var filter = state.adminRedeemFilter || 'all';
    loading();
    apiSoft('/api/miniapp/admin/redeem', { codes: [] }).then(function (j) {
      var items = arr(j, ['codes', 'items']);
      function chip(key, label) {
        return '<button class="chip' + (filter === key ? ' active' : '') +
          '" type="button" data-rf="' + key + '">' + label + '</button>';
      }
      view.innerHTML = head('کدهای ردیم') +
        '<div class="admin-form-grid">' +
        '<div class="field"><label>عنوان</label><input class="input" id="arTitle"></div>' +
        '<div class="field"><label>کد دلخواه (خالی = خودکار)</label><input class="input" id="arCode" dir="ltr"></div>' +
        '<div class="field"><label>مدت اشتراک (روز)</label><input class="input" id="arDays" inputmode="numeric" value="30"></div>' +
        '<div class="field"><label>سقف استفاده کل</label><input class="input" id="arMax" inputmode="numeric" value="100"></div>' +
        '<div class="field"><label>سقف هر کاربر</label><input class="input" id="arPer" inputmode="numeric" value="1"></div>' +
        '<div class="field"><label>انقضای کد (روز، 0 = بدون انقضا)</label><input class="input" id="arExp" inputmode="numeric" value="0"></div></div>' +
        '<button class="btn primary block" type="button" id="arMake">ساخت کد</button>' +
        '<div class="chips">' + chip('all', 'همه') + chip('active', 'فعال') +
        chip('inactive', 'غیرفعال') + '</div>' +
        '<div class="field"><input class="input" id="arQ" placeholder="جستجوی کد یا عنوان…"></div>' +
        '<div id="arList"></div>';
      wireBack();
      function reload() { PAGES.adminRedeem(); }
      Array.prototype.forEach.call(view.querySelectorAll('[data-rf]'),
        function (b) {
          b.addEventListener('click', function () {
            state.adminRedeemFilter = b.dataset.rf; reload();
          });
        });
      function paint(q) {
        var list = items.filter(function (c) {
          var on = c.is_active !== false && c.enabled !== false;
          if (filter === 'active' && !on) return false;
          if (filter === 'inactive' && on) return false;
          if (!q) return true;
          return ((c.code || '') + ' ' + (c.title || '')).toLowerCase()
            .indexOf(q.toLowerCase()) >= 0;
        });
        $('arList').innerHTML = list.length ? list.map(function (c) {
          var on = c.is_active !== false && c.enabled !== false;
          return '<div class="card redeem-card"><div class="redeem-top">' +
            '<span class="cmd" data-copy="' + esc(c.code) + '">' +
            esc(c.code) + '</span>' +
            '<span class="pill ' + (on ? 'green' : 'red') + '">' +
            (on ? 'فعال' : 'غیرفعال') + '</span></div>' +
            '<p class="muted">' + esc(c.title || '') + ' • ' +
            enNum(c.duration_days, 0) + ' روز • استفاده: ' +
            enNum(c.used_count || c.uses, 0) + '/' + enNum(c.max_uses, 0) +
            ' • باقی: ' + enNum(c.remaining, 0) +
            (c.expires_at ? ' • تا ' + esc(c.expires_at) : '') +
            (c.expired ? ' • منقضی' : '') +
            (c.show_in_bell ? ' • زنگوله' : ' • بدون زنگوله') + '</p>' +
            '<div class="admin-actions">' +
            '<button class="btn ' + (on ? 'danger' : 'green') +
            ' small" type="button" data-rt="' + esc(c.id) + '">' +
            (on ? 'غیرفعال کن' : 'فعال کن') + '</button>' +
            '<button class="btn ghost small" type="button" data-rb="' +
            esc(c.id) + '">' + (c.show_in_bell ? 'زنگوله خاموش' : 'زنگوله روشن') +
            '</button>' +
            '<button class="btn ghost small" type="button" data-ra="' +
            esc(c.id) + '">ارسال با ربات</button>' +
            '<button class="btn danger small" type="button" data-rd="' +
            esc(c.id) + '">حذف</button></div></div>';
        }).join('') : '<div class="empty">کدی نیست.</div>';
        wireCopy();
        [['data-rt', '/toggle', 'وضعیت کد عوض شد'],
         ['data-rb', '/bell', 'زنگوله عوض شد'],
         ['data-ra', '/announce', 'برای ارسال با ربات در صف رفت']]
          .forEach(function (spec) {
            Array.prototype.forEach.call(
              $('arList').querySelectorAll('[' + spec[0] + ']'),
              function (b) {
                b.addEventListener('click', function () {
                  admPost('/api/miniapp/admin/redeem/' +
                    b.getAttribute(spec[0]) + spec[1], {}, spec[2], reload);
                });
              });
          });
        Array.prototype.forEach.call(
          $('arList').querySelectorAll('[data-rd]'), function (b) {
            b.addEventListener('click', function () {
              askConfirm('حذف کد', 'این کد ردیم حذف شود؟', function () {
                admPost('/api/miniapp/admin/redeem/' + b.dataset.rd +
                  '/delete', {}, 'کد حذف شد', reload);
              });
            });
          });
      }
      paint('');
      $('arQ').addEventListener('input', function () {
        paint($('arQ').value.trim());
      });
      $('arMake').addEventListener('click', function () {
        admPost('/api/miniapp/admin/redeem', {
          title: $('arTitle').value.trim(), code: $('arCode').value.trim(),
          duration_days: Number($('arDays').value) || 30,
          max_uses: Number($('arMax').value) || 100,
          per_user_limit: Number($('arPer').value) || 1,
          expires_in_days: Number($('arExp').value) || 0,
          show_in_bell: true, send_to_bot: true
        }, 'کد ساخته شد', reload);
      });
    });
  };

  /* قیمت‌ها + کیف پول تتر + فاکتورها + مالی */
  PAGES.adminPricing = function () {
    if (!adminGuard()) return;
    loading();
    Promise.all([
      apiSoft('/api/miniapp/admin/pricing', { items: [] }),
      apiSoft('/api/miniapp/admin/crypto/wallets', { wallets: [] }),
      apiSoft('/api/miniapp/admin/crypto/invoices', { pending: [] }),
      apiSoft('/api/miniapp/admin/finance/orders', { orders: [], pending_payments: [] }),
      apiSoft('/api/miniapp/admin/finance', {})
    ]).then(function (res) {
      var items = arr(res[0], ['items', 'plans']);
      var wallets = arr(res[1], ['wallets']);
      var pendingInv = arr(res[2], ['pending']);
      var orders = arr(res[3], ['orders']);
      var pendingPay = arr(res[3], ['pending_payments']);
      view.innerHTML = head('قیمت‌ها، کیف پول و مالی') +
        '<p class="muted">درآمد تاییدشده: ' + enNum(res[4].revenue, 0) +
        ' تومان • تراکنش: ' + enNum(res[4].transactions, 0) + '</p>' +
        '<h2 class="sec">قیمت‌ها (قابل ویرایش)</h2>' +
        (items.length ? items.map(function (p, i) {
          return '<div class="card"><b>' + esc(p.label_fa || p.title || p.plan || p.key) + '</b>' +
            '<div class="field"><label>قیمت تومان</label><input class="input" id="apT' + i +
            '" inputmode="numeric" value="' + esc(p.price_toman == null ? '' : p.price_toman) + '"></div>' +
            '<div class="field"><label>قیمت USDT</label><input class="input" id="apU' + i +
            '" dir="ltr" value="' + esc(p.price_usdt == null ? '' : p.price_usdt) + '"></div>' +
            (p.duration_days != null
              ? '<div class="field"><label>مدت (روز)</label><input class="input" id="apD' + i +
                '" inputmode="numeric" value="' + esc(p.duration_days) + '"></div>' : '') +
            '<button class="btn primary small" type="button" data-ap="' + i + '">ذخیره قیمت</button></div>';
        }).join('') : '<div class="empty">قیمتی ثبت نشده.</div>') +
        '<h2 class="sec">کیف پول تتر ادمین</h2>' +
        (wallets.length ? wallets.map(function (w) {
          return '<div class="card"><b>' + esc(w.network) + '</b>' +
            '<p class="muted" dir="ltr">' + esc(w.address) + '</p>' +
            '<button class="btn danger small" type="button" data-wd="' + esc(w.network) +
            '">حذف کیف پول</button></div>';
        }).join('') : '<div class="empty">کیف پولی ثبت نشده.</div>') +
        '<div class="field"><label>شبکه</label><select class="input" id="awNet">' +
        '<option>TRC20</option><option>BEP20</option><option>TON</option></select></div>' +
        '<div class="field"><label>آدرس دریافت (فقط آدرس، نه کلید خصوصی)</label>' +
        '<input class="input" id="awAddr" dir="ltr"></div>' +
        '<button class="btn primary block" type="button" id="awSave">ذخیره کیف پول</button>' +
        '<h2 class="sec">فاکتورهای کریپتو در انتظار</h2>' +
        (pendingInv.length ? pendingInv.map(function (inv) {
          return '<div class="card"><b>فاکتور #' + plainId(inv.id) + '</b>' +
            '<p class="muted">کاربر: ' + plainId(inv.user_id) + ' • ' +
            enNum(inv.amount_usdt, 2) + ' USDT • ' + esc(inv.network || '') + '</p>' +
            '<button class="btn green small" type="button" data-ic="' + esc(inv.id) + '">تایید دستی</button> ' +
            '<button class="btn danger small" type="button" data-ix="' + esc(inv.id) + '">لغو</button></div>';
        }).join('') : '<div class="empty">فاکتور در انتظاری نیست.</div>') +
        '<h2 class="sec">پرداخت‌های در انتظار بررسی</h2>' +
        (pendingPay.length ? pendingPay.map(function (pay) {
          return '<div class="card"><b>پرداخت #' + plainId(pay.id) + '</b>' +
            '<p class="muted">کاربر: ' + plainId(pay.user_id) + ' • ' +
            enNum(pay.amount, 0) + ' تومان</p>' +
            '<button class="btn green small" type="button" data-pa="' + esc(pay.id) + '">تایید</button> ' +
            '<button class="btn danger small" type="button" data-pr="' + esc(pay.id) + '">رد</button></div>';
        }).join('') : '<div class="empty">پرداخت در انتظاری نیست.</div>') +
        '<h2 class="sec">سفارش‌های اخیر</h2>' +
        (orders.length ? orders.slice(0, 20).map(function (o) {
          return '<div class="kv"><span>' + esc(o.plan || ('#' + o.id)) + ' • کاربر ' +
            plainId(o.user_id) + '</span><b>' + esc(o.status_fa || o.status || '') + '</b></div>';
        }).join('') : '<div class="empty">سفارشی نیست.</div>');
      wireBack();
      function reload() { PAGES.adminPricing(); }
      Array.prototype.forEach.call(view.querySelectorAll('[data-ap]'), function (b) {
        b.addEventListener('click', function () {
          var i = Number(b.dataset.ap), p = items[i];
          var body = { key: p.key };
          if ($('apT' + i).value !== '') body.price_toman = Number($('apT' + i).value);
          if ($('apU' + i).value !== '') body.price_usdt = $('apU' + i).value.trim();
          if ($('apD' + i)) body.duration_days = Number($('apD' + i).value);
          admPost('/api/miniapp/admin/pricing', body, 'قیمت ذخیره شد', reload);
        });
      });
      $('awSave').addEventListener('click', function () {
        var addr = $('awAddr').value.trim();
        if (!addr) { toast('آدرس را وارد کن'); return; }
        admPost('/api/miniapp/admin/crypto/wallets',
          { network: $('awNet').value, address: addr }, 'کیف پول ذخیره شد', reload);
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-wd]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('حذف کیف پول', 'کیف پول این شبکه حذف شود؟', function () {
            admPost('/api/miniapp/admin/crypto/wallets/delete',
              { network: b.dataset.wd, address: '' }, 'کیف پول حذف شد', reload);
          });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-ic]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/crypto/invoices/' + b.dataset.ic + '/confirm',
            {}, 'فاکتور تایید شد', reload);
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-ix]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/crypto/invoices/' + b.dataset.ix + '/cancel',
            {}, 'فاکتور لغو شد', reload);
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-pa]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/finance/payments/' + b.dataset.pa + '/approve',
            {}, 'پرداخت تایید شد', reload);
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-pr]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/finance/payments/' + b.dataset.pr + '/reject',
            {}, 'پرداخت رد شد', reload);
        });
      });
    });
  };

  /* پیام همگانی: قالب‌های مستقل + عکس + پیش‌نمایش زنده؛
     تاریخچه با انتخاب تکی/همه و حذف تکی/گروهی */
  PAGES.adminBroadcast = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/broadcasts', { broadcasts: [] }).then(function (j) {
      var items = arr(j, ['broadcasts', 'items']);
      var selectedFmts = {};  /* هر قالب سوییچ مستقل خودش را دارد */
      function statusFa(b) {
        if (b.status_fa) return b.status_fa;
        return { sent: 'ارسال شد', queued: 'در صف ارسال',
          pending: 'در صف ارسال', sending: 'در حال ارسال',
          failed: 'ناموفق', error: 'ناموفق' }[b.status] || (b.status || '');
      }
      view.innerHTML = head('پیام همگانی') +
        '<div class="field"><label>متن پیام</label>' +
        '<textarea class="input" id="bcText" ' +
        'placeholder="متن پیام همگانی… (اگر عکس باشد متن اختیاری است)">' +
        '</textarea></div>' +
        '<div class="field"><label>قالب متن (هرکدام مستقل روشن/خاموش)</label>' +
        '<div class="chips fmt-chips" id="bcFmts">' +
        FMT_DEFS.map(function (f) {
          return '<button class="chip fmt-chip" type="button" data-fmt="' +
            f[0] + '" aria-pressed="false">' + esc(f[1]) + '</button>';
        }).join('') + '</div></div>' +
        photoFieldHtml('bcPhoto', 'عکس (اختیاری — متن یا عکس، یکی کافی است)') +
        '<div class="field"><label>مدت ماندن در اعلان‌ها (روز، ۱ تا ۳۰ — پیش‌فرض ۲)</label>' +
        '<input class="input" id="bcExpiry" type="number" min="1" max="30" ' +
        'inputmode="numeric" value="2"></div>' +
        '<div class="field"><label>پیش‌نمایش</label>' +
        '<div class="card bc-preview" id="bcPreview">' +
        '<p class="muted">متن را بنویس تا پیش‌نمایش با قالب‌های انتخابی ' +
        'اینجا دیده شود.</p></div></div>' +
        '<button class="btn primary block" type="button" id="bcSend">' +
        'ارسال به همه</button>' +
        '<h2 class="sec">تاریخچه ارسال</h2>' +
        (items.length
          ? '<div class="bc-history-tools">' +
            '<label class="bc-check-all"><input type="checkbox" ' +
            'id="bcSelectAll"> انتخاب همه</label>' +
            '<button class="btn danger small" type="button" ' +
            'id="bcDeleteSelected" disabled>حذف انتخاب‌شده‌ها</button></div>' +
            items.map(function (b) {
              var fmts = fmtList(b.formats);
              return '<div class="card bc-item">' +
                '<div class="bc-item-top">' +
                '<label class="bc-check"><input type="checkbox" ' +
                'data-bc-check="' + esc(b.id) + '" ' +
                'aria-label="انتخاب این پیام"></label>' +
                '<span class="grow"><b>پیام همگانی #' + plainId(b.id) +
                '</b></span>' +
                '<button class="btn danger small" type="button" ' +
                'data-bc-del="' + esc(b.id) + '">حذف</button></div>' +
                ((b.has_photo || b.photo_url)
                  ? authPhotoHtml(b.photo_url, 'bc-photo') : '') +
                (b.text ? fmtHtml(b.text, fmts) : '') +
                (fmts.length
                  ? '<div class="chips bc-fmt-tags">' + fmts.map(function (f) {
                      return '<span class="pill">' + esc(fmtLabel(f)) +
                        '</span>';
                    }).join('') + '</div>' : '') +
                '<p class="muted bc-meta">' + esc(statusFa(b)) +
                ((b.sent_at || b.created_at)
                  ? ' • <span dir="ltr">' +
                    esc(fmtDateEn(b.sent_at || b.created_at)) + '</span>'
                  : '') + '</p></div>';
            }).join('')
          : '<div class="empty">پیام همگانی فرستاده نشده.</div>');
      wireBack(); wireAuthPhotos(view); wireSpoilers(view);

      function chosenFmts() {
        return FMT_DEFS.map(function (f) { return f[0]; })
          .filter(function (k) { return selectedFmts[k]; });
      }
      function paintPreview() {
        var text = $('bcText').value.trim();
        var box = $('bcPreview');
        box.innerHTML = text
          ? fmtHtml(text, chosenFmts())
          : '<p class="muted">' +
            (hasPhoto('bcPhoto')
              ? 'فقط عکس ارسال می‌شود (بدون متن).'
              : 'متن را بنویس تا پیش‌نمایش با قالب‌های انتخابی اینجا ' +
                'دیده شود.') + '</p>';
        wireSpoilers(box);
      }
      Array.prototype.forEach.call(
        $('bcFmts').querySelectorAll('[data-fmt]'), function (chip) {
          chip.addEventListener('click', function () {
            var key = chip.dataset.fmt;
            selectedFmts[key] = !selectedFmts[key];
            chip.classList.toggle('active', !!selectedFmts[key]);
            chip.setAttribute('aria-pressed',
              selectedFmts[key] ? 'true' : 'false');
            paintPreview();
          });
        });
      $('bcText').addEventListener('input', paintPreview);
      wirePhotoField('bcPhoto', paintPreview);
      paintPreview();

      $('bcSend').addEventListener('click', function () {
        var text = $('bcText').value.trim();
        if (!text && !hasPhoto('bcPhoto')) {
          toast('متن پیام یا عکس را وارد کن'); return;
        }
        askConfirm('پیام همگانی',
          'این پیام برای همه کاربران ارسال شود؟', function () {
            var expiryDays = Math.max(1, Math.min(30,
              Number($('bcExpiry').value) || 2));
            readPhoto($('bcPhoto'), function (b64, name) {
              api('/api/miniapp/admin/broadcast',
                { method: 'POST', body: { text: text, formats: chosenFmts(),
                  photo_base64: b64 || '', photo_name: name || '' } })
                .then(function (j) {
                  var bid = j && j.broadcast && j.broadcast.id;
                  if (!bid) {
                    toast('پیام همگانی در صف ارسال رفت');
                    PAGES.adminBroadcast(); return;
                  }
                  return api('/api/miniapp/admin/notifications/expiry',
                    { method: 'POST',
                      body: { broadcast_id: bid, expiry_days: expiryDays } })
                    .then(function () {
                      toast('پیام همگانی رفت؛ اعلان ' + faNum(expiryDays, 0) +
                        ' روز می‌ماند');
                      PAGES.adminBroadcast();
                    }).catch(function () {
                      toast('پیام رفت ولی مدت اعلان ثبت نشد — پیش‌فرض ۲ روز');
                      PAGES.adminBroadcast();
                    });
                }).catch(function (e) { toast(e.message); });
            });
          }, 'تأیید', 'لغو');
      });

      /* تاریخچه: انتخاب تکی/همه + حذف با تأیید شیشه‌ای */
      function checkedIds() {
        return Array.prototype.slice.call(
          view.querySelectorAll('[data-bc-check]:checked'))
          .map(function (c) { return Number(c.dataset.bcCheck); })
          .filter(function (n) { return !isNaN(n); });
      }
      function paintHistoryTools() {
        var boxes = view.querySelectorAll('[data-bc-check]');
        var ids = checkedIds();
        var btn = $('bcDeleteSelected'), all = $('bcSelectAll');
        if (btn) {
          btn.disabled = !ids.length;
          btn.textContent = 'حذف انتخاب‌شده‌ها' +
            (ids.length ? ' (' + faNum(ids.length, 0) + ')' : '');
        }
        if (all) {
          all.checked = boxes.length > 0 && ids.length === boxes.length;
          all.indeterminate = ids.length > 0 && ids.length < boxes.length;
        }
      }
      Array.prototype.forEach.call(
        view.querySelectorAll('[data-bc-check]'), function (c) {
          c.addEventListener('change', paintHistoryTools);
        });
      var selectAll = $('bcSelectAll');
      if (selectAll) selectAll.addEventListener('change', function () {
        Array.prototype.forEach.call(
          view.querySelectorAll('[data-bc-check]'), function (c) {
            c.checked = selectAll.checked;
          });
        paintHistoryTools();
      });
      var delSelected = $('bcDeleteSelected');
      if (delSelected) delSelected.addEventListener('click', function () {
        var ids = checkedIds();
        if (!ids.length) { toast('اول یک پیام را انتخاب کن'); return; }
        askConfirm('حذف پیام‌های همگانی',
          faNum(ids.length, 0) +
            ' پیام همگانی انتخاب‌شده از تاریخچه حذف شود؟ برگشت ندارد.',
          function () {
            admPost('/api/miniapp/admin/broadcasts/delete',
              { ids: ids, all: false }, 'پیام‌های انتخاب‌شده حذف شد',
              function () { PAGES.adminBroadcast(); });
          }, 'تأیید', 'لغو');
      });
      Array.prototype.forEach.call(
        view.querySelectorAll('[data-bc-del]'), function (b) {
          b.addEventListener('click', function () {
            askConfirm('حذف پیام همگانی',
              'این پیام همگانی از تاریخچه حذف شود؟ برگشت ندارد.',
              function () {
                admPost('/api/miniapp/admin/broadcasts/delete',
                  { ids: [Number(b.dataset.bcDel)], all: false },
                  'پیام همگانی حذف شد',
                  function () { PAGES.adminBroadcast(); });
              }, 'تأیید', 'لغو');
          });
        });
      paintHistoryTools();
    });
  };

  /* تنظیمات سیستم + ویرایشگر دکمه/تم ربات */
  var BOT_BTN_DEFAULTS = [
    { id: 'login', text: 'لاگین کردن سلف', tone: 'green', icon: 'bolt', visible: true },
    { id: 'buy', text: 'خرید سلف', tone: 'red', icon: 'wallet', visible: true },
    { id: 'reporter', text: 'ریپورتر', tone: 'blue', icon: 'shield', visible: true },
    { id: 'activate_license', text: 'فعال‌سازی با لایسنس', tone: 'blue', icon: 'lock', visible: true },
    { id: 'gift', text: 'کد هدیه / ردیم', tone: 'green', icon: 'gift', visible: true },
    { id: 'account', text: 'حساب کاربری', tone: 'blue', icon: 'users', visible: true },
    { id: 'reseller', text: 'نمایندگی سلف', tone: 'blue', icon: 'users', visible: true },
    { id: 'support', text: 'پشتیبانی', tone: 'blue', icon: 'headset', visible: true }
  ];
  PAGES.adminTheme = function () {
    if (!adminGuard()) return;
    loading();
    Promise.all([
      apiSoft('/api/miniapp/theme/bot', { theme: {} }),
      apiSoft('/api/miniapp/admin/settings', {})
    ]).then(function (res) {
      var theme = (res[0] && res[0].theme) || {};
      var registry = (res[0] && res[0].registry) || {};
      var sections = Array.isArray(registry.sections) && registry.sections.length
        ? registry.sections
        : [{ id: 'main_menu', title: 'ربات اصلی — منو و کاربر' }];
      var defaults = Array.isArray(registry.buttons) && registry.buttons.length
        ? registry.buttons : BOT_BTN_DEFAULTS;
      var ICON_MAP = registry.icons || {};
      var LEGACY = { login: 'user_login_account', buy: 'user_renew',
        reporter: 'user_reporter', activate_license: 'user_activate_license',
        gift: 'user_redeem', account: 'user_account',
        reseller: 'user_reseller_info', support: 'user_support',
        help: 'user_help' };
      var saved = Array.isArray(theme.buttons) ? theme.buttons : [];
      var savedById = {};
      saved.forEach(function (b) {
        if (b && b.id) savedById[LEGACY[b.id] || b.id] = b;
      });
      var secIdx = {};
      sections.forEach(function (s, i) { secIdx[s.id] = i; });
      var btns = defaults.map(function (d, i) {
        var s = savedById[d.id] || {};
        return { id: d.id, section: d.section || 'main_menu',
          text: s.text || d.text, tone: s.tone || d.tone || 'blue',
          icon: s.icon != null ? s.icon : (d.icon || ''),
          visible: s.visible !== false,
          order: typeof s.order === 'number' ? s.order : i,
          def: d, defOrder: i };
      });
      btns.sort(function (a, b) {
        return (secIdx[a.section] - secIdx[b.section]) ||
          (a.order - b.order) || (a.defOrder - b.defOrder);
      });
      var selectedId = (btns.filter(function (b) {
        return b.id === 'user_login_account';
      })[0] || btns[0] || {}).id;
      var st = res[1] || {};
      view.innerHTML = head('تنظیمات و دکمه‌ها') +
        '<h2 class="sec">ویرایشگر همه دکمه‌های ربات</h2>' +
        '<p class="muted">همه ' + enNum(btns.length, 0) +
        ' دکمه ربات اصلی، ربات کمکی، پنل ادمین و بقیه اینجاست. روی هر دکمه بزن تا رنگ، متن، آیکون، نمایش و ترتیبش را عوض کنی؛ ذخیره روی ربات واقعی اعمال می‌شود.</p>' +
        '<div class="field"><input class="input" id="btSearch" placeholder="جستجوی دکمه: اسم یا بخش…"></div>' +
        '<div id="btEditor"></div>' +
        '<div class="flex" style="gap:7px;margin:8px 0">' +
        '<button class="btn primary" type="button" id="btSave" style="flex:1">ذخیره دکمه‌ها</button>' +
        '<button class="btn ghost" type="button" id="btResetAll">بازنشانی همه</button></div>' +
        '<div id="btList"></div>' +
        '<h2 class="sec">تنظیمات سیستم</h2>' +
        switchRow('stTrial', 'اشتراک آزمایشی کاربران جدید', '', !!st.trial_enabled) +
        '<div class="field"><label>روزهای آزمایشی</label><input class="input" id="stTrialDays" inputmode="numeric" value="' +
        esc(st.trial_days == null ? 3 : st.trial_days) + '"></div>' +
        switchRow('stGroup', 'اشتراک گروهی', '', !!st.group_sub_enabled) +
        '<div class="field"><label>درصد تخفیف اشتراک دسته‌جمعی (0 تا 50)</label>' +
        '<input class="input" id="stGroupDisc" inputmode="numeric" value="' +
        esc(st.group_discount_percent == null ? 15 : st.group_discount_percent) + '"></div>' +
        '<button class="btn primary block" type="button" id="stSave">ذخیره تنظیمات</button>' +
        '<h2 class="sec">عضویت اجباری</h2>' +
        (arr(st, ['required_chats']).length ? arr(st, ['required_chats']).map(function (c) {
          return '<div class="kv"><span>@' + esc(c.u || c) + '</span>' +
            '<button class="btn danger small" type="button" data-rc="' + esc(c.u || c) +
            '">حذف</button></div>';
        }).join('') : '<div class="empty">کانال اجباری ثبت نشده.</div>') +
        '<div class="field"><label>افزودن کانال/گروه (@یوزرنیم)</label>' +
        '<input class="input" id="rcAdd" dir="ltr"></div>' +
        '<button class="btn ghost block" type="button" id="rcSave">افزودن عضویت اجباری</button>';
      wireBack();
      function reload() { PAGES.adminTheme(); }
      function sel() {
        return btns.filter(function (b) { return b.id === selectedId; })[0] || btns[0];
      }
      function iconEmoji(b) { return ICON_MAP[b.icon] != null ? ICON_MAP[b.icon] : (b.icon || ''); }
      function paintList() {
        var q = (($('btSearch') || {}).value || '').trim().toLowerCase();
        var html = '';
        sections.forEach(function (sec) {
          var items = btns.filter(function (b) {
            return b.section === sec.id &&
              (!q || (b.text + ' ' + b.id + ' ' + sec.title).toLowerCase().indexOf(q) >= 0);
          });
          if (!items.length) return;
          html += '<h2 class="sec admin-sec">' + esc(sec.title) +
            ' <small class="muted">(' + enNum(items.length, 0) + ' دکمه)</small></h2>' +
            '<div class="bot-preview-grid bt-grid">' + items.map(function (b) {
              return '<button type="button" class="bot-btn tone-' + esc(b.tone) +
                (b.visible ? '' : ' hidden-btn') +
                (b.id === selectedId ? ' bt-selected' : '') +
                '" data-bt="' + esc(b.id) + '">' +
                esc(iconEmoji(b)) + ' ' + esc(b.text) +
                (b.visible ? '' : '<small>پنهان</small>') + '</button>';
            }).join('') + '</div>';
        });
        $('btList').innerHTML = html || '<div class="empty">دکمه‌ای پیدا نشد.</div>';
        Array.prototype.forEach.call($('btList').querySelectorAll('[data-bt]'), function (el) {
          el.addEventListener('click', function () {
            selectedId = el.dataset.bt; paintEditor(); paintList();
            var ed = $('btEditor');
            if (ed) ed.scrollIntoView({ behavior: 'smooth', block: 'start' });
          });
        });
      }
      var ICON_NAMES_FA = { bolt: 'برق', wallet: 'کیف پول', shield: 'سپر',
        lock: 'قفل', gift: 'هدیه', users: 'کاربران', headset: 'پشتیبانی',
        chat: 'گفتگو', chart: 'نمودار', book: 'کتاب', ticket: 'تیکت',
        gear: 'تنظیمات', clock: 'ساعت', globe: 'جهان', bell: 'زنگوله',
        crown: 'تاج', star: 'ستاره', tools: 'ابزار', send: 'ارسال',
        check: 'تیک', back: 'بازگشت', home: 'خانه', refresh: 'بروزرسانی',
        fire: 'آتش', diamond: 'الماس', heart: 'قلب', camera: 'دوربین',
        mic: 'میکروفون', download: 'دانلود', calendar: 'تقویم',
        pin: 'سنجاق', none: 'بدون آیکون' };
      function paintEditor() {
        var b = sel(); if (!b) return;
        var iconOpts = Object.keys(ICON_MAP).map(function (k) {
          return '<option value="' + esc(ICON_MAP[k]) + '"' +
            (iconEmoji(b) === ICON_MAP[k] ? ' selected' : '') + '>' +
            esc(ICON_MAP[k] || 'بدون آیکون') + ' ' +
            esc(ICON_NAMES_FA[k] || 'آیکون') + '</option>';
        }).join('');
        $('btEditor').innerHTML =
          '<div class="card bt-editor"><b>ویرایش دکمه: ' + esc(b.text) + '</b>' +
           '<small class="muted" style="display:block">' +
           esc((b.def && b.def.section_title) || '') + '</small>' +
          (b.def.dynamic ? '<p class="muted">متن این دکمه عدد/نام زنده دارد؛ اگر متنش را عوض کنی ثابت می‌شود.</p>' : '') +
          '<div class="field"><label>متن دکمه</label><input class="input" id="btText" value="' +
          esc(b.text) + '"></div>' +
          '<div class="field"><label>رنگ دکمه</label><div class="flex" style="gap:6px;flex-wrap:wrap">' +
          [['plain', 'ساده / شیشه‌ای'], ['blue', 'آبی'], ['green', 'سبز'], ['red', 'قرمز']].map(function (o) {
            return '<button type="button" class="bot-btn tone-' + o[0] +
              (b.tone === o[0] ? ' bt-selected' : '') + '" data-bt-tone="' + o[0] +
              '" style="flex:1;min-height:40px">' + o[1] + '</button>';
          }).join('') + '</div></div>' +
          '<div class="admin-form-grid"><div class="field"><label>آیکون</label>' +
          '<select class="input" id="btIcon">' + iconOpts + '</select></div>' +
          '<div class="field"><label>آیکون سفارشی / ایموجی پرمیوم</label>' +
          '<input class="input" id="btIconCustom" placeholder="ایموجی دلخواه" value="' +
          esc(Object.keys(ICON_MAP).some(function (k) { return ICON_MAP[k] === b.icon; }) ? '' : b.icon) +
          '"></div></div>' +
          '<div class="card switch-row vis-row"><span class="grow"><b>نمایش دکمه</b>' +
          '<small class="muted" style="display:block;margin-top:2px">' +
          (b.visible ? 'نمایش داده می‌شود' : 'پنهان است') + '</small></span>' +
          '<span class="switch big"><input type="checkbox" id="btVisible"' +
          (b.visible ? ' checked' : '') + ' aria-label="نمایش دکمه">' +
          '<span class="track"></span><span class="knob"></span></span></div>' +
          '<div class="bt-order">' +
          '<button class="btn ghost small" type="button" id="btUp">↑ بالا</button>' +
          '<button class="btn ghost small" type="button" id="btDown">↓ پایین</button>' +
          '<button class="btn ghost small" type="button" id="btResetOne">بازنشانی این دکمه</button>' +
          '</div></div>';
        $('btText').addEventListener('input', function () {
          b.text = this.value; paintList();
        });
        Array.prototype.forEach.call($('btEditor').querySelectorAll('[data-bt-tone]'), function (el) {
          el.addEventListener('click', function () {
            b.tone = el.dataset.btTone; paintEditor(); paintList();
          });
        });
        $('btIcon').addEventListener('change', function () {
          b.icon = this.value; $('btIconCustom').value = ''; paintList();
        });
        $('btIconCustom').addEventListener('input', function () {
          if (this.value.trim()) { b.icon = this.value.trim(); paintList(); }
        });
        $('btVisible').addEventListener('change', function () {
          b.visible = this.checked; paintEditor(); paintList();
        });
        function move(dir) {
          var items = btns.filter(function (x) { return x.section === b.section; });
          var i = items.indexOf(b), j = i + dir;
          if (j < 0 || j >= items.length) return;
          var a = btns.indexOf(items[i]), c = btns.indexOf(items[j]);
          var tmp = btns[a]; btns[a] = btns[c]; btns[c] = tmp;
          btns.filter(function (x) { return x.section === b.section; })
            .forEach(function (x, k) { x.order = k; });
          paintList();
        }
        $('btUp').addEventListener('click', function () { move(-1); });
        $('btDown').addEventListener('click', function () { move(1); });
        $('btResetOne').addEventListener('click', function () {
          b.text = b.def.text; b.tone = b.def.tone || 'blue';
          b.icon = b.def.icon || ''; b.visible = true; b.order = b.defOrder;
          paintEditor(); paintList(); toast('این دکمه بازنشانی شد؛ ذخیره کن');
        });
      }
      $('btSearch').addEventListener('input', paintList);
      paintEditor(); paintList();
      $('btSave').addEventListener('click', function () {
        var out = [];
        btns.forEach(function (b) {
          var item = { id: b.id }, changed = false;
          if (b.text !== b.def.text) { item.text = b.text; changed = true; }
          if (b.tone !== (b.def.tone || 'blue')) { item.tone = b.tone; changed = true; }
          if ((b.icon || '') !== (b.def.icon || '')) { item.icon = b.icon; changed = true; }
          if (!b.visible) { item.visible = false; changed = true; }
          var secItems = btns.filter(function (x) { return x.section === b.section; });
          var pos = secItems.indexOf(b);
          var defPos = defaults.filter(function (d) {
            return (d.section || 'main_menu') === b.section;
          }).map(function (d) { return d.id; }).indexOf(b.id);
          if (pos !== defPos) { item.order = pos; changed = true; }
          if (changed) out.push(item);
        });
        var mergedTheme = {}; Object.keys(theme).forEach(function (k) { mergedTheme[k] = theme[k]; });
        mergedTheme.buttons = out;
        admPost('/api/miniapp/theme/bot', { theme: mergedTheme },
          'دکمه‌ها ذخیره شد و روی ربات اعمال می‌شود', reload);
      });
      $('btResetAll').addEventListener('click', function () {
        askConfirm('بازنشانی همه دکمه‌ها',
          'همه دکمه‌ها به حالت پیش‌فرض برگردند؟', function () {
            var mergedTheme = {};
            Object.keys(theme).forEach(function (k) { mergedTheme[k] = theme[k]; });
            mergedTheme.buttons = [];
            admPost('/api/miniapp/theme/bot', { theme: mergedTheme },
              'همه دکمه‌ها بازنشانی شد', reload);
          }, 'تأیید', 'لغو');
      });
      $('stSave').addEventListener('click', function () {
        admPost('/api/miniapp/admin/settings', {
          trial_enabled: $('stTrial').checked,
          trial_days: Number($('stTrialDays').value) || 3,
          group_sub_enabled: $('stGroup').checked,
          group_discount_percent: Number($('stGroupDisc').value) || 0
        }, 'تنظیمات ذخیره شد', reload);
      });
      $('rcSave').addEventListener('click', function () {
        var v = $('rcAdd').value.trim();
        if (!v) { toast('یوزرنیم را وارد کن'); return; }
        admPost('/api/miniapp/admin/settings', { required_chat_add: v },
          'عضویت اجباری اضافه شد', reload);
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-rc]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/settings',
            { required_chat_remove: b.dataset.rc }, 'حذف شد', reload);
        });
      });
    });
  };

  /* اکانت‌های سلف */
  PAGES.adminAccounts = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/accounts', { accounts: [] }).then(function (j) {
      var items = arr(j, ['accounts', 'items']);
      view.innerHTML = head('سلف‌ها / اکانت‌ها') + (items.length ? items.map(function (a, ai) {
        var labels = a.feature_labels || [];
        return '<div class="card"><b>' + esc(a.tag || '') + '</b>' +
          '<p class="muted">کاربر: ' + plainId(a.user_id) + ' • ' + esc(a.phone || '') +
          '</p><span class="pill ' + (a.status === 'ready' ? 'green' : 'red') + '">' +
          esc(a.status || '') + '</span>' +
          (a.orphan ? ' <span class="pill red">بدون مالک</span>' : '') +
          '<button class="btn primary block" type="button" data-acc-open="' +
          esc(a.tag) + '">مدیریت کامل این اکانت</button>' +
          labels.map(function (fl) {
            return switchRow('accF_' + ai + '_' + fl.key, fl.label, '',
              !!(a.features && a.features[fl.key]));
          }).join('') +
          '<button class="btn ' + (a.disabled ? 'green' : 'danger') +
          ' block" type="button" data-acc-dis="' + esc(a.tag) + '">' +
          (a.disabled ? 'فعال‌سازی اکانت' : 'توقف کامل اکانت') + '</button></div>';
      }).join('') : '<div class="empty">اکانتی نیست.</div>');
      wireBack();
      items.forEach(function (a, ai) {
        (a.feature_labels || []).forEach(function (fl) {
          var el = $('accF_' + ai + '_' + fl.key);
          if (!el) return;
          el.addEventListener('change', function (e) {
            admPost('/api/miniapp/admin/accounts/' +
              encodeURIComponent(a.tag) + '/action',
              { action: 'toggle_feature', feature: fl.key,
                value: e.target.checked },
              'قابلیت اکانت عوض شد', null);
          });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-acc-open]'), function (b) {
        b.addEventListener('click', function () {
          state.adminAccountTag = b.dataset.accOpen; sub('adminAccount');
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-acc-dis]'), function (b) {
        b.addEventListener('click', function () {
          var tag = b.dataset.accDis;
          var acc = items.filter(function (x) { return x.tag === tag; })[0] || {};
          askConfirm('اکانت سلف',
            acc.disabled ? 'این اکانت فعال شود؟' : 'این اکانت کامل متوقف شود؟',
            function () {
              admPost('/api/miniapp/admin/accounts/' +
                encodeURIComponent(tag) + '/action',
                { action: acc.disabled ? 'enable' : 'disable' },
                'وضعیت اکانت عوض شد',
                function () { PAGES.adminAccounts(); });
            });
        });
      });
    });
  };

  /* نقش‌ها و درخواست نمایندگی — فقط مالک، هم‌تراز پنل ربات */
  PAGES.adminRoles = function () {
    if (!ownerGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/roles',
      { admins: [], resellers: [], applications: [] }).then(function (j) {
      function roleRows(list, label) {
        return '<h2 class="sec">' + label + '</h2>' + (list.length
          ? list.map(function (e) {
              return '<div class="card"><b>کاربر ' + plainId(e.user_id) + '</b>' +
                '<p class="muted">' + esc(e.role || '') +
                (e.reseller_max_users ? ' • سقف ' + enNum(e.reseller_max_users, 0) + ' مشتری' : '') +
                '</p><button class="btn danger small" type="button" data-role-del="' +
                esc(e.user_id) + '">حذف نقش</button></div>';
            }).join('')
          : '<div class="empty">موردی نیست.</div>');
      }
      var apps = arr(j, ['applications']);
      view.innerHTML = head('نقش‌ها و نمایندگی') +
        roleRows(arr(j, ['admins']), 'ادمین‌ها') +
        roleRows(arr(j, ['resellers']), 'نماینده‌ها') +
        '<h2 class="sec">درخواست‌های نمایندگی</h2>' + (apps.length
          ? apps.map(function (a) {
              return '<div class="card"><b>' +
                esc(a.first_name || 'کاربر') + '</b><p class="muted">' +
                (a.username ? '@' + esc(a.username) + ' • ' : '') +
                'آیدی: ' + plainId(a.user_id) + '</p>' +
                '<button class="btn green small" type="button" data-app-ok="' +
                esc(a.user_id) + '">تأیید نمایندگی</button> ' +
                '<button class="btn danger small" type="button" data-app-no="' +
                esc(a.user_id) + '">رد</button></div>';
            }).join('')
          : '<div class="empty">درخواست در انتظاری نیست.</div>');
      wireBack();
      function reload() { PAGES.adminRoles(); }
      Array.prototype.forEach.call(view.querySelectorAll('[data-role-del]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('حذف نقش', 'نقش این کاربر حذف شود؟', function () {
            admPost('/api/miniapp/admin/roles',
              { action: 'remove_role', user_id: Number(b.dataset.roleDel) },
              'نقش حذف شد', reload);
          });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-app-ok]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/roles',
            { action: 'approve_reseller', user_id: Number(b.dataset.appOk) },
            'نمایندگی تأیید شد', reload);
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-app-no]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/roles',
            { action: 'reject_reseller', user_id: Number(b.dataset.appNo) },
            'درخواست رد شد', reload);
        });
      });
    });
  };

  /* تنظیمات ریپورتر — فقط مالک، همان سوییچ‌های پنل ربات */
  PAGES.adminReporter = function () {
    if (!ownerGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/reporter', {}).then(function (j) {
      var st = j.stats || {};
      view.innerHTML = head('تنظیمات ریپورتر') +
        switchRow('rpOn', 'ریپورتر روشن باشد', '', !!j.enabled) +
        switchRow('rpMulti', 'چنداکانته همزمان', '', !!j.multi_account) +
        '<div class="field"><label>سقف روزانه هر کاربر</label>' +
        '<input class="input" id="rpCap" inputmode="numeric" value="' +
        esc(j.daily_cap == null ? '' : j.daily_cap) + '"></div>' +
        '<div class="field"><label>فاصله گزارش مجدد همان هدف (ساعت)</label>' +
        '<input class="input" id="rpDup" inputmode="numeric" value="' +
        esc(j.dup_hours == null ? '' : j.dup_hours) + '"></div>' +
        '<button class="btn primary block" type="button" id="rpSave">ذخیره تنظیمات</button>' +
        '<div class="card"><p class="muted">امروز: ' + enNum(st.today, 0) +
        ' گزارش • مجموع: ' + enNum(st.total, 0) + ' (' + enNum(st.ok, 0) +
        ' موفق) • کاربران: ' + enNum(st.users, 0) + '</p></div>';
      wireBack();
      $('rpSave').addEventListener('click', function () {
        admPost('/api/miniapp/admin/reporter', {
          enabled: $('rpOn').checked, multi_account: $('rpMulti').checked,
          daily_cap: Number($('rpCap').value) || 0,
          dup_hours: Number($('rpDup').value) || 0
        }, 'تنظیمات ریپورتر ذخیره شد',
        function () { PAGES.adminReporter(); });
      });
    });
  };

  /* لایسنس و کد تخفیف */
  PAGES.adminLicenses = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/settings', {}).then(function (st) {
      var discounts = arr(st, ['discounts']), licenses = arr(st, ['licenses']);
      view.innerHTML = head('لایسنس و کد تخفیف') +
        '<h2 class="sec">ساخت لایسنس</h2>' +
        '<div class="field"><label>مدت (روز)</label><input class="input" id="lcDays" inputmode="numeric" value="30"></div>' +
        '<div class="field"><label>سقف استفاده</label><input class="input" id="lcMax" inputmode="numeric" value="1"></div>' +
        '<button class="btn primary block" type="button" id="lcMake">ساخت لایسنس</button>' +
        (licenses.length ? licenses.map(function (l) {
          return '<div class="card"><span class="cmd" data-copy="' + esc(l.code || l.license || '') +
            '">' + esc(l.code || l.license || l.id) + '</span><p class="muted">' +
            enNum(l.duration_days, 0) + ' روز • ' + esc(l.status_fa || l.status || '') + '</p>' +
            '<button class="btn ghost small" type="button" data-ldeact="' +
            esc(l.code || l.license || '') + '">غیرفعال کن</button> ' +
            '<button class="btn danger small" type="button" data-ldel="' +
            esc(l.code || l.license || '') + '">حذف</button></div>';
        }).join('') : '<div class="empty">لایسنسی ساخته نشده.</div>') +
        '<h2 class="sec">کد تخفیف</h2>' +
        '<div class="field"><label>درصد تخفیف</label><input class="input" id="dcPct" inputmode="numeric" value="10"></div>' +
        '<div class="field"><label>سقف استفاده</label><input class="input" id="dcMax" inputmode="numeric" value="100"></div>' +
        '<button class="btn primary block" type="button" id="dcMake">ساخت کد تخفیف</button>' +
        (discounts.length ? discounts.map(function (d) {
          return '<div class="card"><span class="cmd" data-copy="' + esc(d.code) + '">' +
            esc(d.code) + '</span><p class="muted">' + enNum(d.percent, 0) + '% • ' +
            (d.enabled === false || d.is_active === false ? 'غیرفعال' : 'فعال') + '</p>' +
            '<button class="btn ghost small" type="button" data-dt="' + esc(d.code) +
            '">فعال/غیرفعال</button></div>';
        }).join('') : '<div class="empty">کد تخفیفی نیست.</div>');
      wireBack(); wireCopy();
      function reload() { PAGES.adminLicenses(); }
      $('lcMake').addEventListener('click', function () {
        admPost('/api/miniapp/admin/licenses', {
          license_type: 'account',
          duration_days: Number($('lcDays').value) || 30,
          max_uses: Number($('lcMax').value) || 1
        }, 'لایسنس ساخته شد', reload);
      });
      $('dcMake').addEventListener('click', function () {
        admPost('/api/miniapp/admin/discounts', {
          percent: Number($('dcPct').value) || 0,
          max_uses: Number($('dcMax').value) || 1
        }, 'کد تخفیف ساخته شد', reload);
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-ldeact]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/licenses/action',
            { action: 'deactivate', code: b.dataset.ldeact },
            'لایسنس غیرفعال شد', reload);
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-ldel]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('حذف لایسنس', 'این لایسنس کامل حذف شود؟', function () {
            admPost('/api/miniapp/admin/licenses/action',
              { action: 'delete', code: b.dataset.ldel },
              'لایسنس حذف شد', reload);
          });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-dt]'), function (b) {
        b.addEventListener('click', function () {
          admPost('/api/miniapp/admin/discounts', { toggle_code: b.dataset.dt },
            'وضعیت کد تخفیف عوض شد', reload);
        });
      });
    });
  };


  PAGES.adminBackup = function () {
    if (!ownerGuard()) return;
    loading();
    apiSoft('/api/miniapp/p2/backup/list', { items: [] }).then(function (j) {
      var items = arr(j, ['items']);
      view.innerHTML = head('بکاپ خودکار دیتابیس') +
        '<p class="muted">بکاپ دیتابیس و تنظیمات؛ فقط ادمین.</p>' +
        (items.length ? items.map(function (b) {
          return '<div class="card"><b>بکاپ #' + plainId(b.id) + '</b>' +
            '<p class="muted">' + esc(b.status || '') + ' ' + esc(b.note || '') +
            ' ' + esc(b.created_at || '') + '</p></div>';
        }).join('') : '<div class="empty">بکاپی ثبت نشده.</div>') +
        '<button class="btn primary block" type="button" id="abGo">بکاپ بگیر</button>' +
        '<h2 class="sec">بازیابی از فایل بکاپ</h2>' +
        '<p class="muted">فایل ZIP یا CNB1 بکاپ را انتخاب کن؛ قبل از بازیابی بکاپ اضطراری ساخته می‌شود و اطلاعات فعلی جایگزین می‌شود.</p>' +
        '<div class="field"><label>فایل بکاپ</label><input class="input" id="abFile" type="file" accept=".zip,.cnb1,application/zip"></div>' +
        '<div class="field"><label>رمز بکاپ (فقط فایل رمزگذاری‌شده)</label><input class="input" id="abPass" type="password"></div>' +
        '<button class="btn danger block" type="button" id="abRestore">بازیابی بکاپ</button>';
      wireBack();
      $('abGo').addEventListener('click', function () {
        admPost('/api/miniapp/p2/backup/trigger', {}, 'بکاپ ثبت شد',
          function () { PAGES.adminBackup(); });
      });
      $('abRestore').addEventListener('click', function () {
        var f = $('abFile').files && $('abFile').files[0];
        if (!f) { toast('فایل بکاپ را انتخاب کن'); return; }
        askConfirm('بازیابی بکاپ', 'اطلاعات فعلی سیستم با این بکاپ جایگزین شود؟', function () {
          var rd = new FileReader();
          rd.onload = function () {
            var b64 = String(rd.result || '').split(',')[1] || '';
            admPost('/api/miniapp/admin/backup/restore',
              { file_base64: b64, password: $('abPass').value, confirm: true },
              'بازیابی انجام شد', function () { PAGES.adminBackup(); });
          };
          rd.readAsDataURL(f);
        });
      });
    });
  };

  PAGES.adminBots = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/bots', { bots: [] }).then(function (j) {
      var bots = arr(j, ['bots']);
      view.innerHTML = head('ربات‌های اختصاصی') +
        (bots.length ? bots.map(function (b) {
          return '<div class="card"><b>ربات #' + plainId(b.id) + '</b>' +
            '<p class="muted">مالک ' + esc(b.owner_id) + ' · نماینده ' +
            esc(b.reseller_id) + ' · ' + esc(b.status || '') +
            (b.alive ? ' · در حال اجرا' : ' · متوقف') +
            (b.expire_date ? ' · انقضا ' + esc(b.expire_date) : '') + '</p>' +
            '<div class="flex">' +
            '<button class="btn ghost" type="button" data-bot="toggle:' + b.id + '">اجرا / توقف</button>' +
            '<button class="btn ghost" type="button" data-bot="extend:' + b.id + '">تمدید 30 روز</button>' +
            '<button class="btn ghost" type="button" data-bot="health:' + b.id + '">بررسی سلامت</button>' +
            '<button class="btn danger" type="button" data-bot="revoke:' + b.id + '">لغو دسترسی</button>' +
            '<button class="btn danger" type="button" data-bot="delete:' + b.id + '">حذف کامل</button>' +
            '</div></div>';
        }).join('') : '<div class="empty">ربات اختصاصی ثبت نشده.</div>');
      wireBack();
      Array.prototype.forEach.call(view.querySelectorAll('[data-bot]'), function (btn) {
        btn.addEventListener('click', function () {
          var parts = btn.dataset.bot.split(':'), act = parts[0], id = parts[1];
          function go() {
            admPost('/api/miniapp/admin/bots/' + id + '/action',
              { action: act, days: 30 }, 'انجام شد',
              function () { PAGES.adminBots(); });
          }
          if (act === 'revoke' || act === 'delete') {
            askConfirm('ربات اختصاصی', 'این ربات اختصاصی لغو یا حذف شود؟ برگشت ندارد.', go);
          } else go();
        });
      });
    });
  };

  PAGES.adminUpdate = function () {
    if (!ownerGuard()) return;
    loading();
    /* منبع آپدیت از پیش تنظیم است: GitHub sadiq396/CiaNetSelf شاخه main.
       وضعیت واقعی اتصال سرور به این منبع از API می‌آید؛ اگر سرور هنوز
       به مخزن وصل نباشد، خطا واضح گفته می‌شود نه «تنظیم نشده». */
    apiSoft('/api/miniapp/admin/update', {}).then(function (j) {
      var info = j.info || {};
      var pending = info.pending_commits || [];
      var statusText, statusCls;
      if (info.error) {
        statusText = 'چک آپدیت انجام نشد: ' + info.error;
        statusCls = 'red';
      } else if (!info.update_source_configured) {
        statusText = 'منبع آپدیت GitHub از پیش تنظیم است، ولی سرور هنوز به این مخزن وصل نیست؛ ' +
          'اتصال Git سرور را وصل کن تا چک و آپدیت کار کند.';
        statusCls = 'red';
      } else if (pending.length) {
        statusText = enNum(pending.length, 0) + ' آپدیت تازه روی GitHub هست؛ با دکمه «اعمال آپدیت» نصب می‌شود.';
        statusCls = 'green';
      } else if (info.remote_commit && info.local_commit &&
                 info.remote_commit === info.local_commit) {
        statusText = 'به‌روز هستی؛ آپدیت تازه‌ای روی GitHub نیست.';
        statusCls = 'green';
      } else {
        statusText = 'منبع آپدیت وصل است؛ برای دیدن آخرین وضعیت «چک آپدیت» را بزن.';
        statusCls = 'green';
      }
      view.innerHTML = head('آپدیت و ورژن') +
        '<div class="card"><b>' + esc(enDigits(j.version || 'CiaNet Self ᵛ¹ˑ⁴')) + '</b>' +
        '<div class="kv"><span>نسخه فعلی</span><b dir="ltr">ᵛ¹ˑ⁴</b></div>' +
        '<div class="kv"><span>منبع آپدیت</span><b dir="ltr">GitHub — sadiq396/CiaNetSelf</b></div>' +
        '<div class="kv"><span>شاخه</span><b dir="ltr">main</b></div>' +
        (info.local_commit
          ? '<div class="kv"><span>نسخه نصب‌شده روی سرور</span><b dir="ltr">' +
            esc(String(info.local_commit).slice(0, 12)) + '</b></div>' : '') +
        (info.remote_commit
          ? '<div class="kv"><span>آخرین نسخه GitHub</span><b dir="ltr">' +
            esc(String(info.remote_commit).slice(0, 12)) + '</b></div>' : '') +
        '<p><span class="pill ' + statusCls + '">' +
        (statusCls === 'green' ? 'وضعیت آپدیت' : 'خطای آپدیت') + '</span></p>' +
        '<p class="muted" id="upStatus">' + esc(enDigits(statusText)) + '</p>' +
        (pending.length
          ? '<div class="muted">' + pending.slice(0, 5).map(function (c) {
              return '<div dir="ltr">' + esc(typeof c === 'string' ? c : (c.sha || c.message || '')) + '</div>';
            }).join('') + '</div>' : '') +
        '</div>' +
        '<button class="btn primary block" type="button" id="upCheck">چک آپدیت</button>' +
        '<button class="btn ghost block" type="button" id="upAuto">' +
        (j.auto_update ? 'آپدیت خودکار: فعال' : 'آپدیت خودکار: خاموش') + '</button>' +
        '<button class="btn danger block" type="button" id="upApply">اعمال آپدیت از GitHub</button>' +
        '<h2 class="sec">نسخه‌های قابل بازگشت</h2>' +
        ((j.rollback_versions || []).length ? j.rollback_versions.map(function (v) {
          return '<div class="card"><b dir="ltr">' + esc(v.name) + '</b>' +
            '<p class="muted">' + esc(v.kind || '') + ' • ' +
            enNum(v.size, 0) + ' بایت</p>' +
            '<button class="btn danger block" type="button" data-rollback="' +
            esc(v.name) + '">بازگشت به این نسخه</button></div>';
        }).join('') : '<div class="empty">نسخه پشتیبانی موجود نیست.</div>');
      wireBack();
      $('upCheck').addEventListener('click', function () {
        var btn = $('upCheck');
        btn.disabled = true; btn.textContent = 'در حال چک آپدیت…';
        api('/api/miniapp/admin/update', { method: 'POST', body: { action: 'check' } })
          .then(function () { toast('چک آپدیت انجام شد'); PAGES.adminUpdate(); })
          .catch(function (e) {
            btn.disabled = false; btn.textContent = 'چک آپدیت';
            var st = $('upStatus');
            if (st) st.textContent = 'چک آپدیت انجام نشد: ' + e.message;
            toast(e.message);
          });
      });
      $('upAuto').addEventListener('click', function () {
        admPost('/api/miniapp/admin/update', { action: 'auto_toggle' },
          'تنظیم آپدیت خودکار عوض شد', function () { PAGES.adminUpdate(); });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-rollback]'), function (b) {
        b.addEventListener('click', function () {
          askConfirm('بازگشت به نسخه قبلی',
            'نسخه فعلی اول بکاپ گرفته می‌شود، بعد این نسخه اعمال و سرویس‌ها ری‌استارت می‌شوند. ادامه می‌دهی؟',
            function () {
              api('/api/miniapp/admin/update', { method: 'POST', body: {
                action: 'rollback', name: b.dataset.rollback, confirm: true
              } }).then(function (r) {
                toast(r.message || 'بازگشت به نسخه قبلی انجام شد');
                PAGES.adminUpdate();
              }).catch(function (e) { toast(e.message); });
            }, 'تأیید', 'لغو');
        });
      });
      $('upApply').addEventListener('click', function () {
        askConfirm('اعمال آپدیت از GitHub',
          'آخرین نسخه sadiq396/CiaNetSelf (شاخه main) روی سرور اعمال شود؟ سرویس ممکن است ری‌استارت شود.',
          function () {
            var btn = $('upApply');
            btn.disabled = true; btn.textContent = 'در حال اعمال آپدیت…';
            api('/api/miniapp/admin/update',
              { method: 'POST', body: { action: 'apply', confirm: true } })
              .then(function (r) {
                if (r && r.ok === false) throw new Error(r.message || 'آپدیت اعمال نشد');
                toast((r && r.message) || 'آپدیت اعمال شد');
                PAGES.adminUpdate();
              }).catch(function (e) {
                btn.disabled = false; btn.textContent = 'اعمال آپدیت از GitHub';
                var st = $('upStatus');
                if (st) st.textContent = 'آپدیت اعمال نشد: ' + e.message;
                toast(e.message);
              });
          }, 'تأیید', 'لغو');
      });
    }).catch(function (e) {
      if (!state.authError) {
        view.innerHTML = head('آپدیت و ورژن') + errBox(e) +
          '<button class="btn primary block" type="button" id="upRetry">تلاش دوباره</button>';
        wireBack();
        $('upRetry').addEventListener('click', function () { PAGES.adminUpdate(); });
      }
    });
  };

  PAGES.adminCaps = function () {
    if (!ownerGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/capabilities', { grants: [] }).then(function (j) {
      var grants = arr(j, ['grants']);
      view.innerHTML = head('مجوزهای حساس') +
        '<p class="muted">مجوز امنیت اکانت فقط توسط مالک سیستم داده و گرفته می‌شود و اثرش فوری است.</p>' +
        (grants.length ? grants.map(function (g) {
          return '<div class="card"><b>کاربر ' + esc(g.subject_user_id) + '</b>' +
            '<p class="muted">' + esc(g.scope_type || '') + ' · ' +
            esc(g.scope_id || '') + ' · ' + esc(g.created_at || '') + '</p>' +
            '<button class="btn danger" type="button" data-cap="' +
            esc(g.subject_user_id) + ':' + esc(g.scope_type || '') + ':' +
            esc(g.scope_id || '') + '">سلب مجوز</button></div>';
        }).join('') : '<div class="empty">هیچ‌کس مجوز حساس ندارد.</div>') +
        '<h2 class="sec">اعطای مجوز</h2>' +
        '<div class="field"><label>آیدی عددی کاربر</label><input class="input" id="capUid" dir="ltr" inputmode="numeric"></div>' +
        '<div class="field"><label>دامنه مجوز</label><select class="input" id="capScope">' +
        '<option value="reseller">مشتریانِ خودم</option>' +
        '<option value="dedicated_bot">فقط این ربات اختصاصی</option>' +
        '<option value="account">فقط این اکانت</option></select></div>' +
        '<div class="field"><label>شناسه دامنه</label><input class="input" id="capScopeId" dir="ltr"></div>' +
        '<button class="btn danger block" type="button" id="capGrant">اعطای مجوز حساس</button>';
      wireBack();
      $('capGrant').addEventListener('click', function () {
        var uid = Number($('capUid').value);
        if (!uid) { toast('آیدی عددی کاربر را وارد کن'); return; }
        askConfirm('مجوزهای حساس', 'مجوز قدرتمند امنیت اکانت به این کاربر داده شود؟', function () {
          admPost('/api/miniapp/admin/capabilities',
            { action: 'grant', user_id: uid, scope_type: $('capScope').value,
              scope_id: $('capScopeId').value.trim(), confirm: true },
            'مجوز اعطا شد', function () { PAGES.adminCaps(); });
        });
      });
      Array.prototype.forEach.call(view.querySelectorAll('[data-cap]'), function (btn) {
        btn.addEventListener('click', function () {
          var p = btn.dataset.cap.split(':');
          askConfirm('مجوزهای حساس', 'مجوز حساس این کاربر سلب شود؟', function () {
            admPost('/api/miniapp/admin/capabilities',
              { action: 'revoke', user_id: Number(p[0]), scope_type: p[1],
                scope_id: p[2] || '' }, 'مجوز سلب شد',
              function () { PAGES.adminCaps(); });
          });
        });
      });
    });
  };

  /* ایموجی پرمیوم هر دکمه ربات: همه دکمه‌ها با اسم فارسی و بخش فارسی،
     برای هرکدام آیدی عددی ایموجی پرمیوم تلگرام ذخیره/حذف می‌شود و
     همان نگاشت روی دکمه واقعی ربات و مینی‌اپ مشترک است. شناسه
     انگلیسی دکمه هیچ‌جا به ادمین نشان داده نمی‌شود. */
  PAGES.adminPremiumEmoji = function () {
    if (!adminGuard()) return;
    loading();
    apiSoft('/api/miniapp/p2/premium-emoji/buttons',
      { sections: [], buttons: [] }).then(function (j) {
      var sections = Array.isArray(j.sections) ? j.sections : [];
      var btns = Array.isArray(j.buttons) ? j.buttons : [];
      view.innerHTML = head('ایموجی پرمیوم دکمه‌ها') +
        '<p class="muted">برای هر دکمه، آیدی عددی ' +
        'ایموجی پرمیوم را وارد و ذخیره کن؛ ' +
        'همان ایموجی کنار متن دکمه می‌نشیند. ' +
        'حذف، دکمه را به ایموجی معمولی برمی‌گرداند.</p>' +
        '<p class="muted" id="peCount"></p>' +
        '<div class="field search"><input class="input" id="peQ" ' +
        'placeholder="جستجوی دکمه… مثلا کیف پول یا پنل"></div>' +
        '<div id="peList"></div>';
      wireBack();
      function paintCount() {
        var have = btns.filter(function (b) {
          return b.custom_emoji_id;
        }).length;
        $('peCount').textContent = enNum(btns.length, 0) + ' دکمه • ' +
          enNum(have, 0) + ' دکمه ایموجی پرمیوم دارد';
      }
      function rowHtml(b) {
        var has = !!b.custom_emoji_id;
        return '<div class="card" style="padding:9px 11px;margin:0 0 7px">' +
          '<div class="flex" style="gap:6px;align-items:center">' +
          '<b style="flex:1;min-width:0">' + esc(b.icon || '💎') + ' ' +
          esc(b.label || b.text || 'دکمه') + '</b>' +
          (has ? '<span class="pill green">پرمیوم دارد</span>' : '') +
          '</div>' +
          '<small class="muted">' + esc(b.section_title || '') + '</small>' +
          '<div class="flex" style="gap:6px;margin-top:6px">' +
          '<input class="input" data-pe-input="' + esc(b.id) + '" dir="ltr" ' +
          'inputmode="numeric" autocomplete="off" ' +
          'placeholder="آیدی عددی پرمیوم" ' + 'value="' +
          esc(b.custom_emoji_id || '') + '" style="flex:1;min-width:0">' +
          '<button class="btn primary small" type="button" ' +
          'data-pe-save="' + esc(b.id) + '">ذخیره</button>' +
          (has
            ? '<button class="btn danger small" type="button" ' +
              'data-pe-remove="' + esc(b.id) + '">حذف</button>'
            : '') +
          '</div></div>';
      }
      function paintList() {
        var q = (($('peQ') || {}).value || '').trim();
        var html = '';
        var order = sections.length ? sections
          : [{ id: '', title: 'همه دکمه‌ها' }];
        order.forEach(function (sec) {
          var items = btns.filter(function (b) {
            if (sec.id && b.section !== sec.id) return false;
            if (!q) return true;
            return ((b.label || b.text || '') + ' ' +
              (b.section_title || '')).indexOf(q) >= 0;
          });
          if (!items.length) return;
          html += '<h2 class="sec admin-sec">' + esc(sec.title) +
            ' <small class="muted">(' + enNum(items.length, 0) +
            ' دکمه)</small></h2>' + items.map(rowHtml).join('');
        });
        $('peList').innerHTML = html ||
          '<div class="empty">دکمه‌ای با این اسم پیدا نشد.</div>';
        paintCount();
      }
      function findBtn(id) {
        return btns.filter(function (b) { return b.id === id; })[0];
      }
      function repaintKeepScroll() {
        var y = window.scrollY || 0;
        paintList();
        window.scrollTo(0, y);
      }
      function saveOne(id) {
        var b = findBtn(id); if (!b) return;
        var input = null;
        Array.prototype.forEach.call(
          $('peList').querySelectorAll('[data-pe-input]'), function (el) {
            if (el.dataset.peInput === id) input = el;
          });
        var cid = enDigits((input && input.value) || '')
          .replace(/\s/g, '');
        if (!/^[0-9]{5,20}$/.test(cid)) {
          toast('آیدی فقط عدد باشد (۵ تا ۲۰ رقم)');
          if (input) input.focus();
          return;
        }
        api('/api/miniapp/p2/premium-emoji/buttons/set', {
          method: 'POST',
          body: { button_id: id, custom_emoji_id: cid }
        }).then(function () {
          b.custom_emoji_id = cid;
          b.premium_emoji_id = cid;
          toast('ایموجی پرمیوم «' + (b.label || b.text) + '» ذخیره شد');
          repaintKeepScroll();
        }).catch(function (e) { toast(e.message); });
      }
      function removeOne(id) {
        var b = findBtn(id); if (!b) return;
        askConfirm('حذف ایموجی پرمیوم',
          'ایموجی پرمیوم دکمه «' + (b.label || b.text) + '» حذف شود؟',
          function () {
            api('/api/miniapp/p2/premium-emoji/buttons/remove', {
              method: 'POST', body: { button_id: id }
            }).then(function () {
              b.custom_emoji_id = null;
              b.premium_emoji_id = null;
              toast('ایموجی پرمیوم «' + (b.label || b.text) + '» حذف شد');
              repaintKeepScroll();
            }).catch(function (e) { toast(e.message); });
          }, 'حذف', 'لغو');
      }
      paintList();
      $('peQ').addEventListener('input', paintList);
      $('peList').addEventListener('click', function (ev) {
        var save = ev.target.closest('[data-pe-save]');
        if (save) { saveOne(save.dataset.peSave); return; }
        var rem = ev.target.closest('[data-pe-remove]');
        if (rem) removeOne(rem.dataset.peRemove);
      });
      $('peList').addEventListener('keydown', function (ev) {
        if (ev.key !== 'Enter') return;
        var input = ev.target.closest('[data-pe-input]');
        if (input) saveOne(input.dataset.peInput);
      });
    });
  };

  /* ══ Parity pass 2: ریپورتر، ادمین هر اکانت، بکاپ ساعتی، گروهی،
     ربات اختصاصی خودم، داشبورد نمایندگی ══ */
  function invoiceCard(inv) {
    inv = inv || {};
    return '<div class="card"><p class="muted">مبلغ دقیق را به این آدرس بفرست؛ ' +
      'بعد از تایید شبکه فعال‌سازی خودکار انجام می‌شود.</p>' +
      kvCard({ amount: (inv.amount_usdt || inv.amount || '') + ' USDT',
        network: inv.network || '',
        address: inv.wallet_address || inv.address || '',
        expires: inv.expires_at || '' },
        { amount: 'مبلغ دقیق', network: 'شبکه', address: 'آدرس کیف پول',
          expires: 'انقضای فاکتور' }) +
      '<button class="btn primary block" type="button" data-inv-check="' +
      esc(inv.id || '') + '">پرداخت کردم، بررسی کن</button></div>';
  }
  function wireInvoiceCheck() {
    Array.prototype.forEach.call(view.querySelectorAll('[data-inv-check]'), function (b) {
      b.addEventListener('click', function () {
        api('/api/miniapp/crypto/invoices/' + b.dataset.invCheck + '/check',
          { method: 'POST', body: {} }).then(function (j) {
            var inv = j.invoice || {};
            toast(inv.status === 'paid' ? 'پرداخت تایید و فعال شد'
              : 'هنوز پرداختی دیده نشده — چند لحظه بعد دوباره بررسی کن');
          }).catch(function (e) { toast(e.message); });
      });
    });
  }
  function networkOptions(j) {
    var labels = j.network_labels || {};
    return (j.networks || []).map(function (n) {
      return '<option value="' + esc(n) + '">' +
        esc(labels[n] || n) + '</option>';
    }).join('');
  }

  /* ── ریپورتر: گزارش جدید + تاریخچه ── */
  PAGES.reporter = function () {
    loading();
    apiSoft('/api/miniapp/reporter', {}).then(function (j) {
      var reqs = arr(j, ['requests']);
      var hist = arr(j, ['history']);
      var active = reqs.filter(function (r) {
        return r.status === 'pending' || r.status === 'running';
      })[0];
      var statusFa = { pending: 'در صف اجرا', running: 'در حال اجرا',
        done: 'انجام شد', failed: 'ناموفق', stopped: 'متوقف شد' };
      view.innerHTML = head('ریپورتر') +
        '<div class="card reporter-hero"><span class="tile red">' + ICON.shield + '</span>' +
        '<span class="grow"><b>ریپورتر</b><small class="muted" style="display:block">' +
        'گزارش کانال، گروه یا اکانت جعلی و کلاهبردار — مثل پنل ربات، با قالب آماده و وضعیت زنده.</small></span>' +
        '<span class="pill ' + (j.enabled ? 'green' : 'red') + '">' +
        (j.enabled ? 'فعال' : 'غیرفعال') + '</span></div>' +
        (j.enabled ? '' :
          '<div class="card center"><b>ریپورتر غیرفعال است</b>' +
          '<p class="muted">این بخش فعلا توسط مدیریت غیرفعال شده است.</p></div>') +
        kvCard({ left: faNum(j.quota_left, 0) + ' از ' + faNum(j.daily_cap, 0),
          dup: faNum(j.dup_hours, 0) + ' ساعت',
          multi: j.multi_account ? 'روشن' : 'خاموش' },
          { left: 'سهمیه امروز', dup: 'فاصله گزارش مجدد همان هدف',
            multi: 'ارسال چنداکانته همزمان' }) +
        (active ? '<div class="card"><b>گزارش ' +
          esc(statusFa[active.status] || active.status) + '</b>' +
          '<p class="muted" dir="ltr">' + esc(active.target || '') + '</p>' +
          '<p class="muted">ارسال‌شده: ' + faNum(active.sent, 0) +
          (active.total ? ' از ' + faNum(active.total, 0) : '') + '</p>' +
          '<button class="btn danger block" type="button" id="repStop">توقف گزارش</button>' +
          '<button class="btn ghost block" type="button" id="repRefresh">به‌روزرسانی وضعیت</button></div>' : '') +
        '<h2 class="sec">گزارش جدید</h2>' +
        '<div class="field"><label>نوع هدف</label><select class="input" id="repType">' +
        '<option value="channel">کانال</option><option value="group">گروه</option>' +
        '<option value="user">اکانت</option></select></div>' +
        '<div class="field"><label>هدف (@یوزرنیم، لینک یا آیدی عددی)</label>' +
        '<input class="input" id="repTarget" dir="ltr" placeholder="@username"></div>' +
        '<div class="field"><label>دسته گزارش</label><select class="input" id="repCat">' +
        '<option value="scam">کلاهبرداری</option><option value="fake">جعلی</option></select></div>' +
        '<div class="field"><label>محدوده</label><select class="input" id="repScope">' +
        '<option value="peer">فقط خود هدف</option>' +
        '<option value="msgs">همراه با پیام‌های اخیر (شواهد)</option></select></div>' +
        '<div class="card reporter-template"><div class="muted">قالب گزارش</div>' +
        '<div class="kv"><span>هدف</span><b id="repTplTarget" dir="ltr">—</b></div>' +
        '<div class="kv"><span>نوع هدف</span><b id="repTplType">کانال</b></div>' +
        '<div class="kv"><span>دلیل گزارش</span><b id="repTplCat">کلاهبرداری</b></div>' +
        '<div class="kv"><span>محدوده</span><b id="repTplScope">فقط خود هدف</b></div>' +
        '<div class="kv"><span>وضعیت</span><b id="repTplStatus">' +
        (active ? esc(statusFa[active.status] || active.status) : 'آماده ارسال') + '</b></div></div>' +
        '<p class="muted">با یک تایید، کل سهمیه باقی‌مانده امروز پشت‌سرهم روی همین هدف ارسال می‌شود و همان هدف تا پایان فاصله گزارش مجدد قابل گزارش نیست. گزارش مکرر می‌تواند موجب محدودشدن اکانت شود — با مسئولیت خودت.</p>' +
        '<button class="btn danger block" type="button" id="repGo"' +
        (j.enabled ? '' : ' disabled') + '>ارسال گزارش</button>' +
        '<h2 class="sec">درخواست‌های اخیر</h2>' +
        listCards(reqs, function (r) {
          return '<div class="card"><b dir="ltr">' + esc(r.target || '') + '</b>' +
            '<p class="muted">' + esc(statusFa[r.status] || r.status || '') +
            ' • ارسال‌شده ' + faNum(r.sent, 0) +
            (r.total ? ' از ' + faNum(r.total, 0) : '') + '</p>' +
            (r.result ? '<p class="muted">' + esc(r.result) + '</p>' : '') + '</div>';
        }, 'درخواستی ثبت نشده.') +
        '<h2 class="sec">تاریخچه گزارش‌ها</h2>' +
        listCards(hist, function (r) {
          return '<div class="kv"><span dir="ltr">' + esc(r.target || '') +
            '</span><b>' + esc(statusFa[r.status] || r.status || '') + ' ×' +
            faNum(r.report_count || 1, 0) + '</b></div>';
        }, 'هنوز گزارشی ثبت نشده است.');
      wireBack();
      function paintTemplate() {
        var t = $('repTarget').value.trim();
        $('repTplTarget').textContent = t || '—';
        function selText(id) {
          var el = $(id);
          return el.options[el.selectedIndex] ? el.options[el.selectedIndex].textContent : '';
        }
        $('repTplType').textContent = selText('repType');
        $('repTplCat').textContent = selText('repCat');
        $('repTplScope').textContent = selText('repScope');
      }
      ['repTarget', 'repType', 'repCat', 'repScope'].forEach(function (id) {
        $(id).addEventListener('input', paintTemplate);
        $(id).addEventListener('change', paintTemplate);
      });
      paintTemplate();
      if (active) {
        clearInterval(state.reporterTimer);
        state.reporterTimer = setInterval(function () {
          if (state.page !== 'reporter') {
            clearInterval(state.reporterTimer); state.reporterTimer = null; return;
          }
          PAGES.reporter();
        }, 8000);
      }
      var stop = $('repStop'), ref = $('repRefresh');
      if (stop) stop.addEventListener('click', function () {
        askConfirm('ریپورتر', 'گزارش در حال اجرا متوقف شود؟', function () {
          postForm('/api/miniapp/reporter/stop', { id: active.id },
            'درخواست توقف ثبت شد', function () { PAGES.reporter(); });
        });
      });
      if (ref) ref.addEventListener('click', function () { PAGES.reporter(); });
      $('repGo').addEventListener('click', function () {
        var target = $('repTarget').value.trim();
        if (!target) { toast('هدف گزارش را وارد کن'); return; }
        askConfirm('تایید نهایی گزارش',
          'کل سهمیه باقی‌مانده امروز روی همین هدف شلیک شود؟', function () {
            postForm('/api/miniapp/reporter', {
              target_type: $('repType').value, target: target,
              category: $('repCat').value, scope: $('repScope').value,
              confirm: true
            }, 'درخواست گزارش ثبت شد', function () { PAGES.reporter(); });
          });
      });
    }).catch(function (e) {
      if (!state.authError) { view.innerHTML = head('ریپورتر') + errBox(e); wireBack(); }
    });
  };

  /* ── اشتراک گروهی ── */
  PAGES.groupSub = function () {
    loading();
    apiSoft('/api/miniapp/group-sub', {}).then(function (j) {
      var plans = arr(j, ['plans']);
      view.innerHTML = head('اشتراک گروهی') +
        '<p class="muted">یک پرداخت برای چند نفر با تخفیف ' +
        faNum(j.discount_percent, 0) + '% — بعد از پرداخت، اشتراک تو فعال و کد لایسنس بقیه اعضا صادر می‌شود.</p>' +
        (j.eligible ? '' : '<div class="card center"><b>' +
          esc(j.reason || 'خرید گروهی در دسترس نیست') + '</b></div>') +
        '<div class="field"><label>پلن پایه</label><select class="input" id="gsPlan">' +
        plans.map(function (p) {
          return '<option value="' + esc(p.plan) + '">' + esc(p.plan) +
            ' • ' + faNum(p.duration_days, 0) + ' روز</option>';
        }).join('') + '</select></div>' +
        '<div class="field"><label>تعداد نفرات (با خودت)</label><select class="input" id="gsSeats">' +
        (j.seats || [2, 3, 5]).map(function (s) {
          return '<option value="' + s + '">' + faNum(s, 0) + ' نفره</option>';
        }).join('') + '</select></div>' +
        '<div class="card"><div class="kv"><span>مبلغ کل با تخفیف</span>' +
        '<b id="gsTotal">—</b></div></div>' +
        '<div class="field"><label>شبکه تتر</label><select class="input" id="gsNet">' +
        networkOptions(j) + '</select></div>' +
        '<button class="btn primary block" type="button" id="gsGo">ساخت فاکتور تتر</button>' +
        '<div id="gsOut"></div>';
      wireBack();
      function paintTotal() {
        var p = plans.filter(function (x) {
          return x.plan === $('gsPlan').value;
        })[0];
        var total = p && p.totals ? p.totals[$('gsSeats').value] : null;
        $('gsTotal').textContent = total
          ? faNum(total, 0) + ' تومان (معادل تتری در فاکتور)' : '—';
      }
      if (plans.length) {
        $('gsPlan').addEventListener('change', paintTotal);
        $('gsSeats').addEventListener('change', paintTotal);
        paintTotal();
      }
      $('gsGo').addEventListener('click', function () {
        if (!j.eligible) { toast(j.reason || 'خرید گروهی در دسترس نیست'); return; }
        api('/api/miniapp/group-sub/invoice', { method: 'POST', body: {
          base_plan: $('gsPlan').value, seats: Number($('gsSeats').value),
          network: $('gsNet').value
        } }).then(function (r) {
          $('gsOut').innerHTML = invoiceCard(r.invoice);
          wireInvoiceCheck();
        }).catch(function (e) { toast(e.message); });
      });
    }).catch(function (e) {
      if (!state.authError) { view.innerHTML = head('اشتراک گروهی') + errBox(e); wireBack(); }
    });
  };

  /* ── ربات اختصاصی خودم ── */
  PAGES.dedicatedBot = function () {
    loading();
    apiSoft('/api/miniapp/dedicated-bot', {}).then(function (j) {
      var bots = arr(j, ['bots']);
      view.innerHTML = head('ربات اختصاصی من') +
        '<p class="muted">ربات اختصاصی با توکن خودت؛ هزینه ' +
        faNum(j.price_toman, 0) + ' تومان برای ' + faNum(j.days, 0) +
        ' روز، پرداخت فقط با تتر و فعال‌سازی خودکار بعد از پرداخت.</p>' +
        listCards(bots, function (b) {
          return '<div class="card"><b>ربات #' + plainId(b.id) + '</b>' +
            '<p class="muted">' + esc(b.status || '') +
            (b.alive ? ' • در حال اجرا' : ' • متوقف') +
            (b.expire_date ? ' • انقضا ' + esc(b.expire_date) : '') + '</p>' +
            '<div class="flex"><button class="btn ghost" type="button" data-mybot="toggle:' +
            b.id + '">اجرا / توقف</button>' +
            '<button class="btn ghost" type="button" data-mybot="health:' +
            b.id + '">بررسی سلامت</button></div></div>';
        }, 'هنوز ربات اختصاصی نداری.') +
        '<h2 class="sec">ساخت ربات اختصاصی</h2>' +
        '<div class="field"><label>توکن ربات از BotFather</label>' +
        '<input class="input" id="dbToken" type="password" dir="ltr" placeholder="123456789:AAF..."></div>' +
        '<div class="field"><label>آیدی عددی مالک ربات (خالی = خودت)</label>' +
        '<input class="input" id="dbOwner" dir="ltr" inputmode="numeric"></div>' +
        '<div class="field"><label>شبکه تتر</label><select class="input" id="dbNet">' +
        networkOptions(j) + '</select></div>' +
        '<button class="btn primary block" type="button" id="dbGo">ثبت و ساخت فاکتور</button>' +
        '<div id="dbOut"></div>';
      wireBack();
      Array.prototype.forEach.call(view.querySelectorAll('[data-mybot]'), function (b) {
        b.addEventListener('click', function () {
          var parts = b.dataset.mybot.split(':');
          function go() {
            postForm('/api/miniapp/dedicated-bot/' + parts[1] + '/action',
              { action: parts[0], confirm: true }, 'انجام شد',
              function () { PAGES.dedicatedBot(); });
          }
          if (parts[0] === 'toggle') {
            askConfirm('ربات اختصاصی من', 'وضعیت اجرای این ربات عوض شود؟', go);
          } else go();
        });
      });
      $('dbGo').addEventListener('click', function () {
        var token = $('dbToken').value.trim();
        if (!token) { toast('توکن ربات را وارد کن'); return; }
        askConfirm('ربات اختصاصی من',
          'درخواست ربات با این توکن ثبت و فاکتور تتر ساخته شود؟', function () {
            api('/api/miniapp/dedicated-bot', { method: 'POST', body: {
              token: token,
              owner_id: Number($('dbOwner').value) || 0,
              network: $('dbNet').value
            } }).then(function (r) {
              $('dbToken').value = '';
              $('dbOut').innerHTML =
                (r.bot_username ? '<div class="card"><b dir="ltr">@' +
                  esc(r.bot_username) + '</b></div>' : '') +
                invoiceCard(r.invoice);
              wireInvoiceCheck();
            }).catch(function (e) { toast(e.message); });
          });
      });
    }).catch(function (e) {
      if (!state.authError) { view.innerHTML = head('ربات اختصاصی من') + errBox(e); wireBack(); }
    });
  };

  /* ── داشبورد نمایندگی ── */
  PAGES.resellerDash = function () {
    loading();
    api('/api/miniapp/reseller-dashboard').then(function (j) {
      var customers = arr(j, ['customers']);
      var licenses = arr(j, ['licenses']);
      view.innerHTML = head('داشبورد نمایندگی') +
        '<div class="stat-grid">' +
        '<div class="stat"><b>' + faNum(j.customers_count, 0) +
        '</b><small>مشتری‌های من</small></div>' +
        '<div class="stat"><b>' + faNum(j.active_subscriptions, 0) +
        '</b><small>اشتراک فعال</small></div></div>' +
        '<h2 class="sec">ساخت لایسنس اکانت</h2>' +
        '<div class="field"><label>مدت (روز)</label><input class="input" id="rdDays" inputmode="numeric" value="30"></div>' +
        '<div class="field"><label>تعداد استفاده هر کد</label><input class="input" id="rdUses" inputmode="numeric" value="1"></div>' +
        '<div class="field"><label>تعداد کد</label><input class="input" id="rdCount" inputmode="numeric" value="1"></div>' +
        '<button class="btn primary block" type="button" id="rdGo">ساخت لایسنس</button>' +
        '<div id="rdOut"></div>' +
        '<h2 class="sec">لایسنس‌های من</h2>' +
        listCards(licenses, function (l) {
          return '<div class="kv"><span class="cmd" data-copy="' +
            esc(l.code || '') + '" dir="ltr">' + esc(l.code || '') +
            '</span><b>' + faNum(l.duration_days, 0) + ' روز • ' +
            faNum(l.used_count, 0) + '/' + faNum(l.max_uses, 0) + '</b></div>';
        }, 'لایسنسی ساخته نشده.') +
        '<h2 class="sec">مشتری‌ها و وضعیت اشتراک</h2>' +
        '<div class="field"><input class="input" id="rdQ" placeholder="جستجوی مشتری: نام، یوزرنیم یا آیدی…"></div>' +
        '<div id="rdCustomers"></div>';
      wireBack(); wireCopy();
      function paint(q) {
        var list = customers.filter(function (c) {
          if (!q) return true;
          return ((c.first_name || '') + ' ' + (c.username || '') + ' ' +
            (c.user_id || '')).toLowerCase().indexOf(q.toLowerCase()) >= 0;
        });
        $('rdCustomers').innerHTML = list.length ? list.map(function (c) {
          return '<div class="card"><b>' +
            esc(c.first_name || 'کاربر') + '</b><p class="muted">' +
            (c.username ? '@' + esc(c.username) + ' • ' : '') +
            'آیدی: ' + plainId(c.user_id) + '</p>' +
            '<span class="pill ' + (c.subscription_active ? 'green' : 'red') +
            '">' + (c.subscription_active
              ? 'اشتراک فعال' + (c.expire_date ? ' تا ' + esc(c.expire_date) : '')
              : 'بدون اشتراک فعال') + '</span></div>';
        }).join('') : '<div class="empty">مشتری‌ای پیدا نشد.</div>';
      }
      paint('');
      $('rdQ').addEventListener('input', function () { paint($('rdQ').value.trim()); });
      $('rdGo').addEventListener('click', function () {
        askConfirm('داشبورد نمایندگی', 'لایسنس اکانت با این مشخصات ساخته شود؟', function () {
          api('/api/miniapp/reseller-dashboard/licenses',
            { method: 'POST', body: {
              duration_days: Number($('rdDays').value) || 0,
              max_uses: Number($('rdUses').value) || 1,
              count: Number($('rdCount').value) || 1, confirm: true
            } }).then(function (r) {
              $('rdOut').innerHTML = arr(r, ['created']).map(function (l) {
                return '<div class="card"><b class="cmd" data-copy="' +
                  esc(l.code || '') + '" dir="ltr">' + esc(l.code || '') +
                  '</b><p class="muted">برای کپی روی کد بزن.</p></div>';
              }).join('');
              wireCopy();
              toast('لایسنس ساخته شد');
            }).catch(function (e) { toast(e.message); });
        });
      });
    }).catch(function (e) {
      if (state.authError) return;
      view.innerHTML = head('داشبورد نمایندگی') +
        '<div class="card center"><b>' + esc(e.message || 'دسترسی نداری') +
        '</b><p class="muted">مشتری‌ها و ساخت لایسنس فقط برای نماینده‌هاست.</p></div>' +
        row(ICON.users, 'gold', 'نمایندگی', 'سطح و زیردست‌های نمایندگی', 'reseller');
      wireBack(); wireRows();
    });
  };

  /* ── ادمین: جزئیات هر اکانت ── */
  function pollAdminRequest(tag, id, outEl, done) {
    var tries = 0;
    function tick() {
      api('/api/miniapp/admin/accounts/' + encodeURIComponent(tag) +
        '/requests/' + id).then(function (j) {
          var r = j.request || {};
          if (r.status === 'pending' || r.status === 'running') {
            if (outEl) outEl.innerHTML =
              '<div class="card"><p class="muted">در حال اجرا با سلف همین اکانت…</p></div>';
            if (++tries < 40) setTimeout(tick, 2000);
            else if (outEl) outEl.innerHTML =
              '<div class="card"><p class="muted">هنوز نتیجه نیامده — سلف شاید خاموش است؛ بعدا دوباره بررسی کن.</p></div>';
            return;
          }
          if (done) done(r);
        }).catch(function (e) { toast(e.message); });
    }
    tick();
  }
  PAGES.adminAccount = function () {
    if (!adminGuard()) return;
    var tag = state.adminAccountTag;
    if (!tag) {
      view.innerHTML = head('اکانت سلف') +
        '<div class="empty">اکانتی انتخاب نشده.</div>';
      wireBack(); return;
    }
    loading();
    apiSoft('/api/miniapp/admin/accounts/' + encodeURIComponent(tag), {})
      .then(function (j) {
        var a = j.account || {};
        var proxy = a.proxy || {};
        view.innerHTML = head('اکانت: ' + tag) +
          '<div class="card"><p class="muted">کاربر: ' +
          plainId(a.user_id) + ' • مالک: ' + plainId(a.owner_user_id) +
          ' • ' + esc(a.phone || '') + '</p>' +
          '<span class="pill ' + (a.status === 'ready' ? 'green' : 'red') +
          '">' + esc(a.status || '') + '</span>' +
          (a.orphan ? ' <span class="pill red">بدون مالک</span>' : '') +
          '<button class="btn ' + (a.disabled ? 'green' : 'danger') +
          ' block" type="button" id="aaToggle">' +
          (a.disabled ? 'فعال‌سازی اکانت' : 'توقف کامل اکانت') +
          '</button></div>' +
          '<h2 class="sec">قابلیت‌ها</h2>' +
          (a.feature_labels || []).map(function (fl) {
            return switchRow('aaF_' + fl.key, fl.label, '',
              !!(a.features && a.features[fl.key]));
          }).join('') +
          '<h2 class="sec">ظاهر: اسم پایه و فونت ساعت</h2>' +
          '<div class="field"><label>اسم پایه</label><input class="input" id="aaName" value="' +
          esc(a.base_name || '') + '"></div>' +
          '<button class="btn primary block" type="button" id="aaNameGo">ذخیره اسم پایه</button>' +
          '<div class="field"><label>فونت ساعت</label><select class="input" id="aaFont">' +
          (a.fonts || []).map(function (f) {
            return '<option value="' + esc(f.value) + '"' +
              (f.value === a.current_font ? ' selected' : '') + '>' +
              esc(f.label) + ' • ' + esc(f.sample) + '</option>';
          }).join('') + '</select></div>' +
          '<button class="btn primary block" type="button" id="aaFontGo">ذخیره فونت</button>' +
          '<h2 class="sec">پروکسی اتصال</h2>' +
          (a.proxy ? '<div class="card"><p class="muted" dir="ltr">' +
            esc(proxy.proxy_type || '') + '://' + esc(proxy.addr || '') +
            ':' + esc(proxy.port || '') +
            (proxy.has_auth ? ' • با نام کاربری/رمز' : '') + '</p></div>'
            : '<div class="empty">پروکسی تنظیم نشده است.</div>') +
          '<div class="field"><label>نوع پروکسی</label><select class="input" id="aaProxyType">' +
          '<option value="socks5">SOCKS5</option><option value="socks4">SOCKS4</option>' +
          '<option value="http">HTTP</option></select></div>' +
          '<div class="field"><label>آدرس پروکسی</label><input class="input" id="aaProxyAddr" dir="ltr"></div>' +
          '<div class="field"><label>پورت پروکسی</label><input class="input" id="aaProxyPort" dir="ltr" inputmode="numeric"></div>' +
          '<div class="field"><label>نام کاربری پروکسی (اختیاری)</label><input class="input" id="aaProxyUser" dir="ltr"></div>' +
          '<div class="field"><label>رمز پروکسی (اختیاری)</label><input class="input" id="aaProxyPass" type="password" dir="ltr"></div>' +
          '<button class="btn primary block" type="button" id="aaProxyGo">ذخیره پروکسی و ری‌استارت اکانت</button>' +
          (a.proxy ? '<button class="btn danger block" type="button" id="aaProxyDel">حذف پروکسی</button>' : '') +
          '<h2 class="sec">ارسال پیام با این اکانت</h2>' +
          '<div class="field"><label>مقصد (آیدی عددی، @یوزرنیم یا me برای پیام‌های ذخیره‌شده)</label>' +
          '<input class="input" id="aaMsgTarget" dir="ltr"></div>' +
          '<div class="field"><label>متن پیام</label><textarea class="input" id="aaMsgText"></textarea></div>' +
          '<button class="btn primary block" type="button" id="aaMsgGo">ارسال پیام</button>' +
          '<div id="aaMsgOut"></div>' +
          '<h2 class="sec">نشست‌ها و رمز دو مرحله‌ای</h2>' +
          '<p class="muted">فقط مالک سیستم یا کاربر دارای مجوز امنیت اکانت؛ نقش ادمین به‌تنهایی کافی نیست.</p>' +
          '<button class="btn ghost block" type="button" id="aaSessGo">نمایش نشست‌های فعال</button>' +
          '<div id="aaSessOut"></div>' +
          '<button class="btn danger block" type="button" id="aaSessWipe">بستن همه نشست‌های دیگر</button>' +
          '<button class="btn ghost block" type="button" id="aaTfaStatus">وضعیت رمز دو مرحله‌ای</button>' +
          '<div id="aaTfaOut"></div>' +
          '<div class="field"><label>رمز فعلی دو مرحله‌ای</label><input class="input" id="aaTfaOld" type="password"></div>' +
          '<div class="field"><label>رمز جدید دو مرحله‌ای</label><input class="input" id="aaTfaNew" type="password"></div>' +
          '<div class="field"><label>راهنمای رمز جدید (اختیاری)</label><input class="input" id="aaTfaHint"></div>' +
          '<button class="btn primary block" type="button" id="aaTfaChange">تغییر رمز دو مرحله‌ای</button>' +
          '<button class="btn danger block" type="button" id="aaTfaRemove">حذف رمز دو مرحله‌ای</button>' +
          '<div class="field"><label>ایمیل بازیابی جدید</label><input class="input" id="aaTfaEmail" dir="ltr" type="email"></div>' +
          '<button class="btn ghost block" type="button" id="aaTfaEmailGo">تغییر ایمیل بازیابی</button>' +
          '<button class="btn danger block" type="button" id="aaTfaReset">درخواست بازنشانی رمز (بدون رمز فعلی)</button>' +
          '<button class="btn ghost block" type="button" id="aaTfaResetCancel">لغو درخواست بازنشانی</button>' +
          (a.orphan
            ? '<h2 class="sec">تعیین مالک سلف بدون مالک</h2>' +
              '<div class="field"><label>آیدی عددی یا @یوزرنیم مالک</label>' +
              '<input class="input" id="aaOwner" dir="ltr"></div>' +
              '<button class="btn green block" type="button" id="aaOwnerGo">تعیین مالک</button>'
            : '') +
          '<h2 class="sec">حذف اکانت</h2>' +
          '<p class="muted">حذف کامل این سلف و فایل سشن؛ برگشت ندارد.</p>' +
          '<button class="btn danger block" type="button" id="aaDelete">حذف کامل اکانت</button>';
        wireBack();
        function reload() { PAGES.adminAccount(); }
        function op(body, okMsg, after) {
          api('/api/miniapp/admin/accounts/' + encodeURIComponent(tag) + '/op',
            { method: 'POST', body: body }).then(function (r) {
              toast(r.message || okMsg);
              if (after) after(r);
            }).catch(function (e) {
              if (e.status === 409) {
                askConfirm('محافظت Anti-Ban',
                  'این اکانت شماره غیرایرانی یا نامشخص دارد و این عملیات خطرناک است. با تایید اضافه ادامه می‌دهی؟',
                  function () {
                    body.antiban_confirm = true;
                    op(body, okMsg, after);
                  });
              } else toast(e.message);
            });
        }
        function queueOp(body, outEl, render) {
          op(body, 'درخواست ثبت شد', function (r) {
            if (r.request && r.request.id) {
              pollAdminRequest(tag, r.request.id, outEl, function (req) {
                var res = req.result || {};
                if (render) render(req, res);
                else if (outEl) outEl.innerHTML = '<div class="card"><p>' +
                  esc(res.message || (req.status === 'done'
                    ? 'انجام شد.' : 'ناموفق بود.')) + '</p></div>';
                else toast(res.message || 'انجام شد');
              });
            }
          });
        }
        $('aaToggle').addEventListener('click', function () {
          askConfirm('اکانت سلف',
            a.disabled ? 'این اکانت فعال شود؟' : 'این اکانت کامل متوقف شود؟',
            function () {
              admPost('/api/miniapp/admin/accounts/' +
                encodeURIComponent(tag) + '/action',
                { action: a.disabled ? 'enable' : 'disable' },
                'وضعیت اکانت عوض شد', reload);
            });
        });
        (a.feature_labels || []).forEach(function (fl) {
          var el = $('aaF_' + fl.key);
          if (el) el.addEventListener('change', function (e) {
            admPost('/api/miniapp/admin/accounts/' +
              encodeURIComponent(tag) + '/action',
              { action: 'toggle_feature', feature: fl.key,
                value: e.target.checked }, 'قابلیت اکانت عوض شد', null);
          });
        });
        $('aaNameGo').addEventListener('click', function () {
          op({ action: 'set_name', base_name: $('aaName').value },
            'اسم پایه ذخیره شد', reload);
        });
        $('aaFontGo').addEventListener('click', function () {
          op({ action: 'set_font', font: $('aaFont').value },
            'فونت ذخیره شد', reload);
        });
        $('aaProxyGo').addEventListener('click', function () {
          askConfirm('پروکسی اتصال',
            'پروکسی ذخیره و اکانت با پروکسی جدید ری‌استارت شود؟', function () {
              op({ action: 'set_proxy',
                proxy_type: $('aaProxyType').value,
                addr: $('aaProxyAddr').value.trim(),
                port: Number($('aaProxyPort').value) || 0,
                username: $('aaProxyUser').value.trim(),
                password: $('aaProxyPass').value },
                'پروکسی ذخیره شد', reload);
            });
        });
        var proxyDel = $('aaProxyDel');
        if (proxyDel) proxyDel.addEventListener('click', function () {
          askConfirm('پروکسی اتصال', 'پروکسی حذف و اکانت بدون پروکسی ری‌استارت شود؟',
            function () {
              op({ action: 'remove_proxy', confirm: true },
                'پروکسی حذف شد', reload);
            });
        });
        $('aaMsgGo').addEventListener('click', function () {
          var target = $('aaMsgTarget').value.trim();
          var text = $('aaMsgText').value;
          if (!target || !text.trim()) { toast('مقصد و متن پیام را وارد کن'); return; }
          askConfirm('ارسال پیام با این اکانت',
            'این پیام از طرف همین اکانت سلف ارسال شود؟', function () {
              queueOp({ action: 'send_message', target: target, text: text },
                $('aaMsgOut'));
            });
        });
        $('aaSessGo').addEventListener('click', function () {
          queueOp({ action: 'sessions_list' }, $('aaSessOut'),
            function (req, res) {
              var sessions = res.sessions || [];
              $('aaSessOut').innerHTML = sessions.length
                ? sessions.map(function (s) {
                    return '<div class="card"><label>' +
                      (s.current ? '' :
                        '<input type="checkbox" data-sess="' +
                        esc(s.hash) + '"> ') +
                      '<b>' + esc(s.device || s.app || 'دستگاه') + '</b></label>' +
                      '<p class="muted">' + esc(s.platform || '') + ' ' +
                      esc(s.app || '') + ' ' + esc(s.country || '') +
                      (s.current ? ' • نشست فعلی سلف' : '') + '</p></div>';
                  }).join('') +
                  '<button class="btn danger block" type="button" id="aaSessKill">بستن نشست‌های انتخاب‌شده</button>'
                : '<div class="empty">' +
                  esc(res.message || 'نشستی پیدا نشد.') + '</div>';
              var kill = $('aaSessKill');
              if (kill) kill.addEventListener('click', function () {
                var hashes = Array.prototype.map.call(
                  view.querySelectorAll('[data-sess]:checked'),
                  function (c) { return c.dataset.sess; });
                if (!hashes.length) { toast('نشستی انتخاب نشده است'); return; }
                askConfirm('نشست‌ها', 'نشست‌های انتخاب‌شده بسته شوند؟', function () {
                  queueOp({ action: 'sessions_kill', hashes: hashes,
                    confirm: true }, $('aaSessOut'));
                });
              });
            });
        });
        $('aaSessWipe').addEventListener('click', function () {
          askConfirm('نشست‌ها',
            'همه نشست‌های دیگر این اکانت بسته شوند؟ نشست فعلی سلف می‌ماند.',
            function () {
              queueOp({ action: 'sessions_wipe', confirm: true },
                $('aaSessOut'));
            });
        });
        $('aaTfaStatus').addEventListener('click', function () {
          queueOp({ action: 'tfa_status' }, $('aaTfaOut'),
            function (req, res) {
              $('aaTfaOut').innerHTML = '<div class="card">' +
                (res.message ? '<p>' + esc(res.message) + '</p>' : '') +
                kvCard({
                  pw: res.has_password ? 'فعال' : 'غیرفعال',
                  hint: res.hint || '—',
                  rec: res.has_recovery ? 'دارد' : 'ندارد',
                  email: res.email_pattern || res.login_email_pattern || '—',
                  reset: res.pending_reset_date_local || '—'
                }, { pw: 'رمز دو مرحله‌ای', hint: 'راهنمای رمز',
                  rec: 'ایمیل بازیابی', email: 'الگوی ایمیل',
                  reset: 'پایان انتظار بازنشانی' }) + '</div>';
            });
        });
        $('aaTfaChange').addEventListener('click', function () {
          askConfirm('رمز دو مرحله‌ای', 'رمز دو مرحله‌ای این اکانت عوض شود؟',
            function () {
              queueOp({ action: 'tfa_change', confirm: true,
                old_password: $('aaTfaOld').value,
                new_password: $('aaTfaNew').value,
                hint: $('aaTfaHint').value }, $('aaTfaOut'));
              $('aaTfaOld').value = ''; $('aaTfaNew').value = '';
            });
        });
        $('aaTfaRemove').addEventListener('click', function () {
          askConfirm('رمز دو مرحله‌ای',
            'رمز دو مرحله‌ای این اکانت حذف شود؟ امنیت اکانت کمتر می‌شود.',
            function () {
              queueOp({ action: 'tfa_remove', confirm: true,
                old_password: $('aaTfaOld').value }, $('aaTfaOut'));
              $('aaTfaOld').value = '';
            });
        });
        $('aaTfaEmailGo').addEventListener('click', function () {
          askConfirm('ایمیل بازیابی', 'ایمیل بازیابی این اکانت عوض شود؟',
            function () {
              queueOp({ action: 'tfa_email',
                old_password: $('aaTfaOld').value,
                email: $('aaTfaEmail').value.trim() }, $('aaTfaOut'));
              $('aaTfaOld').value = '';
            });
        });
        $('aaTfaReset').addEventListener('click', function () {
          askConfirm('بازنشانی رمز',
            'درخواست بازنشانی رمز ثبت شود؟ بعد از دوره انتظار تلگرام رمز حذف می‌شود.',
            function () {
              queueOp({ action: 'tfa_reset', confirm: true }, $('aaTfaOut'));
            });
        });
        $('aaTfaResetCancel').addEventListener('click', function () {
          queueOp({ action: 'tfa_reset_cancel' }, $('aaTfaOut'));
        });
        var ownerGo = $('aaOwnerGo');
        if (ownerGo) ownerGo.addEventListener('click', function () {
          var owner = $('aaOwner').value.trim();
          if (!owner) { toast('آیدی عددی یا یوزرنیم مالک را وارد کن'); return; }
          askConfirm('تعیین مالک', 'این سلف به این کاربر وصل شود؟', function () {
            op({ action: 'assign_owner', owner: owner },
              'مالک تعیین شد', reload);
          });
        });
        $('aaDelete').addEventListener('click', function () {
          askConfirm('حذف کامل اکانت',
            'این سلف و فایل سشنش کامل حذف شود؟ برگشت ندارد.', function () {
              op({ action: 'delete_account', confirm: true },
                'حذف اکانت ثبت شد', function () { back(); });
            });
        });
      }).catch(function (e) {
        if (!state.authError) {
          view.innerHTML = head('اکانت سلف') + errBox(e); wireBack();
        }
      });
  };

  /* ── ادمین مالک: گروه بکاپ ساعتی سشن‌ها ── */
  PAGES.adminSelfBackup = function () {
    if (!ownerGuard()) return;
    loading();
    apiSoft('/api/miniapp/admin/self-backup', {}).then(function (j) {
      view.innerHTML = head('بکاپ ساعتی سلف') +
        '<p class="muted">هر ساعت سر ساعت، فایل فقط-سشن رمزگذاری‌شده سلف‌ها به این گروه ارسال می‌شود. ربات باید عضو گروه باشد.</p>' +
        kvCard({ group: j.group_id ? String(j.group_id) : 'تنظیم نشده',
          on: j.enabled ? 'روشن' : 'خاموش' },
          { group: 'گروه مقصد', on: 'وضعیت بکاپ ساعتی' }) +
        '<div class="field"><label>آیدی عددی گروه</label>' +
        '<input class="input" id="sbGroup" dir="ltr" placeholder="-1001234567890"></div>' +
        '<p class="muted">در مینی‌اپ فوروارد از گروه ممکن نیست؛ آیدی عددی گروه را وارد کن تا با تلگرام بررسی و ذخیره شود.</p>' +
        '<button class="btn primary block" type="button" id="sbSet">بررسی و ذخیره گروه</button>' +
        switchRow('sbToggle', 'بکاپ ساعتی روشن باشد', '', !!j.enabled) +
        (j.group_id
          ? '<button class="btn danger block" type="button" id="sbClear">حذف گروه بکاپ</button>'
          : '');
      wireBack();
      function reload() { PAGES.adminSelfBackup(); }
      $('sbSet').addEventListener('click', function () {
        var gid = $('sbGroup').value.trim();
        if (!gid) { toast('آیدی عددی گروه را وارد کن'); return; }
        api('/api/miniapp/admin/self-backup', { method: 'POST', body: {
          action: 'check', group_id: gid
        } }).then(function (r) {
          askConfirm('بکاپ ساعتی سلف',
            'گروه «' + (r.title || gid) + '» مقصد بکاپ ساعتی شود؟',
            function () {
              admPost('/api/miniapp/admin/self-backup',
                { action: 'set', group_id: gid, confirm: true },
                'گروه بکاپ ساعتی ذخیره شد', reload);
            });
        }).catch(function (e) { toast(e.message); });
      });
      $('sbToggle').addEventListener('change', function (e) {
        admPost('/api/miniapp/admin/self-backup',
          { action: 'toggle', enabled: e.target.checked },
          'وضعیت بکاپ ساعتی عوض شد', reload);
      });
      var clear = $('sbClear');
      if (clear) clear.addEventListener('click', function () {
        askConfirm('بکاپ ساعتی سلف', 'گروه بکاپ حذف و بکاپ ساعتی خاموش شود؟',
          function () {
            admPost('/api/miniapp/admin/self-backup',
              { action: 'clear', confirm: true },
              'گروه بکاپ حذف شد', reload);
          });
      });
    });
  };

  /* ── شروع ── */
  /* دکمه «پنل ادمین» کنار دکمه روشن/تاریک: فقط وقتی سرور is_admin بدهد
     ساخته می‌شود؛ برای کاربر عادی اصلاً در DOM نیست. با زدن، پنل کامل
     ادمین باز می‌شود — چه سلف ادمین فعال باشد چه نباشد. */
  function paintAdminCtl() {
    var slot = $('adminCtlSlot');
    if (!slot) return;
    if (!(state.me && state.me._verified && state.me.is_admin)) {
      slot.innerHTML = '';
      if ($('ctlRow')) $('ctlRow').classList.remove('has-admin');
      return;
    }
    /* نوار بالا با دکمه ادمین جمع‌وجور می‌شود تا برچسب روشن/تاریک بریده نشود */
    if ($('ctlRow')) $('ctlRow').classList.add('has-admin');
    if ($('adminCtlBtn')) return;
    var en = window.CiaUI && window.CiaUI.lang === 'en';
    slot.innerHTML = '<button id="adminCtlBtn" type="button" aria-label="' +
      (en ? 'Admin panel' : 'پنل ادمین') + '">' +
      ICON.crown + '<span>' + (en ? 'Admin panel' : 'پنل ادمین') + '</span></button>';
    $('adminCtlBtn').addEventListener('click', function () { sub('admin'); });
  }
  function paintHeader() {
    paintAdminCtl();
    var me = state.me || provisionalMe();
    var name = [me.first_name, me.last_name].filter(Boolean).join(' ') || 'CiaNet Self';
    $('hdrName').textContent = name;
    $('hdrSub').innerHTML = (me.is_admin
      ? '<span class="on">● ادمین — دسترسی کامل</span>'
      : me.self_logged_in
        ? '<span class="on">● سلف فعال است</span>'
        : '<span class="off">● سلف فعال نیست</span>');
    $('hdrAvatar').innerHTML = avatarInner(me, name);
  }
  $('bell').addEventListener('click', function () { sub('notifications'); });
  function boot() {
    state.me = provisionalMe();
    renderNav();
    paintHeader();
    if (!INIT) {
      showAuthError(new Error(
        'مینی‌اپ را از دکمه منوی ربات داخل تلگرام باز کن تا اسم و پروفایل واقعی‌ات خوانده شود.'));
      return;
    }
    loading();
    api('/api/miniapp/me').then(function (me) {
      me._verified = true;
      state.me = me;
      state.authError = false;
      paintHeader();
      api('/api/miniapp/p2/notifications/cleanup',
        { method: 'POST', body: {} }).catch(function () {})
        .then(function () { return api('/api/miniapp/notifications'); })
        .then(function (j) {
          var fresh = arr(j, ['items']).filter(function (n) {
            return n.read !== true;
          });
          paintBell(fresh.length);
        }).catch(function () {});
      go(needsActivation() ? 'login' : 'home');
    }).catch(function (e) {
      /* خطای احراز هویت/سرور: پروفایل واقعی تلگرام + سلف غیرفعال +
         خطای واضح. هرگز داده نمونه و هرگز «سلف فعال است» الکی. */
      showAuthError(e);
    });
  }
  boot();
})();
