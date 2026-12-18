# -*- coding: utf-8 -*-
"""آیتم‌های ۳ و ۴ (2026-12-18): برچسب فارسی همه دکمه‌ها +
ایموجی پرمیوم هر دکمه با آیدی عددی، مشترک ربات و مینی‌اپ."""
import os
import re
import sqlite3
import tempfile
import unittest

from cianet import button_registry as reg
from cianet import miniapp_api as ma
from cianet import miniapp_phase2 as p2
from cianet import premium_emoji as pe

FA = re.compile(r"[\u0600-\u06FF]")
CID = "5368324170671202286"


class PersianLabelsTest(unittest.TestCase):
    def test_every_registry_label_is_persian(self):
        self.assertGreater(len(reg.BUTTONS), 300)
        for btn in reg.BUTTONS:
            self.assertRegex(btn["text"], FA, btn)
            self.assertNotRegex(btn["text"], r"^[A-Za-z0-9_:/.* -]+$", btn)

    def test_section_titles_persian_and_editor_list(self):
        for sec in reg.SECTIONS:
            self.assertRegex(sec["title"], FA, sec)
        listed = reg.list_buttons_for_editor({"user_wallet": CID})
        self.assertEqual(len(listed), len(reg.BUTTONS))
        for item in listed:
            self.assertRegex(item["label"], FA, item)
            self.assertRegex(item["section_title"], FA, item)
        wallet = [b for b in listed if b["id"] == "user_wallet"][0]
        self.assertEqual(wallet["label"], "کیف پول")
        self.assertEqual(wallet["custom_emoji_id"], CID)

    def test_registry_payload_has_persian_label_and_section(self):
        payload = reg.registry_payload()
        for btn in payload["buttons"]:
            self.assertEqual(btn["label"], btn["text"])
            self.assertRegex(btn["section_title"], FA, btn)

    def test_legacy_premium_keys_have_persian_names(self):
        for key in pe.PREMIUM_EMOJI:
            label = pe.premium_label_fa(key)
            self.assertRegex(label, FA, key)
            self.assertNotEqual(label, key)
        self.assertEqual(pe.premium_label_fa("theme_studio"),
                         "استودیو تم و دکمه‌ها")
        self.assertEqual(pe.premium_label_fa("user_wallet"), "کیف پول")
        self.assertRegex(pe.premium_label_fa("unknown_key"), FA)


class CustomEmojiIdValidationTest(unittest.TestCase):
    def test_valid_ids(self):
        self.assertEqual(pe.validate_custom_emoji_id(CID), int(CID))
        self.assertEqual(pe.validate_custom_emoji_id(int(CID)), int(CID))
        self.assertEqual(pe.validate_custom_emoji_id(" 123456789 "),
                         123456789)
        # رقم فارسی هم قبول است
        self.assertEqual(pe.validate_custom_emoji_id("۵۳۶۸۳۲۴۱۷۰۶۷۱۲۰۲۲۸۶"),
                         int(CID))

    def test_invalid_ids_rejected(self):
        for bad in ("", None, "abc", "1234", "1" * 21, "12a456789",
                    "-123456789", True, "99999999999999999999"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                pe.validate_custom_emoji_id(bad)


class PremiumButtonMappingTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")

    def test_set_get_remove_roundtrip_shared_table(self):
        out = pe.set_button_premium_emoji(self.db, "user_wallet", CID)
        self.assertEqual(out["label"], "کیف پول")
        self.assertEqual(pe.get_button_premium_emoji(self.db, "user_wallet"),
                         int(CID))
        self.assertEqual(ma.get_premium_button_icons(self.db),
                         {"user_wallet": int(CID)})
        # همان جدول مشترک p2_premium_emoji با key=شناسه دکمه
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT custom_emoji_id FROM p2_premium_emoji "
                "WHERE key='user_wallet'").fetchone()
        self.assertEqual(row[0], CID)
        listed = pe.list_buttons_with_premium(self.db)
        wallet = [b for b in listed["buttons"]
                  if b["id"] == "user_wallet"][0]
        self.assertEqual(wallet["custom_emoji_id"], CID)
        self.assertEqual(len(listed["buttons"]), len(reg.BUTTONS))

        pe.remove_button_premium_emoji(self.db, "user_wallet")
        self.assertIsNone(
            pe.get_button_premium_emoji(self.db, "user_wallet"))
        self.assertEqual(ma.get_premium_button_icons(self.db), {})

    def test_unknown_button_and_bad_id_rejected(self):
        with self.assertRaises(ValueError):
            pe.set_button_premium_emoji(self.db, "no_such_button", CID)
        with self.assertRaises(ValueError):
            pe.set_button_premium_emoji(self.db, "user_wallet", "abc")
        with self.assertRaises(ValueError):
            pe.remove_button_premium_emoji(self.db, "no_such_button")

    def test_remove_keeps_saved_plain_emoji(self):
        pe.set_premium_emoji_key(self.db, "user_wallet", emoji="💳")
        pe.set_button_premium_emoji(self.db, "user_wallet", CID)
        pe.remove_button_premium_emoji(self.db, "user_wallet")
        mapping = pe.get_premium_mapping(self.db)
        self.assertEqual(mapping["user_wallet"]["emoji"], "💳")
        self.assertIsNone(mapping["user_wallet"]["custom_emoji_id"])
        self.assertEqual(mapping["user_wallet"]["label"], "کیف پول")

    def test_legacy_keys_still_in_mapping_with_persian_label(self):
        mapping = pe.get_premium_mapping(self.db)
        self.assertEqual(mapping["miniapp"]["label"], "مینی‌اپ")
        self.assertEqual(mapping["theme_studio"]["label"],
                         "استودیو تم و دکمه‌ها")


