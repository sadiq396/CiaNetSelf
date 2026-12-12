# -*- coding: utf-8 -*-
"""Shared phone-number validation for self activation (Mini App + bot).

One validator for every entry point so a wrong/invalid number is
rejected with a clear error BEFORE any Telegram send_code call and
never proceeds to the code step:

- letters / stray symbols are rejected (never silently stripped),
- the country (dial) code must be a real one from cianet.countries,
- the national part must have a plausible length for that country
  (exact ranges for the common countries, sane bounds elsewhere),
- obvious fake patterns (all-same digit, 123456789…, repeated
  121212…, long zero tails, NANP fictional 555-01xx) are rejected,
- E.164 bounds overall (7–15 digits, no leading zero country code).

Returns (ok, normalized_e164_or_None, error_fa). The error text is
user-facing Persian; callers show it as-is and stay on the phone step.
"""
import re

from cianet.countries import COUNTRIES

_DIGIT_TRANSLATE = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# National significant number length (min, max) by ISO2 — the digits
# after the dial code, trunk 0 removed (Italy keeps its leading 0).
_NATIONAL_LEN = {
    "AF": (9, 9), "IR": (10, 10), "DE": (10, 11), "GB": (10, 10),
    "FR": (9, 9), "IT": (9, 10), "ES": (9, 9), "TR": (10, 10),
    "RU": (10, 10), "KZ": (10, 10), "UA": (9, 9), "PL": (9, 9),
    "NL": (9, 9), "BE": (8, 9), "CH": (9, 9), "AT": (10, 11),
    "SE": (7, 9), "NO": (8, 8), "DK": (8, 8), "FI": (6, 10),
    "IE": (9, 9), "PT": (9, 9), "GR": (10, 10), "CZ": (9, 9),
    "SK": (9, 9), "HU": (9, 9), "RO": (9, 9), "BG": (8, 9),
    "HR": (8, 9), "RS": (8, 9), "BA": (8, 9), "AL": (9, 9),
    "MK": (8, 8), "ME": (8, 8), "SI": (8, 8), "LT": (8, 8),
    "LV": (8, 8), "EE": (7, 8), "IS": (7, 7), "MT": (8, 8),
    "CY": (8, 8), "LU": (9, 9), "BY": (9, 9), "MD": (8, 8),
    "US": (10, 10), "CA": (10, 10), "MX": (10, 10), "BR": (10, 11),
    "AR": (10, 10), "CL": (9, 9), "CO": (10, 10), "PE": (9, 9),
    "VE": (10, 10), "EC": (9, 9), "BO": (8, 8), "PY": (9, 9),
    "UY": (8, 8), "GT": (8, 8), "CR": (8, 8), "PA": (8, 8),
    "DO": (10, 10), "CU": (8, 8), "JM": (10, 10), "TT": (10, 10),
    "BS": (10, 10), "BB": (10, 10), "AG": (10, 10), "AI": (10, 10),
    "BM": (10, 10), "GU": (10, 10), "PR": (10, 10),
    "IN": (10, 10), "PK": (10, 10), "BD": (10, 10), "LK": (9, 9),
    "NP": (10, 10), "BT": (8, 8), "MV": (7, 7), "CN": (11, 11),
    "JP": (10, 11), "KR": (9, 11), "TW": (9, 9), "HK": (8, 8),
    "SG": (8, 8), "MY": (9, 10), "ID": (9, 12), "TH": (9, 9),
    "VN": (9, 9), "PH": (10, 10), "KH": (8, 9), "MM": (7, 10),
    "LA": (8, 10), "MN": (8, 8), "UZ": (9, 9), "TJ": (9, 9),
    "TM": (8, 8), "KG": (9, 9), "AZ": (9, 9), "GE": (9, 9),
    "AM": (8, 8), "IL": (9, 9), "PS": (9, 9), "JO": (9, 9),
    "LB": (7, 8), "SY": (9, 9), "IQ": (10, 10), "SA": (9, 9),
    "AE": (9, 9), "QA": (8, 8), "KW": (8, 8), "OM": (8, 8),
    "BH": (8, 8), "YE": (9, 9), "EG": (10, 10), "LY": (9, 9),
    "TN": (8, 8), "DZ": (9, 9), "MA": (9, 9), "SD": (9, 9),
    "ET": (9, 9), "KE": (9, 9), "NG": (10, 10), "GH": (9, 9),
    "ZA": (9, 9), "TZ": (9, 9), "UG": (9, 9), "AO": (9, 9),
    "MZ": (9, 9), "ZM": (9, 9), "ZW": (9, 9), "CM": (9, 9),
    "CI": (10, 10), "SN": (9, 9), "ML": (8, 8), "BF": (8, 8),
    "NE": (8, 8), "TD": (8, 8), "SO": (8, 9), "AU": (9, 9),
    "NZ": (8, 10), "FJ": (7, 7), "PG": (8, 8),
}
# Plausible mobile first digit(s) where this is well established.
_NATIONAL_FIRST = {
    "AF": "7", "IR": "9", "IN": "6789", "PK": "3", "BD": "1",
    "TR": "5", "CN": "1", "PH": "9", "ID": "8", "MY": "1",
    "SG": "89", "EG": "1", "SA": "5", "AE": "5", "IQ": "7",
    "SY": "9", "JO": "7", "YE": "7", "NP": "9", "LK": "7",
    "MM": "9", "GB": "7", "FR": "67", "ES": "67",
}
_DIAL_TO_ISOS = {}
for _iso, _dial, _fa, _en in COUNTRIES:
    _DIAL_TO_ISOS.setdefault(_dial, []).append(_iso)
