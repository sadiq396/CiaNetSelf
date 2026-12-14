/* CiaNet Self — Mini App Phase 2 (ابزارها)
   مستقل از app.js: هیچ چیز از state یا توابع داخلی فاز ۱ استفاده نمی‌کند.
   احراز هویت: Telegram.WebApp.initData را خودش می‌خواند و در همه فراخوانی‌ها
   هدر X-Telegram-Init-Data می‌فرستد. بدون initData (دمو) فقط پیام می‌دهد و
   هیچ داده‌ای را واقعی جلوه نمی‌دهد. هیچ توکن/رمز/اعتبارنامه‌ای اینجا نیست.
   همه‌چیز دفاعی است: هر مرحله در try/catch است و قبل از استفاده، وجود
   المنت‌ها بررسی می‌شود؛ اگر چیزی نباشد، مینی‌اپ فاز ۱ سالم می‌ماند. */
(function () {
  'use strict';

  try {
    var tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
    var INIT_DATA = '';
    try { if (tg && tg.initData) INIT_DATA = tg.initData; } catch (e) { INIT_DATA = ''; }
    var API = '/api/miniapp/p2';

    var $ = function (id) { try { return document.getElementById(id); } catch (e) { return null; } };
    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
    function fa(n) { try { return Number(n).toLocaleString('fa-IR'); } catch (e) { return String(n); } }
    function val(id) { var e = $(id); return e ? e.value : ''; }

    function toast(msg) {
      try {
        var t = $('toast');
        if (t) {
          t.textContent = msg; t.classList.remove('hidden');
          clearTimeout(t._h); t._h = setTimeout(function () { t.classList.add('hidden'); }, 2600);
          return;
        }
      } catch (e) {}
      try { if (tg && tg.showToast) tg.showToast(msg); } catch (e2) {}
    }

    /* ---------- API ---------- */
    function api(path, opts) {
      opts = opts || {};
      var headers = { 'Content-Type': 'application/json' };
      if (INIT_DATA) headers['X-Telegram-Init-Data'] = INIT_DATA;
      return fetch(path, {
        method: opts.method || 'GET',
        headers: headers,
        body: opts.body ? JSON.stringify(opts.body) : undefined
      }).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (data) {
          if (!r.ok) {
            var msg = (data && (data.detail || data.error || data.message)) || ('خطا: HTTP ' + r.status);
            throw new Error(String(msg));
          }
          if (data && data.ok === false && data.error) throw new Error(String(data.error));
          return data;
        });
      });
    }
    function p2api(name, opts) { return api(API + name, opts); }

    /* ---------- تایید ---------- */
    var confirmCb = null;
    function askConfirm(title, text, cb) {
      try {
        var modal = $('confirmModal'), t = $('confirmTitle'), x = $('confirmText');
        if (modal && t && x) {
          t.textContent = title; x.textContent = text; confirmCb = cb;
          modal.classList.remove('hidden'); return;
        }
      } catch (e) {}
      if (window.confirm(title + '\n' + text)) cb();
    }
    function bindConfirmModal() {
      try {
        var yes = $('confirmYes'), no = $('confirmNo');
        if (yes && !yes._p2) {
          yes._p2 = true;
          yes.addEventListener('click', function () {
            setTimeout(function () { if (confirmCb) { var cb = confirmCb; confirmCb = null; cb(); } }, 0);
          });
        }
        if (no && !no._p2) {
          no._p2 = true;
          no.addEventListener('click', function () { confirmCb = null; });
        }
      } catch (e) {}
    }

    /* ---------- ناوبری فاز ۲ ---------- */
    var P2_PAGES = ['page-tools', 'page-p2-translate', 'page-p2-voice',
      'page-p2-download', 'page-p2-friends', 'page-p2-xp', 'page-p2-keywords',
      'page-p2-reminders', 'page-p2-giveaway', 'page-p2-groups', 'page-p2-secretary',
      'page-p2-stats'];
    var p2History = [];
    var p2Current = null;
    var LOADERS = {};
    function p2Show(id, push) {
      try {
        if (P2_PAGES.indexOf(id) === -1) return;
        /* ابزارها هم جزو کنترل سلف‌اند: قبل از فعال‌سازی با شماره، قفل */
        if (window.CIANET_SELF_GATE && window.CIANET_SELF_GATE()) return;
        if (push !== false && p2Current && p2Current !== id) p2History.push(p2Current);
        p2Current = id;
        var pages = document.querySelectorAll('.page');
        for (var i = 0; i < pages.length; i++) pages[i].classList.remove('active');
        var el = $(id); if (el) el.classList.add('active');
        var navs = document.querySelectorAll('.nav-btn');
        for (var j = 0; j < navs.length; j++) navs[j].classList.remove('active');
        var navBtn = $('p2NavBtn'); if (navBtn && id === 'page-tools') navBtn.classList.add('active');
        try {
          if (tg && tg.BackButton) { if (id === 'page-tools') tg.BackButton.hide(); else tg.BackButton.show(); }
        } catch (e) {}
        try { window.scrollTo(0, 0); } catch (e2) {}
        if (LOADERS[id]) { try { LOADERS[id](); } catch (e3) {} }
      } catch (e) {}
    }
    function p2Back() {
      try {
        var prev = p2History.pop();
        if (prev) p2Show(prev, false);
        else if (p2Current && p2Current !== 'page-tools') p2Show('page-tools', false);
        else p2ShowSelf();
      } catch (e) {}
    }
    function p2ShowSelf() {
      try {
        if (window.CIANET_SELF_GATE && window.CIANET_SELF_GATE()) return;
        p2History = []; p2Current = null;
        var pages = document.querySelectorAll('.page');
        for (var i = 0; i < pages.length; i++) pages[i].classList.remove('active');
        var self = $('page-self'); if (self) self.classList.add('active');
        var navs = document.querySelectorAll('.nav-btn');
        for (var j = 0; j < navs.length; j++) navs[j].classList.toggle('active', navs[j].getAttribute('data-nav') === 'self');
        try { if (tg && tg.BackButton) tg.BackButton.hide(); } catch (e) {}
        try { window.scrollTo(0, 0); } catch (e2) {}
      } catch (e) {}
    }

    /* ---------- ساخت صفحه‌ها ---------- */
    function backBtn() { return '<button class="btn btn-dark btn-sm p2-back" type="button">‹ بازگشت</button>'; }
    function section(id, title, inner) {
      return '<section class="page" id="' + id + '" data-title="' + esc(title) + '">' +
        '<div class="page-head">' + backBtn() + '<h1>' + esc(title) + '</h1></div>' + inner + '</section>';
    }

    function buildTools() {
      try {
        var app = $('app'); if (!app) return false;
        if ($('page-tools')) return true;

        var grid = $('selfMenuGrid');
        /* دکمه «ابزارها» از قبل در منوی اصلی (index.html) هست؛ فقط اگر نبود اضافه کن تا تکراری نشود. */
        if (grid && !grid.querySelector('[data-p2page="page-tools"]')) {
          var btn = document.createElement('button');
          btn.className = 'menu-btn dark'; btn.type = 'button';
          btn.setAttribute('data-p2page', 'page-tools');
          btn.innerHTML = '<span class="ic-tile ic-white">' + (window.CIANET_ICONS ? window.CIANET_ICONS.tools : '') + '</span>☆ ابزارها ☆';
          grid.appendChild(btn);
        }

        var hub =
          '<div class="card"><h2> ابزارها</h2>' +
          '<p>ترجمه، ویس، دانلود، دوست و دشمن، امتیاز، یادآور و بقیه ابزارهای سلف — همه از اینجا.</p></div>' +
          '<div class="p2-grid">' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-translate">' + '<span class="ic-tile ic-pink">' + (window.CIANET_ICONS ? window.CIANET_ICONS.globe : '') + '</span>' + 'ترجمه</button>' +

          '<button class="menu-btn" type="button" data-p2page="page-p2-voice">' + '<span class="ic-tile ic-purple">' + (window.CIANET_ICONS ? window.CIANET_ICONS.mic : '') + '</span>' + 'ویس و متن</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-download">' + '<span class="ic-tile ic-green">' + (window.CIANET_ICONS ? window.CIANET_ICONS.download : '') + '</span>' + 'دانلودر</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-friends">' + '<span class="ic-tile ic-green">' + (window.CIANET_ICONS ? window.CIANET_ICONS.users : '') + '</span>' + 'دوست و دشمن</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-xp">' + '<span class="ic-tile ic-gold">' + (window.CIANET_ICONS ? window.CIANET_ICONS.gift : '') + '</span>' + 'امتیاز و چرخ شانس</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-keywords">' + '<span class="ic-tile ic-pink">' + (window.CIANET_ICONS ? window.CIANET_ICONS.bell : '') + '</span>' + 'هشدار کلمه</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-reminders">' + '<span class="ic-tile ic-white">' + (window.CIANET_ICONS ? window.CIANET_ICONS.clock : '') + '</span>' + 'یادآورها</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-giveaway">' + '<span class="ic-tile ic-purple">' + (window.CIANET_ICONS ? window.CIANET_ICONS.gift : '') + '</span>' + 'قرعه‌کشی</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-groups">' + '<span class="ic-tile ic-purple">' + (window.CIANET_ICONS ? window.CIANET_ICONS.shield : '') + '</span>' + 'مدیریت گروه</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-secretary">' + '<span class="ic-tile ic-pink">' + (window.CIANET_ICONS ? window.CIANET_ICONS.clipboard : '') + '</span>' + 'منشی و آفلاین</button>' +
          '<button class="menu-btn" type="button" data-p2page="page-p2-stats">' + '<span class="ic-tile ic-green">' + (window.CIANET_ICONS ? window.CIANET_ICONS.stats : '') + '</span>' + 'آمار و تگ</button>' +
          '<button class="menu-btn" type="button" id="p2BtnExtras">' + '<span class="ic-tile ic-gold">' + (window.CIANET_ICONS ? window.CIANET_ICONS.star : '') + '</span>' + 'ابزارهای بیشتر</button>' +
          '</div>' +
          '<div class="card hidden" id="p2AdminCard"><h2> ابزارهای ادمین</h2>' +
          '<div class="field"><label>ساخت کد تخفیف</label><div class="row">' +
          '<input class="input" id="p2DiscCode" placeholder="مثلاً CIA10" style="flex:1">' +
          '<input class="input" id="p2DiscPercent" type="number" min="1" max="100" placeholder="٪" style="max-width:90px">' +
          '<button class="btn btn-blue btn-sm" id="p2BtnDisc" type="button">ساخت</button></div></div>' +
          '<div class="row"><button class="btn btn-dark btn-sm" id="p2BtnBackup" type="button"> بکاپ گرفتن</button>' +
          '<button class="btn btn-dark btn-sm" id="p2BtnWeekly" type="button"> گزارش هفتگی</button></div>' +
          '<div class="p2-result" id="p2AdminOut" style="margin-top:10px"></div>' +
          '<div class="field" style="margin-top:12px"><label>ایموجی پرمیوم یک کلید</label><div class="row">' +
          '<input class="input" id="p2EmojiKey" placeholder="کلید، مثلاً wallet" style="flex:1">' +
          '<input class="input" id="p2EmojiVal" placeholder="ایموجی" style="max-width:90px">' +
          '<button class="btn btn-blue btn-sm" id="p2BtnEmoji" type="button">ثبت</button></div></div>' +
          '<div class="small muted" id="p2EmojiList">در حال بارگذاری ایموجی‌ها…</div></div>';

        var html = '';
        html += section('page-tools', 'ابزارها', hub);
        html += section('page-p2-translate', 'ترجمه',
          '<div class="card"><h2>🌐 ترجمه خودکار پیام‌ها</h2>' +
          '<p class="small">روشن باشد هر پیامی در گروه، کانال و پیوی بفرستی خودکار به زبان انتخاب‌شده ترجمه و ارسال می‌شود؛ خود دستورها ترجمه نمی‌شوند.</p>' +
          '<div class="row"><label class="row" style="gap:6px"><input type="checkbox" id="p2TrAutoOn"> ترجمه خودکار روشن</label></div>' +
          '<div class="field" style="margin-top:10px"><label>جستجوی زبان</label><input class="input" id="p2TrLangSearch" placeholder="مثلاً انگلیسی، پشتو، German، en"></div>' +
          '<div class="field"><label>زبان پیام‌های من</label><select class="input" id="p2TrOutLang"></select></div>' +
          '<div class="field"><label>زبان ترجمه ریپلای</label><select class="input" id="p2TrReplyLang"></select></div>' +
          '<p class="small muted">روی هر پیام ریپلای بزن و بنویس <code>.ترجمه</code> تا به زبان ریپلای ترجمه شود. دستور: <code>.ترجمه روشن</code> · <code>.ترجمه زبان انگلیسی</code> · <code>.ترجمه ریپلای زبان فارسی</code></p>' +
          '<div class="small" id="p2TrAutoStatus">در حال بارگذاری…</div></div>' +
          '<div class="card"><div class="field"><label>متن</label><textarea class="input" id="p2TrText" placeholder="متن را بنویسید…"></textarea></div>' +
          '<div class="field"><label>زبان مقصد</label><select class="input" id="p2TrLang"></select></div>' +
          '<button class="btn btn-blue btn-big" id="p2BtnTranslate" type="button"> ترجمه کن</button>' +
          '<div class="p2-result" id="p2TrOut" style="margin-top:12px"></div></div>');
        html += section('page-p2-voice', 'ویس و متن',
          '<div class="card"><h2> ویس به متن</h2><p>ویس را به سلف‌بات بفرستید و روی آن ریپلای بزنید: <code>.ویس به متن</code> — یا اگر فایل صوتی روی سرور دارید، مسیرش را بدهید.</p>' +
          '<div class="field"><label>مسیر فایل صوتی روی سرور (اختیاری)</label><input class="input" id="p2VoicePath" placeholder="/tmp/voice.ogg" dir="ltr"></div>' +
          '<button class="btn btn-blue" id="p2BtnTranscribe" type="button">تبدیل ویس به متن</button>' +
          '<div class="p2-result" id="p2VoiceOut" style="margin-top:12px"></div></div>' +
          '<div class="card"><h2> متن به ویس</h2><div class="field"><label>متن</label><textarea class="input" id="p2TtsText" placeholder="متن را بنویسید…"></textarea></div>' +
          '<div class="field"><label>زبان</label><select class="input" id="p2TtsLang"><option value="fa">فارسی</option><option value="en">انگلیسی</option><option value="ar">عربی</option><option value="tr">ترکی</option></select></div>' +
          '<button class="btn btn-blue" id="p2BtnTts" type="button">ساخت ویس</button>' +
          '<div class="p2-result" id="p2TtsOut" style="margin-top:12px"></div></div>');
        html += section('page-p2-download', 'دانلودر',
          '<div class="card"><div class="field"><label>لینک (اینستاگرام / یوتیوب / تیک‌تاک / تلگرام)</label><input class="input" id="p2DlUrl" placeholder="https://…" dir="ltr"></div>' +
          '<button class="btn btn-blue btn-big" id="p2BtnDl" type="button"> افزودن به صف دانلود</button>' +
          '<p class="small">دانلود واقعی روی سرور انجام می‌شود و فایل برای شما فرستاده می‌شود.</p></div>' +
          '<div class="card"><h2>صف دانلود</h2><div id="p2DlList"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-friends', 'دوست و دشمن',
          '<div class="card"><h2> دوست‌ها</h2><div class="row"><input class="input" id="p2FriendId" type="number" placeholder="آیدی عددی دوست" style="flex:1"><input class="input" id="p2FriendName" placeholder="نام (اختیاری)" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnFriendAdd" type="button"> افزودن</button></div>' +
          '<div id="p2FriendsList" style="margin-top:10px"><div class="empty">در حال بارگذاری…</div></div></div>' +
          '<div class="card"><h2> دشمن‌ها</h2><p class="small">فقط جواب خنثی — توهین ثبت نمی‌شود و پاسخ دشمن با محدودیت نرخ در سلف‌بات فرستاده می‌شود.</p>' +
          '<div class="row"><input class="input" id="p2EnemyId" type="number" placeholder="آیدی عددی" style="flex:1"><input class="input" id="p2EnemyName" placeholder="نام (اختیاری)" style="flex:1"><button class="btn btn-red btn-sm" id="p2BtnEnemyAdd" type="button"> افزودن</button></div>' +
          '<div class="field" style="margin-top:10px"><label>جواب خنثی دشمن</label><div class="row"><input class="input" id="p2EnemyReply" placeholder="در حال حاضر در دسترس نیستم " style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnEnemyReply" type="button"> ذخیره</button></div></div>' +
          '<div id="p2EnemiesList" style="margin-top:10px"><div class="empty">در حال بارگذاری…</div></div>' +
          '<div class="row" style="margin-top:8px"><button class="btn btn-dark btn-sm" id="p2BtnEnemyClear" type="button"> حذف همه دشمن‌ها</button></div></div>');
        html += section('page-p2-xp', 'امتیاز و چرخ شانس',
          '<div class="card center"><div class="muted small">سطح من</div><div style="font-size:30px;font-weight:900" id="p2XpLevel">—</div>' +
          '<div class="muted small"><span id="p2XpTotal">—</span> امتیاز · رتبه <span id="p2XpRank">—</span></div>' +
          '<div class="p2-xpbar"><i id="p2XpBar" style="width:0%"></i></div>' +
          '<div class="muted small"><span id="p2XpIn">—</span> / <span id="p2XpNext">—</span> تا سطح بعد</div></div>' +
          '<div class="card center"><div class="p2-wheel"></div><div class="p2-prize" id="p2WheelPrize">امروز هنوز نچرخانده‌اید</div>' +
          '<button class="btn btn-yellow btn-big" id="p2BtnWheel" type="button"> چرخاندن چرخ شانس</button>' +
          '<p class="small" id="p2WheelNote">روزی یک بار؛ جایزه: امتیاز، تخفیف یا روز اشتراک.</p></div>' +
          '<div class="card"><h2> جدول امتیاز</h2><div id="p2Board"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-keywords', 'هشدار کلمه',
          '<div class="card"><p>کلمه‌ها را ثبت کنید؛ وقتی اسمتان یا آن کلمه در گروه‌ها گفته شد، نوتیف می‌آید.</p>' +
          '<div class="row"><input class="input" id="p2KwInput" placeholder="کلمه کلیدی…" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnKwAdd" type="button"> افزودن</button></div>' +
          '<div id="p2KwList" style="margin-top:12px"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-reminders', 'یادآورها',
          '<div class="card"><div class="field"><label>متن یادآور</label><input class="input" id="p2RemText" placeholder="مثلاً تماس با پشتیبانی"></div>' +
          '<div class="field"><label>زمان</label><input class="input" id="p2RemTime" type="datetime-local" dir="ltr"></div>' +
          '<button class="btn btn-blue btn-big" id="p2BtnRemAdd" type="button">⏰ ثبت یادآور</button></div>' +
          '<div class="card"><h2>یادآورهای من</h2><div id="p2RemList"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-giveaway', 'قرعه‌کشی',
          '<div class="card"><h2> ساخت قرعه‌کشی</h2><div class="field"><label>عنوان</label><input class="input" id="p2GvTitle" placeholder="عنوان قرعه‌کشی"></div>' +
          '<div class="field"><label>جایزه</label><input class="input" id="p2GvPrize" placeholder="جایزه"></div>' +
          '<button class="btn btn-blue btn-big" id="p2BtnGvCreate" type="button">ساخت قرعه‌کشی</button></div>' +
          '<div class="card"><h2>قرعه‌کشی‌های من</h2><div id="p2GvList"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-groups', 'مدیریت گروه',
          '<div class="card"><h2> ضداسپم گروه</h2>' +
          '<div class="field"><label>شناسه گروه (مثل -1001234567890)</label><input class="input" id="p2GrpChat" placeholder="-100…" dir="ltr"></div>' +
          '<div class="row"><label class="row" style="gap:6px"><input type="checkbox" id="p2GrpSpam"> ضداسپم</label>' +
          '<label class="row" style="gap:6px"><input type="checkbox" id="p2GrpLink"> ضدلینک</label></div>' +
          '<div class="row" style="margin-top:10px"><div class="field" style="flex:1"><label>حد اخطار</label><input class="input" id="p2GrpWarn" type="number" value="3" min="1" max="10"></div>' +
          '<div class="field" style="flex:1"><label>سکوت (دقیقه)</label><input class="input" id="p2GrpMute" type="number" value="10" min="1" max="1440"></div></div>' +
          '<div class="field"><label>پیام خوش‌آمد (اختیاری)</label><input class="input" id="p2GrpWelcome" placeholder="خوش آمدید!"></div>' +
          '<div class="row"><button class="btn btn-blue" id="p2BtnGrpSave" type="button"> ذخیره تنظیمات</button>' +
          '<button class="btn btn-dark" id="p2BtnGrpLoad" type="button"> نمایش</button></div></div>' +
          '<div class="card"><h2>↗ فوروارد خودکار</h2><div class="row"><input class="input" id="p2FwFrom" placeholder="چت مبدا" dir="ltr" style="flex:1"><input class="input" id="p2FwTo" placeholder="چت مقصد" dir="ltr" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnFwAdd" type="button"> افزودن</button></div>' +
          '<div class="field" style="margin-top:10px"><label>کلمات کلیدی (با کاما جدا کنید؛ خالی یعنی همه پیام‌ها)</label><input class="input" id="p2FwKw" placeholder="مثلاً خبر، فروش"></div>' +
          '<div id="p2FwList" style="margin-top:10px"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-secretary', 'منشی و آفلاین',
          '<div class="card"><h2> حالت آفلاین (غایب)</h2><div class="row"><label class="row" style="gap:6px"><input type="checkbox" id="p2AfkOn"> من غایبم (آفلاین)</label></div>' +
          '<div class="field" style="margin-top:10px"><label>پیام غیبت</label><input class="input" id="p2AfkMsg" placeholder="در حال حاضر در دسترس نیستم"></div>' +
          '<button class="btn btn-blue" id="p2BtnAfk" type="button"> ذخیره آفلاین</button></div>' +
          '<div class="card"><h2> منشی خودکار</h2><div class="row"><label class="row" style="gap:6px"><input type="checkbox" id="p2SecOn"> منشی فعال باشد</label></div>' +
          '<div class="row" style="margin-top:10px"><div class="field" style="flex:1"><label>شروع کار</label><input class="input" id="p2SecStart" value="09:00" dir="ltr"></div>' +
          '<div class="field" style="flex:1"><label>پایان کار</label><input class="input" id="p2SecEnd" value="18:00" dir="ltr"></div></div>' +
          '<div class="field"><label>پیام خوش‌آمد منشی</label><input class="input" id="p2SecWelcome" placeholder="سلام! پیام شما ثبت شد"></div>' +
          '<div class="field"><label>پیام خارج از ساعت کاری</label><input class="input" id="p2SecAway" placeholder="الان خارج از ساعت کاری هستم"></div>' +
          '<button class="btn btn-blue" id="p2BtnSec" type="button"> ذخیره منشی</button></div>' +
          '<div class="card"><h2> پاسخ‌های خودکار</h2><div class="row"><input class="input" id="p2ArTrigger" placeholder="کلمه محرک" style="flex:1"><input class="input" id="p2ArReply" placeholder="پاسخ" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnArAdd" type="button"> افزودن</button></div>' +
          '<div id="p2ArList" style="margin-top:10px"><div class="empty">در حال بارگذاری…</div></div></div>');
        html += section('page-p2-stats', 'آمار و تگ',
          '<div class="card"><h2> آمار من</h2><div id="p2StatsBox"><div class="empty">در حال بارگذاری…</div></div></div>' +
          '<div class="card"><h2> تگ‌ها</h2><div class="row"><input class="input" id="p2TagRef" placeholder="آیدی چت/کاربر" dir="ltr" style="flex:1"><input class="input" id="p2TagName" placeholder="تگ، مثلاً vip" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnTagAdd" type="button"> افزودن</button></div>' +
          '<div id="p2TagList" style="margin-top:12px"></div></div>' +
          '<div class="card"><h2> نمایندگی</h2><div class="kv"><span>کد نمایندگی من</span><b id="p2ResCode">—</b></div>' +
          '<div class="kv"><span>سطح در درخت</span><b id="p2ResLevel">—</b></div>' +
          '<div class="kv"><span>زیرمجموعه مستقیم</span><b id="p2ResCount">—</b></div>' +
          '<div class="field" style="margin-top:10px"><label>پیوستن به زیرمجموعه نماینده (آیدی نماینده)</label><div class="row"><input class="input" id="p2ResParent" type="number" placeholder="آیدی نماینده" style="flex:1"><button class="btn btn-blue btn-sm" id="p2BtnResJoin" type="button">پیوستن</button></div></div></div>' +
          '<div class="card"><h2> ورود دومرحله‌ای (2FA)</h2><div class="kv"><span>وضعیت</span><b id="p2FaStatus">—</b></div>' +
          '<div class="row"><button class="btn btn-blue btn-sm" id="p2BtnFaSetup" type="button">ساخت رمز 2FA</button></div>' +
          '<div class="p2-result" id="p2FaSecret" style="margin-top:10px"></div>' +
          '<div class="field" style="margin-top:10px"><label>کد ۶ رقمی برای فعال‌سازی</label><div class="row"><input class="input" id="p2FaCode" placeholder="123456" dir="ltr" style="flex:1;max-width:160px"><button class="btn btn-blue btn-sm" id="p2BtnFaVerify" type="button"> تایید و فعال‌سازی</button></div></div></div>' +
          '<div class="card"><h2> سشن‌ها</h2><div id="p2SessionsBox"><div class="empty">در حال بارگذاری…</div></div></div>');

        var tmp = document.createElement('div');
        tmp.innerHTML = html;
        while (tmp.firstChild) app.appendChild(tmp.firstChild);
        return true;
      } catch (e) { return false; }
    }

    /* ---------- رندر لیست‌ها ---------- */
    function kvRow(label, value, delBtn) {
      return '<div class="kv"><span>' + esc(label) + '</span><span>' + value +
        (delBtn ? ' <button class="btn btn-red btn-sm" type="button" data-p2del="' + delBtn + '"></button>' : '') + '</span></div>';
    }
    function emptyHtml(icon, text) { return '<div class="empty"><span class="big">' + icon + '</span>' + esc(text) + '</div>'; }

    function loadDownloads() {
      var box = $('p2DlList'); if (!box) return;
      p2api('/download/list').then(function (r) {
        var items = r.items || [];
        box.innerHTML = items.length ? items.map(function (d) {
          return '<div class="kv"><span>' + esc(d.platform || 'link') + ' · ' + esc((d.url || '').slice(0, 40)) + '</span><b>' + esc(d.status || '') + '</b></div>';
        }).join('') : emptyHtml('', 'هنوز دانلودی ثبت نشده است.');
      }).catch(function () { box.innerHTML = emptyHtml('', 'لیست دانلود بارگذاری نشد.'); });
    }
    function loadFriends() {
      var fb = $('p2FriendsList'), eb = $('p2EnemiesList');
      if (fb) p2api('/friends').then(function (r) {
        var items = r.items || [];
        fb.innerHTML = items.length ? items.map(function (f) {
          return kvRow(f.friend_name || ('آیدی ' + f.friend_id), '<b>' + esc(String(f.friend_id)) + '</b>', 'friend:' + f.id);
        }).join('') : emptyHtml('', 'دوستی ثبت نشده است.');
      }).catch(function () { fb.innerHTML = emptyHtml('', 'لیست دوست‌ها بارگذاری نشد.'); });
      if (eb) p2api('/enemies').then(function (r) {
        var items = r.items || [];
        eb.innerHTML = items.length ? items.map(function (f) {
          return kvRow(f.target_name || ('آیدی ' + f.target_id), '<b>' + esc(String(f.target_id)) + '</b>', 'enemy:' + f.id);
        }).join('') : emptyHtml('', 'دشمنی ثبت نشده است.');
      }).catch(function () { eb.innerHTML = emptyHtml('', 'لیست دشمن‌ها بارگذاری نشد.'); });
      p2api('/enemy-reply').then(function (r) {
        var inp = $('p2EnemyReply'); if (inp && r.reply) inp.value = r.reply;
      }).catch(function () {});
    }
    function loadXP() {
      p2api('/xp').then(function (r) {
        var lvl = $('p2XpLevel'); if (lvl) lvl.textContent = 'سطح ' + fa(r.level || 1);
        var tot = $('p2XpTotal'); if (tot) tot.textContent = fa(r.xp || 0);
        var rank = $('p2XpRank'); if (rank) rank.textContent = r.rank ? fa(r.rank) : '—';
        var bar = $('p2XpBar');
        if (bar) {
          var pct = (r.xp_in_level != null && r.xp_to_next) ? Math.round(100 * r.xp_in_level / (r.xp_in_level + r.xp_to_next)) : 0;
          bar.style.width = Math.max(0, Math.min(100, pct)) + '%';
        }
        var xin = $('p2XpIn'); if (xin) xin.textContent = fa(r.xp_in_level || 0);
        var xn = $('p2XpNext'); if (xn) xn.textContent = fa(r.xp_to_next || 0);
      }).catch(function () {});
      p2api('/leaderboard').then(function (r) {
        var box = $('p2Board'); if (!box) return;
        var items = r.board || [];
        box.innerHTML = items.length ? items.map(function (u) {
          return '<div class="p2-lb-row' + (u.is_me ? ' me' : '') + '"><span class="p2-lb-rank">' + fa(u.rank) + '</span>' +
            '<span class="nm">' + (u.is_me ? 'شما' : ('کاربر ' + esc(String(u.user_id)))) + ' · سطح ' + fa(u.level) + '</span>' +
            '<span class="xp">' + fa(u.xp) + ' </span></div>';
        }).join('') : emptyHtml('', 'هنوز امتیازی ثبت نشده است.');
      }).catch(function () { var b = $('p2Board'); if (b) b.innerHTML = emptyHtml('', 'جدول امتیاز بارگذاری نشد.'); });
      p2api('/wheel/status').then(function (r) {
        var p = $('p2WheelPrize'); if (p) p.textContent = r.spun_today ? ('جایزه امروز شما: ' + (r.today_prize || '—')) : 'امروز هنوز نچرخانده‌اید';
        var b = $('p2BtnWheel'); if (b) b.disabled = !!r.spun_today;
      }).catch(function () {});
    }
    function loadKeywords() {
      var box = $('p2KwList'); if (!box) return;
      p2api('/keyword-alerts').then(function (r) {
        var items = r.keywords || [];
        box.innerHTML = items.length ? items.map(function (k) {
          return '<span class="p2-tagchip"> ' + esc(k) + ' <button type="button" data-p2del="kw:' + esc(k) + '"></button></span>';
        }).join('') : emptyHtml('', 'کلمه‌ای ثبت نشده است.');
      }).catch(function () { box.innerHTML = emptyHtml('', 'کلمه‌ها بارگذاری نشدند.'); });
    }
    function loadReminders() {
      var box = $('p2RemList'); if (!box) return;
      p2api('/reminders').then(function (r) {
        var items = r.items || [];
        box.innerHTML = items.length ? items.map(function (m) {
          return kvRow(m.text || '', '<span class="muted small">' + esc(m.remind_at || '') + '</span>', 'rem:' + m.id);
        }).join('') : emptyHtml('⏰', 'یادآوری ثبت نشده است.');
      }).catch(function () { box.innerHTML = emptyHtml('⏰', 'یادآورها بارگذاری نشدند.'); });
    }
    function loadGiveaway() {
      var box = $('p2GvList'); if (!box) return;
      p2api('/giveaway/list').then(function (r) {
        var items = r.items || [];
        box.innerHTML = items.length ? items.map(function (g) {
          var open = g.status === 'open';
          return '<div class="card" style="margin-bottom:8px"><div class="row between"><b>' + esc(g.title || '') + '</b><span class="p2-pill' + (open ? '' : ' off') + '">' + (open ? 'باز' : 'قرعه‌کشی‌شده') + '</span></div>' +
            '<p>جایزه: ' + esc(g.prize || '—') + ' · شرکت‌کننده: ' + fa(g.entries || 0) + (g.winner ? ' · برنده: ' + esc(String(g.winner)) : '') + '</p>' +
            (open ? '<div class="row"><button class="btn btn-blue btn-sm" type="button" data-p2gv-enter="' + g.id + '">شرکت کردن</button>' +
            '<button class="btn btn-dark btn-sm" type="button" data-p2gv-draw="' + g.id + '"> قرعه‌کشی</button></div>' : '') + '</div>';
        }).join('') : emptyHtml('', 'قرعه‌کشی‌ای نساخته‌اید.');
      }).catch(function () { box.innerHTML = emptyHtml('', 'قرعه‌کشی‌ها بارگذاری نشدند.'); });
    }
    function loadForward() {
      var box = $('p2FwList'); if (!box) return;
      p2api('/auto-forward').then(function (r) {
        var items = r.items || [];
        box.innerHTML = items.length ? items.map(function (f) {
          return kvRow(esc(f.source_chat) + ' ← ' + esc(f.target_chat),
            '<span class="muted small">' + esc((f.keywords || []).join('، ') || 'همه پیام‌ها') + '</span>', 'fw:' + f.id);
        }).join('') : emptyHtml('↗', 'قانون فورواردی ثبت نشده است.');
      }).catch(function () { box.innerHTML = emptyHtml('↗', 'قوانین بارگذاری نشدند.'); });
    }
    function loadSecretary() {
      p2api('/afk').then(function (r) {
        var a = r.afk || {};
        var on = $('p2AfkOn'); if (on) on.checked = !!a.enabled;
        var msg = $('p2AfkMsg'); if (msg && a.message) msg.value = a.message;
      }).catch(function () {});
      p2api('/secretary').then(function (r) {
        var s = r.secretary || {};
        var on = $('p2SecOn'); if (on) on.checked = !!s.enabled;
        var st = $('p2SecStart'); if (st && s.work_start) st.value = s.work_start;
        var en = $('p2SecEnd'); if (en && s.work_end) en.value = s.work_end;
        var w = $('p2SecWelcome'); if (w && s.welcome_message) w.value = s.welcome_message;
        var aw = $('p2SecAway'); if (aw && s.away_message) aw.value = s.away_message;
      }).catch(function () {});
      var box = $('p2ArList'); if (!box) return;
      p2api('/auto-replies').then(function (r) {
        var items = r.items || [];
        box.innerHTML = items.length ? items.map(function (a) {
          return kvRow(a.trigger || '', '<span class="muted small">' + esc(a.reply || '') + '</span>', 'ar:' + a.id);
        }).join('') : emptyHtml('', 'پاسخ خودکاری ثبت نشده است.');
      }).catch(function () { box.innerHTML = emptyHtml('', 'پاسخ‌ها بارگذاری نشدند.'); });
    }
    function loadStats() {
      var box = $('p2StatsBox');
      if (box) p2api('/stats').then(function (r) {
        var s = r.stats || {};
        box.innerHTML =
          '<div class="grid2">' +
          '<div class="stat"><div class="n">' + fa(s.friends || 0) + '</div><div class="l">دوست</div></div>' +
          '<div class="stat"><div class="n">' + fa(s.enemies || 0) + '</div><div class="l">دشمن</div></div>' +
          '<div class="stat"><div class="n">' + fa(s.xp || 0) + '</div><div class="l">امتیاز (سطح ' + fa(s.level || 1) + ')</div></div>' +
          '<div class="stat"><div class="n">' + fa(s.reminders || 0) + '</div><div class="l">یادآور</div></div>' +
          '<div class="stat"><div class="n">' + fa(s.giveaways || 0) + '</div><div class="l">قرعه‌کشی</div></div>' +
          '<div class="stat"><div class="n">' + fa(s.keyword_alerts || 0) + '</div><div class="l">کلمه هشدار</div></div></div>';
      }).catch(function () { box.innerHTML = emptyHtml('', 'آمار بارگذاری نشد.'); });
      var tb = $('p2TagList');
      if (tb) p2api('/tags').then(function (r) {
        var items = r.items || [];
        tb.innerHTML = items.length ? items.map(function (t) {
          return '<span class="p2-tagchip"> ' + esc(t.tag) + ' · ' + esc(t.ref_id) + ' <button type="button" data-p2del="tag:' + t.id + '"></button></span>';
        }).join('') : emptyHtml('', 'تگی ثبت نشده است.');
      }).catch(function () {});
      p2api('/reseller/tree').then(function (r) {
        var c = $('p2ResCode'); if (c) c.textContent = r.code || '—';
        var l = $('p2ResLevel'); if (l) l.textContent = fa(r.level || 0);
        var n = $('p2ResCount'); if (n) n.textContent = fa(r.direct_count || 0);
      }).catch(function () {});
      p2api('/2fa/status').then(function (r) {
        var s = $('p2FaStatus'); if (s) s.textContent = r.enabled ? ' فعال' : ' غیرفعال';
      }).catch(function () {});
      var sb = $('p2SessionsBox');
      if (sb) p2api('/sessions').then(function (r) {
        var live = r.live_sessions || [];
        sb.innerHTML = live.length ? live.map(function (s) {
          return '<div class="kv"><span>' + esc(s.tag || s.account_type || 'سشن') + '</span><span class="muted small">' + esc(s.phone || '') + '</span></div>';
        }).join('') : emptyHtml('', 'سشنی ثبت نشده است.');
      }).catch(function () { sb.innerHTML = emptyHtml('', 'سشن‌ها بارگذاری نشدند.'); });
    }
    function loadAdminCard() {
      if (!INIT_DATA) return;
      fetch('/api/miniapp/me', { headers: { 'X-Telegram-Init-Data': INIT_DATA } })
        .then(function (r) { return r.ok ? r.json() : {}; })
        .then(function (me) {
          if (!me || !me.is_admin) return;
          var card = $('p2AdminCard'); if (card) card.classList.remove('hidden');
          p2api('/premium-emoji').then(function (r) {
            var el = $('p2EmojiList'); if (!el) return;
            var map = r.map || {};
            var keys = Object.keys(map).slice(0, 12);
            el.textContent = keys.length ? keys.map(function (k) { return k + ' ' + (map[k].emoji || ''); }).join(' · ') : 'هنوز ایموجی خاصی ثبت نشده است.';
          }).catch(function () {});
        }).catch(function () {});
    }

    var TR_LANGS = [{"code": "fa", "name_fa": "فارسی", "name_en": "Persian"}, {"code": "ps", "name_fa": "پشتو", "name_en": "Pashto"}, {"code": "en", "name_fa": "انگلیسی", "name_en": "English"}, {"code": "ar", "name_fa": "عربی", "name_en": "Arabic"}, {"code": "tr", "name_fa": "ترکی", "name_en": "Turkish"}, {"code": "ur", "name_fa": "اردو", "name_en": "Urdu"}, {"code": "ru", "name_fa": "روسی", "name_en": "Russian"}, {"code": "de", "name_fa": "آلمانی", "name_en": "German"}, {"code": "fr", "name_fa": "فرانسوی", "name_en": "French"}, {"code": "es", "name_fa": "اسپانیایی", "name_en": "Spanish"}, {"code": "it", "name_fa": "ایتالیایی", "name_en": "Italian"}, {"code": "pt", "name_fa": "پرتغالی", "name_en": "Portuguese"}, {"code": "nl", "name_fa": "هلندی", "name_en": "Dutch"}, {"code": "hi", "name_fa": "هندی", "name_en": "Hindi"}, {"code": "bn", "name_fa": "بنگالی", "name_en": "Bengali"}, {"code": "zh-CN", "name_fa": "چینی", "name_en": "Chinese"}, {"code": "ja", "name_fa": "ژاپنی", "name_en": "Japanese"}, {"code": "ko", "name_fa": "کره‌ای", "name_en": "Korean"}, {"code": "id", "name_fa": "اندونزیایی", "name_en": "Indonesian"}, {"code": "ms", "name_fa": "مالایی", "name_en": "Malay"}, {"code": "th", "name_fa": "تایلندی", "name_en": "Thai"}, {"code": "vi", "name_fa": "ویتنامی", "name_en": "Vietnamese"}, {"code": "uk", "name_fa": "اوکراینی", "name_en": "Ukrainian"}, {"code": "pl", "name_fa": "لهستانی", "name_en": "Polish"}, {"code": "sv", "name_fa": "سوئدی", "name_en": "Swedish"}, {"code": "da", "name_fa": "دانمارکی", "name_en": "Danish"}, {"code": "no", "name_fa": "نروژی", "name_en": "Norwegian"}, {"code": "fi", "name_fa": "فنلاندی", "name_en": "Finnish"}, {"code": "cs", "name_fa": "چکی", "name_en": "Czech"}, {"code": "el", "name_fa": "یونانی", "name_en": "Greek"}, {"code": "he", "name_fa": "عبری", "name_en": "Hebrew"}, {"code": "az", "name_fa": "آذربایجانی", "name_en": "Azerbaijani"}, {"code": "kk", "name_fa": "قزاقی", "name_en": "Kazakh"}, {"code": "uz", "name_fa": "ازبکی", "name_en": "Uzbek"}, {"code": "tg", "name_fa": "تاجیکی", "name_en": "Tajik"}, {"code": "ku", "name_fa": "کردی", "name_en": "Kurdish"}, {"code": "am", "name_fa": "امهری", "name_en": "Amharic"}, {"code": "sw", "name_fa": "سواحیلی", "name_en": "Swahili"}, {"code": "fil", "name_fa": "فیلیپینی", "name_en": "Filipino"}, {"code": "ro", "name_fa": "رومانیایی", "name_en": "Romanian"}, {"code": "hu", "name_fa": "مجاری", "name_en": "Hungarian"}, {"code": "bg", "name_fa": "بلغاری", "name_en": "Bulgarian"}, {"code": "sr", "name_fa": "صربی", "name_en": "Serbian"}, {"code": "hr", "name_fa": "کرواتی", "name_en": "Croatian"}, {"code": "sk", "name_fa": "اسلواکی", "name_en": "Slovak"}, {"code": "lt", "name_fa": "لیتوانیایی", "name_en": "Lithuanian"}, {"code": "lv", "name_fa": "لتونیایی", "name_en": "Latvian"}, {"code": "et", "name_fa": "استونیایی", "name_en": "Estonian"}, {"code": "ka", "name_fa": "گرجی", "name_en": "Georgian"}, {"code": "hy", "name_fa": "ارمنی", "name_en": "Armenian"}, {"code": "mn", "name_fa": "مغولی", "name_en": "Mongolian"}, {"code": "ne", "name_fa": "نپالی", "name_en": "Nepali"}, {"code": "si", "name_fa": "سینهالی", "name_en": "Sinhala"}, {"code": "ta", "name_fa": "تامیلی", "name_en": "Tamil"}, {"code": "te", "name_fa": "تلوگو", "name_en": "Telugu"}, {"code": "ml", "name_fa": "مالایالام", "name_en": "Malayalam"}, {"code": "mr", "name_fa": "مراتی", "name_en": "Marathi"}, {"code": "gu", "name_fa": "گجراتی", "name_en": "Gujarati"}, {"code": "pa", "name_fa": "پنجابی", "name_en": "Punjabi"}];
    var trSettings = { enabled: false, out_lang: 'en', reply_lang: 'fa' };
    function fillLangSelect(id, selected, query) {
      var sel = $(id); if (!sel) return;
      var q = String(query || '').trim().toLowerCase();
      var keep = selected || sel.value;
      sel.innerHTML = '';
      TR_LANGS.forEach(function (l) {
        if (q && l.name_fa.indexOf(q) === -1 &&
            l.name_en.toLowerCase().indexOf(q) === -1 &&
            l.code.toLowerCase() !== q && l.code !== keep) return;
        var o = document.createElement('option');
        o.value = l.code; o.textContent = l.name_fa + ' (' + l.name_en + ')';
        sel.appendChild(o);
      });
      if (keep) sel.value = keep;
    }
    function renderTranslateSettings() {
      var on = $('p2TrAutoOn'); if (on) on.checked = !!trSettings.enabled;
      var q = val('p2TrLangSearch');
      fillLangSelect('p2TrOutLang', trSettings.out_lang, q);
      fillLangSelect('p2TrReplyLang', trSettings.reply_lang, q);
      fillLangSelect('p2TrLang', trSettings.reply_lang, q);
      var st = $('p2TrAutoStatus');
      if (st) st.textContent = trSettings.enabled
        ? '🟢 روشن — پیام‌هات به «' + (trSettings.out_lang_fa || trSettings.out_lang) + '» ترجمه می‌شود؛ ریپلای به «' + (trSettings.reply_lang_fa || trSettings.reply_lang) + '».'
        : '⚪ خاموش — زبان پیام‌ها: ' + (trSettings.out_lang_fa || trSettings.out_lang) + '؛ زبان ریپلای: ' + (trSettings.reply_lang_fa || trSettings.reply_lang) + '.';
    }
    function loadTranslateSettings() {
      renderTranslateSettings();
      if (!INIT_DATA) return;
      api('/api/miniapp/translate-settings').then(function (r) {
        if (r && r.languages && r.languages.length) TR_LANGS = r.languages;
        trSettings = r || trSettings; renderTranslateSettings();
      }).catch(function () {});
    }
    function saveTranslateSettings(body) {
      if (!INIT_DATA) { toast('اول با تلگرام وارد مینی‌اپ شو'); loadTranslateSettings(); return; }
      api('/api/miniapp/translate-settings', { method: 'POST', body: body })
        .then(function (r) {
          trSettings = r || trSettings; renderTranslateSettings();
          toast(trSettings.enabled ? '🌐 ترجمه خودکار روشن شد' : 'تنظیم ترجمه ذخیره شد');
        })
        .catch(function (err) { toast(err.message || 'ذخیره نشد'); loadTranslateSettings(); });
    }

    LOADERS = {
      'page-p2-download': loadDownloads,
      'page-p2-friends': loadFriends,
      'page-p2-xp': loadXP,
      'page-p2-keywords': loadKeywords,
      'page-p2-reminders': loadReminders,
      'page-p2-giveaway': loadGiveaway,
      'page-p2-groups': loadForward,
      'page-p2-secretary': loadSecretary,
      'page-p2-stats': loadStats,
      'page-p2-translate': loadTranslateSettings
    };

    /* ---------- رویدادها ---------- */
    function on(id, event, fn) {
      try { var e = $(id); if (e) e.addEventListener(event, fn); } catch (err) {}
    }
    function bindEvents() {
      try {
        document.addEventListener('click', function (ev) {
          try {
            var t = ev.target && ev.target.closest ? ev.target.closest('[data-p2page]') : null;
            if (t) { p2Show(t.getAttribute('data-p2page')); return; }
            var b = ev.target && ev.target.closest ? ev.target.closest('.p2-back') : null;
            if (b) { p2Back(); return; }
            var del = ev.target && ev.target.closest ? ev.target.closest('[data-p2del]') : null;
            if (del) { handleDelete(del.getAttribute('data-p2del')); return; }
            var ent = ev.target && ev.target.closest ? ev.target.closest('[data-p2gv-enter]') : null;
            if (ent) {
              p2api('/giveaway/enter', { method: 'POST', body: { giveaway_id: Number(ent.getAttribute('data-p2gv-enter')) } })
                .then(function () { toast('در قرعه‌کشی شرکت کردید '); loadGiveaway(); })
                .catch(function (err) { toast(err.message || 'شرکت کردن انجام نشد'); });
              return;
            }
            var dr = ev.target && ev.target.closest ? ev.target.closest('[data-p2gv-draw]') : null;
            if (dr) {
              var gid = Number(dr.getAttribute('data-p2gv-draw'));
              askConfirm('قرعه‌کشی؟', 'برنده به‌صورت تصادفی انتخاب می‌شود و قرعه‌کشی بسته می‌شود.', function () {
                p2api('/giveaway/draw', { method: 'POST', body: { giveaway_id: gid } })
                  .then(function (r) { toast(' برنده: ' + (r.winner_text || '—')); loadGiveaway(); })
                  .catch(function (err) { toast(err.message || 'قرعه‌کشی انجام نشد'); });
              });
              return;
            }
          } catch (e) {}
        });

        on('p2BtnTranslate', 'click', function () {
          var out = $('p2TrOut'); if (out) out.textContent = 'در حال ترجمه…';
          p2api('/translate', { method: 'POST', body: { text: val('p2TrText'), target_lang: val('p2TrLang') } })
            .then(function (r) { if (out) out.textContent = r.translated_text || '—'; })
            .catch(function (err) { if (out) out.textContent = err.message || 'ترجمه انجام نشد.'; });
        });
        on('p2TrAutoOn', 'change', function () {
          saveTranslateSettings({ enabled: !!$('p2TrAutoOn').checked });
        });
        on('p2TrOutLang', 'change', function () {
          saveTranslateSettings({ out_lang: val('p2TrOutLang') });
        });
        on('p2TrReplyLang', 'change', function () {
          saveTranslateSettings({ reply_lang: val('p2TrReplyLang') });
        });
        on('p2TrLangSearch', 'input', function () { renderTranslateSettings(); });
        on('p2BtnTranscribe', 'click', function () {
          var out = $('p2VoiceOut'); if (out) out.textContent = 'در حال بررسی…';
          p2api('/voice/transcribe', { method: 'POST', body: { local_path: val('p2VoicePath') } })
            .then(function (r) { if (out) out.textContent = r.text || r.instruction || '—'; })
            .catch(function (err) { if (out) out.textContent = err.message || 'تبدیل انجام نشد.'; });
        });
        on('p2BtnTts', 'click', function () {
          var out = $('p2TtsOut'); if (out) out.textContent = 'در حال ساخت ویس…';
          p2api('/voice/tts', { method: 'POST', body: { text: val('p2TtsText'), lang: val('p2TtsLang') } })
            .then(function (r) { if (out) out.textContent = r.note || r.audio_path || 'در صف قرار گرفت '; toast('ویس ساخته شد '); })
            .catch(function (err) { if (out) out.textContent = err.message || 'ساخت ویس انجام نشد.'; });
        });
        on('p2BtnDl', 'click', function () {
          var url = val('p2DlUrl').trim();
          if (!url) { toast('اول لینک را وارد کنید'); return; }
          p2api('/download', { method: 'POST', body: { url: url } })
            .then(function (r) { toast('در صف دانلود قرار گرفت  (' + (r.platform || '') + ')'); loadDownloads(); })
            .catch(function (err) { toast(err.message || 'افزودن به صف انجام نشد'); });
        });
        on('p2BtnFriendAdd', 'click', function () {
          var fid = Number(val('p2FriendId'));
          if (!fid) { toast('آیدی عددی دوست را وارد کنید'); return; }
          p2api('/friends', { method: 'POST', body: { friend_id: fid, friend_name: val('p2FriendName') } })
            .then(function () { toast('دوست اضافه شد '); loadFriends(); })
            .catch(function (err) { toast(err.message || 'افزودن دوست انجام نشد'); });
        });
        on('p2BtnEnemyAdd', 'click', function () {
          var tid = Number(val('p2EnemyId'));
          if (!tid) { toast('آیدی عددی را وارد کنید'); return; }
          p2api('/enemies', { method: 'POST', body: { target_id: tid, target_name: val('p2EnemyName') } })
            .then(function () { toast('دشمن اضافه شد'); loadFriends(); })
            .catch(function (err) { toast(err.message || 'افزودن دشمن انجام نشد'); });
        });
        on('p2BtnEnemyReply', 'click', function () {
          p2api('/enemy-reply', { method: 'POST', body: { reply: val('p2EnemyReply') } })
            .then(function () { toast('جواب دشمن ذخیره شد '); })
            .catch(function (err) { toast(err.message || 'ذخیره نشد'); });
        });
        on('p2BtnEnemyClear', 'click', function () {
          askConfirm('حذف همه دشمن‌ها؟', 'همه دشمن‌ها از لیست شما حذف می‌شوند.', function () {
            p2api('/enemies/delete', { method: 'POST', body: { all: true } })
              .then(function () { toast('همه دشمن‌ها حذف شدند'); loadFriends(); })
              .catch(function (err) { toast(err.message || 'حذف انجام نشد'); });
          });
        });
        on('p2BtnWheel', 'click', function () {
          p2api('/wheel/spin', { method: 'POST', body: {} })
            .then(function (r) {
              toast(' جایزه شما: ' + (r.prize || '—'));
              var p = $('p2WheelPrize'); if (p) p.textContent = 'جایزه امروز شما: ' + (r.prize || '—');
              loadXP();
            })
            .catch(function (err) { toast(err.message || 'چرخاندن انجام نشد'); });
        });
        on('p2BtnKwAdd', 'click', function () {
          var kw = val('p2KwInput').trim();
          if (!kw) { toast('کلمه را وارد کنید'); return; }
          p2api('/keyword-alerts', { method: 'POST', body: { keyword: kw } })
            .then(function () { toast('کلمه اضافه شد '); var i = $('p2KwInput'); if (i) i.value = ''; loadKeywords(); })
            .catch(function (err) { toast(err.message || 'افزودن کلمه انجام نشد'); });
        });
        on('p2BtnRemAdd', 'click', function () {
          var text = val('p2RemText').trim(), when = val('p2RemTime');
          if (!text || !when) { toast('متن و زمان یادآور را وارد کنید'); return; }
          var iso = when.length === 16 ? when + ':00Z' : when;
          p2api('/reminders', { method: 'POST', body: { text: text, remind_at: iso } })
            .then(function () { toast('یادآور ثبت شد '); loadReminders(); })
            .catch(function (err) { toast(err.message || 'ثبت یادآور انجام نشد'); });
        });
        on('p2BtnGvCreate', 'click', function () {
          var title = val('p2GvTitle').trim();
          if (!title) { toast('عنوان قرعه‌کشی را وارد کنید'); return; }
          p2api('/giveaway/create', { method: 'POST', body: { title: title, prize: val('p2GvPrize') } })
            .then(function () { toast('قرعه‌کشی ساخته شد '); loadGiveaway(); })
            .catch(function (err) { toast(err.message || 'ساخت قرعه‌کشی انجام نشد'); });
        });
        on('p2BtnGrpSave', 'click', function () {
          var chat = val('p2GrpChat').trim();
          if (!chat) { toast('شناسه گروه را وارد کنید'); return; }
          p2api('/group-settings', { method: 'POST', body: {
            chat_id: chat,
            anti_spam: !!($('p2GrpSpam') && $('p2GrpSpam').checked),
            anti_link: !!($('p2GrpLink') && $('p2GrpLink').checked),
            warn_limit: Number(val('p2GrpWarn')) || 3,
            mute_minutes: Number(val('p2GrpMute')) || 10,
            welcome_text: val('p2GrpWelcome')
          } }).then(function () { toast('تنظیمات گروه ذخیره شد '); })
            .catch(function (err) { toast(err.message || 'ذخیره نشد'); });
        });
        on('p2BtnGrpLoad', 'click', function () {
          var chat = val('p2GrpChat').trim();
          if (!chat) { toast('شناسه گروه را وارد کنید'); return; }
          api(API + '/group-settings?chat_id=' + encodeURIComponent(chat))
            .then(function (r) {
              var s = r.settings || {};
              if ($('p2GrpSpam')) $('p2GrpSpam').checked = !!s.anti_spam;
              if ($('p2GrpLink')) $('p2GrpLink').checked = !!s.anti_link;
              if ($('p2GrpWarn')) $('p2GrpWarn').value = s.warn_limit || 3;
              if ($('p2GrpMute')) $('p2GrpMute').value = s.mute_minutes || 10;
              if ($('p2GrpWelcome') && s.welcome_text) $('p2GrpWelcome').value = s.welcome_text;
              toast('تنظیمات بارگذاری شد');
            })
            .catch(function (err) { toast(err.message || 'بارگذاری نشد'); });
        });
        on('p2BtnFwAdd', 'click', function () {
          var from = val('p2FwFrom').trim(), to = val('p2FwTo').trim();
          if (!from || !to) { toast('چت مبدا و مقصد را وارد کنید'); return; }
          var kws = val('p2FwKw').split(',').map(function (k) { return k.trim(); }).filter(function (k) { return k; });
          p2api('/auto-forward', { method: 'POST', body: { source_chat: from, target_chat: to, keywords: kws } })
            .then(function () { toast('قانون فوروارد اضافه شد '); loadForward(); })
            .catch(function (err) { toast(err.message || 'افزودن قانون انجام نشد'); });
        });
        on('p2BtnAfk', 'click', function () {
          p2api('/afk', { method: 'POST', body: {
            enabled: !!($('p2AfkOn') && $('p2AfkOn').checked),
            message: val('p2AfkMsg')
          } }).then(function () { toast('وضعیت آفلاین ذخیره شد '); })
            .catch(function (err) { toast(err.message || 'ذخیره نشد'); });
        });
        on('p2BtnSec', 'click', function () {
          p2api('/secretary', { method: 'POST', body: {
            enabled: !!($('p2SecOn') && $('p2SecOn').checked),
            work_start: val('p2SecStart') || '09:00',
            work_end: val('p2SecEnd') || '18:00',
            welcome_message: val('p2SecWelcome'),
            away_message: val('p2SecAway')
          } }).then(function () { toast('منشی ذخیره شد '); })
            .catch(function (err) { toast(err.message || 'ذخیره نشد'); });
        });
        on('p2BtnArAdd', 'click', function () {
          var trig = val('p2ArTrigger').trim(), rep = val('p2ArReply').trim();
          if (!trig || !rep) { toast('کلمه محرک و پاسخ را وارد کنید'); return; }
          p2api('/auto-replies', { method: 'POST', body: { trigger: trig, reply: rep } })
            .then(function () { toast('پاسخ خودکار اضافه شد '); loadSecretary(); })
            .catch(function (err) { toast(err.message || 'افزودن انجام نشد'); });
        });
        on('p2BtnTagAdd', 'click', function () {
          var ref = val('p2TagRef').trim(), tag = val('p2TagName').trim();
          if (!ref || !tag) { toast('شناسه و تگ را وارد کنید'); return; }
          p2api('/tags', { method: 'POST', body: { ref_id: ref, tag: tag } })
            .then(function () { toast('تگ اضافه شد '); loadStats(); })
            .catch(function (err) { toast(err.message || 'افزودن تگ انجام نشد'); });
        });
        on('p2BtnResJoin', 'click', function () {
          var pid = Number(val('p2ResParent'));
          if (!pid) { toast('آیدی نماینده را وارد کنید'); return; }
          p2api('/reseller/join', { method: 'POST', body: { parent_id: pid } })
            .then(function () { toast('به زیرمجموعه پیوستید '); loadStats(); })
            .catch(function (err) { toast(err.message || 'پیوستن انجام نشد'); });
        });
        on('p2BtnFaSetup', 'click', function () {
          p2api('/2fa/setup', { method: 'POST', body: {} })
            .then(function (r) {
              var el = $('p2FaSecret');
              if (el) el.textContent = 'رمز شما: ' + (r.secret || '—') + (r.uri ? '\n' + r.uri : '') + '\n' + (r.note || '');
              toast('رمز ساخته شد — آن را در اپ احراز هویت ثبت کنید');
            })
            .catch(function (err) { toast(err.message || 'ساخت رمز انجام نشد'); });
        });
        on('p2BtnFaVerify', 'click', function () {
          var code = val('p2FaCode').replace(/\D/g, '');
          if (code.length !== 6) { toast('کد باید ۶ رقم باشد'); return; }
          p2api('/2fa/verify', { method: 'POST', body: { code: code } })
            .then(function () { toast(' ورود دومرحله‌ای فعال شد'); loadStats(); })
            .catch(function (err) { toast(err.message || 'تایید انجام نشد'); });
        });
        on('p2BtnDisc', 'click', function () {
          var code = val('p2DiscCode').trim(), pct = Number(val('p2DiscPercent'));
          if (!code || !pct) { toast('کد و درصد تخفیف را وارد کنید'); return; }
          p2api('/discounts/create', { method: 'POST', body: { code: code, percent: pct } })
            .then(function (r) { var o = $('p2AdminOut'); if (o) o.textContent = 'کد ' + r.code + ' با ' + r.percent + '٪ تخفیف ساخته شد '; toast('کد تخفیف ساخته شد '); })
            .catch(function (err) { toast(err.message || 'ساخت کد انجام نشد'); });
        });
        on('p2BtnBackup', 'click', function () {
          askConfirm('بکاپ گرفتن؟', 'یک نسخه پشتیبان از دیتابیس گرفته می‌شود.', function () {
            p2api('/backup/trigger', { method: 'POST', body: {} })
              .then(function (r) { var o = $('p2AdminOut'); if (o) o.textContent = r.note || 'بکاپ انجام شد '; toast('بکاپ انجام شد '); })
              .catch(function (err) { toast(err.message || 'بکاپ انجام نشد'); });
          });
        });
        on('p2BtnWeekly', 'click', function () {
          p2api('/weekly-report').then(function (r) {
            var rep = r.report || {};
            var o = $('p2AdminOut');
            if (o) o.textContent = 'گزارش ۷ روز: یادآور ' + (rep.counts ? rep.counts.reminders : 0) + ' · قرعه‌کشی ' + (rep.counts ? rep.counts.giveaways : 0) + ' · چرخ ' + (rep.counts ? rep.counts.wheel_spins : 0) + ' · امتیاز کل ' + (rep.total_xp || 0) + ' · سطح ' + (rep.level || 1);
          }).catch(function (err) { toast(err.message || 'گزارش بارگذاری نشد'); });
        });
        on('p2BtnEmoji', 'click', function () {
          var key = val('p2EmojiKey').trim(), emoji = val('p2EmojiVal').trim();
          if (!key || !emoji) { toast('کلید و ایموجی را وارد کنید'); return; }
          p2api('/premium-emoji', { method: 'POST', body: { key: key, emoji: emoji } })
            .then(function () { toast('ایموجی ثبت شد '); loadAdminCard(); })
            .catch(function (err) { toast(err.message || 'ثبت ایموجی انجام نشد'); });
        });
      } catch (e) {}
    }

    function handleDelete(spec) {
      try {
        var parts = String(spec).split(':');
        var kind = parts[0], id = parts.slice(1).join(':');
        var routes = {
          friend: ['/friends/delete', { id: Number(id) }],
          enemy: ['/enemies/delete', { id: Number(id) }],
          rem: ['/reminders/delete', { id: Number(id) }],
          ar: ['/auto-replies/delete', { id: Number(id) }],
          fw: ['/auto-forward/delete', { id: Number(id) }],
          tag: ['/tags/delete', { id: Number(id) }],
          kw: ['/keyword-alerts/delete', { keyword: id }]
        };
        var route = routes[kind];
        if (!route) return;
        askConfirm('حذف شود؟', 'این مورد حذف می‌شود.', function () {
          p2api(route[0], { method: 'POST', body: route[1] })
            .then(function () {
              toast('حذف شد ');
              if (kind === 'friend' || kind === 'enemy') loadFriends();
              else if (kind === 'rem') loadReminders();
              else if (kind === 'ar') loadSecretary();
              else if (kind === 'fw') loadForward();
              else if (kind === 'tag') loadStats();
              else if (kind === 'kw') loadKeywords();
            })
            .catch(function (err) { toast(err.message || 'حذف انجام نشد'); });
        });
      } catch (e) {}
    }

    /* ---------- شروع ---------- */
    function init() {
      try {
        bindConfirmModal();
        if (!buildTools()) return;
        bindEvents();
        loadAdminCard();
        /* دکمه بازگشت تلگرام را اینجا ثبت نمی‌کنیم: app.js خودش
           BackButton.onClick(goBack) را دارد و با زدن آن، صفحه فاز ۲
           مخفی و صفحه قبلی/اصلی نمایش داده می‌شود. اینجا فقط نمایش/
           مخفی کردن دکمه (در p2Show) مدیریت می‌شود تا دو هندلر
           هم‌زمان ناوبری را دو بار انجام ندهند. */
      } catch (e) {}
    }

    try {
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
      else init();
    } catch (e) {}
  } catch (e) {}
})();