class FakeStyle:
    def __init__(self, bg_primary=None, bg_danger=None, bg_success=None,
                 icon=None):
        self.bg_primary = bg_primary
        self.bg_danger = bg_danger
        self.bg_success = bg_success
        self.icon = icon


class FakeButton:
    """شبیه دکمه telethon جدید: text + type.data + style.icon"""

    def __init__(self, text, data, style=None):
        self.text = text
        self.type = type("T", (), {"data": data})()
        self.style = style


class ApplyPremiumIconsTest(unittest.TestCase):
    def test_apply_by_route_and_wildcard_keeps_colour_and_status(self):
        rows = [[FakeButton("💰 کیف پول", b"user_wallet",
                            FakeStyle(bg_success=True))],
                [FakeButton("🟢 آنلاین", b"hb:fa:online", FakeStyle())],
                [FakeButton("راهنما", b"hhelp:fa", FakeStyle())]]
        out = pe.apply_premium_icons(
            rows, {"user_wallet": CID, "hb:fa:*": "123456789012345678"})
        self.assertEqual(out[0][0].style.icon, int(CID))
        self.assertTrue(out[0][0].style.bg_success)
        self.assertEqual(out[0][0].text, "کیف پول")  # ایموجی تکراری رفت
        self.assertEqual(out[1][0].style.icon, 123456789012345678)
        self.assertEqual(out[1][0].text, "🟢 آنلاین")  # نقطه وضعیت ماند
        self.assertIsNone(out[2][0].style.icon)
        # ورودی دست نخورده
        self.assertIsNone(rows[0][0].style.icon)
        self.assertEqual(rows[0][0].text, "💰 کیف پول")

    def test_apply_flat_list_and_owner_prefix(self):
        btns = [FakeButton("کیف پول", b"o123|user_wallet", FakeStyle())]
        out = pe.apply_premium_icons(btns, {"user_wallet": CID})
        self.assertEqual(out[0].style.icon, int(CID))

    def test_entity_info(self):
        info = pe.premium_entity_info(CID)
        self.assertEqual(info["icon"], int(CID))
        self.assertEqual(info["icon_custom_emoji_id"], CID)
        self.assertEqual(info["entity"]["type"], "custom_emoji")


class PremiumEndpointsTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")

    def test_all_premium_routes_are_admin_only(self):
        routes = [r for r in p2.PHASE2_ROUTES if "premium-emoji" in r["path"]]
        self.assertEqual(len(routes), 5)
        for route in routes:
            self.assertTrue(route["admin"], route)

    def test_buttons_endpoint_list_set_remove(self):
        listed = p2.premium_emoji_buttons(self.db, 1, {})
        self.assertTrue(listed["ok"])
        self.assertEqual(len(listed["buttons"]), len(reg.BUTTONS))
        for btn in listed["buttons"]:
            self.assertRegex(btn["label"], FA, btn)
            self.assertRegex(btn["section_title"], FA, btn)

        saved = p2.premium_emoji_button_set(
            self.db, 1, {"button_id": "hb:fa:tools",
                         "custom_emoji_id": CID})
        self.assertEqual(saved["label"], "ابزارها")
        got = p2.premium_emoji_get(self.db, 1, {})
        self.assertEqual(got["button_map"]["hb:fa:tools"], CID)
        self.assertEqual(got["map"]["miniapp"]["label"], "مینی‌اپ")
        self.assertEqual(len(got["buttons"]), len(reg.BUTTONS))

        with self.assertRaises(ValueError):
            p2.premium_emoji_button_set(
                self.db, 1, {"button_id": "hb:fa:tools",
                             "custom_emoji_id": "not-a-number"})
        with self.assertRaises(ValueError):
            p2.premium_emoji_button_set(
                self.db, 1, {"button_id": "nope", "custom_emoji_id": CID})

        removed = p2.premium_emoji_button_remove(
            self.db, 1, {"button_id": "hb:fa:tools"})
        self.assertIsNone(removed["custom_emoji_id"])
        self.assertEqual(p2.premium_emoji_get(self.db, 1, {})["button_map"],
                         {})

    def test_legacy_set_validates_numeric_id(self):
        with self.assertRaises(ValueError):
            p2.premium_emoji_set(self.db, 1,
                                 {"key": "miniapp",
                                  "custom_emoji_id": "xyz"})
        out = p2.premium_emoji_set(self.db, 1,
                                   {"key": "miniapp",
                                    "custom_emoji_id": CID})
        self.assertEqual(out["label"], "مینی‌اپ")
        out = p2.premium_emoji_set(self.db, 1,
                                   {"key": "miniapp", "remove": True})
        self.assertIsNone(out["custom_emoji_id"])


class MiniAppUiTest(unittest.TestCase):
    def test_admin_page_lists_buttons_persian_with_save_remove(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "web_static/miniapp/app.js"),
                  encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("/api/miniapp/p2/premium-emoji/buttons", js)
        self.assertIn("/api/miniapp/p2/premium-emoji/buttons/set", js)
        self.assertIn("/api/miniapp/p2/premium-emoji/buttons/remove", js)
        self.assertIn("ایموجی پرمیوم دکمه‌ها", js)
        self.assertIn("adminGuard()", js)
        # کلیدهای انگلیسی قدیمی دیگر در ویرایشگر نیستند
        self.assertNotIn("theme_studio", js)
        self.assertNotIn("miniapp_roles", js)
        with open(os.path.join(root, "web_static/miniapp/index.html"),
                  encoding="utf-8") as fh:
            self.assertIn("app.js?v=98", fh.read())


if __name__ == "__main__":
    unittest.main()
