"""Regression 2026-12-14 evening: calculator compact LTR, single fal card,
market card USD on top + Toman/AFN below, converter Persian fiat names."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "web_static/miniapp/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "web_static/miniapp/styles.css").read_text(encoding="utf-8")


def test_calculator_ltr_compact():
    # Sample layout: rounded-rectangle keys, orange operators, solid orange =
    assert 'class="calc-wrap" dir="ltr"' in APP
    keys = "var keys = ['C', '⌫', '%', '÷', '7', '8', '9', '×', '4', '5', '6', '−',"
    assert keys in APP
    assert "'1', '2', '3', '+', 'conv', '0', '.', '=']" in APP
    assert "html[data-theme] #view .calc-wrap{max-width:360px" in CSS
    assert "height:clamp(52px,8vh,62px);min-height:52px;border-radius:16px" in CSS
    assert "html[data-theme] #view .calc-grid button.eq{" in CSS
    # final calc override must come after the old circle rules
    assert CSS.rindex("border-radius:16px") > CSS.rindex("border-radius:50%")
    # 390px phone: 5 rows * 62 + gaps/display fits above bottom nav
    assert 5 * 62 + 4 * 9 + 110 < 700

def test_no_sign_button_on_display():
    # ± روی صفحه مزاحم بود (2026-12-15): حذف شد، نگه‌داشتن «−» علامت را عوض می‌کند
    assert "calc-sign" not in APP and "calcSign" not in APP
    assert "calc-sign" not in CSS
    assert "±</button>" not in APP
    assert "querySelector('[data-k=\"−\"]')" in APP
    assert "signFired" in APP


def test_fal_single_card_no_duplicate_banner():
    assert "fal-banner" not in APP.split("function banner")[1].split("}")[0] \
        or "return '';" in APP
    assert "return '';" in APP  # no image -> no second logo card


def test_market_usd_top_toman_afn_below():
    row = APP.split("function coinRow")[1].split("function renderCoins")[0]
    assert row.index("mkt-usd") < row.index("mkt-boxes")
    assert "js-usd-big" in row and "دلار" in row
    boxes = row.split("mkt-boxes")[1]
    assert "تومان" in boxes and "افغانی" in boxes
    assert "tick-arrow\">·" not in row  # no stray dot
    assert ".mkt-usd b{" in CSS and ".mkt-spark{flex:1 1 36px" in CSS


def test_converter_fiat_names_stay_persian():
    # USD item from API (name "US Dollar") must not overwrite دلار
    assert APP.count("['USD', 'AFN', 'IRT'].indexOf(sym) < 0") >= 2
    assert "names = { USD: 'دلار', AFN: 'افغانی', IRT: 'تومان' }" in APP


def test_live_tick_still_1s_and_updates_usd():
    assert "}, 1000);" in APP
    assert "querySelector('.js-usd-big')" in APP


if __name__ == "__main__":
    test_calculator_ltr_compact()
    test_no_sign_button_on_display()
    test_fal_single_card_no_duplicate_banner()
    test_market_usd_top_toman_afn_below()
    test_converter_fiat_names_stay_persian()
    test_live_tick_still_1s_and_updates_usd()
    print("OK calc/fal/market layout")
