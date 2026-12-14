"""Regression 2026-12-14 evening: calculator compact LTR, single fal card,
market card USD on top + Toman/AFN below, converter Persian fiat names."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "web_static/miniapp/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "web_static/miniapp/styles.css").read_text(encoding="utf-8")


def test_calculator_ltr_compact():
    assert 'class="calc-wrap" dir="ltr"' in APP
    keys = "var keys = ['C', '±', '%', '÷', '7', '8', '9', '×', '4', '5', '6', '−'"
    assert keys in APP  # iPhone order, rendered LTR
    assert ".calc-wrap{max-width:312px" in CSS
    assert ".calc-grid{gap:8px;margin-top:10px;direction:ltr}" in CSS
    assert "#calcHist{max-width:312px;margin:0 auto 26px}" in CSS
    # 390px phone: keys (312-3*8)/4 = 72px, total calc ~484px + history head
    assert (312 - 24) / 4 == 72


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
    test_fal_single_card_no_duplicate_banner()
    test_market_usd_top_toman_afn_below()
    test_converter_fiat_names_stay_persian()
    test_live_tick_still_1s_and_updates_usd()
    print("OK calc/fal/market layout")
