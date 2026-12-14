/* CiaNet Self — Mini App (فرانت‌اند فاز ۱)
   احراز هویت: Telegram.WebApp.initData -> هدر X-Telegram-Init-Data در همه فراخوانی‌ها.
   بدون initData (پیش‌نمایش در مرورگر): حالت دمو با بنر، بدون ادعای داده واقعی.
   هیچ توکن/رمز/اعتبارنامه‌ای اینجا هاردکد نشده است. */
(function () {
  'use strict';

  var tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
  var INIT_DATA = '';
  try { if (tg && tg.initData) INIT_DATA = tg.initData; } catch (e) { INIT_DATA = ''; }
  var DEMO = !INIT_DATA;
  try { if (tg) { tg.ready(); tg.expand(); } } catch (e) {}

  var state = {
    me: null, isAdmin: false, selfLoggedIn: false, selfHasAccount: false,
    meLoaded: false, page: 'login', history: [], currentChatId: null, fmt: null,
    theme: { preset: 'dark', buttons: [] },
    marketTimer: null, marketItems: [], favorites: [], priceAlerts: [],
    fx: null, weatherLocTried: false, ipInfo: null
  };

  /* ---------- آیکون‌های خطی تک‌رنگ (سبک چی‌کو) ---------- */
  var ICONS = {
    wallet: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2"/></svg>',
    bolt: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>',
    chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.5L3 21l2-5.6A8.5 8.5 0 1 1 21 11.5z"/></svg>',
    users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M17.5 14.5a6.5 6.5 0 0 1 4 5.5"/></svg>',
    stats: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 20v-6M11 20V6M17 20v-9M3 20h18"/></svg>',
    tools: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V6a3 3 0 0 1 6 0v2M3 13h18"/></svg>',
    chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/></svg>',
    book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V2H6.5A2.5 2.5 0 0 0 4 4.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/></svg>',
    ticket: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4z"/><path d="M13 6v2M13 11v2M13 16v2"/></svg>',
    headset: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 13a8 8 0 0 1 16 0"/><rect x="3" y="13" width="4" height="6" rx="2"/><rect x="17" y="13" width="4" height="6" rx="2"/><path d="M19 19a3 3 0 0 1-3 3h-3"/></svg>',
    receipt: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2h12v20l-2-1.5L14 22l-2-1.5L10 22l-2-1.5L6 22z"/><path d="M9 7h6M9 11h6"/></svg>',
    crown: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16M4 20v-9l4 3 4-6 4 6 4-3v9"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l2.7 5.6 6.1.8-4.5 4.3 1.1 6-5.4-2.9L6.6 19.7l1.1-6L3.2 9.4l6.1-.8z"/></svg>',
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14 0 18M12 3c-3 3.5-3 14 0 18"/></svg>',
    mic: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
    download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12M6 11l6 6 6-6M4 21h16"/></svg>',
    bell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 9a6 6 0 1 0-12 0c0 6-2 7-2 7h16s-2-1-2-7"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>',
    gift: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="8" width="18" height="4"/><path d="M5 12v9h14v-9M12 8v13M12 8s-4 0-4-2.5S12 4 12 8zm0 0s4 0 4-2.5S12 4 12 8z"/></svg>',
    shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M9 12l2 2 4-4"/></svg>',
    clipboard: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="4" width="12" height="17" rx="2"/><path d="M9 4a3 3 0 0 1 6 0M9 11h6M9 15h4"/></svg>'
  };
  window.CIANET_ICONS = ICONS;
  var ICON_LABELS = { wallet: 'کیف پول', bolt: 'سلف', gear: 'خودکار', clock: 'ساعت', chat: 'چت', users: 'دوست‌ها', stats: 'آمار', tools: 'ابزارها', chart: 'بازار', book: 'راهنما', ticket: 'تیکت', headset: 'پشتیبانی', receipt: 'سفارش', crown: 'ادمین', star: 'ستاره', globe: 'ترجمه', mic: 'ویس', download: 'دانلود', bell: 'هشدار', gift: 'جایزه', shield: 'امنیت', clipboard: 'منشی' };
  function iconSvg(name) { return ICONS[name] || ICONS.star; }

  var $ = function (id) { return document.getElementById(id); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fa(n) { try { return Number(n).toLocaleString('fa-IR'); } catch (e) { return String(n); } }
  function toast(msg) { var t = $('toast'); t.textContent = msg; t.classList.remove('hidden'); clearTimeout(t._h); t._h = setTimeout(function () { t.classList.add('hidden'); }, 2600); }

  /* ---------- API ---------- */
  var STATUS_FA = { open: 'باز', closed: 'بسته', pending: 'در انتظار', paid: 'پرداخت‌شده',
    cancelled: 'لغوشده', canceled: 'لغوشده', expired: 'منقضی', active: 'فعال',
    inactive: 'غیرفعال', running: 'در حال انجام', done: 'انجام‌شده', completed: 'تکمیل‌شده',
    failed: 'ناموفق', sent: 'ارسال‌شده', queued: 'در صف ارسال', approved: 'تاییدشده',
    rejected: 'ردشده', banned: 'مسدود', online: 'آنلاین', offline: 'آفلاین' };
  function statusFa(v) { return STATUS_FA[v] || v || ''; }
  function api(path, opts) {
    opts = opts || {};
    var headers = { 'Content-Type': 'application/json' };
    if (INIT_DATA) headers['X-Telegram-Init-Data'] = INIT_DATA;
    return fetch(path, {
      method: opts.method || 'GET',
      headers: headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var e = new Error((j && (j.detail || j.error)) || ('خطای سرور (' + fa(r.status) + ')'));
          e.status = r.status; e.body = j; throw e;
        }
        return j;
      });
    });
  }

  /* ---------- تایید (Confirm) ---------- */
  var confirmCb = null;
  function askConfirm(title, text, cb) {
    $('confirmTitle').textContent = title; $('confirmText').textContent = text;
    confirmCb = cb; $('confirmModal').classList.remove('hidden');
  }
  $('confirmYes').addEventListener('click', function () { $('confirmModal').classList.add('hidden'); if (confirmCb) confirmCb(); confirmCb = null; });
  $('confirmNo').addEventListener('click', function () { $('confirmModal').classList.add('hidden'); confirmCb = null; });

  /* ---------- ساعت سلف: مبنای افغانستان/ایران + ویرایش همه‌چیز ---------- */
  var CLOCK_FONTS = [
    ['bold', 'بولد', '𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗'], ['double', 'دابل', '𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡'],
    ['sans', 'سانس', '𝟢𝟣𝟤𝟥𝟦𝟧𝟨𝟩𝟪𝟫'], ['sans_bold', 'سانس‌بولد', '𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵'],
    ['mono', 'مونو', '𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿'], ['normal', 'نرمال', '0123456789'],
    ['persian', 'فارسی', '۰۱۲۳۴۵۶۷۸۹'], ['arabic', 'عربی', '٠١٢٣٤٥٦٧٨٩'],
    ['fullwidth', 'پهن', '０１２３４５６７８９'], ['circled', 'دایره‌ای', '⓪①②③④⑤⑥⑦⑧⑨'],
    ['black_circle', 'دایره سیاه', '⓿❶❷❸❹❺❻❼❽❾'],
    ['paren', 'پرانتزی', '⓪⑴⑵⑶⑷⑸⑹⑺⑻⑼'],
    ['superscript', 'بالانویس', '⁰¹²³⁴⁵⁶⁷⁸⁹'], ['subscript', 'پایین‌نویس', '₀₁₂₃₄₅₆₇₈₉'],
    ['keycap', 'دکمه‌ای', null], ['segmented', 'دیجیتالی', '🯰🯱🯲🯳🯴🯵🯶🯷🯸🯹']
  ];
  var clockState = {
    self_logged_in: false, clock_on: false, bio_clock_on: false,
    base: localStorage.getItem('cianet_clock_base') || 'tehran',
    hour12: localStorage.getItem('cianet_clock_12h') === '1',
    font: localStorage.getItem('cianet_clock_font') || 'bold',
    separator: localStorage.getItem('cianet_clock_separator') || ':',
    show_date: false, base_name: '', base_bio: ''
  };
  function clockFontDigits(text, font) {
    var row = CLOCK_FONTS.filter(function (f) { return f[0] === font; })[0];
    if (!row || font === 'normal') return text;
    return String(text).replace(/[0-9]/g, function (d) {
      if (font === 'keycap') return d + '\ufe0f\u20e3';
      return Array.from(row[2])[Number(d)] || d;
    });
  }
  function clockParts(tz) {
    var parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: tz, hour: '2-digit', minute: '2-digit', second: '2-digit',
      hourCycle: 'h23'
    }).formatToParts(new Date());
    var out = {};
    parts.forEach(function (x) { out[x.type] = Number(x.value); });
    return out;
  }
  function clockPreviewText() {
    var tz = clockState.base === 'kabul' ? 'Asia/Kabul' : 'Asia/Tehran';
    var p = clockParts(tz);
    var h = clockState.hour12 ? (p.hour % 12 || 12) : p.hour;
    var raw = String(h).padStart(2, '0') + clockState.separator +
      String(p.minute).padStart(2, '0');
    return clockFontDigits(raw, clockState.font);
  }
  function renderClockControls() {
    $$('[data-clock-base]').forEach(function (b) {
      var on = b.dataset.clockBase === clockState.base;
      b.classList.toggle('active', on); b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    $$('[data-clock-hour12]').forEach(function (b) {
      var on = (b.dataset.clockHour12 === '1') === !!clockState.hour12;
      b.classList.toggle('active', on); b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    $$('[data-clock-card]').forEach(function (c) {
      c.classList.toggle('active', c.dataset.clockCard === clockState.base);
    });
    var sw = $('clockSelfSwitch'), bio = $('clockBioSwitch'), dateSw = $('clockDateSwitch');
    if (sw) { sw.checked = !!clockState.clock_on; sw.setAttribute('aria-checked', sw.checked ? 'true' : 'false'); }
    if (bio) { bio.checked = !!clockState.bio_clock_on; bio.setAttribute('aria-checked', bio.checked ? 'true' : 'false'); }
    if (dateSw) { dateSw.checked = !!clockState.show_date; dateSw.setAttribute('aria-checked', dateSw.checked ? 'true' : 'false'); }
    if ($('clockSelfStatus')) $('clockSelfStatus').textContent =
      clockState.clock_on ? 'روشن — ساعت هر دقیقه روی نام می‌آید.' : 'خاموش';
    if ($('clockBioStatus')) $('clockBioStatus').textContent =
      clockState.bio_clock_on ? 'روشن — ساعت هر دقیقه روی بیو می‌آید.' : 'خاموش';
    if ($('clockDateStatus')) $('clockDateStatus').textContent =
      clockState.show_date ? 'روشن' : 'خاموش';
    if ($('clockBaseLabel')) $('clockBaseLabel').textContent = 'مبنای ساعت: ' +
      (clockState.base === 'kabul' ? 'افغانستان — کابل' : 'ایران — تهران');
    $$('#clockFontGrid .font-btn').forEach(function (b) {
      b.classList.toggle('active', b.dataset.clockFont === clockState.font);
      b.setAttribute('aria-pressed', b.dataset.clockFont === clockState.font ? 'true' : 'false');
    });
    $$('#clockSeparatorRow .separator-btn').forEach(function (b) {
      b.classList.toggle('active', b.dataset.clockSeparator === clockState.separator);
      b.setAttribute('aria-pressed', b.dataset.clockSeparator === clockState.separator ? 'true' : 'false');
    });
    tickClock();
  }
  function buildClockEditors() {
    var grid = $('clockFontGrid');
    if (grid && !grid.children.length) {
      CLOCK_FONTS.forEach(function (f) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'font-btn'; b.dataset.clockFont = f[0];
        b.innerHTML = '<b>' + esc(clockFontDigits('12:34', f[0])) + '</b><span>' + esc(f[1]) + '</span>';
        b.addEventListener('click', function () { saveClockSettings({ font: f[0] }, 'فونت ساعت ذخیره شد'); });
        grid.appendChild(b);
      });
    }
    var row = $('clockSeparatorRow');
    if (row && !row.children.length) {
      [':', '·', '-', '|', '/', ' '].forEach(function (sep) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'separator-btn'; b.dataset.clockSeparator = sep;
        b.textContent = sep === ' ' ? '12 34' : '12' + sep + '34';
        b.addEventListener('click', function () {
          saveClockSettings({ separator: sep }, 'جداکننده ساعت ذخیره شد');
        });
        row.appendChild(b);
      });
    }
  }
  function applyClockState(r) {
    if (!r) return;
    clockState = Object.assign({}, clockState, r);
    localStorage.setItem('cianet_clock_base', clockState.base);
    localStorage.setItem('cianet_clock_12h', clockState.hour12 ? '1' : '0');
    localStorage.setItem('cianet_clock_font', clockState.font);
    localStorage.setItem('cianet_clock_separator', clockState.separator);
    if ($('clockBaseName') && document.activeElement !== $('clockBaseName'))
      $('clockBaseName').value = clockState.base_name || '';
    if ($('clockBaseBio') && document.activeElement !== $('clockBaseBio'))
      $('clockBaseBio').value = clockState.base_bio || '';
    var locked = $('clockLocked');
    if (locked) locked.classList.toggle('hidden', !!clockState.self_logged_in || DEMO);
    renderClockControls();
  }
  function saveClockSettings(patch, okMsg) {
    var before = Object.assign({}, clockState);
    var optimistic = Object.assign({}, patch, { self_logged_in: clockState.self_logged_in });
    if (patch.enabled !== undefined) optimistic.clock_on = patch.enabled;
    if (patch.bio_enabled !== undefined) optimistic.bio_clock_on = patch.bio_enabled;
    applyClockState(optimistic);
    if (DEMO) { toast('پیش‌نمایش ساعت تغییر کرد'); return; }
    if (!clockState.self_logged_in) {
      toast('اول وارد سلف شوید تا تنظیم ساعت ذخیره شود'); return;
    }
    api('/api/miniapp/clock', { method: 'POST', body: patch }).then(function (r) {
      applyClockState(r); toast(okMsg || 'تنظیم ساعت ذخیره شد');
    }).catch(function () {
      applyClockState(before); toast('ذخیره تنظیم ساعت انجام نشد');
    });
  }
  function tickClock() {
    var now = new Date();
    [['Asia/Kabul', 'clockKabul', 'dateKabul'], ['Asia/Tehran', 'clockTehran', 'dateTehran'],
     ['Asia/Kabul', 'clockKabulBig', 'dateKabulBig'], ['Asia/Tehran', 'clockTehranBig', 'dateTehranBig']]
      .forEach(function (c) {
        try {
          if ($(c[1])) $(c[1]).textContent = new Intl.DateTimeFormat('fa-IR', {
            timeZone: c[0], hour: '2-digit', minute: '2-digit', second: '2-digit',
            hour12: !!clockState.hour12
          }).format(now);
          if ($(c[2])) $(c[2]).textContent = new Intl.DateTimeFormat('fa-IR', {
            timeZone: c[0], weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'
          }).format(now);
        } catch (e) {}
      });
    /* نوار باریک ساعت خانه: فقط ساعت و دقیقه، بدون تاریخ و ثانیه */
    [['Asia/Kabul', 'clockKabulHome'], ['Asia/Tehran', 'clockTehranHome']]
      .forEach(function (c) {
        try {
          if ($(c[1])) $(c[1]).textContent = new Intl.DateTimeFormat('fa-IR', {
            timeZone: c[0], hour: '2-digit', minute: '2-digit',
            hour12: !!clockState.hour12
          }).format(now);
        } catch (e) {}
      });
    if ($('clockFormatHome')) $('clockFormatHome').textContent =
      clockState.hour12 ? '۱۲ ساعته' : '۲۴ ساعته';
    var tz = clockState.base === 'kabul' ? 'Asia/Kabul' : 'Asia/Tehran';
    try {
      if ($('clockBaseBig')) $('clockBaseBig').textContent =
        new Intl.DateTimeFormat('fa-IR', { timeZone: tz, hour: '2-digit',
          minute: '2-digit', second: '2-digit', hour12: !!clockState.hour12 }).format(now);
      if ($('dateBaseBig')) $('dateBaseBig').textContent =
        new Intl.DateTimeFormat('fa-IR', { timeZone: tz, weekday: 'long',
          day: 'numeric', month: 'long', year: 'numeric' }).format(now);
      var p = clockParts(tz);
      var setHand = function (id, deg) {
        var el = $(id); if (el) el.style.transform = 'rotate(' + deg + 'deg)';
      };
      setHand('analogHour', ((p.hour % 12) + p.minute / 60) * 30);
      setHand('analogMinute', (p.minute + p.second / 60) * 6);
      setHand('analogSecond', p.second * 6);
    } catch (e) {}
    var preview = clockPreviewText();
    var name = clockState.base_name || 'نام شما';
    if ($('clockNamePreview')) $('clockNamePreview').textContent = name + ' ' + preview;
    if ($('clockSettingsPreview')) $('clockSettingsPreview').textContent = name + ' ' + preview;
    if ($('clockSettingsPreviewBio')) $('clockSettingsPreviewBio').textContent =
      ((clockState.base_bio || 'بیوی شما') + ' ' + preview +
       (clockState.show_date && $('dateBaseBig') ? ' · ' + $('dateBaseBig').textContent : ''));
  }
  function loadClockState() {
    buildClockEditors(); renderClockControls();
    if (DEMO) {
      clockState.self_logged_in = true; renderClockControls();
      if ($('clockSelfStatus')) $('clockSelfStatus').textContent =
        clockState.clock_on ? 'روشن — حالت پیش‌نمایش' : 'خاموش — حالت پیش‌نمایش';
      return;
    }
    api('/api/miniapp/clock').then(applyClockState).catch(function () {
      if ($('clockSelfStatus')) $('clockSelfStatus').textContent = 'وضعیت ساعت خوانده نشد.';
    });
  }
  $$('[data-clock-base]').forEach(function (b) {
    b.addEventListener('click', function () {
      saveClockSettings({ base: b.dataset.clockBase },
        b.dataset.clockBase === 'kabul' ? 'مبنای ساعت: افغانستان — کابل' : 'مبنای ساعت: ایران — تهران');
    });
  });
  $$('[data-clock-hour12]').forEach(function (b) {
    b.addEventListener('click', function () {
      saveClockSettings({ hour12: b.dataset.clockHour12 === '1' },
        b.dataset.clockHour12 === '1' ? 'قالب ۱۲ ساعته ذخیره شد' : 'قالب ۲۴ ساعته ذخیره شد');
    });
  });
  $('clockSelfSwitch').addEventListener('change', function () {
    saveClockSettings({ enabled: $('clockSelfSwitch').checked },
      $('clockSelfSwitch').checked ? 'ساعت روی نام روشن شد' : 'ساعت روی نام خاموش شد');
  });
  $('clockBioSwitch').addEventListener('change', function () {
    saveClockSettings({ bio_enabled: $('clockBioSwitch').checked },
      $('clockBioSwitch').checked ? 'ساعت روی بیو روشن شد' : 'ساعت روی بیو خاموش شد');
  });
  $('clockDateSwitch').addEventListener('change', function () {
    saveClockSettings({ show_date: $('clockDateSwitch').checked },
      $('clockDateSwitch').checked ? 'تاریخ شمسی کنار ساعت بیو روشن شد' : 'تاریخ شمسی خاموش شد');
  });
  $('clockSaveProfile').addEventListener('click', function () {
    saveClockSettings({ base_name: $('clockBaseName').value,
      base_bio: $('clockBaseBio').value }, 'نام و بیوی پایه ذخیره شد');
  });
  $('clockResetBtn').addEventListener('click', function () {
    saveClockSettings({ base: 'tehran', hour12: false, font: 'bold',
      separator: ':', show_date: false }, 'تنظیمات ساعت بازنشانی شد');
  });
  buildClockEditors(); renderClockControls(); setInterval(tickClock, 1000);

  /* ---------- ناوبری + دکمه بازگشت تلگرام ---------- */
  var NAV_PAGES = { self: 'page-self', chats: 'page-chats', wallet: 'page-wallet', orders: 'page-orders', support: 'page-support', admin: 'page-admin', profile: 'page-profile', market: 'page-market', help: 'page-help', theme: 'page-theme', login: 'page-login', clock: 'page-clock', settings: 'page-settings', tickets: 'page-tickets', extras: 'page-extras', notifications: 'page-notifications' };
  window.CIANET_SHOW_PAGE = showPage; /* پل برای دکمه‌های ابزارها (phase2.js) */
  var SELF_TABS = ['self', 'chats']; // تب‌های کنترل سلف که بدون لاگین قفل می‌شوند
  /* قفل فعال‌سازی: تا سلف با شماره+کد(+2FA) فعال نشود، کنترل سلف و
     ابزارهایش باز نمی‌شوند و کاربر اول صفحه فعال‌سازی را می‌بیند.
     فقط صفحه‌های لازم برای شروع (کیف پول/سفارش برای خرید اشتراک،
     پشتیبانی/تیکت/راهنما) قبل از فعال‌سازی بازند. ادمین مستقیم
     وارد پنل ادمین می‌شود. */
  var PRE_ACTIVATION_PAGES = ['login', 'wallet', 'orders', 'support', 'tickets', 'help', 'notifications'];
  function selfGateBlocked() { return !state.isAdmin && !state.selfLoggedIn; }
  window.CIANET_SELF_GATE = function () {
    if (!selfGateBlocked()) return false;
    toast('اول سلف را با شماره فعال کن');
    showPage('login');
    return true;
  };
  function showPage(key, push) {
    if (selfGateBlocked() && PRE_ACTIVATION_PAGES.indexOf(key) === -1) {
      if (key !== 'admin') toast('اول سلف را با شماره فعال کن');
      key = 'login';
    }
    if (key === 'admin' && !state.isAdmin) { toast('فقط ادمین'); return; }
    if (key === 'theme' && !state.isAdmin) { toast('فقط ادمین می‌تواند رنگ دکمه‌ها را تغییر دهد'); return; }
    if (push !== false && state.page && state.page !== key) state.history.push(state.page);
    state.page = key;
    $$('.page').forEach(function (p) { p.classList.remove('active'); });
    var el = $(NAV_PAGES[key]); if (el) el.classList.add('active');
    $$('.nav-btn').forEach(function (b) { b.classList.toggle('active', b.dataset.nav === key); });
    updateBackButton(); window.scrollTo(0, 0);
    if (key === 'chats') { loadChats(); loadFormatMode(); loadPresence(); loadCopyList(); loadDeleteMy(); loadTracker(); loadReplyTexts(); loadKwReply(); loadScheduled(); loadStorySave(); loadGroupStats(); loadSettingsBackup(); loadOfflineReply(); }
    if (key === 'wallet') { loadWallet(); loadCrypto(); loadRedeem(); }
    if (key === 'orders') loadOrders();
    if (key === 'market') loadMarket();
    if (key === 'admin') loadAdmin();
    if (key === 'clock' || key === 'settings') loadClockState();
    if (key === 'settings') loadClockState();
    if (key === 'tickets') loadTickets();
    if (key === 'notifications') loadNotifications();
    if (key === 'extras') loadExtras();
  }
  function goBack() {
    var prev = state.history.pop();
    if (prev) showPage(prev, false); else showPage('self', false);
  }
  function updateBackButton() {
    var show = state.history.length > 0 || (state.page !== 'self');
    try {
      if (!tg || !tg.BackButton) return;
      if (show) tg.BackButton.show(); else tg.BackButton.hide();
    } catch (e) {}
  }
  try { if (tg && tg.BackButton) tg.BackButton.onClick(goBack); } catch (e) {}
  $$('.back-btn').forEach(function (b) { b.addEventListener('click', goBack); });
  $$('.nav-btn').forEach(function (b) { b.addEventListener('click', function () { showPage(b.dataset.nav); }); });
  $$('[data-goto]').forEach(function (b) { b.addEventListener('click', function () { showPage(b.dataset.goto); }); });
  $$('[data-cmd]').forEach(function (b) { b.addEventListener('click', function () { toast('دستور ' + b.dataset.cmd + ' در سلف‌بات اجرا می‌شود'); }); });

  /* ---------- پروفایل: هدر + کارت کامل ---------- */
  function avatarHtml(photoUrl, name, size) {
    if (photoUrl) return '<img src="' + esc(photoUrl) + '" alt="عکس پروفایل" style="width:' + (size || 36) + 'px;height:' + (size || 36) + 'px">';
    var ch = (name || '؟').trim().charAt(0) || '؟';
    return '<span class="avatar-fallback">' + esc(ch) + '</span>';
  }
  function fillProfile(me) {
    var name = me.first_name || 'کاربر';
    var sub = me.subscription || 'بدون اشتراک';
    $('chipName').textContent = name;
    $('chipSub').textContent = sub;
    $('chipAvatarWrap').innerHTML = avatarHtml(me.photo_url, name, 36);
    $('selfHelloName').textContent = name;
    /* کارت .پنل افقی خانه: عکس دایره‌ای وسط قاب + اسم/@یوزرنیم/آیدی */
    var pcA = $('panelCardAvatar'); if (pcA) pcA.innerHTML = avatarHtml(me.photo_url, name, 78);
    var pcN = $('panelCardName'); if (pcN) pcN.textContent = name;
    var pcU = $('panelCardUser'); if (pcU) pcU.textContent = me.username ? '@' + me.username : '@—';
    var pcI = $('panelCardId'); if (pcI) pcI.textContent = 'آیدی: ' + (me.user_id || '—');
    ['unofficialName', 'unofficialName2'].forEach(function (id) { var e = $(id); if (e) e.textContent = name; });
    $('profileBigName').textContent = name;
    $('profileBigUser').textContent = me.username ? '@' + me.username : ('آیدی: ' + (me.user_id || '—'));
    $('profileBigSub').textContent = sub;
    $('profileBigAvatar').innerHTML = avatarHtml(me.photo_url, name, 96);
    $('pfId').textContent = me.user_id || '—';
    $('pfUsername').textContent = me.username ? '@' + me.username : '—';
    $('pfFirstName').textContent = name;
    $('pfSub').textContent = sub;
    $('pfWallet').textContent = (me.wallet_balance != null ? fa(me.wallet_balance) + ' تومان' : '—');
    $('pfBio').textContent = me.bio || '—';
    $('modalName').textContent = name;
    $('modalUser').textContent = me.username ? '@' + me.username : ('آیدی: ' + (me.user_id || '—'));
    $('modalSub').textContent = sub;
    $('modalSub2').textContent = sub;
    $('modalId').textContent = me.user_id || '—';
    $('modalWallet').textContent = (me.wallet_balance != null ? fa(me.wallet_balance) + ' تومان' : '—');
    $('modalSelf').textContent = state.selfLoggedIn ? ' لاگین شده' : ' لاگین نشده';
    $('modalAvatar').innerHTML = avatarHtml(me.photo_url, name, 96);
    var chipSub = $('chipSub'); chipSub.className = '';
    if (!me.subscription || me.subscription === 'بدون اشتراک') chipSub.className = 'badge-sub none';
  }
  function openProfileModal() { if (state.me) fillProfile(state.me); $('profileModal').classList.remove('hidden'); }
  $('profileChip').addEventListener('click', openProfileModal);
  $('btnCloseProfileModal').addEventListener('click', function () { $('profileModal').classList.add('hidden'); });
  $('btnModalGoProfile').addEventListener('click', function () { $('profileModal').classList.add('hidden'); showPage('profile'); });
  $('btnGoProfile').addEventListener('click', function () { showPage('profile'); });
  var _btnPanelCard = $('btnOpenPanelCard');
  if (_btnPanelCard) _btnPanelCard.addEventListener('click', function () {
    var grid = $('selfMenuGrid');
    if (grid && grid.scrollIntoView) grid.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  $$('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () {
      var t = $(b.dataset.copy).textContent;
      if (navigator.clipboard) navigator.clipboard.writeText(t).then(function () { toast('کپی شد '); });
      else toast(t);
    });
  });

  /* ---------- پروفایل سلف: ۳ دکمه شیشه‌ای ---------- */
  $('btnSetPhoto').addEventListener('click', function () { toast('تنظیم عکس: عکس جدید را در چت ربات بفرستید یا از بک‌اند انتخاب کنید (در فاز بعد وصل می‌شود)'); });
  $('btnEditInfo').addEventListener('click', function () {
    $('profileEditCard').classList.remove('hidden');
    if (state.me) { $('editFirstName').value = state.me.first_name || ''; $('editBio').value = state.me.bio || ''; }
  });
  $('btnCancelEdit').addEventListener('click', function () { $('profileEditCard').classList.add('hidden'); });
  $('btnSaveProfile').addEventListener('click', function () {
    askConfirm('ذخیره اطلاعات؟', 'نام و بیوی سلف شما به‌روز می‌شود.', function () {
      api('/api/miniapp/profile', { method: 'POST', body: { first_name: $('editFirstName').value.trim(), bio: $('editBio').value.trim() } })
        .then(function () { toast('ذخیره شد '); $('profileEditCard').classList.add('hidden'); loadMe(); })
        .catch(function () { toast('ذخیره نشد — بک‌اند هنوز این مسیر را ندارد'); });
    });
  });
  $('btnProfileSettings').addEventListener('click', function () { showPage('settings'); });

  /* ---------- سلف: روشن/خاموش + نوع اتصال ---------- */
  function renderSelfStatus() {
    var on = state.selfLoggedIn;
    $('selfDot').className = 'status-dot ' + (on ? 'on' : 'off');
    var hd = $('hdrDot'); if (hd) hd.className = 'status-dot ' + (on ? 'on' : 'off');
    $('selfStatusText').textContent = on ? ' سلف روشن و لاگین شده است' : ' سلف خاموش / لاگین نشده است';
    $('selfSessionText').textContent = on ? 'سشن سلف فعال است.' : 'برای فعال شدن سلف، وارد شوید.';
    $('selfToggle').checked = on;
    var show = on;
    ['unofficialBanner', 'unofficialBanner2'].forEach(function (id) { $(id).classList.toggle('hidden', !show); });
    $$('.nav-btn').forEach(function (b) {
      if (SELF_TABS.indexOf(b.dataset.nav) !== -1) b.classList.toggle('locked', !on);
    });
  }
  $('selfToggle').addEventListener('change', function () {
    var want = $('selfToggle').checked;
    if (!state.selfLoggedIn && want) { $('selfToggle').checked = false; showPage('login'); return; }
    askConfirm(want ? 'روشن کردن سلف؟' : 'خاموش کردن سلف؟', want ? 'سلف شما روشن می‌شود.' : 'سلف شما خاموش می‌شود.', function () {
      api('/api/miniapp/self-toggle', { method: 'POST', body: { enabled: want } })
        .then(function () { toast(want ? 'سلف روشن شد ' : 'سلف خاموش شد'); })
        .catch(function () { toast('تغییر وضعیت انجام نشد — بک‌اند هنوز این مسیر را ندارد'); $('selfToggle').checked = !want; });
    });
  });
  $$('#connSwitch button').forEach(function (b) {
    b.addEventListener('click', function () {
      var mode = b.dataset.conn;
      askConfirm('تغییر نوع اتصال؟', mode === 'official'
        ? 'سشن سلف قطع می‌شود و فقط ربات رسمی می‌ماند؛ کنترل سلف خاموش می‌شود.'
        : 'سلف با Telethon (غیررسمی) وصل می‌شود؛ تلگرام هشدار کلاینت غیررسمی را نشان می‌دهد.', function () {
        $$('#connSwitch button').forEach(function (x) { x.classList.toggle('active', x === b); });
        api('/api/miniapp/connection-mode', { method: 'POST', body: { mode: mode } })
          .then(function () { toast('نوع اتصال تغییر کرد '); loadMe(); })
          .catch(function () { toast('تغییر اتصال ثبت نشد — بک‌اند هنوز این مسیر را ندارد'); });
      });
    });
  });

  /* ---------- لاگین سلف: شماره → کد → 2FA + کیبورد عددی ---------- */
  var resendLeft = 0, resendTimerId = null;
  function loginStep(n) {
    ['step1', 'step2', 'step3'].forEach(function (id, i) { $(id).classList.toggle('on', i === n - 1); });
    $('loginStepPhone').classList.toggle('hidden', n !== 1);
    $('loginStepCode').classList.toggle('hidden', n !== 2);
    $('loginStep2fa').classList.toggle('hidden', n !== 3);
  }
  function formatCode(v) { var d = v.replace(/\D/g, '').slice(0, 5); return d.length > 2 ? d.slice(0, 2) + ' ' + d.slice(2) : d; }
  $('loginCode').addEventListener('input', function () { $('loginCode').value = formatCode($('loginCode').value); });
  $('keypad').addEventListener('click', function (e) {
    var b = e.target.closest('[data-k]'); if (!b) return;
    var k = b.dataset.k, inp = $('loginCode'), d = inp.value.replace(/\D/g, '');
    if (k === 'back' || k === 'del') d = d.slice(0, -1);
    else if (d.length < 5) d += k;
    inp.value = formatCode(d); inp.focus();
  });
  function startResendTimer(sec) {
    resendLeft = sec; $('btnResendCode').disabled = true;
    clearInterval(resendTimerId);
    resendTimerId = setInterval(function () {
      resendLeft--;
      $('resendTimer').textContent = resendLeft > 0 ? '(' + fa(resendLeft) + ' ثانیه)' : '';
      if (resendLeft <= 0) { clearInterval(resendTimerId); $('btnResendCode').disabled = false; $('resendTimer').textContent = ''; }
    }, 1000);
  }
  function sendLoginCode(phone) {
    $('loginError').textContent = ''; $('btnSendCode').disabled = true;
    api('/api/miniapp/self-login/phone', { method: 'POST', body: { phone: phone } })
      .then(function (r) {
        $('btnSendCode').disabled = false;
        if (r && r.error) { $('loginError').textContent = r.detail || r.error; return; }
        loginStep(2); startResendTimer(60); toast('کد به تلگرام شما ارسال شد');
      })
      .catch(function (e) { $('btnSendCode').disabled = false; $('loginError').textContent = (e && e.message) || 'ارسال کد ناموفق بود — اتصال را بررسی کنید.'; });
  }
  // هیچ کشوری از پیش انتخاب نیست و دکمه‌ی سریع کشور وجود ندارد؛
  // فقط کشوری که کاربر از جستجو انتخاب کند نشان داده می‌شود.
  var selectedCountry = null;
  function flagEmoji(iso) {
    return String(iso || '').toUpperCase().split('').map(function (c) {
      return String.fromCodePoint(0x1F1E6 + c.charCodeAt(0) - 65);
    }).join('');
  }
  function renderCountryResults(q) {
    var box = $('countryResults'); if (!box) return;
    q = String(q || '').trim().toLowerCase().replace(/^\+/, '');
    if (!q) { box.innerHTML = ''; return; }
    var list = (window.CIANET_COUNTRIES || []).filter(function (c) {
      return c[2].toLowerCase().indexOf(q) >= 0 || c[3].toLowerCase().indexOf(q) >= 0 ||
        c[0].toLowerCase() === q || c[1].indexOf(q) === 0;
    }).slice(0, 12);
    box.innerHTML = list.map(function (c) {
      return '<button type="button" class="country-item" data-iso="' + esc(c[0]) +
        '" data-dial="' + esc(c[1]) + '" data-name="' + esc(c[2]) + '">' +
        '<span>' + flagEmoji(c[0]) + '</span><span>' + esc(c[2]) + ' · ' + esc(c[3]) +
        '</span><b>+' + esc(c[1]) + '</b></button>';
    }).join('') || '<div class="empty">کشوری پیدا نشد.</div>';
    $$('.country-item', box).forEach(function (b) {
      b.addEventListener('click', function () {
        selectedCountry = { iso: b.dataset.iso, dial: b.dataset.dial, name: b.dataset.name };
        $('countrySelected').textContent = flagEmoji(b.dataset.iso) + ' ' + b.dataset.name + ' (+' + b.dataset.dial + ')';
        box.innerHTML = ''; $('countrySearch').value = '';
        $('loginPhone').focus();
      });
    });
  }
  if ($('countrySearch')) $('countrySearch').addEventListener('input', function () { renderCountryResults(this.value); });
  function buildPhone() {
    var raw = String($('loginPhone').value || '')
      .replace(/[۰-۹]/g, function (d) { return '۰۱۲۳۴۵۶۷۸۹'.indexOf(d); })
      .replace(/[٠-٩]/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(d); })
      .replace(/[\s\-()]/g, '');
    if (raw.indexOf('00') === 0) raw = '+' + raw.slice(2);
    if (raw.charAt(0) === '+') return raw;
    var national = raw.replace(/^0+/, '');
    if (!selectedCountry) return '';
    if (national.indexOf(selectedCountry.dial) === 0 && national.length >= 10) return '+' + national;
    return '+' + selectedCountry.dial + national;
  }
  $('btnSendCode').addEventListener('click', function () {
    var phone = buildPhone();
    if (!/^\+[1-9]\d{7,14}$/.test(phone)) { $('loginError').textContent = selectedCountry ? 'شماره معتبر نیست؛ شماره را درست وارد کن (همه کشورها پشتیبانی می‌شوند).' : 'اول کشورت را از جستجو انتخاب کن، یا شماره کامل را با + و کد کشور وارد کن.'; return; }
    state.loginPhoneFull = phone;
    askConfirm('تایید شماره', 'کد ورود تلگرام به شماره ' + phone + ' ارسال شود؟', function () {
      sendLoginCode(phone);
    });
  });
  if ($('btnToggle2fa')) $('btnToggle2fa').addEventListener('click', function () {
    var inp = $('login2fa');
    var show = inp.type === 'password';
    inp.type = show ? 'text' : 'password';
    this.setAttribute('aria-pressed', show);
    this.setAttribute('aria-label', show ? 'پنهان کردن رمز دومرحله‌ای' : 'نشان دادن رمز دومرحله‌ای');
    this.querySelector('.pw-eye-open').classList.toggle('hidden', show);
    this.querySelector('.pw-eye-off').classList.toggle('hidden', !show);
    inp.focus();
  });
  function submitCode() {
    var code = $('loginCode').value.replace(/\D/g, '');
    if (code.length !== 5) { $('loginError').textContent = 'کد باید ۵ رقم باشد.'; return; }
    $('loginError').textContent = '';
    api('/api/miniapp/self-login/code', { method: 'POST', body: { code: code } })
      .then(function (r) {
        if (r && (r.need_2fa || r.error === 'password_needed')) {
          loginStep(3); toast('رمز دو مرحله‌ای را وارد کن'); return;
        }
        if (r && r.error) { $('loginError').textContent = r.detail || r.error; return; }
        onLoginSuccess();
      })
      .catch(function (e) { $('loginError').textContent = (e && e.message) || 'تایید کد ناموفق بود.'; });
  }
  $('btnVerifyCode').addEventListener('click', submitCode);
  $('btnResendCode').addEventListener('click', function () { sendLoginCode(state.loginPhoneFull || buildPhone()); });
  $('btnVerify2fa').addEventListener('click', function () {
    var pw = $('login2fa').value;
    if (!pw) { $('loginError').textContent = 'رمز دومرحله‌ای را وارد کنید.'; return; }
    api('/api/miniapp/self-login/code', { method: 'POST', body: { code: $('loginCode').value.replace(/\D/g, ''), password: pw } })
      .then(function (r) {
        if (r && r.error) { $('loginError').textContent = r.detail || r.error; return; }
        onLoginSuccess();
      })
      .catch(function (e) { $('loginError').textContent = (e && e.message) || 'تایید رمز ناموفق بود.'; });
  });
  function cancelLogin() {
    api('/api/miniapp/self-login/cancel', { method: 'POST', body: {} }).catch(function () {});
    loginStep(1); $('loginCode').value = ''; $('login2fa').value = ''; showPage(state.selfLoggedIn ? 'self' : 'login');
  }
  $('btnCancelLogin').addEventListener('click', cancelLogin);
  $('btnCancelLogin2').addEventListener('click', cancelLogin);
  function onLoginSuccess() {
    state.selfLoggedIn = true; state.selfHasAccount = true; renderSelfStatus();
    toast(' ورود سلف با موفقیت انجام شد'); loginStep(1);
    loadMe(); showPage('self');
  }

  /* ---------- چت‌ها + نقل‌قول + قالب‌بندی ---------- */
  var chatsCache = [];
  function loadChats() {
    if (DEMO) { $('chatList').innerHTML = '<div class="empty">حالت دمو: چت‌ها فقط بعد از ورود با تلگرام نمایش داده می‌شوند.</div>'; return; }
    api('/api/miniapp/chats').then(function (r) {
      chatsCache = (r && (r.chats || r.items)) || [];
      renderChats('');
    }).catch(function () {
      $('chatList').innerHTML = '<div class="empty">چت‌ها بارگذاری نشدند — بک‌اند هنوز این مسیر را ندارد.</div>';
    });
  }
  function renderChats(q) {
    q = (q || '').trim();
    var list = chatsCache.filter(function (c) { return !q || ((c.title || '') + ' ' + (c.last_message || '')).indexOf(q) !== -1; });
    if (!list.length) { $('chatList').innerHTML = '<div class="empty">چتی پیدا نشد.</div>'; return; }
    $('chatList').innerHTML = list.map(function (c) {
      var photo = c.photo_url ? '<img src="' + esc(c.photo_url) + '" alt="">' : '<span class="avatar-fallback" style="width:48px;height:48px;display:grid;place-items:center">' + esc((c.title || '؟').charAt(0)) + '</span>';
      return '<div class="chat-item" data-chat="' + esc(c.id) + '">' + photo +
        '<div style="min-width:0"><div class="nm">' + esc(c.title || 'چت') + '</div><div class="last">' + esc(c.last_message || '') + '</div></div>' +
        '<div class="meta">' + esc(c.unread ? fa(c.unread) + ' خوانده‌نشده' : '') + '</div></div>';
    }).join('');
    $$('#chatList .chat-item').forEach(function (el) { el.addEventListener('click', function () { openChat(el.dataset.chat); }); });
  }
  $('chatSearch').addEventListener('input', function () { renderChats($('chatSearch').value); });
  function openChat(id) {
    state.currentChatId = id;
    var c = chatsCache.filter(function (x) { return String(x.id) === String(id); })[0] || {};
    $('chatDetailTitle').textContent = c.title || 'چت';
    $('chatDetail').classList.remove('hidden');
    var msgs = c.messages || [];
    $('chatMessages').innerHTML = msgs.length ? msgs.map(function (m) {
      var quote = m.reply_to ? '<div class="quote-block" data-msg="' + esc(m.reply_to.id || '') + '"><div class="qwho">' + esc(m.reply_to.from || 'پیام') + '</div><div class="qtext">' + esc(m.reply_to.text || '') + '</div></div>' : '';
      var who = m.from_bot ? ' ربات' : esc(m.from || '');
      return '<div class="msg' + (m.out ? ' me' : '') + '">' + quote + (m.from_bot ? '<div class="who">' + who + '</div>' : '') + esc(m.text || '') + '</div>';
    }).join('') : '<div class="empty">پیامی در این چت بارگذاری نشده است.</div>';
    $$('#chatMessages .quote-block').forEach(function (q) { q.addEventListener('click', function () { toast('رفتن به پیام اصلی (آیدی ' + q.dataset.msg + ')'); }); });
    loadFormatMode();
    $('chatDetail').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  $('btnCloseChat').addEventListener('click', function () { $('chatDetail').classList.add('hidden'); state.currentChatId = null; });

  var FMT_LABELS = { quote: 'نقل‌قول', spoiler: 'اسپویلر', mono: 'مونواسپیس', italic: 'ایتالیک', bold: 'بولد', underline: 'زیرخط', strike: 'خط‌خورده' };
  function markFmtBtn() {
    $$('#fmtToolbar [data-fmt-toggle]').forEach(function (input) {
      var on = input.dataset.fmtToggle === state.fmt;
      input.checked = on;
      input.setAttribute('aria-checked', on ? 'true' : 'false');
      var row = input.closest('[data-fmt-row]');
      if (row) row.classList.toggle('active', on);
      var st = document.querySelector('[data-fmt-state="' + input.dataset.fmtToggle + '"]');
      if (st) st.textContent = on ? 'روشن' : 'خاموش';
    });
    var status = $('fmtModeStatus');
    if (status) {
      status.textContent = state.fmt ? ('روشن: ' + (FMT_LABELS[state.fmt] || state.fmt)) : 'همه خاموش';
      status.classList.toggle('on', !!state.fmt);
    }
  }
  /* §32: حالت قالب سراسری و ماندگار — روی همه‌ی پیام‌های ارسالی در
     گروه، کانال و پیوی اعمال می‌شود تا وقتی خاموش شود. منبع حقیقت
     سرور است (همان state دستور .قالب و دکمه‌ی پنل). */
  function loadFormatMode() {
    if (DEMO) { markFmtBtn(); return; }
    api('/api/miniapp/format-mode').then(function (r) {
      state.fmt = (r && r.mode) || null; markFmtBtn();
    }).catch(function () { /* آفلاین: حالت فعلی می‌ماند */ });
  }
  function saveFormatMode(mode) {
    state.fmt = mode; markFmtBtn();
    if (DEMO) return;
    api('/api/miniapp/format-mode', { method: 'POST', body: { mode: mode } })
      .then(function (r) {
        state.fmt = (r && r.mode) || null; markFmtBtn();
        toast(state.fmt ? ('قالب «' + (FMT_LABELS[state.fmt] || state.fmt) + '» روشن شد — در همه چت‌ها اعمال می‌شود') : 'قالب پیام خاموش شد');
      })
      .catch(function () { toast('ذخیره‌ی قالب نشد — دوباره تلاش کنید'); loadFormatMode(); });
  }
  $$('#fmtToolbar [data-fmt-toggle]').forEach(function (input) {
    input.addEventListener('change', function () {
      /* هر قالب سوییچ خودش را دارد؛ روشن‌کردن یکی بقیه را خاموش
         می‌کند و خاموش‌کردن قالب فعال، قالب سراسری را برمی‌دارد. */
      saveFormatMode(input.checked ? input.dataset.fmtToggle : null);
    });
  });
  $('btnClearFmt').addEventListener('click', function () { saveFormatMode(null); });
  loadFormatMode();
  $('btnSendMsg').addEventListener('click', function () {
    var txt = $('msgInput').value.trim();
    if (!txt) { toast('اول پیام را بنویسید'); return; }
    if (!state.currentChatId) { toast('اول یک چت را انتخاب کنید'); return; }
    var body = { chat_id: state.currentChatId, text: txt, format: state.fmt };
    api('/api/miniapp/chats/send', { method: 'POST', body: body })
      .then(function () { toast('پیام ارسال شد '); $('msgInput').value = ''; loadChats(); })
      .catch(function () { toast('ارسال نشد — بک‌اند هنوز این مسیر را ندارد'); });
  });

  /* ---------- کیف پول / سفارش‌ها ---------- */
  function loadWallet() {
    if (DEMO) { $('walletBalance').textContent = '—'; $('walletTx').innerHTML = '<div class="empty">حالت دمو: موجودی فقط بعد از ورود با تلگرام نمایش داده می‌شود.</div>'; return; }
    api('/api/miniapp/wallet').then(function (r) {
      $('walletBalance').textContent = fa((r && r.balance != null) ? r.balance : (state.me && state.me.wallet_balance) || 0);
      var tx = (r && (r.transactions || r.items)) || [];
      $('walletTx').innerHTML = tx.length ? tx.map(function (t) {
        return '<div class="kv"><span>' + esc(t.title || t.type || 'تراکنش') + ' <span class="muted small">' + esc(t.date || '') + '</span></span><b class="' + ((t.amount || 0) >= 0 ? 'up' : 'down') + '">' + fa(t.amount || 0) + '</b></div>';
      }).join('') : '<div class="empty">تراکنشی ثبت نشده است.</div>';
    }).catch(function () { $('walletTx').innerHTML = '<div class="empty">کیف پول بارگذاری نشد — بک‌اند هنوز این مسیر را ندارد.</div>'; });
  }
  $('btnWalletRefresh').addEventListener('click', function () { loadWallet(); loadCrypto(); });

  /* ---------- خرید کریپتویی (فقط تتر) ---------- */
  var cryptoState = { plans: [], wallets: [], labels: {} };
  function cryptoInvoiceHtml(inv) {
    var st = { pending: '⏳ در انتظار واریز', paid: '✅ پرداخت شد', expired: '❌ منقضی', cancelled: '🚫 لغو' };
    return '<div class="card" style="margin-top:10px"><div class="row between"><b>' + esc(inv.invoice_no) + '</b><span class="badge-sub">' + esc(st[inv.status] || inv.status) + '</span></div>' +
      '<div class="kv"><span>پلن</span><b>' + esc(inv.plan) + '</b></div>' +
      '<div class="kv"><span>شبکه</span><b>' + esc(inv.network_label_fa || inv.network) + '</b></div>' +
      '<div class="kv"><span>مبلغ دقیق</span><b dir="ltr">' + esc(inv.amount_usdt) + ' USDT</b></div>' +
      '<div class="kv"><span>آدرس کیف پول</span><span dir="ltr" style="word-break:break-all">' + esc(inv.wallet_address) + '</span></div>' +
      '<div class="kv"><span>انقضا (UTC)</span><b dir="ltr">' + esc(inv.expires_at) + '</b></div>' +
      (inv.status === 'pending'
        ? '<p class="small muted">دقیقاً همین مبلغ را روی همین شبکه بفرست؛ بعد از واریز اشتراک خودکار فعال می‌شود.</p>' +
          '<div class="row"><button class="btn btn-blue btn-sm" type="button" data-crypto-check="' + inv.id + '">بررسی پرداخت</button>' +
          '<button class="btn btn-dark btn-sm" type="button" data-copytext="' + esc(inv.wallet_address) + '">کپی آدرس</button>' +
          '<button class="btn btn-dark btn-sm" type="button" data-crypto-cancel="' + inv.id + '">لغو فاکتور</button></div>'
        : '') + '</div>';
  }
  function bindCryptoInvoiceButtons(root) {
    $$('[data-crypto-check]', root).forEach(function (b) {
      b.addEventListener('click', function () {
        api('/api/miniapp/crypto/invoices/' + b.dataset.cryptoCheck + '/check', { method: 'POST', body: {} })
          .then(function (r) { $('cryptoInvoice').innerHTML = cryptoInvoiceHtml(r.invoice); bindCryptoInvoiceButtons($('cryptoInvoice')); loadCryptoInvoices(); if (r.invoice.status === 'paid') toast('پرداخت تایید و اشتراک فعال شد'); })
          .catch(function (e) { toast(e.message || 'بررسی نشد'); });
      });
    });
    $$('[data-crypto-cancel]', root).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('لغو فاکتور کریپتویی؟', 'این فاکتور دیگر قابل پرداخت نیست.', function () {
          api('/api/miniapp/crypto/invoices/' + b.dataset.cryptoCancel + '/cancel', { method: 'POST', body: {} })
            .then(function () { $('cryptoInvoice').innerHTML = ''; loadCryptoInvoices(); toast('فاکتور لغو شد'); })
            .catch(function (e) { toast(e.message || 'لغو نشد'); });
        });
      });
    });
    $$('[data-copytext]', root).forEach(function (b) {
      b.addEventListener('click', function () {
        if (navigator.clipboard) navigator.clipboard.writeText(b.dataset.copytext).then(function () { toast('کپی شد'); });
      });
    });
  }
  function loadCryptoInvoices() {
    if (DEMO) { $('cryptoInvoices').innerHTML = '<div class="empty">حالت دمو</div>'; return; }
    api('/api/miniapp/crypto/invoices').then(function (r) {
      var list = r.invoices || [];
      $('cryptoInvoices').innerHTML = list.length ? list.map(cryptoInvoiceHtml).join('') : '<div class="empty">فاکتور کریپتویی نداری.</div>';
      bindCryptoInvoiceButtons($('cryptoInvoices'));
    }).catch(function () { $('cryptoInvoices').innerHTML = '<div class="empty">فاکتورها بارگذاری نشدند.</div>'; });
  }
  function loadCrypto() {
    if (DEMO) { $('cryptoPlans').innerHTML = '<div class="empty">حالت دمو: خرید فقط داخل تلگرام.</div>'; return; }
    api('/api/miniapp/plans').then(function (r) {
      cryptoState.plans = r.plans || []; cryptoState.wallets = r.wallets || []; cryptoState.labels = r.network_labels || {};
      var sel = $('cryptoNetwork');
      sel.innerHTML = cryptoState.wallets.length
        ? cryptoState.wallets.map(function (w) { return '<option value="' + esc(w.network) + '">' + esc(w.label_fa || w.network) + '</option>'; }).join('')
        : '<option value="">کیف پول تتر هنوز توسط ادمین تنظیم نشده</option>';
      $('cryptoPlans').innerHTML = cryptoState.plans.map(function (pl) {
        var price = pl.price_usdt ? (pl.price_usdt + ' USDT') : (fa(pl.price_toman) + ' تومان (معادل تتری در فاکتور)');
        return '<div class="kv"><span><b>' + esc(pl.label_fa) + '</b>' + (pl.duration_days ? ' · ' + fa(pl.duration_days) + ' روز' : '') + '<br><span class="muted small">' + esc(price) + '</span></span>' +
          '<button class="btn btn-blue btn-sm" type="button" data-buy-plan="' + esc(pl.plan) + '">خرید با تتر</button></div>';
      }).join('') || '<div class="empty">پلنی نیست.</div>';
      $$('#cryptoPlans [data-buy-plan]').forEach(function (b) {
        b.addEventListener('click', function () {
          var net = $('cryptoNetwork').value;
          if (!net) { toast('کیف پول تتر هنوز توسط ادمین تنظیم نشده'); return; }
          askConfirm('ساخت فاکتور کریپتویی؟', 'پلن «' + b.dataset.buyPlan + '» روی شبکه ' + (cryptoState.labels[net] || net) + ' — مبلغ دقیق یکتا در فاکتور می‌آید.', function () {
            api('/api/miniapp/crypto/invoice', { method: 'POST', body: { plan: b.dataset.buyPlan, network: net } })
              .then(function (r2) { $('cryptoInvoice').innerHTML = cryptoInvoiceHtml(r2.invoice); bindCryptoInvoiceButtons($('cryptoInvoice')); loadCryptoInvoices(); toast('فاکتور ساخته شد'); })
              .catch(function (e) { toast(e.message || 'ساخت فاکتور نشد'); });
          });
        });
      });
    }).catch(function () { $('cryptoPlans').innerHTML = '<div class="empty">پلن‌ها بارگذاری نشدند.</div>'; });
    loadCryptoInvoices();
  }

  /* ---------- ادمین: کیف پول کریپتو + قیمت‌ها + فاکتورها ---------- */
  function loadAdminCrypto() {
    if (!state.isAdmin) return;
    api('/api/miniapp/admin/crypto/wallets').then(function (r) {
      var byNet = {}; (r.wallets || []).forEach(function (w) { byNet[w.network] = w; });
      $('adminCryptoWallets').innerHTML = (r.networks || []).map(function (net) {
        var w = byNet[net];
        return '<div class="field"><label>' + esc((r.network_labels || {})[net] || net) + '</label>' +
          '<input class="input ltr" dir="ltr" id="cw_' + net + '" placeholder="آدرس دریافت ' + net + '" value="' + esc(w ? w.address : '') + '"></div>' +
          '<div class="row" style="margin-bottom:12px"><button class="btn btn-blue btn-sm" type="button" data-cw-save="' + net + '">ذخیره ' + net + '</button>' +
          (w ? '<button class="btn btn-dark btn-sm" type="button" data-cw-del="' + net + '">حذف ' + net + '</button>' : '') + '</div>';
      }).join('');
      $$('#adminCryptoWallets [data-cw-save]').forEach(function (b) {
        b.addEventListener('click', function () {
          var net = b.dataset.cwSave;
          api('/api/miniapp/admin/crypto/wallets', { method: 'POST', body: { network: net, address: $('cw_' + net).value.trim(), enabled: true } })
            .then(function () { toast('کیف پول ' + net + ' ذخیره شد'); loadAdminCrypto(); })
            .catch(function (e) { toast(e.message || 'ذخیره نشد'); });
        });
      });
      $$('#adminCryptoWallets [data-cw-del]').forEach(function (b) {
        b.addEventListener('click', function () {
          askConfirm('حذف کیف پول ' + b.dataset.cwDel + '؟', 'کاربران دیگر روی این شبکه نمی‌توانند پرداخت کنند.', function () {
            api('/api/miniapp/admin/crypto/wallets/delete', { method: 'POST', body: { network: b.dataset.cwDel, address: '' } })
              .then(function () { toast('حذف شد'); loadAdminCrypto(); })
              .catch(function (e) { toast(e.message || 'حذف نشد'); });
          });
        });
      });
    }).catch(function () { $('adminCryptoWallets').innerHTML = '<div class="empty">کیف پول‌ها بارگذاری نشدند.</div>'; });
    api('/api/miniapp/admin/crypto/invoices').then(function (r) {
      var list = r.pending || [];
      $('adminCryptoInvoices').innerHTML = list.length ? list.map(function (inv) {
        return '<div class="kv"><span><b>' + esc(inv.invoice_no) + '</b> · کاربر ' + esc(inv.user_id) + '<br><span class="muted small">' + esc(inv.plan) + ' — ' + esc(inv.amount_usdt) + ' USDT (' + esc(inv.network) + ')</span></span>' +
          '<span><button class="btn btn-blue btn-sm" type="button" data-ci-confirm="' + inv.id + '">تایید دستی</button> ' +
          '<button class="btn btn-dark btn-sm" type="button" data-ci-cancel="' + inv.id + '">لغو</button></span></div>';
      }).join('') : '<div class="empty">فاکتور در انتظاری نیست.</div>';
      $$('#adminCryptoInvoices [data-ci-confirm]').forEach(function (b) {
        b.addEventListener('click', function () {
          askConfirm('تایید دستی فاکتور؟', 'اشتراک کاربر همین حالا فعال می‌شود.', function () {
            api('/api/miniapp/admin/crypto/invoices/' + b.dataset.ciConfirm + '/confirm', { method: 'POST', body: {} })
              .then(function () { toast('تایید و فعال شد'); loadAdminCrypto(); })
              .catch(function (e) { toast(e.message || 'تایید نشد'); });
          });
        });
      });
      $$('#adminCryptoInvoices [data-ci-cancel]').forEach(function (b) {
        b.addEventListener('click', function () {
          api('/api/miniapp/admin/crypto/invoices/' + b.dataset.ciCancel + '/cancel', { method: 'POST', body: {} })
            .then(function () { toast('لغو شد'); loadAdminCrypto(); })
            .catch(function (e) { toast(e.message || 'لغو نشد'); });
        });
      });
    }).catch(function () { $('adminCryptoInvoices').innerHTML = '<div class="empty">فاکتورها بارگذاری نشدند.</div>'; });
  }
  function loadAdminPricing() {
    if (!state.isAdmin) return;
    api('/api/miniapp/admin/pricing').then(function (r) {
      $('adminPricing').innerHTML = (r.items || []).map(function (it, i) {
        if (it.kind === 'percent') {
          return '<div class="field"><label>' + esc(it.label_fa) + ' (٪)</label>' +
            '<input class="input ltr" dir="ltr" type="number" min="0" max="50" id="pr_pct_' + i + '" value="' + esc(it.percent) + '"></div>' +
            '<div class="row" style="margin-bottom:12px"><button class="btn btn-blue btn-sm" type="button" data-pr-save="' + i + '">ذخیره</button></div>';
        }
        return '<div style="margin-bottom:12px"><b>' + esc(it.label_fa) + '</b>' + (it.derived ? ' <span class="muted small">(مشتق از پلن پایه)</span>' : '') +
          '<div class="row"><div class="field" style="flex:1"><label>تومان</label><input class="input ltr" dir="ltr" type="number" id="pr_toman_' + i + '" value="' + esc(it.price_toman) + '"></div>' +
          '<div class="field" style="flex:1"><label>USDT</label><input class="input ltr" dir="ltr" id="pr_usdt_' + i + '" placeholder="خالی = تبدیل" value="' + esc(it.price_usdt || '') + '"></div>' +
          (it.kind === 'plan' ? '<div class="field" style="flex:1"><label>روز</label><input class="input ltr" dir="ltr" type="number" id="pr_days_' + i + '" value="' + esc(it.duration_days) + '"></div>' : '') +
          '</div>' + (it.derived ? '' : '<button class="btn btn-blue btn-sm" type="button" data-pr-save="' + i + '">ذخیره قیمت</button>') + '</div>';
      }).join('');
      $$('#adminPricing [data-pr-save]').forEach(function (b) {
        b.addEventListener('click', function () {
          var i = Number(b.dataset.prSave); var it = (r.items || [])[i];
          var body = { key: it.key };
          if (it.kind === 'percent') body.percent = Number($('pr_pct_' + i).value);
          else {
            body.price_toman = Number($('pr_toman_' + i).value);
            body.price_usdt = $('pr_usdt_' + i).value.trim();
            if (it.kind === 'plan') body.duration_days = Number($('pr_days_' + i).value);
          }
          api('/api/miniapp/admin/pricing', { method: 'POST', body: body })
            .then(function () { toast('قیمت ذخیره شد — روی فاکتورهای جدید اعمال می‌شود'); loadAdminPricing(); })
            .catch(function (e) { toast(e.message || 'ذخیره قیمت نشد'); });
        });
      });
    }).catch(function () { $('adminPricing').innerHTML = '<div class="empty">قیمت‌ها بارگذاری نشدند.</div>'; });
  }
  function loadOrders() {
    if (DEMO) { $('ordersList').innerHTML = '<div class="empty">حالت دمو: سفارش‌ها فقط بعد از ورود با تلگرام نمایش داده می‌شوند.</div>'; return; }
    api('/api/miniapp/orders').then(function (r) {
      var list = (r && (r.orders || r.items)) || [];
      $('ordersList').innerHTML = list.length ? list.map(function (o) {
        return '<div class="card"><div class="row between"><b>' + esc(o.title || o.plan || 'سفارش') + '</b><span class="badge-sub">' + esc(statusFa(o.status)) + '</span></div>' +
          '<p>مبلغ: ' + fa(o.amount || 0) + ' تومان' + (o.date ? ' · ' + esc(o.date) : '') + '</p></div>';
      }).join('') : '<div class="empty">سفارشی ثبت نشده است.</div>';
    }).catch(function () { $('ordersList').innerHTML = '<div class="empty">سفارش‌ها بارگذاری نشدند — بک‌اند هنوز این مسیر را ندارد.</div>'; });
  }

  /* ---------- بازار: قیمت + نمودار ۷ روزه ---------- */
  var MARKET_SYMBOLS = ['BTC', 'ETH', 'USDT', 'TON', 'TRX', 'SOL', 'BNB', 'DOGE', 'XRP', 'LTC', 'NOT'];
  function drawSpark(canvas, points) {
    if (!canvas || !points || points.length < 2) return;
    var ctx = canvas.getContext && canvas.getContext('2d'); if (!ctx) return;
    var w = canvas.width = canvas.offsetWidth || 300, h = canvas.height = 44;
    var min = Math.min.apply(null, points), max = Math.max.apply(null, points), range = (max - min) || 1;
    ctx.clearRect(0, 0, w, h); ctx.beginPath();
    points.forEach(function (p, i) {
      var x = i / (points.length - 1) * (w - 4) + 2, y = h - 4 - ((p - min) / range) * (h - 8);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = points[points.length - 1] >= points[0] ? '#4ade80' : '#fb7185';
    ctx.lineWidth = 2; ctx.stroke();
    ctx.lineTo(w - 2, h); ctx.lineTo(2, h); ctx.closePath();
    ctx.fillStyle = 'rgba(0,194,255,.12)'; ctx.fill();
  }
  function fmtUsd(p) {
    if (p == null || isNaN(Number(p))) return '—';
    p = Number(p);
    if (p >= 1000) return fa(Math.round(p));
    if (p >= 1) return fa(p.toFixed(2));
    return fa(p.toFixed(4));
  }
  function coinVisual(c) {
    var letter = esc((c.symbol || '?').charAt(0));
    var img = c.image
      ? '<img class="coin-logo" src="' + esc(c.image) + '" alt="" loading="lazy" onerror="this.remove()">'
      : '';
    return '<div class="coin-wrap"><div class="coin">' + letter + '</div>' + img + '</div>';
  }
  function marketCard(c, i) {
    var ch = Number(c.change_24h || 0);
    var isFav = state.favorites.indexOf(c.symbol) !== -1;
    var toman = c.price_toman != null
      ? '<div class="toman">' + fa(c.price_toman) + ' تومان</div>' : '';
    var afn = c.price_afn != null
      ? '<div class="afn">' + fa(c.price_afn) + ' افغانی</div>' : '';
    return '<div class="card market-card" style="display:block">' +
      '<div style="display:flex;gap:12px;align-items:center">' +
      coinVisual(c) +
      '<div><div class="sym">' + esc(c.symbol || '') +
      (isFav ? ' <span class="fav-badge">★</span>' : '') + '</div>' +
      '<div class="nm">' + esc(c.name || c.symbol || '') + '</div></div>' +
      '<div class="price"><div>$' + fmtUsd(c.price_usd != null ? c.price_usd : c.price) + '</div>' +
      toman + afn +
      '<div class="' + (ch >= 0 ? 'up' : 'down') + '" style="font-size:12px">' +
      (ch >= 0 ? '▲' : '▼') + ' ' + fa(Math.abs(ch).toFixed(2)) + '٪</div></div>' +
      '<div class="market-actions">' +
      '<button class="icon-btn' + (isFav ? ' fav-on' : '') + '" type="button" data-fav="' +
      esc(c.symbol || '') + '" title="علاقه‌مندی">' + (isFav ? '★' : '☆') + '</button>' +
      '<button class="icon-btn" type="button" data-alert="' + esc(c.symbol || '') +
      '" title="هشدار قیمت">' + (ICONS.bell || '🔔') + '</button>' +
      '</div></div>' +
      '<canvas class="spark" data-spark="' + i + '"></canvas></div>';
  }
  function renderMarket() {
    var items = state.marketItems.slice();
    if (!items.length) {
      $('marketList').innerHTML = '<div class="empty">قیمتی دریافت نشد.</div>';
      $('marketFavs').innerHTML = '';
      return;
    }
    // علاقه‌مندی‌ها اول لیست می‌آیند
    items.sort(function (a, b) {
      var fa1 = state.favorites.indexOf(a.symbol) !== -1 ? 0 : 1;
      var fb1 = state.favorites.indexOf(b.symbol) !== -1 ? 0 : 1;
      return fa1 - fb1;
    });
    var favs = items.filter(function (c) {
      return state.favorites.indexOf(c.symbol) !== -1;
    });
    $('marketFavs').innerHTML = favs.length
      ? '<div class="card"><h2>★ علاقه‌مندی‌ها</h2>' + favs.map(function (c) {
          return '<div class="fiat-row">' + coinVisual(c) +
            '<div><b>' + esc(c.symbol) + '</b><div class="nm">' + esc(c.name || '') + '</div></div>' +
            '<div class="price"><div>$' + fmtUsd(c.price_usd) + '</div>' +
            (c.price_toman != null ? '<div class="toman">' + fa(c.price_toman) + ' تومان</div>' : '') +
            (c.price_afn != null ? '<div class="afn">' + fa(c.price_afn) + ' افغانی</div>' : '') +
            (c.price_afn != null ? '<div class="afn">' + fa(c.price_afn) + ' افغانی</div>' : '') +
            '</div></div>';
        }).join('') + '</div>'
      : '';
    $('marketList').innerHTML = items.map(marketCard).join('');
    items.forEach(function (c, i) {
      var cv = document.querySelector('[data-spark="' + i + '"]');
      var pts = c.sparkline_7d || c.sparkline || null;
      if (pts && pts.length > 1) drawSpark(cv, pts);
      else if (cv) cv.style.display = 'none';
    });
    $$('#marketList [data-fav]').forEach(function (b) {
      b.addEventListener('click', function () { toggleFavorite(b.dataset.fav); });
    });
    $$('#marketList [data-alert]').forEach(function (b) {
      b.addEventListener('click', function () {
        showPage('extras');
        var sel = $('alertSymbol');
        if (sel) sel.value = b.dataset.alert;
        var t = $('alertTarget'); if (t) t.focus();
        toast('هشدار قیمت ' + b.dataset.alert + ' را ثبت کنید');
      });
    });
  }
  function loadFavorites() {
    return api('/api/miniapp/favorites').then(function (r) {
      state.favorites = (r && r.favorites) || [];
    }).catch(function () { /* علاقه‌مندی اختیاری است */ });
  }
  function toggleFavorite(sym) {
    if (!sym) return;
    api('/api/miniapp/favorites', { method: 'POST', body: { symbol: sym } })
      .then(function (r) {
        state.favorites = (r && r.favorites) || state.favorites;
        renderMarket(); renderFavList();
        toast(state.favorites.indexOf(sym) !== -1
          ? sym + ' به علاقه‌مندی‌ها اضافه شد ★' : sym + ' از علاقه‌مندی‌ها حذف شد');
      })
      .catch(function () { toast('ثبت علاقه‌مندی انجام نشد'); });
  }
  function loadFiat() {
    api('/api/miniapp/fiat').then(function (r) {
      var rates = (r && r.rates) || [];
      if (!rates.length) {
        $('fiatList').innerHTML = '<div class="empty">نرخ ارز دریافت نشد.</div>';
        return;
      }
      $('fiatList').innerHTML = rates.map(function (f) {
        return '<div class="fiat-row"><div class="coin fiat-coin">' + esc(f.symbol || f.code) + '</div>' +
          '<div><b>' + esc(f.name_fa) + '</b><div class="nm">' + esc(f.code) + '</div></div>' +
          '<div class="price"><div>' + fa(f.price_toman) + ' تومان</div>' +
          (f.price_afn != null ? '<div class="afn">' + fa(f.price_afn) + ' افغانی</div>' : '') +
          '</div></div>';
      }).join('');
    }).catch(function () {
      $('fiatList').innerHTML = '<div class="empty">نرخ ارز بارگذاری نشد.</div>';
    });
  }
  function loadMarket() {
    loadFiat(); loadConverter();
    loadFavorites().then(function () {
      return api('/api/miniapp/market');
    }).then(function (r) {
      var items = (r && (r.items || r.coins)) || [];
      state.marketItems = items;
      $('marketUpdated').textContent = r && r.updated_at
        ? ('به‌روز شده: ' + new Date(r.updated_at * 1000).toLocaleTimeString('fa-IR'))
        : '';
      renderMarket();
    }).catch(function () {
      $('marketList').innerHTML = '<div class="empty">قیمت‌ها بارگذاری نشدند — اتصال به سرور را بررسی کنید.</div>';
    });
  }
  $('btnMarketRefresh').addEventListener('click', loadMarket);
  $('btnGoMarket').addEventListener('click', function () { showPage('market'); });

  /* ---------- مبدل ارز: دلار ↔ افغانی ↔ تومان ↔ کریپتو (§31) ---------- */
  var FX_LABELS = { USD: 'دلار آمریکا', AFN: 'افغانی', IRT: 'تومان' };
  function fxUnit(code) {
    if (!state.fx || !state.fx.unit_usd) return null;
    var v = state.fx.unit_usd[code];
    return (v && v > 0) ? v : null;
  }
  function fxConvert(amount, from, to) {
    var a = fxUnit(from), b = fxUnit(to);
    if (!a || !b || isNaN(amount)) return null;
    return amount * a / b;
  }
  function fmtFx(v, code) {
    if (v == null || isNaN(v)) return '—';
    if (code === 'IRT' || code === 'AFN') return fa(Math.round(v));
    if (v >= 1000) return fa(Math.round(v));
    if (v >= 1) return fa(v.toFixed(2));
    return fa(v.toFixed(6));
  }
  function renderConverter() {
    var from = $('fxFrom').value, to = $('fxTo').value;
    var amount = parseFloat(String($('fxAmount').value).replace(/,/g, ''));
    if (!state.fx) { $('fxResult').textContent = 'در حال دریافت نرخ‌ها…'; return; }
    if (isNaN(amount)) { $('fxResult').textContent = 'مبلغ را وارد کنید'; $('fxTriple').innerHTML = ''; return; }
    var result = fxConvert(amount, from, to);
    var toLabel = FX_LABELS[to] || to;
    $('fxResult').textContent = result == null ? 'نرخ این ارز در دسترس نیست'
      : fa(amount) + ' ' + (FX_LABELS[from] || from) + ' = ' + fmtFx(result, to) + ' ' + toLabel;
    // هر سه ارز اصلی هم‌زمان: دلار، افغانی، تومان
    $('fxTriple').innerHTML = ['USD', 'AFN', 'IRT'].map(function (code) {
      var v = fxConvert(amount, from, code);
      return '<div class="fx-cell"><b>' + fmtFx(v, code) + '</b><span>' +
        (FX_LABELS[code] || code) + '</span></div>';
    }).join('');
    var fx = state.fx;
    $('fxRateLine').textContent =
      (fx.usd_afn ? '۱ دلار = ' + fa(Math.round(fx.usd_afn * 100) / 100) + ' افغانی' : '') +
      (fx.usd_toman ? ' • ۱ دلار = ' + fa(Math.round(fx.usd_toman)) + ' تومان' : '') +
      (fx.afn_toman ? ' • ۱ افغانی = ' + fa(Math.round(fx.afn_toman)) + ' تومان' : '');
  }
  function loadConverter() {
    api('/api/miniapp/converter').then(function (r) {
      state.fx = r || null;
      var units = (r && r.units) || [];
      if (!units.length) { $('fxResult').textContent = 'نرخ ارز دریافت نشد.'; return; }
      var prevFrom = $('fxFrom').value, prevTo = $('fxTo').value;
      var opts = units.map(function (u) {
        return '<option value="' + esc(u.code) + '">' + esc(u.code) + ' — ' +
          esc(u.name_fa || u.code) + '</option>';
      }).join('');
      $('fxFrom').innerHTML = opts; $('fxTo').innerHTML = opts;
      $('fxFrom').value = prevFrom && fxUnit(prevFrom) ? prevFrom : 'USD';
      $('fxTo').value = prevTo && fxUnit(prevTo) ? prevTo : 'AFN';
      renderConverter();
    }).catch(function () {
      $('fxResult').textContent = 'نرخ ارز بارگذاری نشد — اتصال را بررسی کنید.';
    });
  }
  ['fxAmount', 'fxFrom', 'fxTo'].forEach(function (id) {
    $(id).addEventListener('input', renderConverter);
    $(id).addEventListener('change', renderConverter);
  });
  $('fxSwap').addEventListener('click', function () {
    var t = $('fxFrom').value;
    $('fxFrom').value = $('fxTo').value; $('fxTo').value = t;
    renderConverter();
  });
  $('fxChips').innerHTML = [1, 10, 100, 1000, 10000].map(function (n) {
    return '<button type="button" data-fx-amt="' + n + '">' + fa(n) + '</button>';
  }).join('');
  $$('#fxChips [data-fx-amt]').forEach(function (b) {
    b.addEventListener('click', function () {
      $('fxAmount').value = b.dataset.fxAmt; renderConverter();
    });
  });

  /* ---------- ابزارهای بیشتر: آب‌وهوا، هشدار قیمت، علاقه‌مندی،
     مبدل واحد، ماشین‌حساب، تقویم شمسی و رویدادها ---------- */
  var extrasInit = false;
  function loadExtras() {
    loadWeather();
    loadAlerts();
    loadFavorites().then(renderFavList);
    if (!extrasInit) {
      extrasInit = true;
      initConverter();
      initCalculator();
      initCalendar();
    } else {
      renderCalendar();
      renderEvents();
    }
  }
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (t && t.closest && t.closest('#p2BtnExtras')) showPage('extras');
  });

  /* آیکون واضح برای هر وضعیت هوا: آفتابی، شب صاف، نیمه‌ابری، ابری،
     مه، نم‌نم، باران، باران شدید، برف، رگبار، رعدوبرق و باد.
     کلید وضعیت از بک‌اند می‌آید (condition) و اگر نبود از کد WMO
     ساخته می‌شود تا کارت اصلی و ردیف‌های پیش‌بینی یک آیکون داشته باشند. */
  var W_ICONS = {
    'clear': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    'clear-night': '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/><path d="M17 3l.6 1.8L19.4 5.4l-1.8.6L17 7.8l-.6-1.8-1.8-.6 1.8-.6z"/>',
    'mainly-clear': '<circle cx="9" cy="9" r="3.2"/><path d="M9 2.5v1.6M2.5 9h1.6M4.4 4.4l1.1 1.1M13.6 4.4l-1.1 1.1"/><path d="M19.5 20a3.8 3.8 0 0 0 0-7.6 5.2 5.2 0 0 0-9.9 1.2A3.4 3.4 0 0 0 10 20z"/>',
    'partly-cloudy': '<circle cx="8.5" cy="8.5" r="3"/><path d="M8.5 2v1.5M2 8.5h1.5M3.9 3.9l1 1"/><path d="M19.5 20a3.8 3.8 0 0 0 0-7.6 5.2 5.2 0 0 0-9.9 1.2A3.4 3.4 0 0 0 10 20z"/>',
    'cloudy': '<path d="M17.5 19a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 19z"/>',
    'fog': '<path d="M17.5 14a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 14z"/><path d="M5 18h14M7 21h10"/>',
    'drizzle': '<path d="M17.5 14a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 14z"/><path d="M8.5 17.5v.5M12.5 17.5v.5M16.5 17.5v.5M10.5 20.5v.5M14.5 20.5v.5"/>',
    'rain': '<path d="M17.5 14a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 14z"/><path d="M8.5 17l-1 3.5M13 17l-1 3.5M17.5 17l-1 3.5"/>',
    'heavy-rain': '<path d="M17.5 13a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 13z"/><path d="M7 15.5l-1.2 4M11 15.5l-1.2 4M15 15.5l-1.2 4M19 15.5l-1.2 4"/>',
    'freezing-rain': '<path d="M17.5 13a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 13z"/><path d="M8 16l-1 3M16 16l-1 3M12 15v4M10.5 17.5h3"/>',
    'showers': '<circle cx="8" cy="7.5" r="2.6"/><path d="M8 1.8v1.4M1.8 7.5h1.4"/><path d="M19.5 15a3.8 3.8 0 0 0 0-7.6 5.2 5.2 0 0 0-9.9 1.2A3.4 3.4 0 0 0 10 15z"/><path d="M10 17.5l-.9 3M14.5 17.5l-.9 3M19 17.5l-.9 3"/>',
    'snow': '<path d="M17.5 13a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 13z"/><path d="M8 17h.01M12 17h.01M16 17h.01M10 20h.01M14 20h.01"/>',
    'heavy-snow': '<path d="M12 4v16M5.5 8l13 8M18.5 8l-13 8M12 4L9.8 6M12 4l2.2 2M12 20l-2.2-2M12 20l2.2-2"/>',
    'snow-showers': '<path d="M17.5 13a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 13z"/><path d="M9 16v4M7.5 17.5h3M15 16v4M13.5 17.5h3"/>',
    'thunderstorm': '<path d="M17.5 13a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 13z"/><path d="M12.5 13L9 18h3l-1.5 4L15 16.5h-3z"/>',
    'thunderstorm-hail': '<path d="M17.5 12a4.5 4.5 0 0 0 0-9 6 6 0 0 0-11.6 1.6A4 4 0 0 0 6.5 12z"/><path d="M11 12L8 16.5h2.6L9.4 20 13.5 15h-2.6z"/><path d="M16.5 15h.01M18.5 18h.01M15 19.5h.01"/>',
    'wind': '<path d="M3 8h9.5a2.5 2.5 0 1 0-2.4-3.2M2 12.5h13.5a2.5 2.5 0 1 1-2.4 3.2M3 17h6"/>',
    'humidity': '<path d="M12 3.5s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z"/>'
  };
  function weatherConditionKey(code, isDay) {
    if (code == null) return 'cloudy';
    code = Number(code);
    if (code === 0) return isDay === 0 ? 'clear-night' : 'clear';
    if (code === 1) return isDay === 0 ? 'clear-night' : 'mainly-clear';
    if (code === 2) return 'partly-cloudy';
    if (code === 3) return 'cloudy';
    if (code === 45 || code === 48) return 'fog';
    if (code >= 51 && code <= 55) return 'drizzle';
    if (code === 56 || code === 57 || code === 66 || code === 67) return 'freezing-rain';
    if (code === 61 || code === 63) return 'rain';
    if (code === 65 || code === 82) return 'heavy-rain';
    if (code === 71 || code === 77) return 'snow';
    if (code === 73 || code === 75) return 'heavy-snow';
    if (code >= 80 && code <= 81) return 'showers';
    if (code === 85 || code === 86) return 'snow-showers';
    if (code === 95) return 'thunderstorm';
    if (code === 96 || code === 99) return 'thunderstorm-hail';
    return 'cloudy';
  }
  function weatherIcon(code, condition, isDay, label) {
    var key = condition && W_ICONS[condition]
      ? condition : weatherConditionKey(code, isDay);
    return '<span class="w-cond w-cond-' + key + '" role="img" aria-label="' +
      esc(label || key) + '" title="' + esc(label || key) +
      '" data-condition="' + key + '">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" ' +
      'aria-hidden="true">' + (W_ICONS[key] || W_ICONS.cloudy) +
      '</svg></span>';
  }
  function wMetaIcon(key) {
    return '<span class="w-meta-ic w-cond-' + key + '" aria-hidden="true">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      W_ICONS[key] + '</svg></span>';
  }
  function weatherCardHtml(c, mine) {
    var fc = (c.forecast || []).map(function (d) {
      var dayName = '';
      try { dayName = new Intl.DateTimeFormat('fa-IR', { weekday: 'short' }).format(new Date(d.date + 'T12:00:00')); } catch (e) {}
      return '<div class="w-day"><b>' + esc(dayName) + '</b>' +
        '<div class="w-day-ic">' +
        weatherIcon(d.code, d.condition, 1, d.desc_fa) + '</div>' +
        '<div class="w-day-desc">' + esc(d.desc_fa || '') + '</div>' +
        '<div>' + (d.max_c != null ? fa(Math.round(d.max_c)) + '°' : '—') + ' / ' +
        (d.min_c != null ? fa(Math.round(d.min_c)) + '°' : '—') + '</div>' +
        (d.rain_pct != null ? '<div>باران ' + fa(d.rain_pct) + '٪</div>' : '') + '</div>';
    }).join('');
    var windy = c.wind_kmh != null && c.wind_kmh >= 30;
    return '<div class="weather-card">' +
      '<div class="w-ic">' +
      weatherIcon(c.code, c.condition, c.is_day, c.desc_fa) + '</div>' +
      '<div class="w-city">' + esc(c.name_fa || c.name_en || '') +
      (c.country ? ' <span class="muted small">' + esc(c.country) + '</span>' : '') + '</div>' +
      '<div class="w-temp">' + (c.temp_c != null ? fa(Math.round(c.temp_c)) + '°' : '—') + '</div>' +
      '<div class="w-desc"><span class="w-cond-pill">' +
      weatherIcon(c.code, c.condition, c.is_day, c.desc_fa) +
      esc(c.desc_fa || '') + '</span>' +
      (c.feels_c != null ? ' • حس واقعی ' + fa(Math.round(c.feels_c)) + '°' : '') + '</div>' +
      '<div class="w-meta">' +
      '<span class="w-meta-chip">' + wMetaIcon('humidity') + 'رطوبت ' +
      (c.humidity != null ? fa(c.humidity) + '٪' : '—') + '</span>' +
      '<span class="w-meta-chip' + (windy ? ' w-windy' : '') + '">' +
      wMetaIcon('wind') + 'باد ' +
      (c.wind_kmh != null ? fa(Math.round(c.wind_kmh)) + ' km/h' : '—') +
      (windy ? ' • باد شدید' : '') + '</span></div>' +
      (fc ? '<div class="w-forecast">' + fc + '</div>' : '') + '</div>';
  }
  function loadWeather() {
    api('/api/miniapp/weather').then(function (r) {
      var cities = (r && r.cities) || [];
      if (!cities.length) {
        $('weatherGrid').innerHTML = '<div class="empty">آب‌وهوا دریافت نشد.</div>';
        return;
      }
      $('weatherGrid').innerHTML = cities.map(function (c) {
        return weatherCardHtml(c, false);
      }).join('');
    }).catch(function () {
      $('weatherGrid').innerHTML = '<div class="empty">آب‌وهوا بارگذاری نشد.</div>';
    });
    maybeAutoLocationWeather();
  }
  function showMyWeather(lat, lon, label) {
    $('weatherMine').innerHTML = '<div class="empty">در حال دریافت آب‌وهوای منطقه‌ی شما…</div>';
    api('/api/miniapp/weather?lat=' + encodeURIComponent(lat) +
        '&lon=' + encodeURIComponent(lon) +
        '&name=' + encodeURIComponent(label || '')).then(function (r) {
      if (!r || !r.ok || !r.city) {
        $('weatherMine').innerHTML = '<div class="empty">آب‌وهوای این منطقه دریافت نشد.</div>';
        return;
      }
      $('weatherMine').innerHTML = '<div class="weather-mine">' +
        weatherCardHtml(r.city, true) + '</div>';
    }).catch(function () {
      $('weatherMine').innerHTML = '<div class="empty">آب‌وهوای این منطقه بارگذاری نشد.</div>';
    });
  }
  function requestLocationWeather(manual) {
    var note = $('weatherLocNote');
    // ۱) Telegram LocationManager (مینی‌اپ واقعی)
    try {
      var lm = tg && tg.LocationManager;
      if (lm) {
        var go = function () {
          lm.getLocation(function (loc) {
            if (loc && loc.latitude != null) {
              if (note) note.textContent = 'لوکیشن شما گرفته شد.';
              showMyWeather(loc.latitude, loc.longitude, 'منطقه‌ی شما');
            } else if (manual) {
              toast('دسترسی لوکیشن داده نشد');
              browserLocationWeather(manual);
            }
          });
        };
        if (lm.isInited) go(); else lm.init(go);
        return;
      }
    } catch (e) { /* به ژئولوکیشن مرورگر برو */ }
    browserLocationWeather(manual);
  }
  function browserLocationWeather(manual) {
    if (!navigator.geolocation) {
      if (manual) toast('این دستگاه لوکیشن ندارد');
      return;
    }
    navigator.geolocation.getCurrentPosition(function (pos) {
      var note = $('weatherLocNote');
      if (note) note.textContent = 'لوکیشن شما گرفته شد.';
      showMyWeather(pos.coords.latitude, pos.coords.longitude, 'منطقه‌ی شما');
    }, function () {
      if (manual) toast('دسترسی لوکیشن داده نشد — شهر را جستجو کنید');
    }, { timeout: 10000, maximumAge: 600000 });
  }
  function maybeAutoLocationWeather() {
    // اگر دسترسی لوکیشن از قبل فعال است، بدون پرسیدن دوباره آب‌وهوای
    // منطقه‌ی کاربر نشان داده شود (plan §31).
    if (state.weatherLocTried) return;
    state.weatherLocTried = true;
    try {
      var lm = tg && tg.LocationManager;
      if (lm && lm.isInited && lm.isLocationAvailable) {
        requestLocationWeather(false); return;
      }
    } catch (e) {}
    try {
      if (navigator.permissions && navigator.permissions.query) {
        navigator.permissions.query({ name: 'geolocation' }).then(function (st) {
          if (st.state === 'granted') browserLocationWeather(false);
        }).catch(function () {});
      }
    } catch (e) {}
  }
  $('btnWeatherLoc').addEventListener('click', function () {
    requestLocationWeather(true);
  });
  var weatherSearchTimer = null;
  $('weatherSearch').addEventListener('input', function () {
    var q = $('weatherSearch').value.trim();
    clearTimeout(weatherSearchTimer);
    if (q.length < 2) { $('weatherResults').innerHTML = ''; return; }
    weatherSearchTimer = setTimeout(function () {
      api('/api/miniapp/weather/search?q=' + encodeURIComponent(q)).then(function (r) {
        var list = (r && r.results) || [];
        if (!list.length) {
          $('weatherResults').innerHTML = '<div class="empty">شهری پیدا نشد.</div>';
          return;
        }
        $('weatherResults').innerHTML = list.map(function (c, i) {
          return '<div class="list-row" data-wcity="' + i + '"><div class="tx"><b>' +
            esc(c.name_fa || c.name) + '</b><span>' +
            esc([c.admin1, c.country].filter(Boolean).join('، ')) +
            '</span></div><span class="chev">‹</span></div>';
        }).join('');
        $$('#weatherResults [data-wcity]').forEach(function (el) {
          el.addEventListener('click', function () {
            var c = list[Number(el.dataset.wcity)];
            $('weatherResults').innerHTML = '';
            $('weatherSearch').value = c.name_fa || c.name;
            showMyWeather(c.lat, c.lon, c.name_fa || c.name);
          });
        });
      }).catch(function () {
        $('weatherResults').innerHTML = '<div class="empty">جستجوی شهر انجام نشد.</div>';
      });
    }, 450);
  });

  /* ---------- تست آی‌پی تمیز (§31) ---------- */
  function renderIpInfo(r) {
    if (!r || !r.ok) {
      $('ipTestBody').innerHTML = '<div class="empty">' +
        esc((r && r.verdict_fa) || 'اطلاعات آی‌پی دریافت نشد.') + '</div>';
      return;
    }
    state.ipInfo = r;
    var verdictCls = r.clean === true ? 'clean'
      : (r.clean === false ? 'dirty' : 'unknown');
    var kv = function (k, v) {
      return '<div class="kv"><span>' + k + '</span><b>' +
        esc(v == null || v === '' ? '—' : v) + '</b></div>';
    };
    $('ipTestBody').innerHTML =
      '<div class="ip-hero">' +
      (r.flag ? '<div class="ip-flag">' + esc(r.flag) + '</div>' : '') +
      '<div class="ip-addr">' + esc(r.ip || '—') + '</div>' +
      '<div><span class="ip-verdict ' + verdictCls + '">' +
      esc(r.verdict_fa || '') + '</span></div></div>' +
      kv('کشور', r.country) + kv('شهر', r.city) +
      kv('منطقه', r.region) + kv('زیپ‌کد', r.postal) +
      kv('آدرس', r.address) +
      kv('مختصات', (r.lat != null && r.lon != null)
        ? (r.lat + '، ' + r.lon) : null) +
      kv('منطقه‌ی زمانی', r.timezone) +
      kv('اینترنت (ISP)', r.isp) + kv('سازمان', r.org) +
      kv('ASN', r.asn) +
      kv('پروکسی/VPN', r.proxy == null ? 'نامشخص' : (r.proxy ? 'بله' : 'خیر')) +
      kv('دیتاسنتر', r.hosting == null ? 'نامشخص' : (r.hosting ? 'بله' : 'خیر')) +
      kv('موبایل', r.mobile == null ? 'نامشخص' : (r.mobile ? 'بله' : 'خیر')) +
      '<div class="row" style="margin-top:10px">' +
      '<button class="btn btn-dark btn-sm" type="button" id="btnCopyIp">کپی آی‌پی</button></div>';
    var cp = $('btnCopyIp');
    if (cp) cp.addEventListener('click', function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(r.ip || '').then(function () {
          toast('آی‌پی کپی شد');
        });
      }
    });
  }
  $('btnIpTest').addEventListener('click', function () {
    $('ipTestBody').innerHTML = '<div class="empty">در حال تست آی‌پی…</div>';
    api('/api/miniapp/ip-test').then(renderIpInfo).catch(function () {
      $('ipTestBody').innerHTML =
        '<div class="empty">تست آی‌پی انجام نشد — داخل تلگرام باز کنید.</div>';
    });
  });

  function renderAlerts() {
    var list = state.priceAlerts || [];
    if (!list.length) {
      $('alertsList').innerHTML = '<div class="empty">هشداری ثبت نشده است.</div>';
      return;
    }
    $('alertsList').innerHTML = list.map(function (a) {
      var done = !!a.triggered_at;
      return '<div class="list-row"><div class="grow"><b>' + esc(a.symbol) + '</b> ' +
        (a.direction === 'above' ? 'بالاتر رفت از' : 'پایین‌تر آمد از') +
        ' $' + fmtUsd(a.target_usd) +
        (done ? ' <span class="badge-ok">انجام شد ✓</span>' : ' <span class="badge-wait">در انتظار</span>') +
        '</div><button class="icon-btn" type="button" data-del-alert="' + a.id +
        '" title="حذف">✕</button></div>';
    }).join('');
    $$('#alertsList [data-del-alert]').forEach(function (b) {
      b.addEventListener('click', function () {
        api('/api/miniapp/price-alerts/delete',
            { method: 'POST', body: { id: Number(b.dataset.delAlert) } })
          .then(function (r) {
            state.priceAlerts = (r && r.alerts) || [];
            renderAlerts(); toast('هشدار حذف شد');
          })
          .catch(function () { toast('حذف هشدار انجام نشد'); });
      });
    });
  }
  function loadAlerts() {
    api('/api/miniapp/price-alerts').then(function (r) {
      state.priceAlerts = (r && r.alerts) || [];
      renderAlerts();
    }).catch(function () { /* هشدارها اختیاری‌اند */ });
  }
  $('btnAddAlert').addEventListener('click', function () {
    var sym = $('alertSymbol').value;
    var target = parseFloat($('alertTarget').value);
    if (!target || target <= 0) { toast('قیمت هدف را وارد کنید'); return; }
    api('/api/miniapp/price-alerts', {
      method: 'POST',
      body: { symbol: sym, target_usd: target, direction: $('alertDir').value }
    }).then(function (r) {
      state.priceAlerts = (r && r.alerts) || state.priceAlerts;
      renderAlerts();
      $('alertTarget').value = '';
      toast('هشدار قیمت ' + sym + ' ثبت شد 🔔');
    }).catch(function () { toast('ثبت هشدار انجام نشد'); });
  });

  function renderFavList() {
    var favs = state.favorites || [];
    if (!favs.length) {
      $('favList').innerHTML = '<div class="empty">هنوز ارزی را ستاره‌دار نکرده‌اید — در بازار روی ستاره‌ی هر ارز بزنید.</div>';
      return;
    }
    var bySym = {};
    state.marketItems.forEach(function (c) { bySym[c.symbol] = c; });
    $('favList').innerHTML = favs.map(function (sym) {
      var c = bySym[sym] || { symbol: sym, name: sym };
      return '<div class="fiat-row">' + coinVisual(c) +
        '<div><b>' + esc(sym) + '</b><div class="nm">' + esc(c.name || '') + '</div></div>' +
        '<div class="price">' + (c.price_usd != null
          ? '<div>$' + fmtUsd(c.price_usd) + '</div>' +
            (c.price_toman != null ? '<div class="toman">' + fa(c.price_toman) + ' تومان</div>' : '')
          : '<div class="nm">برای قیمت، بازار را باز کنید</div>') + '</div>' +
        '<button class="icon-btn fav-on" type="button" data-unfav="' + esc(sym) +
        '" title="حذف از علاقه‌مندی">★</button></div>';
    }).join('');
    $$('#favList [data-unfav]').forEach(function (b) {
      b.addEventListener('click', function () { toggleFavorite(b.dataset.unfav); });
    });
  }

  /* مبدل واحد */
  var CONV = {
    length: { m: ['متر', 1], km: ['کیلومتر', 1000], cm: ['سانتی‌متر', 0.01],
      mm: ['میلی‌متر', 0.001], mi: ['مایل', 1609.344], ft: ['فوت', 0.3048],
      inch: ['اینچ', 0.0254], yd: ['یارد', 0.9144] },
    weight: { kg: ['کیلوگرم', 1], g: ['گرم', 0.001], mg: ['میلی‌گرم', 0.000001],
      lb: ['پوند', 0.453592], oz: ['اونس', 0.0283495], t: ['تن', 1000] },
    volume: { l: ['لیتر', 1], ml: ['میلی‌لیتر', 0.001],
      gal: ['گالن', 3.78541], cup: ['لیوان', 0.236588] },
    temp: { c: ['سانتی‌گراد', 1], f: ['فارنهایت', 1], k: ['کلوین', 1] }
  };
  function convFillUnits() {
    var units = CONV[$('convCat').value] || {};
    var opts = Object.keys(units).map(function (k) {
      return '<option value="' + k + '">' + units[k][0] + '</option>';
    }).join('');
    $('convFrom').innerHTML = opts;
    $('convTo').innerHTML = opts;
    var keys = Object.keys(units);
    if (keys.length > 1) $('convTo').value = keys[1];
    convCalc();
  }
  function convCalc() {
    var cat = $('convCat').value;
    var from = $('convFrom').value, to = $('convTo').value;
    var val = parseFloat($('convInput').value);
    if (isNaN(val) || !from || !to) { $('convResult').textContent = '—'; return; }
    var out;
    if (cat === 'temp') {
      var celsius = from === 'c' ? val : from === 'f' ? (val - 32) * 5 / 9 : val - 273.15;
      out = to === 'c' ? celsius : to === 'f' ? celsius * 9 / 5 + 32 : celsius + 273.15;
    } else {
      out = val * CONV[cat][from][1] / CONV[cat][to][1];
    }
    var shown = Math.abs(out) >= 1000 ? fa(Math.round(out))
      : fa(Number(out.toFixed(4)));
    $('convResult').textContent = fa(val) + ' ' + CONV[cat][from][0] +
      ' = ' + shown + ' ' + CONV[cat][to][0];
  }
  function initConverter() {
    $('convCat').addEventListener('change', convFillUnits);
    $('convFrom').addEventListener('change', convCalc);
    $('convTo').addEventListener('change', convCalc);
    $('convInput').addEventListener('input', convCalc);
    convFillUnits();
  }

  /* ماشین‌حساب (بدون eval) + تاریخچه مثل آیفون.
     عملگر ضرب همیشه «×» نشان داده می‌شود، هرگز «*» یا «**»:
     نمایش عبارت جدا از نتیجه است («12 × 3») و زدن دوباره‌ی عملگر
     فقط عملگر را عوض می‌کند، چیزی به عبارت اضافه نمی‌کند. */
  var calc = { cur: '0', prev: null, op: null, fresh: true,
               lastOp: null, lastOperand: null, expr: '' };
  var calcHistory = [];
  try {
    calcHistory = JSON.parse(
      localStorage.getItem('cianet_calc_history') || '[]');
    if (!Array.isArray(calcHistory)) calcHistory = [];
  } catch (e) { calcHistory = []; }
  function calcFmt(v) {
    if (v === 'خطا' || v == null || v === '') return v || '0';
    var neg = String(v).charAt(0) === '-';
    var parts = String(v).replace('-', '').split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + parts.join('.');
  }
  function calcShow() {
    $('calcDisplay').textContent = calcFmt(calc.cur);
    var expr = calc.expr;
    if (!expr && calc.op && calc.prev != null) {
      expr = calcFmt(calc.prev) + ' ' + calc.op +
        (calc.fresh ? '' : ' ' + calcFmt(calc.cur));
    }
    $('calcExpr').textContent = expr || '';
  }
  function calcSaveHistory() {
    try {
      localStorage.setItem('cianet_calc_history',
        JSON.stringify(calcHistory.slice(0, 50)));
    } catch (e) {}
  }
  function renderCalcHistory() {
    var box = $('calcHistory');
    var clearBtn = $('btnCalcClearHistory');
    if (!box) return;
    if (!calcHistory.length) {
      box.innerHTML = '<div class="calc-history-empty">هنوز محاسبه‌ای نیست</div>';
      if (clearBtn) clearBtn.classList.add('hidden');
      return;
    }
    if (clearBtn) clearBtn.classList.remove('hidden');
    box.innerHTML = calcHistory.map(function (h, i) {
      return '<button class="calc-history-item" type="button" ' +
        'data-calc-history="' + i + '" title="استفاده از نتیجه">' +
        '<span class="calc-history-expr">' + esc(h.expr) + ' =</span>' +
        '<span class="calc-history-result">' + esc(calcFmt(h.result)) +
        '</span></button>';
    }).join('');
    $$('#calcHistory [data-calc-history]').forEach(function (b) {
      b.addEventListener('click', function () {
        var h = calcHistory[Number(b.dataset.calcHistory)];
        if (!h) return;
        calc = { cur: String(h.result), prev: null, op: null,
                 fresh: true, lastOp: null, lastOperand: null,
                 expr: h.expr + ' =' };
        calcShow();
      });
    });
  }
  function calcPushHistory(expr, result) {
    calcHistory.unshift({ expr: expr, result: String(result),
                          at: Date.now() });
    calcHistory = calcHistory.slice(0, 50);
    calcSaveHistory();
    renderCalcHistory();
  }
  function calcCompute(a, b, op) {
    if (op === '+') return a + b;
    if (op === '−') return a - b;
    if (op === '×') return a * b;
    if (op === '÷') return b === 0 ? NaN : a / b;
    return b;
  }
  function calcRound(r) { return Math.round(r * 1e10) / 1e10; }
  function calcEquals() {
    var a, b, op;
    if (calc.op && calc.prev != null) {
      a = calc.prev; b = parseFloat(calc.cur); op = calc.op;
    } else if (calc.lastOp && calc.lastOperand != null) {
      /* آیفون: زدن دوباره‌ی «=» آخرین عمل را تکرار می‌کند. */
      a = parseFloat(calc.cur); b = calc.lastOperand; op = calc.lastOp;
    } else { return; }
    var r = calcCompute(a, b, op);
    var expr = calcFmt(a) + ' ' + op + ' ' + calcFmt(b);
    if (isNaN(r) || !isFinite(r)) {
      calc.cur = 'خطا'; calc.expr = expr + ' =';
      calc.prev = null; calc.op = null; calc.fresh = true;
      calcShow(); return;
    }
    r = calcRound(r);
    calcPushHistory(expr, r);
    calc.expr = expr + ' =';
    calc.cur = String(r);
    calc.lastOp = op; calc.lastOperand = b;
    calc.prev = null; calc.op = null; calc.fresh = true;
    calcShow();
  }
  function calcKey(k) {
    /* هر ورودی ستاره‌ای (کیبورد/قدیمی) به «×» تبدیل می‌شود تا
       هیچ‌وقت «*» یا «**» روی نمایشگر نیاید. */
    if (k === '*' || k === 'x' || k === 'X') k = '×';
    if (k === '-') k = '−';
    if (k === '/') k = '÷';
    if (/^[0-9]$/.test(k)) {
      if (calc.cur === 'خطا') calc.cur = '0';
      calc.cur = (calc.fresh || calc.cur === '0') ? k : calc.cur + k;
      calc.fresh = false; calc.expr = '';
    } else if (k === '.') {
      if (calc.fresh || calc.cur === 'خطا') {
        calc.cur = '0.'; calc.fresh = false;
      } else if (calc.cur.indexOf('.') === -1) calc.cur += '.';
      calc.expr = '';
    } else if (k === 'C') {
      /* C فقط محاسبه‌ی جاری را پاک می‌کند؛ تاریخچه می‌ماند. */
      calc = { cur: '0', prev: null, op: null, fresh: true,
               lastOp: null, lastOperand: null, expr: '' };
    } else if (k === '⌫') {
      if (!calc.fresh && calc.cur !== 'خطا') {
        calc.cur = calc.cur.length > 1 ? calc.cur.slice(0, -1) : '0';
        if (calc.cur === '-') calc.cur = '0';
      }
    } else if (k === '±') {
      if (calc.cur !== 'خطا') {
        calc.cur = String(-parseFloat(calc.cur) || 0);
      }
    } else if (k === '%') {
      if (calc.cur !== 'خطا') {
        calc.cur = String(calcRound((parseFloat(calc.cur) || 0) / 100));
        calc.fresh = true;
      }
    } else if (k === '=') {
      calcEquals(); return;
    } else { /* عملگر: + − × ÷ — جایگزین می‌شود، تکرار نمی‌شود */
      if (calc.cur === 'خطا') return;
      if (calc.op && calc.prev != null && !calc.fresh) {
        var r2 = calcCompute(calc.prev, parseFloat(calc.cur), calc.op);
        if (isNaN(r2) || !isFinite(r2)) {
          calc.cur = 'خطا'; calc.prev = null; calc.op = null;
          calc.fresh = true; calcShow(); return;
        }
        calc.cur = String(calcRound(r2));
      }
      calc.prev = parseFloat(calc.cur);
      calc.op = k; calc.fresh = true; calc.expr = '';
    }
    calcShow();
  }
  function initCalculator() {
    var keys = ['C', '⌫', '%', '÷', '7', '8', '9', '×', '4', '5', '6', '−',
                '1', '2', '3', '+', '±', '0', '.', '='];
    $('calcGrid').innerHTML = keys.map(function (k) {
      var cls = 'calc-key' + (k === '=' ? ' calc-eq'
        : '÷×−+'.indexOf(k) !== -1 ? ' calc-op' : '');
      return '<button class="' + cls + '" type="button" data-calc="' + k + '">' + k + '</button>';
    }).join('');
    $$('#calcGrid [data-calc]').forEach(function (b) {
      b.addEventListener('click', function () { calcKey(b.dataset.calc); });
    });
    var histBtn = $('btnCalcHistory');
    if (histBtn) histBtn.addEventListener('click', function () {
      var box = $('calcHistory');
      var open = box.classList.toggle('hidden') === false;
      histBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    var clearBtn = $('btnCalcClearHistory');
    if (clearBtn) clearBtn.addEventListener('click', function () {
      calcHistory = []; calcSaveHistory(); renderCalcHistory();
    });
    renderCalcHistory();
    calcShow();
  }

  /* تقویم شمسی + رویدادها (Intl fa-IR — بدون کتابخانه) */
  var JALALI_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
    'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'];
  var calCursor = new Date();       /* هر تاریخی داخل ماه نمایش‌داده‌شده */
  var calSelected = null;           /* {jy, jm, jd} */
  function jalaliParts(date) {
    try {
      var parts = new Intl.DateTimeFormat('fa-IR-u-nu-latn', {
        year: 'numeric', month: 'numeric', day: 'numeric'
      }).formatToParts(date);
      var out = {};
      parts.forEach(function (p) { out[p.type] = parseInt(p.value, 10); });
      return { jy: out.year, jm: out.month, jd: out.day };
    } catch (e) { return null; }
  }
  function jalaliMonthStart(date) {
    var d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    var p = jalaliParts(d);
    if (!p) return null;
    d.setDate(d.getDate() - (p.jd - 1));
    return d;
  }
  function renderCalendar() {
    var start = jalaliMonthStart(calCursor);
    if (!start) { $('calGrid').innerHTML = '<div class="empty">تقویم در این دستگاه پشتیبانی نمی‌شود.</div>'; return; }
    var p0 = jalaliParts(start);
    $('calTitle').textContent = JALALI_MONTHS[p0.jm - 1] + ' ' + fa(p0.jy);
    var today = jalaliParts(new Date());
    var events = loadEvents();
    var eventDays = {};
    events.forEach(function (e) {
      if (e.jy === p0.jy && e.jm === p0.jm) eventDays[e.jd] = true;
    });
    var html = ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج'].map(function (d) {
      return '<div class="cal-dow">' + d + '</div>';
    }).join('');
    /* شنبه = ستون اول؛ getDay: یکشنبه=0 … شنبه=6 */
    var firstCol = (start.getDay() + 1) % 7;
    for (var i = 0; i < firstCol; i++) html += '<div class="cal-day empty-day"></div>';
    var d = new Date(start);
    while (true) {
      var p = jalaliParts(d);
      if (!p || p.jm !== p0.jm) break;
      var isToday = today && p.jy === today.jy && p.jm === today.jm && p.jd === today.jd;
      var isSel = calSelected && p.jy === calSelected.jy &&
        p.jm === calSelected.jm && p.jd === calSelected.jd;
      html += '<button class="cal-day' + (isToday ? ' today' : '') +
        (isSel ? ' selected' : '') + '" type="button" data-cal-day="' + p.jd + '">' +
        fa(p.jd) + (eventDays[p.jd] ? '<span class="cal-dot"></span>' : '') + '</button>';
      d.setDate(d.getDate() + 1);
    }
    $('calGrid').innerHTML = html;
    $$('#calGrid [data-cal-day]').forEach(function (b) {
      b.addEventListener('click', function () {
        calSelected = { jy: p0.jy, jm: p0.jm, jd: Number(b.dataset.calDay) };
        updateEventDayLabel();
        renderCalendar();
      });
    });
    updateEventDayLabel();
  }
  function updateEventDayLabel() {
    var sel = calSelected || jalaliParts(new Date());
    if (!sel) return;
    $('eventDayLabel').textContent = 'روز انتخاب‌شده: ' + fa(sel.jd) + ' ' +
      JALALI_MONTHS[sel.jm - 1] + ' ' + fa(sel.jy);
  }
  function loadEvents() {
    try { return JSON.parse(localStorage.getItem('cianet_events') || '[]'); }
    catch (e) { return []; }
  }
  function saveEvents(events) {
    try { localStorage.setItem('cianet_events', JSON.stringify(events)); } catch (e) {}
  }
  function renderEvents() {
    var events = loadEvents().slice().sort(function (a, b) {
      return (a.jy - b.jy) || (a.jm - b.jm) || (a.jd - b.jd);
    });
    if (!events.length) {
      $('eventsList').innerHTML = '<div class="empty">رویدادی ثبت نشده است.</div>';
      return;
    }
    $('eventsList').innerHTML = events.map(function (e) {
      return '<div class="list-row"><div class="grow"><b>' + esc(e.title) + '</b>' +
        '<div class="nm">' + fa(e.jd) + ' ' + JALALI_MONTHS[e.jm - 1] + ' ' + fa(e.jy) + '</div></div>' +
        '<button class="icon-btn" type="button" data-del-event="' + e.id +
        '" title="حذف">✕</button></div>';
    }).join('');
    $$('#eventsList [data-del-event]').forEach(function (b) {
      b.addEventListener('click', function () {
        saveEvents(loadEvents().filter(function (e) {
          return String(e.id) !== String(b.dataset.delEvent);
        }));
        renderEvents(); renderCalendar(); toast('رویداد حذف شد');
      });
    });
  }
  function initCalendar() {
    $('calPrev').addEventListener('click', function () {
      var start = jalaliMonthStart(calCursor);
      if (start) { start.setDate(start.getDate() - 1); calCursor = start; }
      renderCalendar();
    });
    $('calNext').addEventListener('click', function () {
      var start = jalaliMonthStart(calCursor);
      if (start) { start.setDate(start.getDate() + 32); calCursor = start; }
      renderCalendar();
    });
    $('btnAddEvent').addEventListener('click', function () {
      var title = $('eventTitle').value.trim();
      if (!title) { toast('عنوان رویداد را بنویسید'); return; }
      var sel = calSelected || jalaliParts(new Date());
      if (!sel) return;
      var events = loadEvents();
      events.push({ id: Date.now(), jy: sel.jy, jm: sel.jm, jd: sel.jd, title: title });
      saveEvents(events);
      $('eventTitle').value = '';
      renderEvents(); renderCalendar();
      toast('رویداد ثبت شد');
    });
    renderCalendar();
    renderEvents();
  }

  /* ---------- راهنما: راهنمای کامل ۶۹ قابلیت (پلن §21) ----------
     منبع حقیقت: cianet/help_text.py — همان فهرست در help_data.js هم
     جاسازی شده تا راهنما حتی وقتی بک‌اند/اینترنت در دسترس نیست هم
     کامل رندر شود؛ با بک‌اند، از GET /api/miniapp/help به‌روز می‌شود. */
  var HELP = [];
  var HELP_TOTAL = 0;
  function normalizeHelpItems(raw) {
    var items = (raw && raw.items) || raw || [];
    if (!Array.isArray(items)) return [];
    items = items.filter(function (f) { return f && f.key !== 'font_maker'; });
    return items.map(function (f) {
      return {
        cat: f.category || f.cat || '',
        title: f.title_fa || f.title || '',
        cmd: f.dot_command || f.cmd || '',
        ex: f.example || f.ex || '',
        desc: f.description || f.desc || f.ex || ''
      };
    }).filter(function (h) { return h.title || h.cmd; });
  }
  function loadHelpEmbedded() {
    var data = window.CIANET_HELP || null;
    if (data) {
      HELP = normalizeHelpItems(data);
      HELP_TOTAL = HELP.length;
      return HELP.length > 0;
    }
    return false;
  }
  function renderHelp(q) {
    q = (q || '').trim();
    var list = HELP.filter(function (h) {
      if (!q) return true;
      return (h.title + ' ' + h.desc + ' ' + h.cmd + ' ' + h.ex + ' ' + h.cat).indexOf(q) !== -1;
    });
    var countEl = $('helpCount');
    if (countEl) countEl.textContent = 'نمایش ' + fa(list.length) + ' از ' + fa(HELP_TOTAL || HELP.length) + ' قابلیت';
    if (!list.length) { $('helpList').innerHTML = '<div class="empty">موردی پیدا نشد.</div>'; return; }
    var cats = [], byCat = {};
    list.forEach(function (h) {
      var c = h.cat || 'دیگر';
      if (!byCat[c]) { byCat[c] = []; cats.push(c); }
      byCat[c].push(h);
    });
    $('helpList').innerHTML = cats.map(function (c) {
      return '<h2 style="margin:16px 0 8px">━━ ' + esc(c) + ' ━━</h2>' + byCat[c].map(function (h) {
        return '<div class="cmd-row" data-cmd="' + esc(h.cmd || h.title) + '">' +
          '<span class="muted small">' + esc(c) + '</span><br>' +
          '<b>' + esc(h.title) + '</b>' +
          (h.cmd ? '<br><code>' + esc(h.cmd) + '</code>' : '') +
          (h.ex ? '<div class="ex">مثال: ' + esc(h.ex) + '</div>' : '') +
          (h.desc ? '<div class="ex">' + esc(h.desc) + '</div>' : '') +
          '</div>';
      }).join('');
    }).join('');
    $$('#helpList .cmd-row').forEach(function (el) { el.addEventListener('click', function () { toast(el.dataset.cmd + ' — در سلف‌بات تایپ کنید'); }); });
  }
  function refreshHelpFromApi() {
    if (DEMO) return; // در حالت دمو، همان فهرست جاسازی‌شده کافی است
    api('/api/miniapp/help').then(function (r) {
      var items = normalizeHelpItems(r);
      if (items.length >= HELP.length && items.length > 0) {
        HELP = items; HELP_TOTAL = items.length;
        renderHelp($('helpSearch').value);
      }
    }).catch(function () { /* بک‌اند در دسترس نیست: فهرست جاسازی‌شده می‌ماند */ });
  }
  loadHelpEmbedded();
  renderHelp('');
  refreshHelpFromApi();
  $('helpSearch').addEventListener('input', function () { renderHelp($('helpSearch').value); });
  $('btnGoHelp').addEventListener('click', function () { showPage('help'); });

  /* ---------- استودیو تم ---------- */
  var DEFAULT_BTNS = [
    { id: 'chats', icon: 'chat', text: 'چت‌ها', color: '#ff4da6', visible: true },
    { id: 'wallet', icon: 'wallet', text: 'کیف پول', color: '#f5b301', visible: true },
    { id: 'orders', icon: 'receipt', text: 'سفارش‌ها', color: '#ff4d6d', visible: true },
    { id: 'market', icon: 'chart', text: 'بازار و قیمت', color: '#22c55e', visible: true },
    { id: 'help', icon: 'book', text: 'راهنما و دستورها', color: '#a855f7', visible: true },
    { id: 'support', icon: 'headset', text: 'پشتیبانی', color: '#eef0ff', visible: true }
  ];
  var EMOJI_ICON = { '': 'chat', '': 'wallet', '': 'receipt', '': 'chart', '': 'book', '': 'headset', '': 'bolt', '': 'users', '': 'star', '': 'book', '': 'globe', '': 'mic', '': 'download', '': 'bell', '⏰': 'clock', '': 'gift', '': 'users', '': 'clipboard', '': 'stats', '': 'users', '': 'star', '': 'tools', '': 'bolt', '': 'shield' };
  function migrateBtnIcon(b) {
    if (!b.icon) b.icon = EMOJI_ICON[b.emoji] || 'star';
    return b;
  }
  function loadThemeLocal() {
    try { var saved = JSON.parse(localStorage.getItem('cianet_theme') || 'null'); if (saved) { state.theme = saved; (state.theme.buttons || []).forEach(migrateBtnIcon); } } catch (e) {}
    if (!state.theme.buttons || !state.theme.buttons.length) state.theme = { preset: 'dark', buttons: JSON.parse(JSON.stringify(DEFAULT_BTNS)) };
    applyPreset(state.theme.preset, false);
  }
  function applyPreset(name, save) {
    state.theme.preset = name;
    document.body.classList.remove('theme-turquoise', 'theme-gold', 'theme-purple');
    if (name === 'turquoise') document.body.classList.add('theme-turquoise');
    if (name === 'gold') document.body.classList.add('theme-gold');
    if (name === 'purple') document.body.classList.add('theme-purple');
    $$('.preset').forEach(function (p) { p.classList.toggle('sel', p.dataset.theme === name); });
    if (save) localStorage.setItem('cianet_theme', JSON.stringify(state.theme));
  }
  $$('.preset').forEach(function (p) { p.addEventListener('click', function () { if (!state.isAdmin) { toast('فقط ادمین'); return; } applyPreset(p.dataset.theme, true); renderThemeEditor(); }); });
  function renderThemeEditor() {
    $('themeBtnList').innerHTML = state.theme.buttons.map(function (b, i) {
      migrateBtnIcon(b);
      var opts = Object.keys(ICON_LABELS).map(function (k) { return '<option value="' + k + '"' + (b.icon === k ? ' selected' : '') + '>' + ICON_LABELS[k] + '</option>'; }).join('');
      return '<div class="btn-row-item"><input type="checkbox" data-i="' + i + '" data-f="visible" ' + (b.visible ? 'checked' : '') + ' title="نمایش">' +
        '<select class="input" data-i="' + i + '" data-f="icon" title="آیکون">' + opts + '</select>' +
        '<input type="text" class="input" data-i="' + i + '" data-f="text" value="' + esc(b.text) + '" title="متن دکمه">' +
        '<input type="color" data-i="' + i + '" data-f="color" value="' + esc(b.color) + '" title="رنگ دکمه">' +
        '<button class="btn btn-blue btn-sm" type="button" data-edit="' + i + '">ویرایش</button>' +
        '<button class="btn btn-dark btn-sm" type="button" data-up="' + i + '">↑</button>' +
        '<button class="btn btn-dark btn-sm" type="button" data-down="' + i + '">↓</button>' +
        '<button class="btn btn-red btn-sm" type="button" data-del="' + i + '"></button></div>';
    }).join('');
    $('themePreview').innerHTML = state.theme.buttons.filter(function (b) { return b.visible; }).map(function (b) {
      migrateBtnIcon(b);
      return '<button class="menu-btn" type="button"><span class="ic-tile" style="color:' + esc(b.color) + '">' + iconSvg(b.icon) + '</span>' + esc(b.text) + '</button>';
    }).join('') || '<div class="empty">همه دکمه‌ها مخفی شده‌اند.</div>';
    $$('#themeBtnList input').forEach(function (inp) {
      inp.addEventListener('change', function () {
        var b = state.theme.buttons[Number(inp.dataset.i)];
        if (inp.dataset.f === 'visible') b.visible = inp.checked;
        else b[inp.dataset.f] = inp.value;
        localStorage.setItem('cianet_theme', JSON.stringify(state.theme));
        renderThemeEditor();
      });
    });
    $$('#themeBtnList [data-edit]').forEach(function (btn) { btn.addEventListener('click', function () { openBtnEditor(Number(btn.dataset.edit)); }); });
    $$('#themeBtnList [data-up]').forEach(function (btn) { btn.addEventListener('click', function () { moveBtn(Number(btn.dataset.up), -1); }); });
    $$('#themeBtnList [data-down]').forEach(function (btn) { btn.addEventListener('click', function () { moveBtn(Number(btn.dataset.down), 1); }); });
    $$('#themeBtnList [data-del]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var i = Number(btn.dataset.del);
        askConfirm('حذف دکمه؟', 'دکمه «' + state.theme.buttons[i].text + '» حذف می‌شود.', function () {
          state.theme.buttons.splice(i, 1); localStorage.setItem('cianet_theme', JSON.stringify(state.theme)); renderThemeEditor();
        });
      });
    });
  }

  /* ---------- ویرایشگر دکمه — شیت پایین صفحه ---------- */
  var BE_COLORS = { plain: '#c9c6e0', blue: '#2f7bff', green: '#22c55e', red: '#ff4d6d' };
  var BE_TONE = { plain: 'plain', blue: 'blue', green: 'green', red: 'red' };
  var beIndex = -1, beTone = 'plain', beIcon = 'star';
  function beColorOf(b) {
    if (b.tone && BE_COLORS[b.tone]) return BE_COLORS[b.tone];
    return b.color || '#ff4da6';
  }
  function beToneOf(b) {
    if (b.tone && BE_COLORS[b.tone]) return b.tone;
    var c = (b.color || '').toLowerCase();
    if (c === '#2f7bff') return 'blue';
    if (c === '#22c55e') return 'green';
    if (c === '#ff4d6d') return 'red';
    return 'plain';
  }
  function renderBePreview() {
    var txt = $('beText').value.trim() || 'دکمه';
    $('bePreview').innerHTML = '<button class="menu-btn" type="button"><span class="ic-tile" style="color:' + esc(beColorOf({ tone: beTone, color: BE_COLORS[beTone] })) + '">' + iconSvg(beIcon) + '</span>' + esc(txt) + '</button>';
    $$('#beColors .color-pick').forEach(function (b) { b.classList.toggle('sel', b.dataset.beColor === beTone); });
    $$('#beIcons .ic-tile').forEach(function (t) { t.classList.toggle('sel', t.dataset.beIcon === beIcon); });
  }
  function openBtnEditor(i) {
    if (!state.isAdmin) { toast('فقط ادمین می‌تواند رنگ دکمه‌ها را تغییر دهد'); return; }
    var b = state.theme.buttons[i]; if (!b) return;
    migrateBtnIcon(b);
    beIndex = i; beTone = beToneOf(b); beIcon = b.icon || 'star';
    $('beText').value = b.text || '';
    var grid = $('beIcons');
    grid.innerHTML = Object.keys(ICONS).map(function (k) {
      return '<span class="ic-tile" data-be-icon="' + k + '" title="' + esc(ICON_LABELS[k] || k) + '">' + ICONS[k] + '</span>';
    }).join('');
    $$('#beIcons .ic-tile').forEach(function (t) {
      t.addEventListener('click', function () { beIcon = t.dataset.beIcon; renderBePreview(); });
    });
    $$('#beColors .color-pick').forEach(function (b2) {
      b2.addEventListener('click', function () { beTone = b2.dataset.beColor; renderBePreview(); });
    });
    renderBePreview();
    $('btnEditorSheet').classList.remove('hidden');
  }
  function closeBtnEditor() { $('btnEditorSheet').classList.add('hidden'); beIndex = -1; }
  $('beText').addEventListener('input', renderBePreview);
  $('beLikeTheme').addEventListener('click', function () {
    if (beIndex < 0) return;
    var b = state.theme.buttons[beIndex];
    var def = null;
    DEFAULT_BTNS.forEach(function (d) { if (d.id === b.id) def = d; });
    beTone = 'plain'; beIcon = def ? def.icon : 'star';
    $('beText').value = def ? def.text : b.text;
    renderBePreview();
    toast('مثل تم شد');
  });
  $('beDone').addEventListener('click', function () {
    if (!state.isAdmin) { toast('فقط ادمین'); closeBtnEditor(); return; }
    if (beIndex < 0) { closeBtnEditor(); return; }
    var b = state.theme.buttons[beIndex];
    b.text = $('beText').value.trim() || b.text;
    b.icon = beIcon; b.tone = beTone; b.color = BE_COLORS[beTone];
    localStorage.setItem('cianet_theme', JSON.stringify(state.theme));
    renderThemeEditor();
    // ذخیره در سرور (تم مینی‌اپ) + اگر ادمین است، تم دکمه‌های ربات هم
    api('/api/miniapp/theme', { method: 'POST', body: state.theme }).catch(function () {});
    if (state.isAdmin) {
      api('/api/miniapp/theme/bot', { method: 'POST', body: { buttons: state.theme.buttons } }).catch(function () {});
    }
    closeBtnEditor();
    toast('دکمه ذخیره شد');
  });
  $('btnEditorSheet').addEventListener('click', function (e) { if (e.target === $('btnEditorSheet')) closeBtnEditor(); });
  function moveBtn(i, d) {
    var j = i + d; if (j < 0 || j >= state.theme.buttons.length) return;
    var t = state.theme.buttons[i]; state.theme.buttons[i] = state.theme.buttons[j]; state.theme.buttons[j] = t;
    localStorage.setItem('cianet_theme', JSON.stringify(state.theme)); renderThemeEditor();
  }
  $('btnAddThemeBtn').addEventListener('click', function () {
    if (!state.isAdmin) { toast('فقط ادمین'); return; }
    state.theme.buttons.push({ id: 'custom' + Date.now(), icon: 'star', text: 'دکمه جدید', color: '#ff4da6', visible: true });
    renderThemeEditor();
  });
  $('btnSaveTheme').addEventListener('click', function () {
    if (!state.isAdmin) { toast('فقط ادمین'); return; }
    askConfirm('ذخیره تم؟', 'تم جدید برای همه کاربران مینی‌اپ اعمال می‌شود.', function () {
      api('/api/miniapp/theme', { method: 'POST', body: state.theme })
        .then(function () { toast('تم ذخیره شد '); })
        .catch(function () { localStorage.setItem('cianet_theme', JSON.stringify(state.theme)); toast('تم به‌صورت محلی ذخیره شد — بک‌اند هنوز این مسیر را ندارد'); });
    });
  });
  $('btnResetTheme').addEventListener('click', function () {
    if (!state.isAdmin) { toast('فقط ادمین'); return; }
    askConfirm('بازنشانی تم؟', 'تم به حالت پیش‌فرض شیشه‌ای تیره برمی‌گردد.', function () {
      state.theme = { preset: 'dark', buttons: JSON.parse(JSON.stringify(DEFAULT_BTNS)) };
      localStorage.setItem('cianet_theme', JSON.stringify(state.theme));
      applyPreset('dark', false); renderThemeEditor(); toast('تم بازنشانی شد');
    });
  });
  $('btnGoTheme').addEventListener('click', function () { showPage('theme'); });
  if ($('btnAdminTheme')) $('btnAdminTheme').addEventListener('click', function () { showPage('theme'); });
  if ($('btnAdminBroadcast')) $('btnAdminBroadcast').addEventListener('click', function () {
    var txt = $('adminBroadcastText').value.trim();
    if (!txt) { toast('متن پیام همگانی را بنویس'); return; }
    askConfirm('ارسال پیام همگانی؟', 'به همه کاربران ثبت‌شده فرستاده می‌شود.', function () {
      api('/api/miniapp/admin/broadcast', { method: 'POST', body: { text: txt } })
        .then(function () { toast('در صف ارسال ربات قرار گرفت'); $('adminBroadcastText').value = ''; loadAdminParity(); })
        .catch(function (e) { toast(e.message || 'ارسال نشد'); });
    });
  });
  loadThemeLocal(); renderThemeEditor();



  /* ---------- زنگوله اعلان‌ها + کد ردیم (𝒗₁.₁) ---------- */
  function redeemChipHtml(c) {
    return '<div class="redeem-code-chip" data-redeem-code="' + esc(c.code) + '">' +
      '<div><code dir="ltr">' + esc(c.code) + '</code><div class="muted small">' +
      esc(c.title || c.plan || 'اشتراک هدیه') + ' · ' + fa(c.duration_days) + ' روز' +
      (c.remaining != null ? ' · ' + fa(c.remaining) + ' ظرفیت مانده' : '') +
      (c.expires_at ? ' · تا ' + esc(String(c.expires_at).slice(0, 10)) : '') +
      '</div></div><button class="btn btn-green btn-sm" type="button">فعال کردن</button></div>';
  }
  function bindRedeemChips(scope) {
    $$((scope || '') + ' [data-redeem-code]').forEach(function (el) {
      el.addEventListener('click', function () { doRedeem(el.dataset.redeemCode); });
    });
  }
  function doRedeem(code) {
    code = (code || '').trim();
    if (!code) { toast('کد هدیه را وارد کن'); return; }
    if (DEMO) { toast('در حالت دمو کد فعال نمی‌شود — داخل تلگرام باز کنید'); return; }
    askConfirm('فعال کردن کد هدیه؟', 'کد «' + code + '» روی اشتراک شما فعال می‌شود.', function () {
      api('/api/miniapp/redeem', { method: 'POST', body: { code: code } }).then(function (r) {
        toast(r.message || 'اشتراک فعال شد 🎉');
        if ($('redeemInput')) $('redeemInput').value = '';
        if ($('notifRedeemInput')) $('notifRedeemInput').value = '';
        loadRedeem(); refreshBell(); loadMe();
      }).catch(function (e) { toast(e.message || 'کد معتبر نیست'); });
    });
  }
  function loadRedeem() {
    if (!$('redeemAvailable')) return;
    if (DEMO) { $('redeemAvailable').innerHTML = '<div class="empty">در حالت دمو کد هدیه نمایش داده نمی‌شود.</div>'; return; }
    api('/api/miniapp/redeem').then(function (r) {
      var codes = r.codes || r.available || [];
      $('redeemAvailable').innerHTML = codes.length
        ? codes.map(redeemChipHtml).join('')
        : '<div class="empty">الان کد هدیه فعالی نیست؛ هر وقت ادمین کد بسازد، در زنگوله‌ی بالا می‌بینی.</div>';
      bindRedeemChips('#redeemAvailable');
      var hist = r.history || [];
      $('redeemHistory').innerHTML = hist.length
        ? '<h3>کدهای استفاده‌شده من</h3>' + hist.map(function (h) {
            return '<div class="kv"><span dir="ltr">' + esc(h.code) + '</span><b>' +
              esc(h.plan || '') + ' · ' + fa(h.duration_days) + ' روز</b></div>';
          }).join('')
        : '';
    }).catch(function () { $('redeemAvailable').innerHTML = '<div class="empty">کدهای هدیه بارگذاری نشدند.</div>'; });
  }
  function refreshBell() {
    if (DEMO || !$('bellBadge')) return;
    api('/api/miniapp/notifications').then(function (r) {
      var n = r.unread || 0;
      $('bellBadge').textContent = fa(n);
      $('bellBadge').classList.toggle('hidden', !n);
    }).catch(function () {});
  }
  function loadNotifications() {
    if (DEMO) {
      $('notifCodes').innerHTML = '<div class="empty">در حالت دمو اعلان‌ها نمایش داده نمی‌شوند.</div>';
      $('notifList').innerHTML = '<div class="empty">اعلان تازه‌ای نیست.</div>';
      return;
    }
    api('/api/miniapp/notifications').then(function (r) {
      var codes = r.redeem_codes || r.codes || [];
      $('notifCodes').innerHTML = codes.length
        ? codes.map(redeemChipHtml).join('')
        : '<div class="empty">الان کد هدیه فعالی نیست.</div>';
      bindRedeemChips('#notifCodes');
      var items = (r.items || []).filter(function (it) { return it.kind !== 'redeem'; });
      $('notifList').innerHTML = items.length ? items.map(function (it) {
        return '<div class="list-row"><div class="tx"><b>' + esc(it.title || 'اعلان') +
          '</b><span>' + esc(it.text || '') + '</span></div></div>';
      }).join('') : '<div class="empty">اعلان تازه‌ای نیست.</div>';
      api('/api/miniapp/notifications/seen', { method: 'POST', body: {} })
        .then(function () { refreshBell(); }).catch(function () {});
    }).catch(function () { $('notifCodes').innerHTML = '<div class="empty">اعلان‌ها بارگذاری نشدند.</div>'; });
  }
  if ($('btnBell')) $('btnBell').addEventListener('click', function () { showPage('notifications'); });
  if ($('btnRedeem')) $('btnRedeem').addEventListener('click', function () { doRedeem($('redeemInput').value); });
  if ($('btnNotifRedeem')) $('btnNotifRedeem').addEventListener('click', function () { doRedeem($('notifRedeemInput').value); });
  setTimeout(refreshBell, 1200);
  setInterval(refreshBell, 60000);

  /* ---------- ادمین: مدیریت کدهای ردیم ---------- */
  function loadAdminRedeem() {
    if (!state.isAdmin || !$('adminRedeemList')) return;
    api('/api/miniapp/admin/redeem').then(function (r) {
      var codes = r.codes || [], st = r.stats || {};
      $('adminRedeemList').innerHTML =
        '<div class="muted small" style="margin-bottom:8px">' + fa(st.codes || 0) +
        ' کد · ' + fa(st.active_codes || 0) + ' فعال · ' +
        fa(st.total_redemptions || 0) + ' بار استفاده‌شده</div>' +
        (codes.length ? codes.map(function (c) {
          return '<div class="card" style="margin:8px 0"><div class="row between">' +
            '<code dir="ltr" style="font-weight:800">' + esc(c.code) + '</code>' +
            '<span class="badge-sub' + (c.is_active && !c.expired ? '' : ' expired') + '">' +
            (c.expired ? 'منقضی' : (c.is_active ? 'فعال' : 'غیرفعال')) + '</span></div>' +
            '<div class="muted small">' + esc(c.title || c.plan || '') + ' · ' +
            fa(c.duration_days) + ' روز · استفاده ' + fa(c.used_count) + '/' + fa(c.max_uses) +
            ' · سقف هر کاربر ' + fa(c.per_user_limit) +
            (c.expires_at ? ' · تا ' + esc(String(c.expires_at).slice(0, 10)) : ' · بدون انقضا') +
            ' · زنگوله: ' + (c.show_in_bell ? 'روشن 🔔' : 'خاموش 🔕') + '</div>' +
            '<div class="row" style="margin-top:8px;flex-wrap:wrap">' +
            '<button class="btn btn-dark btn-sm" type="button" data-rd-toggle="' + c.id + '">' +
            (c.is_active ? 'غیرفعال کردن' : 'فعال کردن') + '</button>' +
            '<button class="btn btn-dark btn-sm" type="button" data-rd-bell="' + c.id + '">' +
            (c.show_in_bell ? 'پنهان از زنگوله' : 'نمایش در زنگوله') + '</button>' +
            '<button class="btn btn-blue btn-sm" type="button" data-rd-announce="' + c.id + '">ارسال از ربات</button>' +
            '<button class="btn btn-red btn-sm" type="button" data-rd-delete="' + c.id + '">حذف</button>' +
            '</div></div>';
        }).join('') : '<div class="empty">هنوز کد ردیمی ساخته نشده.</div>');
      function rdAct(attr, path, okMsg, confirmTitle) {
        $$('#adminRedeemList [' + attr + ']').forEach(function (b) {
          b.addEventListener('click', function () {
            var id = b.getAttribute(attr);
            var go = function () {
              api('/api/miniapp/admin/redeem/' + id + path, { method: 'POST', body: {} })
                .then(function () { toast(okMsg); loadAdminRedeem(); refreshBell(); })
                .catch(function (e) { toast(e.message || 'انجام نشد'); });
            };
            if (confirmTitle) askConfirm(confirmTitle, 'مطمئنی؟', go); else go();
          });
        });
      }
      rdAct('data-rd-toggle', '/toggle', 'وضعیت کد عوض شد');
      rdAct('data-rd-bell', '/bell', 'نمایش زنگوله عوض شد');
      rdAct('data-rd-announce', '/announce', 'کد از ربات برای همه ارسال شد', 'ارسال کد از ربات؟');
      rdAct('data-rd-delete', '/delete', 'کد حذف شد', 'حذف کد ردیم؟');
    }).catch(function () { $('adminRedeemList').innerHTML = '<div class="empty">کدهای ردیم بارگذاری نشدند.</div>'; });
  }
  if ($('btnAdminRedeemCreate')) $('btnAdminRedeemCreate').addEventListener('click', function () {
    if (!state.isAdmin) { toast('فقط ادمین'); return; }
    var days = Number($('rdDays').value), maxUses = Number($('rdMaxUses').value);
    if (!days || !maxUses) { toast('روز اشتراک و سقف استفاده را وارد کن'); return; }
    var body = {
      title: $('rdTitle').value.trim(), plan: $('rdPlan').value.trim(),
      duration_days: days, max_uses: maxUses,
      per_user_limit: Number($('rdPerUser').value) || 1,
      expires_in_days: Number($('rdExpiry').value) || 0,
      code: $('rdCustom').value.trim(),
      announce_text: $('rdAnnounce').value.trim(),
      show_in_bell: $('rdBell').checked, send_to_bot: $('rdSendBot').checked
    };
    api('/api/miniapp/admin/redeem', { method: 'POST', body: body }).then(function (r) {
      toast('کد ردیم ساخته شد: ' + ((r.code || {}).code || ''));
      $('rdCustom').value = ''; loadAdminRedeem(); refreshBell();
    }).catch(function (e) { toast(e.message || 'ساخت کد نشد'); });
  });

  /* ---------- تیکت‌ها ---------- */
  var tkCurrent = null;
  var tkPhotoData = null, tkReplyPhotoData = null;
  function readTicketPhoto(input, nameEl, previewEl, setter) {
    var f = input.files && input.files[0];
    if (!f) { setter(null); return; }
    if (f.size > 8 * 1024 * 1024) { toast('عکس باید زیر ۸ مگابایت باشد'); input.value = ''; return; }
    var rd = new FileReader();
    rd.onload = function () {
      setter({ data: rd.result, name: f.name });
      if (nameEl) nameEl.textContent = f.name;
      if (previewEl) previewEl.innerHTML = '<img src="' + rd.result + '" alt="پیش‌نمایش عکس تیکت">';
    };
    rd.readAsDataURL(f);
  }
  if ($('tkPhoto')) $('tkPhoto').addEventListener('change', function () {
    readTicketPhoto($('tkPhoto'), $('tkPhotoName'), $('tkPhotoPreview'),
      function (v) { tkPhotoData = v; });
  });
  if ($('tkReplyPhoto')) $('tkReplyPhoto').addEventListener('change', function () {
    readTicketPhoto($('tkReplyPhoto'), $('tkReplyPhotoName'), $('tkReplyPhotoPreview'),
      function (v) { tkReplyPhotoData = v; });
  });
  function loadTicketPhotos(ticketId) {
    $$('#tkThread img[data-tk-photo]').forEach(function (img) {
      fetch('/api/miniapp/tickets/' + ticketId + '/photo/' + img.dataset.tkPhoto,
            { headers: { 'X-Telegram-Init-Data': INIT_DATA || '' } })
        .then(function (r) { return r.ok ? r.blob() : null; })
        .then(function (b) { if (b) img.src = URL.createObjectURL(b); })
        .catch(function () {});
    });
  }
  function tkTab(name) {
    $$('#ticketTabs button').forEach(function (b) { b.classList.toggle('active', b.dataset.ttab === name); });
    if (name === 'messages') {
      if (!tkCurrent) { toast('اول یک تیکت را از لیست انتخاب کنید'); tkTab('list'); return; }
      $('ticketListView').classList.add('hidden'); $('ticketThreadView').classList.remove('hidden');
    } else {
      $('ticketListView').classList.remove('hidden'); $('ticketThreadView').classList.add('hidden');
    }
  }
  function loadTickets() {
    if (DEMO) { $('ticketList').innerHTML = '<div class="empty">در حالت دمو تیکت‌ها نمایش داده نمی‌شوند — داخل تلگرام باز کنید.</div>'; return; }
    api('/api/miniapp/tickets').then(function (r) {
      var list = (r && (r.tickets || r.items)) || [];
      if (!list.length) { $('ticketList').innerHTML = '<div class="empty">هنوز تیکتی ثبت نکرده‌اید.<br>از فرم بالا تیکت جدید بفرستید؛ پاسخ پشتیبانی همین‌جا می‌آید.</div>'; return; }
      $('ticketList').innerHTML = list.map(function (t) {
        return '<div class="list-row" data-ticket="' + t.id + '"><span class="ic-tile sm ic-pink">' + (ICONS.ticket || '') + '</span><div class="tx"><b>' + esc(t.title || ('تیکت #' + t.id)) + '</b><span>' + esc(t.status === 'open' ? 'باز' : 'بسته') + (t.last ? ' · ' + esc(t.last) : '') + '</span></div><span class="chev">‹</span></div>';
      }).join('');
      $$('#ticketList .list-row').forEach(function (el) { el.addEventListener('click', function () { openTicket(Number(el.dataset.ticket)); }); });
    }).catch(function () { $('ticketList').innerHTML = '<div class="empty">تیکت‌ها بارگذاری نشدند.</div>'; });
  }
  function openTicket(id) {
    api('/api/miniapp/tickets/' + id).then(function (r) {
      var t = r.ticket || {}; var msgs = r.messages || [];
      tkCurrent = id;
      $('tkThreadTitle').textContent = (t.unit || t.title || ('تیکت #' + id)) + (t.status === 'closed' ? ' (بسته)' : '');
      $('tkThread').innerHTML = msgs.length ? msgs.map(function (m) {
        var mine = state.isAdmin ? (m.sender_role === 'admin') : (m.sender_role === 'user');
        var who = m.sender_role === 'admin' ? 'پشتیبانی' : (m.sender_role === 'user' ? 'شما' : 'سیستم');
        var photo = m.has_photo ? '<img class="ticket-photo" data-tk-photo="' + m.id + '" alt="عکس تیکت">' : '';
        return '<div class="msg' + (mine ? ' me' : '') + '"><div class="who">' + who + '</div>' + photo + esc(m.text || '') + '</div>';
      }).join('') : '<div class="empty">هنوز پیامی در این تیکت نیست.</div>';
      $('btnTkClose').classList.toggle('hidden', !(state.isAdmin && t.status === 'open'));
      $('btnTkReply').disabled = (t.status === 'closed');
      loadTicketPhotos(id);
      tkTab('messages');
    }).catch(function () { toast('تیکت باز نشد'); });
  }
  function sendTicket() {
    var subj = $('tkSubject').value.trim(), msg = $('tkMessage').value.trim();
    if (!subj || (!msg && !tkPhotoData)) { toast('موضوع و پیام یا عکس تیکت را بفرستید'); return; }
    if (DEMO) { toast('در حالت دمو تیکت فرستاده نمی‌شود — داخل تلگرام باز کنید'); return; }
    api('/api/miniapp/tickets', { method: 'POST', body: { subject: subj, message: msg,
      photo_base64: tkPhotoData ? tkPhotoData.data : '', photo_name: tkPhotoData ? tkPhotoData.name : '' } }).then(function (r) {
      $('tkSubject').value = ''; $('tkMessage').value = '';
      tkPhotoData = null; if ($('tkPhoto')) $('tkPhoto').value = '';
      if ($('tkPhotoName')) $('tkPhotoName').textContent = '';
      if ($('tkPhotoPreview')) $('tkPhotoPreview').innerHTML = '';
      toast('تیکت فرستاده شد' + (r && r.id ? ' — تیکت #' + r.id : ''));
      loadTickets();
    }).catch(function () { toast('ارسال تیکت نشد — دوباره تلاش کنید'); });
  }
  function replyTicket() {
    var txt = $('tkReply').value.trim();
    if ((!txt && !tkReplyPhotoData) || !tkCurrent) return;
    api('/api/miniapp/tickets/' + tkCurrent + '/reply', { method: 'POST', body: { text: txt,
      photo_base64: tkReplyPhotoData ? tkReplyPhotoData.data : '',
      photo_name: tkReplyPhotoData ? tkReplyPhotoData.name : '' } }).then(function () {
      $('tkReply').value = ''; tkReplyPhotoData = null;
      if ($('tkReplyPhoto')) $('tkReplyPhoto').value = '';
      if ($('tkReplyPhotoName')) $('tkReplyPhotoName').textContent = '';
      if ($('tkReplyPhotoPreview')) $('tkReplyPhotoPreview').innerHTML = '';
      openTicket(tkCurrent); loadTickets();
    }).catch(function () { toast('ارسال پاسخ نشد'); });
  }
  function closeTicket() {
    if (!tkCurrent) return;
    askConfirm('بستن تیکت؟', 'تیکت #' + tkCurrent + ' بسته می‌شود.', function () {
      api('/api/miniapp/tickets/' + tkCurrent + '/close', { method: 'POST', body: {} }).then(function () { toast('تیکت بسته شد'); openTicket(tkCurrent); loadTickets(); }).catch(function () { toast('بستن تیکت نشد'); });
    });
  }
  $$('#ticketTabs button').forEach(function (b) { b.addEventListener('click', function () { tkTab(b.dataset.ttab); }); });
  $('btnTkSend').addEventListener('click', sendTicket);
  $('btnTkReply').addEventListener('click', replyTicket);
  $('btnTkBack').addEventListener('click', function () { tkCurrent = null; tkTab('list'); });
  $('btnTkClose').addEventListener('click', closeTicket);
  $('tkHelpLink').addEventListener('click', function (e) { e.preventDefault(); showPage('help'); });

  /* ---------- پنل ادمین: کاربران ثبت‌شده ---------- */
  var adminUsersCache = [];
  function renderAdminUsers(q) {
    q = (q || '').trim();
    var list = adminUsersCache.filter(function (u) {
      if (!q) return true;
      return ((u.first_name || '') + ' ' + (u.last_name || '') + ' ' + (u.username || '') + ' ' + String(u.user_id)).indexOf(q) !== -1;
    });
    var cnt = $('adminUsersCount');
    if (cnt) cnt.textContent = 'نمایش ' + fa(list.length) + ' از ' + fa(adminUsersCache.length) + ' کاربر';
    if (!list.length) { $('adminUsers').innerHTML = '<div class="empty">کاربری پیدا نشد.</div>'; return; }
    $('adminUsers').innerHTML = list.map(function (u) {
      var name = ((u.first_name || '') + ' ' + (u.last_name || '')).trim() || 'کاربر';
      var av = u.photo_url
        ? '<img src="' + esc(u.photo_url) + '" alt="عکس پروفایل" style="width:48px;height:48px;border-radius:50%;object-fit:cover">'
        : '<span class="avatar-fallback" style="width:48px;height:48px;display:grid;place-items:center;font-size:20px">' + esc(name.charAt(0) || '؟') + '</span>';
      // شماره فقط وقتی تلگرام خودش داده باشد؛ وگرنه «مخفی» — شماره‌ی مخفی هرگز گرفته نمی‌شود.
      var phone = u.phone ? esc(u.phone) : '<span class="muted">مخفی</span>';
      return '<div class="card user-card">' +
        '<div class="row"><div style="flex:none">' + av + '</div><div style="min-width:0;flex:1"><b style="font-size:15px">' + esc(name) + '</b>' +
        (u.is_premium ? ' <span class="badge-sub">پرمیوم</span>' : '') +
        '<div class="muted small" style="direction:ltr;text-align:right">' + (u.username ? '@' + esc(u.username) : '—') + '</div></div>' +
        '<span class="badge-sub' + (u.subscription === 'فعال' ? '' : ' expired') + '">' + esc(u.subscription || '—') + '</span></div>' +
        '<div class="kv"><span>آیدی عددی</span><span><b>' + esc(u.user_id) + '</b> <button class="copy-btn" type="button" data-copyid="' + esc(u.user_id) + '">کپی</button></span></div>' +
        '<div class="kv"><span>بیو</span><b style="font-weight:500">' + esc(u.bio || '—') + '</b></div>' +
        '<div class="kv"><span>موجودی کیف پول</span><b>' + fa(u.wallet_balance || 0) + '</b></div>' +
        '<div class="kv"><span>شماره</span><b style="direction:ltr">' + phone + '</b></div>' +
        '<button class="btn btn-blue btn-sm" type="button" data-manage-user="' + esc(u.user_id) + '">مدیریت کاربر</button>' +
        '</div>';
    }).join('');
    $$('#adminUsers [data-manage-user]').forEach(function (b) {
      b.addEventListener('click', function () { loadAdminUserDetail(Number(b.dataset.manageUser)); });
    });
    $$('#adminUsers [data-copyid]').forEach(function (b) {
      b.addEventListener('click', function () {
        if (navigator.clipboard) navigator.clipboard.writeText(b.dataset.copyid).then(function () { toast('کپی شد'); });
      });
    });
  }


  /* ---------- ادمین: مدیریت کامل (برابری با پنل ربات) ---------- */
  function loadAdminUserDetail(uid) {
    api('/api/miniapp/admin/users/' + uid).then(function (r) {
      var sub = r.subscription;
      $('adminUserDetail').innerHTML =
        '<div class="kv"><span>کاربر</span><b>' + esc(uid) + ' · ' + esc(r.role || '') + (r.blocked ? ' · ⛔ بلاک' : '') + '</b></div>' +
        '<div class="kv"><span>اشتراک</span><b>' + (sub ? esc(sub.plan) + ' تا ' + esc(sub.expires_at) : 'ندارد') + '</b></div>' +
        '<div class="kv"><span>موجودی کیف پول</span><b>' + fa(r.wallet_balance || 0) + ' تومان</b></div>' +
        '<div class="row"><div class="field" style="flex:1"><label>روز اشتراک</label><input class="input ltr" dir="ltr" type="number" id="auDays" value="30"></div>' +
        '<div class="field" style="flex:1"><label>مبلغ کیف پول (تومان)</label><input class="input ltr" dir="ltr" type="number" id="auAmount" value="0"></div></div>' +
        '<div class="row" style="flex-wrap:wrap;gap:8px">' +
        '<button class="btn btn-blue btn-sm" type="button" id="auGrant">اعطا/تمدید اشتراک</button>' +
        '<button class="btn btn-dark btn-sm" type="button" id="auRevoke">لغو اشتراک</button>' +
        (r.blocked
          ? '<button class="btn btn-blue btn-sm" type="button" id="auUnban">رفع بلاک</button>'
          : '<button class="btn btn-dark btn-sm" type="button" id="auBan">بلاک کاربر</button>') +
        '<button class="btn btn-blue btn-sm" type="button" id="auCredit">شارژ کیف پول</button>' +
        '<button class="btn btn-dark btn-sm" type="button" id="auDebit">کسر کیف پول</button></div>' +
        '<h3 style="margin-top:12px">سفارش‌های کاربر</h3>' +
        ((r.orders || []).length ? r.orders.map(function (o) {
          return '<div class="kv"><span>' + esc(o.order_no || o.id) + ' · ' + esc(o.plan) + '</span><b>' + esc(statusFa(o.status)) + ' · ' + fa(o.amount_toman || 0) + '</b></div>';
        }).join('') : '<div class="empty">سفارشی نیست.</div>');
      function act(path, body, msg) {
        askConfirm(msg + '؟', 'کاربر ' + uid, function () {
          api(path, { method: 'POST', body: body || {} })
            .then(function () { toast(msg + ' انجام شد'); loadAdminUserDetail(uid); loadAdmin(); })
            .catch(function (e) { toast(e.message || 'انجام نشد'); });
        });
      }
      $('auGrant').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/subscription', { action: 'grant', days: Number($('auDays').value) }, 'اعطا/تمدید اشتراک'); });
      $('auRevoke').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/subscription', { action: 'revoke' }, 'لغو اشتراک'); });
      if ($('auBan')) $('auBan').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/ban', {}, 'بلاک کاربر'); });
      if ($('auUnban')) $('auUnban').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/unban', {}, 'رفع بلاک'); });
      $('auCredit').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/wallet', { action: 'credit', amount: Number($('auAmount').value) }, 'شارژ کیف پول'); });
      $('auDebit').addEventListener('click', function () { act('/api/miniapp/admin/users/' + uid + '/wallet', { action: 'debit', amount: Number($('auAmount').value) }, 'کسر کیف پول'); });
      $('adminUserDetail').scrollIntoView({ behavior: 'smooth' });
    }).catch(function (e) { toast(e.message || 'جزئیات کاربر بارگذاری نشد'); });
  }
  function loadAdminParity() {
    if (!state.isAdmin) return;
    api('/api/miniapp/admin/finance/orders').then(function (r) {
      var pays = r.pending_payments || [];
      $('adminFinanceOrders').innerHTML =
        '<h3>پرداخت‌های قدیمی در انتظار</h3>' +
        (pays.length ? pays.map(function (pm) {
          return '<div class="kv"><span>پرداخت ' + esc(pm.id) + ' · کاربر ' + esc(pm.user_id) + '</span><span>' +
            '<button class="btn btn-blue btn-sm" type="button" data-pay-approve="' + pm.id + '">تایید</button> ' +
            '<button class="btn btn-dark btn-sm" type="button" data-pay-reject="' + pm.id + '">رد</button></span></div>';
        }).join('') : '<div class="empty">پرداخت قدیمی در انتظاری نیست.</div>') +
        '<h3 style="margin-top:12px">آخرین سفارش‌ها</h3>' +
        ((r.orders || []).length ? r.orders.map(function (o) {
          return '<div class="kv"><span>' + esc(o.order_no || o.id) + ' · کاربر ' + esc(o.user_id) + ' · ' + esc(o.plan) + '</span><b>' + esc(statusFa(o.status)) + ' · ' + fa(o.amount_toman || 0) + ' تومان</b></div>';
        }).join('') : '<div class="empty">سفارشی نیست.</div>');
      $$('#adminFinanceOrders [data-pay-approve]').forEach(function (b) {
        b.addEventListener('click', function () {
          askConfirm('تایید پرداخت قدیمی؟', 'اشتراک کاربر فعال می‌شود.', function () {
            api('/api/miniapp/admin/finance/payments/' + b.dataset.payApprove + '/approve', { method: 'POST', body: {} })
              .then(function () { toast('تایید شد'); loadAdminParity(); }).catch(function (e) { toast(e.message || 'نشد'); });
          });
        });
      });
      $$('#adminFinanceOrders [data-pay-reject]').forEach(function (b) {
        b.addEventListener('click', function () {
          api('/api/miniapp/admin/finance/payments/' + b.dataset.payReject + '/reject', { method: 'POST', body: {} })
            .then(function () { toast('رد شد'); loadAdminParity(); }).catch(function (e) { toast(e.message || 'نشد'); });
        });
      });
    }).catch(function () { $('adminFinanceOrders').innerHTML = '<div class="empty">مالی بارگذاری نشد.</div>'; });
    api('/api/miniapp/admin/broadcasts').then(function (r) {
      $('adminBroadcasts').innerHTML = (r.broadcasts || []).length
        ? r.broadcasts.map(function (b) { return '<div class="kv"><span>' + esc(String(b.text).slice(0, 60)) + '</span><b>' + esc(statusFa(b.status)) + '</b></div>'; }).join('')
        : '<div class="empty">پیام همگانی قبلی نیست.</div>';
    }).catch(function () {});
    api('/api/miniapp/admin/settings').then(function (r) {
      $('adminSettings').innerHTML =
        '<div class="kv"><span>اشتراک آزمایشی</span><button class="btn btn-blue btn-sm" type="button" id="asTrial">' + (r.trial_enabled ? 'روشن — خاموش کن' : 'خاموش — روشن کن') + '</button></div>' +
        '<div class="row"><div class="field" style="flex:1"><label>روزهای آزمایشی</label><input class="input ltr" dir="ltr" type="number" id="asTrialDays" value="' + esc(r.trial_days) + '"></div>' +
        '<button class="btn btn-blue btn-sm" type="button" id="asTrialDaysSave" style="align-self:flex-end">ذخیره</button></div>' +
        '<div class="kv"><span>خرید دسته‌جمعی</span><button class="btn btn-blue btn-sm" type="button" id="asGroup">' + (r.group_sub_enabled ? 'روشن — خاموش کن' : 'خاموش — روشن کن') + '</button></div>' +
        '<div class="kv"><span>تخفیف دسته‌جمعی</span><b>' + fa(r.group_discount_percent) + '٪ (در بخش قیمت‌ها)</b></div>' +
        '<h3 style="margin-top:12px">کانال‌های عضویت اجباری</h3>' +
        ((r.required_chats || []).length ? r.required_chats.map(function (c) {
          return '<div class="kv"><span dir="ltr">@' + esc(c.u) + '</span><button class="btn btn-dark btn-sm" type="button" data-req-del="' + esc(c.u) + '">حذف</button></div>';
        }).join('') : '<div class="empty">کانال اجباری نیست.</div>') +
        '<div class="row"><div class="field" style="flex:1"><label>افزودن کانال/گروه (@username)</label><input class="input ltr" dir="ltr" id="asReqAdd"></div>' +
        '<button class="btn btn-blue btn-sm" type="button" id="asReqAddBtn" style="align-self:flex-end">افزودن</button></div>';
      function saveSettings(body, msg) {
        api('/api/miniapp/admin/settings', { method: 'POST', body: body })
          .then(function () { toast(msg); loadAdminParity(); }).catch(function (e) { toast(e.message || 'ذخیره نشد'); });
      }
      $('asTrial').addEventListener('click', function () { saveSettings({ trial_enabled: !r.trial_enabled }, 'آزمایشی به‌روز شد'); });
      $('asTrialDaysSave').addEventListener('click', function () { saveSettings({ trial_days: Number($('asTrialDays').value) }, 'روزهای آزمایشی ذخیره شد'); });
      $('asGroup').addEventListener('click', function () { saveSettings({ group_sub_enabled: !r.group_sub_enabled }, 'دسته‌جمعی به‌روز شد'); });
      $('asReqAddBtn').addEventListener('click', function () { saveSettings({ required_chat_add: $('asReqAdd').value }, 'کانال افزوده شد'); });
      $$('#adminSettings [data-req-del]').forEach(function (b) {
        b.addEventListener('click', function () { saveSettings({ required_chat_remove: b.dataset.reqDel }, 'کانال حذف شد'); });
      });
      $('adminDiscountsLicenses').innerHTML =
        '<div class="row"><div class="field" style="flex:1"><label>درصد تخفیف</label><input class="input ltr" dir="ltr" type="number" id="adPct" value="10"></div>' +
        '<div class="field" style="flex:1"><label>تعداد استفاده</label><input class="input ltr" dir="ltr" type="number" id="adUses" value="1"></div>' +
        '<button class="btn btn-blue btn-sm" type="button" id="adCreate" style="align-self:flex-end">ساخت کد تخفیف</button></div>' +
        ((r.discounts || []).length ? r.discounts.map(function (d) {
          return '<div class="kv"><span dir="ltr">' + esc(d.code) + '</span><span>' + fa(d.percent) + '٪ · ' + (d.is_active ? 'فعال' : 'غیرفعال') +
            ' <button class="btn btn-dark btn-sm" type="button" data-disc-toggle="' + esc(d.code) + '">تغییر وضعیت</button></span></div>';
        }).join('') : '<div class="empty">کد تخفیفی نیست.</div>') +
        '<div class="row" style="margin-top:12px"><div class="field" style="flex:1"><label>روز لایسنس</label><input class="input ltr" dir="ltr" type="number" id="alDays" value="30"></div>' +
        '<button class="btn btn-blue btn-sm" type="button" id="alCreate" style="align-self:flex-end">ساخت لایسنس</button></div>' +
        ((r.licenses || []).length ? r.licenses.map(function (l) {
          return '<div class="kv"><span dir="ltr">' + esc(l.code) + '</span><b>' + esc(l.license_type) + ' · ' + fa(l.duration_days) + ' روز</b></div>';
        }).join('') : '<div class="empty">لایسنسی نیست.</div>');
      $('adCreate').addEventListener('click', function () {
        api('/api/miniapp/admin/discounts', { method: 'POST', body: { percent: Number($('adPct').value), max_uses: Number($('adUses').value) } })
          .then(function (r2) { toast('کد تخفیف ساخته شد: ' + ((r2.result || {}).code || '')); loadAdminParity(); })
          .catch(function (e) { toast(e.message || 'ساخته نشد'); });
      });
      $$('#adminDiscountsLicenses [data-disc-toggle]').forEach(function (b) {
        b.addEventListener('click', function () {
          api('/api/miniapp/admin/discounts', { method: 'POST', body: { toggle_code: b.dataset.discToggle } })
            .then(function () { toast('وضعیت کد عوض شد'); loadAdminParity(); }).catch(function (e) { toast(e.message || 'نشد'); });
        });
      });
      $('alCreate').addEventListener('click', function () {
        api('/api/miniapp/admin/licenses', { method: 'POST', body: { license_type: 'account', duration_days: Number($('alDays').value), max_uses: 1 } })
          .then(function (r2) { toast('لایسنس ساخته شد: ' + ((r2.license || {}).code || '')); loadAdminParity(); })
          .catch(function (e) { toast(e.message || 'ساخته نشد'); });
      });
    }).catch(function () { $('adminSettings').innerHTML = '<div class="empty">تنظیمات بارگذاری نشد.</div>'; });
  }

  /* ---------- پنل ادمین ---------- */
  function loadAdmin() {
    if (!state.isAdmin) return;
    loadAdminCrypto(); loadAdminPricing(); loadAdminParity(); loadAdminRedeem();
    api('/api/miniapp/admin/stats').then(function (r) {
      $('stUsers').textContent = fa(r.users || 0); $('stAccounts').textContent = fa(r.accounts || 0);
      $('stRevenue').textContent = fa(r.revenue || 0); $('stTickets').textContent = fa(r.open_tickets || 0);
    }).catch(function () { /* آمار در صورت نبود بک‌اند خالی می‌ماند */ });
    api('/api/miniapp/admin/users').then(function (r) {
      adminUsersCache = (r && (r.users || r.items)) || [];
      renderAdminUsers('');
    }).catch(function () { $('adminUsers').innerHTML = '<div class="empty">لیست کاربران بارگذاری نشد — بک‌اند هنوز این مسیر را ندارد.</div>'; });
    api('/api/miniapp/admin/accounts').then(function (r) {
      var list = (r && (r.accounts || r.items)) || [];
      $('adminAccounts').innerHTML = list.length ? list.map(function (a) {
        return '<div class="kv"><span>' + esc(a.phone || a.user_id || 'اکانت') + '</span><b>' + esc(statusFa(a.status)) + '</b></div>';
      }).join('') : '<div class="empty">اکانتی ثبت نشده است.</div>';
    }).catch(function () { $('adminAccounts').innerHTML = '<div class="empty">لیست اکانت‌ها بارگذاری نشد — بک‌اند هنوز این مسیر را ندارد.</div>'; });
    api('/api/miniapp/admin/finance').then(function (r) {
      $('adminFinance').innerHTML = r ? '<div class="kv"><span>درآمد کل</span><b>' + fa(r.revenue || 0) + '</b></div><div class="kv"><span>تراکنش‌ها</span><b>' + fa(r.transactions || 0) + '</b></div>' : '<div class="empty">داده مالی نیست.</div>';
    }).catch(function () { $('adminFinance').innerHTML = '<div class="empty">داده مالی بارگذاری نشد — بک‌اند هنوز این مسیر را ندارد.</div>'; });
    api('/api/miniapp/admin/tickets').then(function (r) {
      var list = (r && (r.tickets || r.items)) || [];
      $('adminTickets').innerHTML = list.length ? list.map(function (t) {
        return '<div class="list-row" data-ticket="' + t.id + '"><span class="ic-tile sm ic-pink">' + (ICONS.ticket || '') + '</span><div class="tx"><b>' + esc(t.title || t.user || 'تیکت') + '</b><span>' + esc(statusFa(t.status)) + '</span></div><span class="chev">‹</span></div>';
      }).join('') : '<div class="empty">تیکت بازی نیست.</div>';
      $$('#adminTickets .list-row').forEach(function (el) { el.addEventListener('click', function () { openTicket(Number(el.dataset.ticket)); showPage('tickets'); }); });
    }).catch(function () { $('adminTickets').innerHTML = '<div class="empty">تیکت‌ها بارگذاری نشدند — بک‌اند هنوز این مسیر را ندارد.</div>'; });
  }
  var _aus = $('adminUserSearch');
  if (_aus) _aus.addEventListener('input', function () { renderAdminUsers(_aus.value); });

  /* ---------- حضور / کپی محتوا / ضد حذف / متن پاسخ ---------- */
  function renderPresence(mode) {
    var on = $('presenceOnlineToggle'), off = $('presenceOfflineToggle');
    if (!on) return;
    on.checked = mode === 'online'; off.checked = mode === 'offline';
    on.setAttribute('aria-checked', on.checked); off.setAttribute('aria-checked', off.checked);
    $('presenceOnlineState').textContent = on.checked ? 'روشن' : 'خاموش';
    $('presenceOfflineState').textContent = off.checked ? 'روشن' : 'خاموش';
  }
  function loadPresence() {
    if (DEMO) { renderPresence('offline'); return; }
    api('/api/miniapp/presence').then(function (r) { renderPresence(r.mode); }).catch(function () {});
  }
  function setPresence(mode) {
    if (DEMO) { renderPresence(mode); toast('حالت نمایشی — وضعیت واقعی تلگرام عوض نشد.'); return; }
    api('/api/miniapp/presence', { method: 'POST', body: { mode: mode } })
      .then(function (r) { renderPresence(r.mode); toast('حالت حضور: ' + r.mode_fa); })
      .catch(function (e) { toast(e.message || 'خطا'); loadPresence(); });
  }
  if ($('presenceOnlineToggle')) $('presenceOnlineToggle').addEventListener('change', function () {
    setPresence(this.checked ? 'online' : 'normal');
  });
  if ($('presenceOfflineToggle')) $('presenceOfflineToggle').addEventListener('change', function () {
    setPresence(this.checked ? 'offline' : 'normal');
  });

  var copyPoll = null;
  function renderCopyList(items) {
    var box = $('copyList'); if (!box) return;
    if (!items || !items.length) { box.innerHTML = '<div class="empty">درخواستی نیست.</div>'; return; }
    var st = { pending: '⏳ در صف', running: '🔄 در حال کپی', done: '✅ انجام شد — پیوی ربات را ببین', failed: '❌ ناموفق' };
    box.innerHTML = items.map(function (it) {
      return '<div class="log-row"><b>' + esc(st[it.status] || it.status) + '</b>' +
        '<div class="muted" dir="ltr" style="text-align:left">' + esc(it.link) + '</div>' +
        (it.result ? '<div>' + esc(it.result) + '</div>' : '') + '</div>';
    }).join('');
  }
  function loadCopyList() {
    if (DEMO) { renderCopyList([]); return; }
    api('/api/miniapp/copy').then(function (r) { renderCopyList(r.items); }).catch(function () {});
  }
  if ($('btnCopyRefresh')) $('btnCopyRefresh').addEventListener('click', loadCopyList);
  if ($('btnCopyConfirm')) $('btnCopyConfirm').addEventListener('click', function () {
    var link = $('copyLink').value.trim();
    if (!link) { toast('اول لینک را وارد کن.'); return; }
    askConfirm('تایید کپی محتوا', 'کپی این لینک به پیوی رباتت فرستاده شود؟ فقط اگر اکانت سلف خودت به آن محتوا دسترسی داشته باشد.', function () {
      if (DEMO) { toast('حالت نمایشی — کپی واقعی انجام نشد.'); return; }
      api('/api/miniapp/copy', { method: 'POST', body: { link: link } })
        .then(function () {
          toast('درخواست ثبت شد؛ کپی به پیوی ربات می‌آید.');
          $('copyLink').value = ''; loadCopyList();
          clearInterval(copyPoll); var n = 0;
          copyPoll = setInterval(function () { loadCopyList(); if (++n >= 6) clearInterval(copyPoll); }, 4000);
        })
        .catch(function (e) { toast(e.message || 'لینک نامعتبر است.'); });
    });
  });

  var deleteMyPoll = null;
  function renderDeleteMyList(items) {
    var box = $('deleteMyList'); if (!box) return;
    if (!items || !items.length) { box.innerHTML = '<div class="empty">درخواستی نیست.</div>'; return; }
    var st = { pending: '⏳ در صف', running: '🔄 در حال حذف', done: '✅ انجام شد', failed: '❌ ناتمام/ناموفق' };
    box.innerHTML = items.map(function (it) {
      var what = it.limit_count ? ('آخرین ' + fa(it.limit_count) + ' پیامم') : 'همه‌ی پیام‌هام';
      var prog = (it.status === 'running' || it.deleted_count)
        ? '<div>تا اینجا حذف شد: <b>' + fa(it.deleted_count || 0) + '</b> پیام</div>' : '';
      return '<div class="log-row"><b>' + esc(st[it.status] || it.status) + '</b> · ' +
        '<span dir="ltr">' + esc(it.chat_ref) + '</span> · ' + esc(what) + prog +
        (it.result ? '<div>' + esc(it.result) + '</div>' : '') + '</div>';
    }).join('');
    var active = items.some(function (it) { return it.status === 'pending' || it.status === 'running'; });
    if (active && !deleteMyPoll) {
      var n = 0;
      deleteMyPoll = setInterval(function () {
        loadDeleteMy();
        if (++n >= 45) { clearInterval(deleteMyPoll); deleteMyPoll = null; }
      }, 4000);
    } else if (!active && deleteMyPoll) {
      clearInterval(deleteMyPoll); deleteMyPoll = null;
    }
  }
  function loadDeleteMy() {
    if (DEMO) { renderDeleteMyList([]); return; }
    api('/api/miniapp/delete-my').then(function (r) { renderDeleteMyList(r.items); }).catch(function () {});
  }
  if ($('btnDeleteMyRefresh')) $('btnDeleteMyRefresh').addEventListener('click', loadDeleteMy);
  if ($('deleteMyCount')) $('deleteMyCount').addEventListener('change', function () {
    $('deleteMyCustomWrap').classList.toggle('hidden', this.value !== 'custom');
  });
  if ($('btnDeleteMy')) $('btnDeleteMy').addEventListener('click', function () {
    var chat = $('deleteMyChat').value.trim();
    if (!chat) { toast('اول آیدی عددی یا یوزرنیم گروه/چت خصوصی را وارد کن.'); return; }
    var sel = $('deleteMyCount').value;
    var count = null, whatFa = 'همه‌ی پیام‌هام';
    if (sel === 'custom') {
      count = Number($('deleteMyCustom').value);
      if (!count || count < 1 || count > 1000) { toast('عدد دلخواه باید بین ۱ تا ۱۰۰۰ باشد.'); return; }
      whatFa = 'آخرین ' + fa(count) + ' پیامم';
    } else if (sel !== 'all') {
      count = Number(sel); whatFa = 'آخرین ' + fa(count) + ' پیامم';
    }
    askConfirm('تایید حذف پیام‌هام',
      whatFa + ' در چت «' + chat + '» حذف شود؟ فقط پیام‌های خودت حذف می‌شود و حذف برگشت ندارد!',
      function () {
        if (DEMO) { toast('حالت نمایشی — حذف واقعی انجام نشد.'); return; }
        api('/api/miniapp/delete-my', { method: 'POST', body: { chat_ref: chat, count: count } })
          .then(function () {
            toast('درخواست ثبت شد؛ سلف خودت پیام‌هات را حذف می‌کند.');
            loadDeleteMy();
          })
          .catch(function (e) { toast(e.message || 'آیدی یا یوزرنیم معتبر نیست.'); });
      });
  });

  function renderTracker(r) {
    var t = $('trackerToggle'); if (!t) return;
    t.checked = !!r.enabled; t.setAttribute('aria-checked', t.checked);
    $('trackerState').textContent = r.enabled ? 'روشن' : 'خاموش';
    var box = $('trackerLog');
    if (!r.log || !r.log.length) { box.innerHTML = '<div class="empty">لاگی نیست.</div>'; return; }
    box.innerHTML = r.log.map(function (it) {
      var head = it.kind === 'deleted' ? '🗑 حذف شد' : '✏️ ادیت شد';
      return '<div class="log-row"><b>' + head + '</b> · ' + esc(it.sender_name || it.sender_id || '') +
        ' <span class="muted">' + esc(it.created_at || '') + '</span>' +
        (it.media_type ? '<div>رسانه: ' + esc(it.media_type) + '</div>' : '') +
        '<div>نسخه قبلی: ' + esc(it.old_text || '—') + '</div>' +
        (it.kind === 'edited' ? '<div>نسخه جدید: ' + esc(it.new_text || '—') + '</div>' : '') + '</div>';
    }).join('');
  }
  function loadTracker() {
    if (DEMO) { renderTracker({ enabled: false, log: [] }); return; }
    api('/api/miniapp/tracker').then(renderTracker).catch(function () {});
  }
  if ($('trackerToggle')) $('trackerToggle').addEventListener('change', function () {
    var enabled = this.checked;
    if (DEMO) { renderTracker({ enabled: enabled, log: [] }); toast('حالت نمایشی.'); return; }
    api('/api/miniapp/tracker', { method: 'POST', body: { enabled: enabled } })
      .then(function () { toast(enabled ? 'ضد حذف و ادیت روشن شد.' : 'ضد حذف و ادیت خاموش شد.'); loadTracker(); })
      .catch(function (e) { toast(e.message || 'خطا'); loadTracker(); });
  });
  if ($('btnTrackerRefresh')) $('btnTrackerRefresh').addEventListener('click', loadTracker);
  if ($('btnTrackerClear')) $('btnTrackerClear').addEventListener('click', function () {
    askConfirm('پاک کردن لاگ', 'همه لاگ ضد حذف و ادیت پاک شود؟', function () {
      if (DEMO) { renderTracker({ enabled: false, log: [] }); return; }
      api('/api/miniapp/tracker/clear', { method: 'POST', body: {} }).then(loadTracker).catch(function () {});
    });
  });

  var rtKind = 'enemy';
  function renderReplyTexts(items) {
    var box = $('replyTextsList'); if (!box) return;
    $('rtTabEnemy').className = 'btn btn-sm ' + (rtKind === 'enemy' ? 'btn-blue' : 'btn-dark');
    $('rtTabFriend').className = 'btn btn-sm ' + (rtKind === 'friend' ? 'btn-blue' : 'btn-dark');
    if (!items || !items.length) {
      box.innerHTML = '<div class="empty">' + (rtKind === 'enemy'
        ? 'لیست خالی است — پاسخ خنثی پیش‌فرض فرستاده می‌شود.'
        : 'لیست خالی است — به دوست‌ها پاسخ خودکار داده نمی‌شود.') + '</div>';
      return;
    }
    box.innerHTML = items.map(function (it, i) {
      return '<div class="log-row"><b>' + fa(i + 1) + '.</b> ' + esc(it.text) +
        ' <button class="btn btn-dark btn-sm" type="button" data-rt-del="' + it.id + '">حذف</button></div>';
    }).join('');
    $$('[data-rt-del]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('حذف متن', 'این متن پاسخ حذف شود؟', function () {
          if (DEMO) { toast('حالت نمایشی.'); return; }
          api('/api/miniapp/reply-texts/delete', { method: 'POST', body: { kind: rtKind, id: Number(b.dataset.rtDel) } })
            .then(function (r) { renderReplyTexts(r.items); toast('حذف شد.'); })
            .catch(function (e) { toast(e.message || 'خطا'); });
        });
      });
    });
  }
  function loadReplyTexts() {
    if (DEMO) { renderReplyTexts([]); return; }
    api('/api/miniapp/reply-texts?kind=' + rtKind)
      .then(function (r) { renderReplyTexts(r.items); }).catch(function () {});
  }
  if ($('rtTabEnemy')) $('rtTabEnemy').addEventListener('click', function () { rtKind = 'enemy'; loadReplyTexts(); });
  if ($('rtTabFriend')) $('rtTabFriend').addEventListener('click', function () { rtKind = 'friend'; loadReplyTexts(); });
  if ($('btnReplyTextAdd')) $('btnReplyTextAdd').addEventListener('click', function () {
    var text = $('replyTextInput').value.trim();
    if (!text) { toast('اول متن را بنویس.'); return; }
    if (DEMO) { toast('حالت نمایشی — ذخیره واقعی انجام نشد.'); return; }
    api('/api/miniapp/reply-texts', { method: 'POST', body: { kind: rtKind, text: text } })
      .then(function (r) { $('replyTextInput').value = ''; renderReplyTexts(r.items); toast('متن اضافه شد.'); })
      .catch(function (e) { toast(e.message || 'خطا'); });
  });

  /* ---------- شش قابلیت تازه: پاسخ کلمه‌ای، زمان‌بندی، استوری،
     آمار گروه، بکاپ تنظیمات، پاسخ آفلاین (state مشترک با پنل/دستور) ---------- */
  function ufErr(e) { toast((e && e.message) || 'خطا'); }
  function renderKwReply(r) {
    var t = $('kwReplyToggle'); if (!t) return;
    t.checked = !!r.enabled; t.setAttribute('aria-checked', t.checked);
    $('kwReplyState').textContent = r.enabled ? 'روشن' : 'خاموش';
    var box = $('kwReplyList');
    if (!r.items || !r.items.length) { box.innerHTML = '<div class="empty">قانونی نیست — کلمه و پاسخ را پایین اضافه کن.</div>'; return; }
    box.innerHTML = r.items.map(function (it, i) {
      return '<div class="log-row"><b>' + fa(i + 1) + '.</b> ' + (it.is_active ? '🟢' : '⚪') +
        ' «' + esc(it.keyword) + '» ← «' + esc(it.reply) + '»' +
        ' <button class="btn btn-dark btn-sm" type="button" data-kw-act="' + it.id + '" data-kw-on="' + (it.is_active ? '0' : '1') + '">' + (it.is_active ? 'خاموش' : 'روشن') + '</button>' +
        ' <button class="btn btn-dark btn-sm" type="button" data-kw-del="' + it.id + '">حذف</button></div>';
    }).join('');
    $$('[data-kw-del]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('حذف قانون', 'این قانون پاسخ کلمه‌ای حذف شود؟', function () {
          if (DEMO) { toast('حالت نمایشی.'); return; }
          api('/api/miniapp/kw-reply/delete', { method: 'POST', body: { id: Number(b.dataset.kwDel) } })
            .then(function () { loadKwReply(); toast('حذف شد.'); }).catch(ufErr);
        });
      });
    });
    $$('[data-kw-act]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        if (DEMO) { toast('حالت نمایشی.'); return; }
        api('/api/miniapp/kw-reply/toggle', { method: 'POST', body: { rule_id: Number(b.dataset.kwAct), active: b.dataset.kwOn === '1' } })
          .then(loadKwReply).catch(ufErr);
      });
    });
  }
  function loadKwReply() {
    if (DEMO) { renderKwReply({ enabled: true, items: [] }); return; }
    api('/api/miniapp/kw-reply').then(renderKwReply).catch(function () {});
  }
  if ($('kwReplyToggle')) $('kwReplyToggle').addEventListener('change', function () {
    var enabled = this.checked;
    if (DEMO) { renderKwReply({ enabled: enabled, items: [] }); toast('حالت نمایشی.'); return; }
    api('/api/miniapp/kw-reply/toggle', { method: 'POST', body: { enabled: enabled } })
      .then(function (r) { renderKwReply(r); toast(enabled ? 'پاسخ کلمه‌ای روشن شد.' : 'پاسخ کلمه‌ای خاموش شد.'); })
      .catch(function (e) { ufErr(e); loadKwReply(); });
  });
  if ($('btnKwReplyAdd')) $('btnKwReplyAdd').addEventListener('click', function () {
    var keyword = $('kwReplyKeyword').value.trim(), reply = $('kwReplyText').value.trim();
    if (!keyword || !reply) { toast('کلمه و متن پاسخ هر دو لازم‌اند.'); return; }
    if (DEMO) { toast('حالت نمایشی — ذخیره واقعی انجام نشد.'); return; }
    api('/api/miniapp/kw-reply', { method: 'POST', body: { keyword: keyword, reply: reply } })
      .then(function () { $('kwReplyKeyword').value = ''; $('kwReplyText').value = ''; loadKwReply(); toast('قانون اضافه شد.'); })
      .catch(ufErr);
  });

  function renderScheduled(items) {
    var box = $('schedList'); if (!box) return;
    var st = { pending: '⏳ در انتظار', sending: '🔄 در حال ارسال', sent: '✅ ارسال شد', failed: '❌ ناموفق', cancelled: '🚫 لغو شد' };
    if (!items || !items.length) { box.innerHTML = '<div class="empty">پیام زمان‌بندی‌شده‌ای نیست.</div>'; return; }
    box.innerHTML = items.map(function (it) {
      return '<div class="log-row"><b>' + esc(st[it.status] || it.status) + '</b> · ' +
        '<span dir="ltr">' + esc(it.chat_ref) + '</span> · ' + esc(it.run_at_local || '') +
        ' (' + esc(it.timezone_fa || '') + ')<div>' + esc(it.text) + '</div>' +
        (it.result ? '<div class="muted">' + esc(it.result) + '</div>' : '') +
        (it.status === 'pending'
          ? ' <button class="btn btn-dark btn-sm" type="button" data-sched-cancel="' + it.id + '">لغو</button>' : '') +
        '</div>';
    }).join('');
    $$('[data-sched-cancel]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('لغو پیام زمان‌بندی‌شده', 'این پیام لغو شود و ارسال نشود؟', function () {
          if (DEMO) { toast('حالت نمایشی.'); return; }
          api('/api/miniapp/scheduled/cancel', { method: 'POST', body: { id: Number(b.dataset.schedCancel) } })
            .then(function () { loadScheduled(); toast('لغو شد.'); }).catch(ufErr);
        });
      });
    });
  }
  function loadScheduled() {
    if (DEMO) { renderScheduled([]); return; }
    api('/api/miniapp/scheduled').then(function (r) { renderScheduled(r.items); }).catch(function () {});
  }
  if ($('btnSchedRefresh')) $('btnSchedRefresh').addEventListener('click', loadScheduled);
  if ($('btnSchedAdd')) $('btnSchedAdd').addEventListener('click', function () {
    var chat = $('schedChat').value.trim(), text = $('schedText').value.trim(), when = $('schedWhen').value;
    if (!chat || !text || !when) { toast('چت، متن و تاریخ/ساعت هر سه لازم‌اند.'); return; }
    var parts = when.split('T');
    var tzFa = $('schedTz').value === 'kabul' ? 'کابل' : 'تهران';
    askConfirm('تایید زمان‌بندی',
      'پیام در ' + parts[0] + ' ساعت ' + (parts[1] || '') + ' به وقت ' + tzFa + ' به «' + chat + '» ارسال شود؟',
      function () {
        if (DEMO) { toast('حالت نمایشی — زمان‌بندی واقعی انجام نشد.'); return; }
        api('/api/miniapp/scheduled', { method: 'POST', body: { chat_ref: chat, text: text, date: parts[0], time: parts[1] || '', timezone: $('schedTz').value } })
          .then(function () { $('schedText').value = ''; loadScheduled(); toast('پیام زمان‌بندی شد.'); })
          .catch(ufErr);
      });
  });

  var storyPoll = null;
  function renderStorySave(r) {
    var box = $('storySaveList'); if (!box) return;
    var st = { pending: '⏳ در صف', running: '🔄 در حال ذخیره', done: '✅ انجام شد', failed: '❌ ناموفق' };
    var html = '';
    (r.requests || []).forEach(function (it) {
      html += '<div class="log-row"><b>' + esc(st[it.status] || it.status) + '</b> · ' +
        '<span dir="ltr">' + esc(it.target_ref) + '</span>' +
        (it.result ? '<div>' + esc(it.result) + '</div>' : '') + '</div>';
    });
    (r.items || []).forEach(function (it) {
      html += '<div class="log-row">' + (it.kind === 'story' ? '📸 استوری' : '🖼 عکس پروفایل') +
        ' <span dir="ltr">' + esc(it.target_ref || '') + '</span> · ' + esc(it.created_at || '') +
        ' <button class="btn btn-dark btn-sm" type="button" data-story-view="' + it.id + '" data-story-type="' + esc(it.media_type || 'photo') + '">دیدن</button></div>';
    });
    box.innerHTML = html || '<div class="empty">هنوز چیزی ذخیره نشده.</div>';
    $$('[data-story-view]', box).forEach(function (b) {
      b.addEventListener('click', function () { viewStoryItem(b.dataset.storyView, b.dataset.storyType); });
    });
    var active = (r.requests || []).some(function (it) { return it.status === 'pending' || it.status === 'running'; });
    if (active && !storyPoll) {
      var n = 0;
      storyPoll = setInterval(function () { loadStorySave(); if (++n >= 30) { clearInterval(storyPoll); storyPoll = null; } }, 4000);
    } else if (!active && storyPoll) { clearInterval(storyPoll); storyPoll = null; }
  }
  function viewStoryItem(id, mediaType) {
    var viewer = $('storySaveViewer'); if (!viewer) return;
    if (DEMO) { toast('حالت نمایشی.'); return; }
    viewer.innerHTML = '<div class="empty">در حال بارگذاری فایل…</div>';
    var headers = {};
    if (INIT_DATA) headers['X-Telegram-Init-Data'] = INIT_DATA;
    fetch('/api/miniapp/story-save/file/' + id, { headers: headers })
      .then(function (r) { if (!r.ok) throw new Error('فایل گرفته نشد'); return r.blob(); })
      .then(function (blob) {
        var url = URL.createObjectURL(blob);
        viewer.innerHTML = mediaType === 'video'
          ? '<video controls playsinline style="width:100%;border-radius:12px" src="' + url + '"></video>'
          : '<img alt="فایل ذخیره‌شده" style="width:100%;border-radius:12px" src="' + url + '">';
      })
      .catch(function (e) { viewer.innerHTML = ''; ufErr(e); });
  }
  function loadStorySave() {
    if (DEMO) { renderStorySave({ requests: [], items: [] }); return; }
    api('/api/miniapp/story-save').then(renderStorySave).catch(function () {});
  }
  if ($('btnStoryRefresh')) $('btnStoryRefresh').addEventListener('click', loadStorySave);
  if ($('btnStorySave')) $('btnStorySave').addEventListener('click', function () {
    var target = $('storyTarget').value.trim();
    if (!target) { toast('اول یوزرنیم یا آیدی عددی کاربر را وارد کن.'); return; }
    askConfirm('تایید ذخیره',
      'استوری و عکس پروفایل «' + target + '» ذخیره شود؟ فقط محتوایی که اکانت خودت می‌بیند.',
      function () {
        if (DEMO) { toast('حالت نمایشی — ذخیره واقعی انجام نشد.'); return; }
        api('/api/miniapp/story-save', { method: 'POST', body: { target_ref: target, want: $('storyWant').value } })
          .then(function () { loadStorySave(); toast('درخواست ثبت شد؛ فایل‌ها به پیوی ربات می‌آیند.'); })
          .catch(ufErr);
      });
  });

  var gstatsPoll = null;
  function renderGroupStats(items) {
    var box = $('gstatsList'); if (!box) return;
    var st = { pending: '⏳ در صف', running: '🔄 در حال شمردن', done: '✅ انجام شد', failed: '❌ ناموفق' };
    if (!items || !items.length) { box.innerHTML = '<div class="empty">هنوز آماری گرفته نشده.</div>'; return; }
    box.innerHTML = items.map(function (it) {
      var html = '<div class="log-row"><b>' + esc(st[it.status] || it.status) + '</b> · ' +
        '<span dir="ltr">' + esc(it.chat_ref) + '</span> · ' + fa(it.days) + ' روز';
      if (it.stats) {
        html += '<div>مجموع پیام‌ها: <b>' + fa(it.stats.total_messages) + '</b> · اعضای فعال: <b>' +
          fa(it.stats.active_members) + '</b></div>';
        (it.stats.ranking || []).forEach(function (r, i) {
          html += '<div>' + fa(i + 1) + '. ' + esc(r.name || r.sender_id) + ' — ' +
            fa(r.count) + ' پیام (' + fa(r.percent) + '٪)</div>';
        });
      } else if (it.result) {
        html += '<div>' + esc(it.result) + '</div>';
      }
      return html + '</div>';
    }).join('');
    var active = items.some(function (it) { return it.status === 'pending' || it.status === 'running'; });
    if (active && !gstatsPoll) {
      var n = 0;
      gstatsPoll = setInterval(function () { loadGroupStats(); if (++n >= 30) { clearInterval(gstatsPoll); gstatsPoll = null; } }, 4000);
    } else if (!active && gstatsPoll) { clearInterval(gstatsPoll); gstatsPoll = null; }
  }
  function loadGroupStats() {
    if (DEMO) { renderGroupStats([]); return; }
    api('/api/miniapp/group-stats').then(function (r) { renderGroupStats(r.items); }).catch(function () {});
  }
  if ($('btnGstatsRefresh')) $('btnGstatsRefresh').addEventListener('click', loadGroupStats);
  if ($('btnGstats')) $('btnGstats').addEventListener('click', function () {
    var chat = $('gstatsChat').value.trim();
    if (!chat) { toast('اول آیدی یا یوزرنیم گروه را وارد کن.'); return; }
    if (DEMO) { toast('حالت نمایشی — آمار واقعی گرفته نشد.'); return; }
    api('/api/miniapp/group-stats', { method: 'POST', body: { chat_ref: chat, days: Number($('gstatsDays').value) } })
      .then(function () { loadGroupStats(); toast('درخواست آمار ثبت شد.'); })
      .catch(ufErr);
  });

  function renderSettingsBackup(r) {
    var t = $('backupToggle'); if (!t) return;
    var s = r.settings || {};
    t.checked = !!s.enabled; t.setAttribute('aria-checked', t.checked);
    $('backupState').textContent = s.enabled ? 'روشن' : 'خاموش';
    if (s.interval_hours) $('backupInterval').value = String(s.interval_hours);
    var box = $('backupList');
    if (!r.items || !r.items.length) { box.innerHTML = '<div class="empty">بکاپی نیست.</div>'; return; }
    box.innerHTML = r.items.map(function (it) {
      return '<div class="log-row"><b>#' + fa(it.id) + '</b> ' + esc(it.label || '') +
        ' <span class="muted">(' + fa(it.size_bytes) + ' بایت)</span>' +
        ' <button class="btn btn-dark btn-sm" type="button" data-backup-restore="' + it.id + '">بازیابی</button></div>';
    }).join('');
    $$('[data-backup-restore]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('تایید بازیابی',
          'تنظیمات فعلی‌ات با بکاپ #' + b.dataset.backupRestore + ' جایگزین شود؟',
          function () {
            if (DEMO) { toast('حالت نمایشی.'); return; }
            api('/api/miniapp/settings-backup/restore', { method: 'POST', body: { id: Number(b.dataset.backupRestore) } })
              .then(function () { loadSettingsBackup(); toast('تنظیمات بازیابی شد.'); }).catch(ufErr);
          });
      });
    });
  }
  function loadSettingsBackup() {
    if (DEMO) { renderSettingsBackup({ settings: { enabled: true, interval_hours: 24 }, items: [] }); return; }
    api('/api/miniapp/settings-backup').then(renderSettingsBackup).catch(function () {});
  }
  if ($('backupToggle')) $('backupToggle').addEventListener('change', function () {
    var enabled = this.checked;
    if (DEMO) { toast('حالت نمایشی.'); loadSettingsBackup(); return; }
    api('/api/miniapp/settings-backup/settings', { method: 'POST', body: { enabled: enabled } })
      .then(function () { loadSettingsBackup(); toast(enabled ? 'بکاپ خودکار روشن شد.' : 'بکاپ خودکار خاموش شد.'); })
      .catch(function (e) { ufErr(e); loadSettingsBackup(); });
  });
  if ($('backupInterval')) $('backupInterval').addEventListener('change', function () {
    if (DEMO) { toast('حالت نمایشی.'); return; }
    api('/api/miniapp/settings-backup/settings', { method: 'POST', body: { interval_hours: Number(this.value) } })
      .then(function () { toast('دوره بکاپ ذخیره شد.'); }).catch(ufErr);
  });
  if ($('btnBackupRefresh')) $('btnBackupRefresh').addEventListener('click', loadSettingsBackup);
  if ($('btnBackupNow')) $('btnBackupNow').addEventListener('click', function () {
    if (DEMO) { toast('حالت نمایشی — بکاپ واقعی گرفته نشد.'); return; }
    api('/api/miniapp/settings-backup', { method: 'POST', body: {} })
      .then(function () { loadSettingsBackup(); toast('بکاپ تنظیمات گرفته شد.'); }).catch(ufErr);
  });

  function renderOfflineReply(r) {
    var t = $('offlineToggle'); if (!t) return;
    var s = r.settings || {};
    t.checked = !!s.enabled; t.setAttribute('aria-checked', t.checked);
    $('offlineState').textContent = s.enabled ? 'روشن' : 'خاموش';
    if (s.cooldown_hours) $('offlineCooldown').value = String(s.cooldown_hours);
    if (s.idle_minutes) $('offlineIdle').value = String(s.idle_minutes);
    var box = $('offlineTextsList');
    if (!r.items || !r.items.length) {
      box.innerHTML = '<div class="empty">متنی نیست — پیام آفلاین یا متن پیش‌فرض می‌رود.</div>'; return;
    }
    box.innerHTML = r.items.map(function (it, i) {
      return '<div class="log-row"><b>' + fa(i + 1) + '.</b> ' + esc(it.text) +
        ' <button class="btn btn-dark btn-sm" type="button" data-offline-del="' + it.id + '">حذف</button></div>';
    }).join('');
    $$('[data-offline-del]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        askConfirm('حذف متن', 'این متن پاسخ آفلاین حذف شود؟', function () {
          if (DEMO) { toast('حالت نمایشی.'); return; }
          api('/api/miniapp/offline-reply/texts/delete', { method: 'POST', body: { id: Number(b.dataset.offlineDel) } })
            .then(function () { loadOfflineReply(); toast('حذف شد.'); }).catch(ufErr);
        });
      });
    });
  }
  function loadOfflineReply() {
    if (DEMO) { renderOfflineReply({ settings: { enabled: false, cooldown_hours: 6, idle_minutes: 15 }, items: [] }); return; }
    api('/api/miniapp/offline-reply').then(renderOfflineReply).catch(function () {});
  }
  function saveOfflineSettings(body, msg) {
    if (DEMO) { toast('حالت نمایشی.'); loadOfflineReply(); return; }
    api('/api/miniapp/offline-reply/settings', { method: 'POST', body: body })
      .then(function () { loadOfflineReply(); if (msg) toast(msg); })
      .catch(function (e) { ufErr(e); loadOfflineReply(); });
  }
  if ($('offlineToggle')) $('offlineToggle').addEventListener('change', function () {
    saveOfflineSettings({ enabled: this.checked },
      this.checked ? 'پاسخ آفلاین روشن شد.' : 'پاسخ آفلاین خاموش شد.');
  });
  if ($('offlineCooldown')) $('offlineCooldown').addEventListener('change', function () {
    saveOfflineSettings({ cooldown_hours: Number(this.value) }, 'فاصله پاسخ ذخیره شد.');
  });
  if ($('offlineIdle')) $('offlineIdle').addEventListener('change', function () {
    saveOfflineSettings({ idle_minutes: Number(this.value) }, 'زمان بی‌فعالیتی ذخیره شد.');
  });
  if ($('btnOfflineTextAdd')) $('btnOfflineTextAdd').addEventListener('click', function () {
    var text = $('offlineTextInput').value.trim();
    if (!text) { toast('اول متن را بنویس.'); return; }
    if (DEMO) { toast('حالت نمایشی — ذخیره واقعی انجام نشد.'); return; }
    api('/api/miniapp/offline-reply/texts', { method: 'POST', body: { text: text } })
      .then(function () { $('offlineTextInput').value = ''; loadOfflineReply(); toast('متن اضافه شد.'); })
      .catch(ufErr);
  });

  /* ---------- me / شروع ---------- */
  function loadMe() {
    if (DEMO) {
      $('demoBanner').classList.add('show');
      state.me = { first_name: 'کاربر دمو', username: '', user_id: '', subscription: 'بدون اشتراک', wallet_balance: null };
      state.selfLoggedIn = false; state.meLoaded = true;
      fillProfile(state.me); renderSelfStatus(); showPage('login', false);
      return;
    }
    api('/api/miniapp/me').then(function (r) {
      state.me = r || {};
      state.isAdmin = !!(r.is_admin || r.role === 'admin' || r.role === 'owner');
      state.selfLoggedIn = !!r.self_logged_in;
      state.selfHasAccount = !!(r.self_has_account || r.self_logged_in);
      state.meLoaded = true;
      if (state.isAdmin) {
        $('navAdmin').classList.remove('hidden');
        // فقط ادمین استودیو تم / ویرایشگر دکمه را می‌بیند (plan §31)
        var _bt = $('btnGoTheme'); if (_bt) _bt.classList.remove('hidden');
        var _st = $('settingsThemeBtn'); if (_st) _st.classList.remove('hidden');
      }
      fillProfile(state.me); renderSelfStatus();
      // ادمین (ADMIN_ID) مستقیم وارد پنل ادمین می‌شود — بدون رمز؛
      // ورود فقط با هویت تلگرام (initData) است و بک‌اند آیدی را با
      // ADMIN_ID سرور چک می‌کند. کاربر عادی مثل قبل به سلف/لاگین می‌رود.
      if (state.isAdmin) showPage('admin', false);
      else if (!state.selfLoggedIn) showPage('login', false); else showPage('self', false);
    }).catch(function () {
      $('demoBanner').classList.add('show');
      $('demoBanner').textContent = 'اتصال به سرور برقرار نشد — حالت نمایشی. داده‌ها واقعی نیستند.';
      state.me = { first_name: 'کاربر', username: '', user_id: '', subscription: '—', wallet_balance: null };
      fillProfile(state.me); renderSelfStatus(); showPage('login', false);
      $('loginError').textContent = 'اتصال به سرور برقرار نشد — مینی‌اپ را داخل تلگرام باز کن یا دوباره تلاش کن.';
    });
  }
  loadMe();
})();