_DIALS_SORTED = sorted(_DIAL_TO_ISOS, key=len, reverse=True)

ERR_FORMAT = ("❌ شماره معتبر نیست. شماره را درست وارد کن — فقط رقم، "
              "با کد کشور (مثل +93701234567 یا +989123456789).")
ERR_COUNTRY = ("❌ کد کشور این شماره معتبر نیست. کشور را درست انتخاب کن "
               "یا شماره کامل را با + و کد کشور بفرست.")
ERR_LENGTH = ("❌ طول شماره برای این کشور درست نیست — شماره اشتباه است. "
              "شماره موبایل کامل و درست را وارد کن.")
ERR_FAKE = ("❌ این شماره واقعی به نظر نمی‌رسد. شماره موبایل واقعی "
            "تلگرامت را وارد کن.")


def _fake_pattern(national):
    if len(set(national)) == 1:
        return True
    if re.search(r"0{6,}$", national):
        return True
    seq_up = "01234567890123456789"
    seq_dn = "98765432109876543210"
    if len(national) >= 7 and (national in seq_up or national in seq_dn):
        return True
    # One digit repeated 7+ times in a row is a fake pattern. (A plain
    # ascending tail like …1234567 is NOT rejected: real assigned
    # numbers can contain it, e.g. the +93701234567 example shape.)
    if re.search(r"(\d)\1{6,}", national):
        return True
    if len(national) >= 8 and national[:2] * (len(national) // 2) == \
            national[:len(national) // 2 * 2] and \
            len(set(national)) == 2:
        return True
    return False


def _check_national(iso, dial, national):
    """None if plausible, else the user-facing error text."""
    if not national or not national.isdigit():
        return ERR_FORMAT
    # Trunk 0 must not follow the dial code (Italy keeps its 0).
    if national.startswith("0") and iso != "IT":
        return ERR_LENGTH
    lo, hi = _NATIONAL_LEN.get(iso, (4, 13))
    if not (lo <= len(national) <= hi):
        return ERR_LENGTH
    first = _NATIONAL_FIRST.get(iso)
    if first and national[0] not in first:
        return ERR_LENGTH
    if dial == "1":  # NANP: area + exchange start 2-9, no fictional range
        if len(national) != 10 or national[0] in "01" or national[3] in "01":
            return ERR_LENGTH
        if national[3:6] == "555" and national[6:8] == "01":
            return ERR_FAKE
    if _fake_pattern(national):
        return ERR_FAKE
    return None


def validate_phone(raw, iso=None):
    """Validate a full international number. Returns (ok, e164, error)."""
    if raw is None:
        return False, None, ERR_FORMAT
    s = str(raw).strip().translate(_DIGIT_TRANSLATE)
    if not s:
        return False, None, ERR_FORMAT
    # Letters or stray symbols: reject, never silently strip them.
    if re.search(r"[^\d\+\s\-\(\)\.]", s):
        return False, None, ERR_FORMAT
    compact = re.sub(r"[\s\-\(\)\.]", "", s)
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    if not re.fullmatch(r"\+[1-9]\d{6,14}", compact):
        return False, None, ERR_FORMAT
    digits = compact[1:]
    # Telegram anonymous (Fragment) numbers: +888 + 8 digits.
    if digits.startswith("888"):
        national = digits[3:]
        if len(national) != 8 or _fake_pattern(national):
            return False, None, ERR_LENGTH
        return True, compact, None
    dial = next((d for d in _DIALS_SORTED if digits.startswith(d)), None)
    if dial is None:
        return False, None, ERR_COUNTRY
    national = digits[len(dial):]
    isos = _DIAL_TO_ISOS[dial]
    if iso and iso.upper() in isos:
        err = _check_national(iso.upper(), dial, national)
        return (err is None), (compact if err is None else None), err
    # Dial shared by several countries: plausible for any of them wins.
    errors = [_check_national(i, dial, national) for i in isos]
    if any(e is None for e in errors):
        return True, compact, None
    return False, None, errors[0]


def validate_national(iso, dial, raw_national):
    """Validate the national part for a chosen country (Mini App picker).

    Returns (ok, e164, error). A single trunk 0 is accepted and removed
    (except Italy); letters/too short/too long/fake are rejected.
    """
    if raw_national is None:
        return False, None, ERR_FORMAT
    s = str(raw_national).strip().translate(_DIGIT_TRANSLATE)
    if not s or re.search(r"[^\d\s\-\(\)\.]", s):
        return False, None, ERR_FORMAT
    national = re.sub(r"[\s\-\(\)\.]", "", s)
    iso = (iso or "").upper() or None
    dial = re.sub(r"\D", "", str(dial or ""))
    if not dial or dial not in _DIAL_TO_ISOS:
        return False, None, ERR_COUNTRY
    if iso and iso not in _DIAL_TO_ISOS[dial]:
        iso = None
    # User pasted the full number into the national box.
    if national.startswith(dial) and len(national) > 10:
        return validate_phone("+" + national, iso=iso)
    if national.startswith("0") and iso != "IT":
        national = national[1:]
    if iso:
        err = _check_national(iso, dial, national)
        if err:
            return False, None, err
        return True, "+" + dial + national, None
    errors = [_check_national(i, dial, national)
              for i in _DIAL_TO_ISOS[dial]]
    if any(e is None for e in errors):
        return True, "+" + dial + national, None
    return False, None, errors[0]
