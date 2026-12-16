"""Shared live progress bars (items 7-9: delete-my, login code, downloads).

One rendering + throttling helper reused everywhere a bot message shows
«در حال …» progress, so every surface looks identical:

    ⏳ در حال حذف پیام‌های شما…
    ▰▰▰▰▰▰▱▱▱▱ 60%
    حذف شد: 60/100

Rules:
  * 10 blocks, ``▰`` filled / ``▱`` empty, English digits everywhere.
  * Unknown total -> indeterminate (cycling) bar + amount done so far;
    never a fake percentage.
  * Edits are throttled (Telegram FloodWait): at most one edit per
    ``min_interval`` seconds unless progress jumped >= ``min_delta_pct``
    or reached 100%.
  * Animated (login) progress asymptotically approaches a cap below
    100 and only completes when the real operation succeeds.
"""
import asyncio
import math
import time

FULL = "▰"
EMPTY = "▱"
WIDTH = 10


def clamp_pct(pct):
    """Percent clamped to 0..100 (None passes through = unknown)."""
    if pct is None:
        return None
    try:
        value = float(pct)
    except (TypeError, ValueError):
        return None
    if math.isnan(value):
        return None
    return max(0.0, min(100.0, value))


def progress_bar(pct, width=WIDTH):
    """``▰▰▰▰▰▱▱▱▱▱`` for 50; 0 -> all empty, 100 -> all full.

    ``pct=None`` (unknown total) renders an all-empty bar; callers that
    animate should use :func:`indeterminate_bar` instead.
    """
    width = max(1, int(width))
    value = clamp_pct(pct)
    if value is None:
        return EMPTY * width
    filled = int(round(value / 100.0 * width))
    filled = max(0, min(width, filled))
    return FULL * filled + EMPTY * (width - filled)


def indeterminate_bar(tick, width=WIDTH):
    """Cycling bar for unknown totals: a 3-block window that moves."""
    width = max(1, int(width))
    pos = int(tick) % width
    cells = [EMPTY] * width
    for offset in range(3):
        cells[(pos + offset) % width] = FULL
    return "".join(cells)


def percent_of(done, total):
    """done/total as 0..100, or None when the total is unknown/zero."""
    if not total:
        return None
    try:
        return clamp_pct(float(done) * 100.0 / float(total))
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def format_bytes_mb(num_bytes):
    """``12.3 MB`` with English digits (``0.0 MB`` for unknown)."""
    try:
        mb = float(num_bytes or 0) / (1024 * 1024)
    except (TypeError, ValueError):
        mb = 0.0
    return f"{mb:.1f} MB"


def progress_text(title, pct=None, done=None, total=None, detail=None,
                  tick=0):
    """Title + bar line (+ optional detail line), English digits.

    Known percent: ``▰▰▰▰▰▰▱▱▱▱ 60%`` and, when done/total are given,
    ``60/100`` after it. Unknown percent: indeterminate bar and the
    detail (e.g. MB downloaded) instead of a made-up number.
    """
    value = clamp_pct(pct)
    if value is None and done is not None and total:
        value = percent_of(done, total)
    lines = [str(title)]
    if value is None:
        bar = indeterminate_bar(tick)
        suffix = f" {detail}" if detail else ""
        lines.append(f"{bar}{suffix}")
    else:
        line = f"{progress_bar(value)} {value:.0f}%"
        if done is not None and total:
            line += f"  ({int(done)}/{int(total)})"
        lines.append(line)
        if detail:
            lines.append(str(detail))
    return "\n".join(lines)


class ProgressThrottle:
    """Decides when a progress edit may actually be sent.

    First update and 100% always go through; otherwise an edit needs
    ``min_interval`` seconds since the last one OR a jump of at least
    ``min_delta_pct`` percent. Unknown-percent updates are time-only.
    """

    def __init__(self, min_interval=1.8, min_delta_pct=5.0):
        self.min_interval = float(min_interval)
        self.min_delta_pct = float(min_delta_pct)
        self._last_ts = None
        self._last_pct = None

    def should_emit(self, pct=None, now=None, force=False):
        now = time.time() if now is None else float(now)
        value = clamp_pct(pct)
        if force or self._last_ts is None:
            self._record(value, now)
            return True
        if value is not None and value >= 100.0 and (
                self._last_pct is None or self._last_pct < 100.0):
            self._record(value, now)
            return True
        elapsed = now - self._last_ts
        jumped = (value is not None and self._last_pct is not None
                  and abs(value - self._last_pct) >= self.min_delta_pct)
        if elapsed >= self.min_interval or jumped:
            # A time-based emit with an unchanged percent is a wasted
            # edit (Telegram: MessageNotModified) unless indeterminate.
            if value is not None and value == self._last_pct and not jumped:
                return False
            self._record(value, now)
            return True
        return False

    def _record(self, value, now):
        self._last_ts = now
        if value is not None:
            self._last_pct = value

    def reset(self):
        self._last_ts = None
        self._last_pct = None


class AnimatedProgress:
    """Animated 0->cap progress while a real operation runs (login).

    ``edit`` is an async callable taking the full message text. The bar
    rises asymptotically toward ``cap`` (default 90) and NEVER reaches
    100 on its own: :meth:`finish` (real success) renders 100%, and
    :meth:`fail` renders a clear error state at the frozen percent.
    """

    def __init__(self, edit, title, cap=90.0, interval=1.2, tau=4.0):
        self._edit = edit
        self.title = title
        self.cap = min(99.0, float(cap))
        self.interval = float(interval)
        self.tau = float(tau)
        self.pct = 0.0
        self._task = None
        self._started = None
        self._done = False

    async def _safe_edit(self, text):
        try:
            await self._edit(text)
        except Exception:
            pass

    def _current_pct(self):
        if self._started is None:
            return 0.0
        elapsed = max(0.0, time.time() - self._started)
        return self.cap * (1.0 - math.exp(-elapsed / self.tau))

    async def _run(self):
        await self._safe_edit(progress_text(self.title, 0))
        while not self._done:
            await asyncio.sleep(self.interval)
            if self._done:
                break
            self.pct = self._current_pct()
            await self._safe_edit(progress_text(self.title, self.pct))

    def start(self):
        self._started = time.time()
        self._task = asyncio.ensure_future(self._run())
        return self

    async def _stop(self):
        self._done = True
        self.pct = self._current_pct()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    async def stop(self):
        """Silent stop (caller renders the real result right after)."""
        await self._stop()

    async def finish(self, done_title):
        """Real success only: stop animating and show a full 100% bar."""
        await self._stop()
        self.pct = 100.0
        await self._safe_edit(progress_text(done_title, 100))

    async def fail(self, error_title):
        """Clear error state: frozen bar + ❌ title, never 100%."""
        await self._stop()
        await self._safe_edit(
            f"❌ {error_title}\n{progress_bar(self.pct)} {self.pct:.0f}%")
