#!/usr/bin/env python3
"""
ON7 / Yurdum — Single-Source South Azerbaijani (`azb`) Language Pack Builder

Reads ONE canonical layout (`source/layout_spec.json`) + the On7Sözlük / Wikipedia azb /
Shahriar corpus and generates validated, ready-to-install artifacts for every platform:

  1. Unicode CLDR LDML Part 7 Keyboard XML (`dist/cldr/azb-Arab-IR.xml` + `azb_exemplars.json`)
  2. macOS Native Keyboard Layout (`dist/macos/SouthAzerbaijani.keylayout`)
  3. Linux X11 / Wayland XKB Symbols (`dist/linux/azb`)
  4. Windows MSKLC Layout Source (`dist/windows/azb.klc`, UTF-16LE BOM + LIGATURE table)
  5. Keyman Cross-Platform Desktop + iOS/Android Touch Layout & Lexical Model (`dist/keyman/*`)
  6. Hunspell Agglutinative Dictionary (`dist/hunspell/azb_IR.aff` & `azb_IR.dic`)
  7. AOSP / HeliBoard Android Combined Wordlist + Bigrams (`dist/android/azb_wordlist.combined`)
  8. ON7 Web Keyboard Offline Predictive Model (`dist/web/azb-predict.json`)
"""

from __future__ import annotations

import gzip
import html
import json
import math
import re
import shutil
import sqlite3
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from libzim.reader import Archive

PACK_ROOT = Path(__file__).resolve().parents[1]
ON7_ROOT = PACK_ROOT.parents[1]
LAYOUT_SPEC = PACK_ROOT / "source" / "layout_spec.json"
DIST = PACK_ROOT / "dist"
ADA_DB = ON7_ROOT / "adasozluk" / "ada.sqlite"
ZIM_PATH = ON7_ROOT / "resources" / "wikipedia_azb_all_nopic_2026-10.zim"
SHAHRIAR_TXT = ON7_ROOT / "resources" / "کتاب_کلیات_اشعار_ترکی_شهریار.txt"

ZWNJ = "\u200c"
AZB_BASE = set("آابپتثجچحخدذرزژسشصضطظعغفقکگڭلمنوهیئؤۆێأإ")
AZB_MARKS = set("\u0652\u064f\u064e\u0650\u0651")
STRIP_CTRL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\ufeff\u00ad]")
OPT_MARKS_RE = re.compile(r"[\u064b-\u065f\u0670\u0640]")
P_TAG_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")
TOKEN_RE = re.compile(r"[\u0621-\u065f\u0670-\u06d3\u200c]+")


def xml_attr_escape(s: str) -> str:
    """Escape string for XML attribute, encoding control/ZWNJ/combining cleanly as hex entities."""
    out = []
    for ch in s:
        cp = ord(ch)
        if ch == "&":
            out.append("&amp;")
        elif ch == '"':
            out.append("&quot;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif cp == 0x200C or cp == 0x200D or (0x064B <= cp <= 0x065F):
            out.append(f"&#x{cp:04X};")
        else:
            out.append(ch)
    return "".join(out)


def u_escape_ldml(s: str) -> str:
    """Format LDML output string using \\u{...} for ZWNJ/ZWJ/marks for clean readability."""
    out = []
    for ch in s:
        cp = ord(ch)
        if cp in (0x200C, 0x200D) or (0x064B <= cp <= 0x065F):
            out.append(f"\\u{{{cp:04X}}}")
        else:
            out.append(xml_escape(ch, {'"': "&quot;"}))
    return "".join(out)


# ---------------------------------------------------------------------------
# 1. Unicode CLDR LDML Part 7 (<keyboard3>) + Exemplar Sets
# ---------------------------------------------------------------------------
def build_cldr(spec: dict) -> None:
    out_dir = DIST / "cldr"
    out_dir.mkdir(parents=True, exist_ok=True)

    key_defs = []
    base_rows: dict[str, list[str]] = defaultdict(list)
    shift_rows: dict[str, list[str]] = defaultdict(list)
    alt_rows: dict[str, list[str]] = defaultdict(list)

    for k in spec["keys"]:
        iso = k["iso"]
        row_ch = iso[0]
        for layer, bucket in (("base", base_rows), ("shift", shift_rows), ("alt", alt_rows)):
            val = k[layer]
            kid = f"{iso.lower()}-{layer}"
            key_defs.append(f'    <key id="{kid}" output="{u_escape_ldml(val)}" />')
            bucket[row_ch].append(kid)

    def render_rows(bucket: dict[str, list[str]]) -> str:
        lines = []
        for r in ("E", "D", "C", "B", "A"):
            if bucket.get(r):
                lines.append(f'        <row keys="{" ".join(bucket[r])}" />')
        return "\n".join(lines)

    ldml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!--
  Unicode CLDR LDML Part 7 Keyboard Definition (UTS #35)
  Locale: {spec["id"]} ({spec["name"]} / {spec["nativeName"]})
  Generated from ON7 single-source layout specification ({spec["repository"]})
-->
<keyboard3 conformsTo="46" locale="{spec["id"]}">
  <info author="{xml_escape(spec["author"])}" name="{xml_escape(spec["name"])}" indicator="تور" layout="ISIRI-9141-AZB" />
  <version number="{spec["version"]}" />

  <keys>
{chr(10).join(key_defs)}
  </keys>

  <layers formId="iso">
    <layer modifiers="none">
{render_rows(base_rows)}
    </layer>
    <layer modifiers="shift">
{render_rows(shift_rows)}
    </layer>
    <layer modifiers="altR">
{render_rows(alt_rows)}
    </layer>
  </layers>
</keyboard3>
"""
    (out_dir / "azb-Arab-IR.xml").write_text(ldml, encoding="utf-8")

    exemplars = {
        "locale": "azb-Arab-IR",
        "cldrAlias": "az_Arab_IR",
        "nativeName": "جنوبی آذربایجان تورکجه‌سی",
        "exemplarCharacters": {
            "main": "[آ ا ب پ ت ث ج چ ح خ د ذ ر ز ژ س ش ص ض ط ظ ع غ ف ق ک گ ڭ ل م ن و ؤ {وْ} {وُ} ه ی ئ ێ]",
            "auxiliary": "[أ إ ۆ ء ً ٌ ٍ َ ُ ِ ّ ْ \u200c \u200d]",
            "punctuation": "[\\- ‐ ‑ – — ، ؛ \\: ! ؟ . … « » ( ) \\[ \\] \\{ \\}]",
            "numbers": "[۰ ۱ ۲ ۳ ۴ ۵ ۶ ۷ ۸ ۹ ٫ ٬ ٪]",
        },
        "notes": "Follows standard South Azerbaijani (Varlıq / On7Sözlük) Perso-Arabic orthography: Persian/Turkic ک (U+06A9) and ی (U+06CC), explicit Turkic vowels وْ (o), ؤ (ö), وُ (u), ئ (e), ێ (ı), and velar ڭ (ng).",
    }
    (out_dir / "azb_exemplars.json").write_text(
        json.dumps(exemplars, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("  [CLDR] Wrote dist/cldr/azb-Arab-IR.xml & azb_exemplars.json")


# ---------------------------------------------------------------------------
# 2. macOS Native .keylayout + .bundle (Ukelele-grade XML 1.1 + Command QWERTY)
# ---------------------------------------------------------------------------
def build_macos(spec: dict) -> None:
    out_dir = DIST / "macos"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Full US QWERTY map for Command shortcuts (Cmd+C/V/A/Z/X/Q/W/T/F/S work normally!)
    mac_qwerty = {
        50: "`", 18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7",
        28: "8", 25: "9", 29: "0", 27: "-", 24: "=",
        12: "q", 13: "w", 14: "e", 15: "r", 17: "t", 16: "y", 32: "u", 34: "i",
        31: "o", 35: "p", 33: "[", 30: "]", 42: "\\",
        0: "a", 1: "s", 2: "d", 3: "f", 5: "g", 4: "h", 38: "j", 40: "k",
        37: "l", 41: ";", 39: "'",
        6: "z", 7: "x", 8: "c", 9: "v", 11: "b", 45: "n", 46: "m", 43: ",",
        47: ".", 44: "/", 49: " ", 10: "`",
    }

    # Standard ASCII control layer (Ctrl+A..Z for Terminal / Emacs bindings)
    mac_control = {
        0: "&#x0001;", 11: "&#x0002;", 8: "&#x0003;", 2: "&#x0004;", 14: "&#x0005;",
        3: "&#x0006;", 5: "&#x0007;", 4: "&#x0008;", 34: "&#x0009;", 38: "&#x000A;",
        40: "&#x000B;", 37: "&#x000C;", 46: "&#x000D;", 45: "&#x000E;", 31: "&#x000F;",
        35: "&#x0010;", 12: "&#x0011;", 15: "&#x0012;", 1: "&#x0013;", 17: "&#x0014;",
        32: "&#x0015;", 9: "&#x0016;", 13: "&#x0017;", 7: "&#x0018;", 16: "&#x0019;",
        6: "&#x001A;", 33: "&#x001B;", 42: "&#x001C;", 30: "&#x001D;", 22: "&#x001E;",
        27: "&#x001F;", 49: " ",
    }

    # Essential control, navigation, function & numpad keys (valid in XML 1.1)
    special_keys = [
        (36, "&#x000D;"),   # Return
        (48, "&#x0009;"),   # Tab
        (51, "&#x0008;"),   # Delete / Backspace
        (52, "&#x0003;"),   # PowerBook Enter
        (53, "&#x001B;"),   # Escape
        (65, "."),          # Numpad .
        (66, "&#x001D;"),   # Numpad Right
        (67, "*"),          # Numpad *
        (69, "+"),          # Numpad +
        (70, "&#x001C;"),   # Numpad Left
        (71, "&#x001B;"),   # Clear
        (72, "&#x001F;"),   # Numpad Down
        (75, "/"),          # Numpad /
        (76, "&#x0003;"),   # Numpad Enter
        (77, "&#x001E;"),   # Numpad Up
        (78, "-"),          # Numpad -
        (81, "="),          # Numpad =
        (82, "0"), (83, "1"), (84, "2"), (85, "3"), (86, "4"),
        (87, "5"), (88, "6"), (89, "7"), (91, "8"), (92, "9"),
        (96, "&#x0010;"), (97, "&#x0010;"), (98, "&#x0010;"), (99, "&#x0010;"),
        (100, "&#x0010;"), (101, "&#x0010;"), (103, "&#x0010;"), (105, "&#x0010;"),
        (106, "&#x0010;"), (107, "&#x0010;"), (109, "&#x0010;"), (111, "&#x0010;"),
        (113, "&#x0010;"), (114, "&#x0005;"),  # Help
        (115, "&#x0001;"),  # Home
        (116, "&#x000B;"),  # Page Up
        (117, "&#x007F;"),  # Forward Delete
        (118, "&#x0010;"),
        (119, "&#x0004;"),  # End
        (120, "&#x0010;"),
        (121, "&#x000C;"),  # Page Down
        (122, "&#x0010;"),
        (123, "&#x001C;"),  # Left Arrow
        (124, "&#x001D;"),  # Right Arrow
        (125, "&#x001F;"),  # Down Arrow
        (126, "&#x001E;"),  # Up Arrow
    ]

    def render_azb_map(layer_name: str, idx: int) -> str:
        lines = [f'    <keyMap index="{idx}">']
        seen: set[int] = set()
        for k in spec["keys"]:
            mc = k["mac"]
            seen.add(mc)
            val = k[layer_name]
            lines.append(f'      <key code="{mc}" output="{xml_attr_escape(val)}" />')
        # ISO extra key (code 10) mirrors backtick/ZWNJ key (code 50)
        if 10 not in seen:
            iso_val = spec["keys"][0][layer_name]
            lines.append(f'      <key code="10" output="{xml_attr_escape(iso_val)}" />')
            seen.add(10)
        for mc, ent in special_keys:
            if mc not in seen:
                lines.append(f'      <key code="{mc}" output="{ent}" />')
                seen.add(mc)
        lines.append("    </keyMap>")
        return "\n".join(lines)

    def render_static_map(mapping: dict[int, str], idx: int, raw_entities: bool = False) -> str:
        lines = [f'    <keyMap index="{idx}">']
        seen: set[int] = set()
        for mc, val in sorted(mapping.items()):
            seen.add(mc)
            out_s = val if raw_entities else xml_attr_escape(val)
            lines.append(f'      <key code="{mc}" output="{out_s}" />')
        for mc, ent in special_keys:
            if mc not in seen:
                lines.append(f'      <key code="{mc}" output="{ent}" />')
                seen.add(mc)
        lines.append("    </keyMap>")
        return "\n".join(lines)

    def render_keylayout(kb_name: str) -> str:
        return f"""<?xml version="1.1" encoding="UTF-8"?>
<!DOCTYPE keyboard SYSTEM "file://localhost/System/Library/DTDs/KeyboardLayout.dtd">
<!--
  South Azerbaijani (ON7 / ISIRI 9141+) macOS Keyboard Layout
  Recommended install: copy SouthAzerbaijani.bundle to ~/Library/Keyboard Layouts/
  Log out and back in, then enable under System Settings -> Keyboard -> Input Sources -> + -> Azerbaijani.
-->
<keyboard group="126" id="-28676" name="{kb_name}" maxout="4">
  <layouts>
    <layout first="0" last="17" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="18" last="18" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="21" last="23" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="30" last="30" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="33" last="33" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="36" last="36" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="194" last="194" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="197" last="197" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="200" last="201" mapSet="azbMapSet" modifiers="commonModifiers" />
    <layout first="206" last="207" mapSet="azbMapSet" modifiers="commonModifiers" />
  </layouts>
  <modifierMap id="commonModifiers" defaultIndex="0">
    <keyMapSelect mapIndex="0">
      <modifier keys="" />
      <modifier keys="caps" />
    </keyMapSelect>
    <keyMapSelect mapIndex="1">
      <modifier keys="anyShift caps?" />
    </keyMapSelect>
    <keyMapSelect mapIndex="2">
      <modifier keys="anyOption anyShift? caps?" />
    </keyMapSelect>
    <keyMapSelect mapIndex="3">
      <modifier keys="command anyShift? anyOption? caps?" />
    </keyMapSelect>
    <keyMapSelect mapIndex="4">
      <modifier keys="anyControl anyShift? anyOption? caps? command?" />
    </keyMapSelect>
  </modifierMap>
  <keyMapSet id="azbMapSet">
{render_azb_map("base", 0)}
{render_azb_map("shift", 1)}
{render_azb_map("alt", 2)}
{render_static_map(mac_qwerty, 3, raw_entities=False)}
{render_static_map(mac_control, 4, raw_entities=True)}
  </keyMapSet>
</keyboard>
"""

    # 1. Loose .keylayout (for power users / Ukelele inspection)
    (out_dir / "SouthAzerbaijani.keylayout").write_text(
        render_keylayout("South Azerbaijani (ON7)"), encoding="utf-8"
    )

    # 2. Proper macOS .bundle (categorized under "Azerbaijani" in System Settings!)
    bundle_dir = out_dir / "SouthAzerbaijani.bundle"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    contents = bundle_dir / "Contents"
    res = contents / "Resources"
    (res / "en.lproj").mkdir(parents=True, exist_ok=True)
    (res / "az.lproj").mkdir(parents=True, exist_ok=True)

    # Filename stem, <keyboard name="...">, and KLInfo_<stem> MUST match identically!
    (res / "SouthAzerbaijani.keylayout").write_text(
        render_keylayout("SouthAzerbaijani"), encoding="utf-8"
    )

    info_plist = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>CFBundleDevelopmentRegion</key>
\t<string>en</string>
\t<key>CFBundleIdentifier</key>
\t<string>org.on7.keyboardlayout.southazerbaijani</string>
\t<key>CFBundleInfoDictionaryVersion</key>
\t<string>6.0</string>
\t<key>CFBundleName</key>
\t<string>SouthAzerbaijani</string>
\t<key>CFBundlePackageType</key>
\t<string>BNDL</string>
\t<key>CFBundleShortVersionString</key>
\t<string>0.2.0</string>
\t<key>CFBundleVersion</key>
\t<string>2</string>
\t<key>KLInfo_SouthAzerbaijani</key>
\t<dict>
\t\t<key>TISInputSourceID</key>
\t\t<string>org.on7.keyboardlayout.southazerbaijani.standard</string>
\t\t<key>TISIntendedLanguage</key>
\t\t<string>az</string>
\t</dict>
</dict>
</plist>
"""
    (contents / "Info.plist").write_text(info_plist, encoding="utf-8")

    # Localized display names (UTF-16 with BOM, standard macOS .strings format)
    en_strings = '"SouthAzerbaijani" = "South Azerbaijani (ON7)";\n'
    az_strings = '"SouthAzerbaijani" = "Cənubi Azərbaycan (ON7)";\n'
    (res / "en.lproj" / "InfoPlist.strings").write_bytes(b"\xff\xfe" + en_strings.encode("utf-16-le"))
    (res / "az.lproj" / "InfoPlist.strings").write_bytes(b"\xff\xfe" + az_strings.encode("utf-16-le"))

    # Zip the .bundle cleanly for web download (preserves bundle folder intact on Safari!)
    zip_path = out_dir / "SouthAzerbaijani.bundle.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(out_dir)
                zf.write(file_path, arcname)

    print("  [macOS] Wrote dist/macos/SouthAzerbaijani.keylayout & SouthAzerbaijani.bundle.zip")


# ---------------------------------------------------------------------------
# 3. Linux X11 / Wayland XKB Symbols (~/.config/xkb/symbols/azb)
# ---------------------------------------------------------------------------
def xkb_sym(val: str) -> str:
    if val == " ":
        return "space"
    if len(val) == 1:
        cp = ord(val)
        if 0x20 < cp < 0x7F and val.isalnum():
            return val
        return f"U{cp:04X}"
    # XKB single keysym cannot emit 2 codepoints directly; emit primary mark or base with comment
    # (for وْ -> sukun U0652 on AltGr or base U0648; note in XKB users pair with Compose or Keyman/IBus)
    if val == "وْ":
        return "U0652"
    if val == "وُ":
        return "U064F"
    return f"U{ord(val[0]):04X}"


def build_linux_xkb(spec: dict) -> None:
    out_dir = DIST / "linux"
    out_dir.mkdir(parents=True, exist_ok=True)

    iso_to_xkb = {
        "E00": "TLDE", "E01": "AE01", "E02": "AE02", "E03": "AE03", "E04": "AE04",
        "E05": "AE05", "E06": "AE06", "E07": "AE07", "E08": "AE08", "E09": "AE09",
        "E10": "AE10", "E11": "AE11", "E12": "AE12",
        "D01": "AD01", "D02": "AD02", "D03": "AD03", "D04": "AD04", "D05": "AD05",
        "D06": "AD06", "D07": "AD07", "D08": "AD08", "D09": "AD09", "D10": "AD10",
        "D11": "AD11", "D12": "AD12", "D13": "BKSL",
        "C01": "AC01", "C02": "AC02", "C03": "AC03", "C04": "AC04", "C05": "AC05",
        "C06": "AC06", "C07": "AC07", "C08": "AC08", "C09": "AC09", "C10": "AC10",
        "C11": "AC11",
        "B01": "AB01", "B02": "AB02", "B03": "AB03", "B04": "AB04", "B05": "AB05",
        "B06": "AB06", "B07": "AB07", "B08": "AB08", "B09": "AB09", "B10": "AB10",
        "A03": "SPCE",
    }

    lines = [
        "// South Azerbaijani (ON7 / ISIRI 9141+) XKB Keyboard Layout",
        "// User-level install (Wayland & X11, no sudo): copy to ~/.config/xkb/symbols/azb",
        "// Activate on X11: setxkbmap -layout azb",
        "",
        'default partial alphanumeric_keys',
        'xkb_symbols "basic" {',
        '    name[Group1] = "South Azerbaijani (ON7)";',
        "",
    ]
    for k in spec["keys"]:
        xkey = iso_to_xkb.get(k["iso"])
        if not xkey:
            continue
        b, s, a = xkb_sym(k["base"]), xkb_sym(k["shift"]), xkb_sym(k["alt"])
        lines.append(f"    key <{xkey}> {{ [ {b:8s}, {s:8s}, {a:8s}, {a:8s} ] }};")

    lines += [
        "",
        '    include "level3(ralt_switch)"',
        "};",
        "",
    ]
    (out_dir / "azb").write_text("\n".join(lines), encoding="utf-8")
    print("  [Linux] Wrote dist/linux/azb (XKB symbols)")


# ---------------------------------------------------------------------------
# 4. Windows MSKLC .klc (UTF-16LE BOM + LIGATURE table for single-key وْ / وُ!)
# ---------------------------------------------------------------------------
def build_windows_klc(spec: dict) -> None:
    out_dir = DIST / "windows"
    out_dir.mkdir(parents=True, exist_ok=True)

    iso_to_sc = {
        "E00": "29", "E01": "02", "E02": "03", "E03": "04", "E04": "05", "E05": "06",
        "E06": "07", "E07": "08", "E08": "09", "E09": "0a", "E10": "0b", "E11": "0c", "E12": "0d",
        "D01": "10", "D02": "11", "D03": "12", "D04": "13", "D05": "14", "D06": "15",
        "D07": "16", "D08": "17", "D09": "18", "D10": "19", "D11": "1a", "D12": "1b", "D13": "2b",
        "C01": "1e", "C02": "1f", "C03": "20", "C04": "21", "C05": "22", "C06": "23",
        "C07": "24", "C08": "25", "C09": "26", "C10": "27", "C11": "28",
        "B01": "2c", "B02": "2d", "B03": "2e", "B04": "2f", "B05": "30", "B06": "31",
        "B07": "32", "B08": "33", "B09": "34", "B10": "35",
        "A03": "39",
    }

    def klc_cell(val: str) -> str:
        if len(val) == 1:
            return f"{ord(val):04x}"
        return "%%"  # Multi-codepoint ligature (defined in LIGATURE table below!)

    layout_rows = []
    ligature_rows = []
    for k in spec["keys"]:
        sc = iso_to_sc.get(k["iso"])
        if not sc:
            continue
        vk = k["vk"]
        b, s, a = klc_cell(k["base"]), klc_cell(k["shift"]), klc_cell(k["alt"])
        layout_rows.append(f"{sc}\t{vk:10s}\t0\t{b}\t{s}\t{a}")
        for mod_idx, val in ((0, k["base"]), (1, k["shift"]), (2, k["alt"])):
            if len(val) > 1:
                cps = "\t".join(f"{ord(c):04x}" for c in val)
                ligature_rows.append(f"{vk:10s}\t{mod_idx}\t{cps}\t// {val}")

    klc = (
        'KBD\tazbON7\t"South Azerbaijani (ON7)"\r\n\r\n'
        'COPYRIGHT\t"(c) 2026 ON7 / Yurdum Contributors (MIT)"\r\n\r\n'
        'COMPANY\t"ON7 / Yurdum"\r\n\r\n'
        'LOCALENAME\t"azb-Arab-IR"\r\n\r\n'
        'LOCALEID\t"00000429"\r\n\r\n'
        'VERSION\t1.0\r\n\r\n'
        'SHIFTSTATE\r\n\r\n'
        '0\t// Column 4 (Base)\r\n'
        '1\t// Column 5 (Shift)\r\n'
        '6\t// Column 6 (Ctrl+Alt / AltGr)\r\n\r\n'
        'LAYOUT\t\t; an extra @ at the end is a dead key\r\n\r\n'
        '//SC\tVK_\tCap\t0\t1\t6\r\n'
        + "\r\n".join(layout_rows)
        + "\r\n\r\nLIGATURE\r\n\r\n//VK_\tMod#\tChar0\tChar1\r\n"
        + "\r\n".join(ligature_rows)
        + "\r\n\r\nKEYNAME\r\n01\tEsc\r\n\r\nDESCRIPTIONS\r\n0409\tSouth Azerbaijani (ON7)\r\n\r\n"
        "LANGUAGENAMES\r\n0409\tSouth Azerbaijani (Iran)\r\n\r\nENDKBD\r\n"
    )
    (out_dir / "azb.klc").write_bytes(b"\xff\xfe" + klc.encode("utf-16-le"))
    print("  [Windows] Wrote dist/windows/azb.klc (UTF-16LE + LIGATURE)")


# ---------------------------------------------------------------------------
# 5. Keyman Cross-Platform Desktop + iOS/Android Touch Layout + Package Spec
# ---------------------------------------------------------------------------
def kmn_output(val: str) -> str:
    return " ".join(f"U+{ord(c):04X}" for c in val)


def build_keyman(spec: dict) -> None:
    out_dir = DIST / "keyman"
    out_dir.mkdir(parents=True, exist_ok=True)

    vk_to_kmn = {
        "OEM_3": "K_BKQUOTE", "1": "K_1", "2": "K_2", "3": "K_3", "4": "K_4", "5": "K_5",
        "6": "K_6", "7": "K_7", "8": "K_8", "9": "K_9", "0": "K_0", "OEM_MINUS": "K_HYPHEN",
        "OEM_PLUS": "K_EQUAL", "OEM_4": "K_LBRKT", "OEM_6": "K_RBRKT", "OEM_5": "K_BKSLASH",
        "OEM_1": "K_COLON", "OEM_7": "K_QUOTE", "OEM_COMMA": "K_COMMA", "OEM_PERIOD": "K_PERIOD",
        "OEM_2": "K_SLASH", "SPACE": "K_SPACE",
    }

    rules = []
    for k in spec["keys"]:
        vk = k["vk"]
        kmn_k = vk_to_kmn.get(vk, f"K_{vk}")
        rules.append(f"+ [{kmn_k}] > {kmn_output(k['base'])}")
        rules.append(f"+ [SHIFT {kmn_k}] > {kmn_output(k['shift'])}")
        rules.append(f"+ [RALT {kmn_k}] > {kmn_output(k['alt'])}")

    kmn = f"""c South Azerbaijani (ON7 / ISIRI 9141+) Keyman Keyboard
c Supports Windows, macOS, Linux, Web, iOS, and Android.
store(&VERSION) '15.0'
store(&NAME) 'South Azerbaijani (ON7)'
store(&COPYRIGHT) '© 2026 ON7 / Yurdum Contributors (MIT)'
store(&KEYBOARDVERSION) '{spec["version"]}'
store(&TARGETS) 'any'
store(&KMW_RTL) '1'
store(&LAYOUTFILE) 'azb_on7.keyman-touch-layout'
store(&VISUALKEYBOARD) 'azb_on7.kvk'

begin Unicode > use(main)

group(main) using keys
{chr(10).join(rules)}
"""
    (out_dir / "azb_on7.kmn").write_text(kmn, encoding="utf-8")

    # Mobile Touch Layout JSON (iOS & Android) with authentic South Azerbaijani long-press popups!
    def mk_key(text: str, kid: str, sk: list[dict] | None = None, width: str | None = None, sp: str | None = None) -> dict:
        obj: dict = {"id": kid, "text": text}
        if width:
            obj["width"] = width
        if sp:
            obj["sp"] = sp
        if sk:
            obj["sk"] = sk
        return obj

    touch = {
        "phone": {
            "font": "Noto Sans Azerbaijan",
            "displayUnderlying": False,
            "layer": [
                {
                    "id": "default",
                    "row": [
                        {
                            "id": 1,
                            "key": [
                                mk_key("ض", "K_Q", [mk_key("ْ", "U_0652")]),
                                mk_key("ص", "K_W", [mk_key("ُ", "U_064F")]),
                                mk_key("ث", "K_E", [mk_key("َ", "U_064E")]),
                                mk_key("ق", "K_R", [mk_key("ِ", "U_0650")]),
                                mk_key("ف", "K_T", [mk_key("ّ", "U_0651")]),
                                mk_key("غ", "K_Y"),
                                mk_key("ع", "K_U"),
                                mk_key("ه", "K_I", [mk_key("ۀ", "U_06C0")]),
                                mk_key("خ", "K_O"),
                                mk_key("ح", "K_P"),
                                mk_key("ج", "K_LBRKT", [mk_key("چ", "K_RBRKT")]),
                            ],
                        },
                        {
                            "id": 2,
                            "key": [
                                mk_key("ش", "K_A"),
                                mk_key("س", "K_S"),
                                mk_key("ی", "K_D", [mk_key("ئ", "U_0626"), mk_key("ێ", "U_06CE")]),
                                mk_key("ب", "K_F", [mk_key("پ", "K_M")]),
                                mk_key("ل", "K_G"),
                                mk_key("ا", "K_H", [mk_key("آ", "U_0622"), mk_key("أ", "U_0623"), mk_key("إ", "U_0625")]),
                                mk_key("ت", "K_J"),
                                mk_key("ن", "K_K", [mk_key("ڭ", "U_06AD")]),
                                mk_key("م", "K_L"),
                                mk_key("ک", "K_COLON", [mk_key("گ", "K_QUOTE"), mk_key("ڭ", "U_06AD")]),
                                mk_key("گ", "K_QUOTE"),
                            ],
                        },
                        {
                            "id": 3,
                            "key": [
                                {"id": "K_SHIFT", "text": "⇧", "width": "130", "sp": "1", "nextlayer": "shift"},
                                mk_key("چ", "K_RBRKT"),
                                mk_key("ظ", "K_Z"),
                                mk_key("ط", "K_X"),
                                mk_key("ز", "K_C", [mk_key("ژ", "U_0698")]),
                                mk_key("ر", "K_V"),
                                mk_key("ذ", "K_B"),
                                mk_key("د", "K_N"),
                                mk_key("پ", "K_M"),
                                mk_key("و", "K_COMMA", [
                                    mk_key("وْ", "U_0648_0652"),
                                    mk_key("ؤ", "U_0624"),
                                    mk_key("وُ", "U_0648_064F"),
                                    mk_key("ۆ", "U_06C6"),
                                ]),
                                {"id": "K_BKSP", "text": "⌫", "width": "130", "sp": "1"},
                            ],
                        },
                        {
                            "id": 4,
                            "key": [
                                {"id": "K_LOPT", "text": "۱۲۳", "width": "150", "sp": "1", "nextlayer": "numeric"},
                                mk_key("‌", "U_200C", width="120", sp="1"),
                                mk_key("تورکجه", "K_SPACE", width="480"),
                                mk_key(".", "K_PERIOD", [mk_key("،", "U_060C"), mk_key("؟", "U_061F"), mk_key("!", "U_0021")], width="110"),
                                {"id": "K_ENTER", "text": "↵", "width": "140", "sp": "1"},
                            ],
                        },
                    ],
                },
                {
                    "id": "shift",
                    "row": [
                        {
                            "id": 1,
                            "key": [
                                mk_key("وْ", "U_0648_0652"),
                                mk_key("ؤ", "U_0624"),
                                mk_key("وُ", "U_0648_064F"),
                                mk_key("ۆ", "U_06C6"),
                                mk_key("ئ", "U_0626"),
                                mk_key("ێ", "U_06CE"),
                                mk_key("آ", "U_0622"),
                                mk_key("ڭ", "U_06AD"),
                                mk_key("ژ", "U_0698"),
                                mk_key("ْ", "U_0652"),
                                mk_key("ُ", "U_064F"),
                            ],
                        },
                        {
                            "id": 2,
                            "key": [
                                mk_key("َ", "U_064E"),
                                mk_key("ِ", "U_0650"),
                                mk_key("ّ", "U_0651"),
                                mk_key("«", "U_00AB"),
                                mk_key("»", "U_00BB"),
                                mk_key("،", "U_060C"),
                                mk_key("؛", "U_061B"),
                                mk_key("؟", "U_061F"),
                                mk_key("ـ", "U_0640"),
                                {"id": "K_BKSP", "text": "⌫", "width": "150", "sp": "1"},
                            ],
                        },
                        {
                            "id": 3,
                            "key": [
                                {"id": "K_SHIFT", "text": "تور", "width": "200", "sp": "1", "nextlayer": "default"},
                                mk_key("‌", "U_200C", width="150", sp="1"),
                                mk_key(" ", "K_SPACE", width="500"),
                                {"id": "K_ENTER", "text": "↵", "width": "150", "sp": "1"},
                            ],
                        },
                    ],
                },
                {
                    "id": "numeric",
                    "row": [
                        {
                            "id": 1,
                            "key": [mk_key(d, f"K_{i}") for i, d in enumerate("۱۲۳۴۵۶۷۸۹۰")],
                        },
                        {
                            "id": 2,
                            "key": [
                                mk_key("-", "K_HYPHEN"), mk_key("/", "K_SLASH"), mk_key(":", "U_003A"),
                                mk_key("؛", "U_061B"), mk_key("(", "U_0028"), mk_key(")", "U_0029"),
                                mk_key("«", "U_00AB"), mk_key("»", "U_00BB"), mk_key("٪", "U_066A"),
                                {"id": "K_BKSP", "text": "⌫", "width": "140", "sp": "1"},
                            ],
                        },
                        {
                            "id": 3,
                            "key": [
                                {"id": "K_LOPT", "text": "تور", "width": "200", "sp": "1", "nextlayer": "default"},
                                mk_key(" ", "K_SPACE", width="600"),
                                {"id": "K_ENTER", "text": "↵", "width": "200", "sp": "1"},
                            ],
                        },
                    ],
                },
            ],
        }
    }
    (out_dir / "azb_on7.keyman-touch-layout").write_text(
        json.dumps(touch, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    kps = f"""<?xml version="1.0" encoding="utf-8"?>
<Package>
  <System>
    <KeymanDeveloperVersion>17.0</KeymanDeveloperVersion>
    <FileVersion>7.0</FileVersion>
  </System>
  <Options>
    <ExecuteProgram></ExecuteProgram>
    <MSIFileName></MSIFileName>
    <MSIOptions></MSIOptions>
  </Options>
  <Info>
    <Name URL="{spec["homepage"]}">South Azerbaijani (ON7)</Name>
    <Copyright URL="{spec["repository"]}">© 2026 ON7 / Yurdum Contributors (MIT)</Copyright>
    <Author URL="{spec["homepage"]}">ON7 / Yurdum</Author>
    <Version URL="">{spec["version"]}</Version>
    <Description>South Azerbaijani (azb / تورکجه) ISIRI 9141+ keyboard with single-key Turkic vowels (وْ، ؤ، وُ، ئ، ێ، ڭ، ZWNJ) and predictive lexicon.</Description>
  </Info>
  <Keyboards>
    <Keyboard>
      <Name>South Azerbaijani (ON7)</Name>
      <ID>azb_on7</ID>
      <Version>{spec["version"]}</Version>
      <Languages>
        <Language ID="azb-Arab-IR">South Azerbaijani</Language>
      </Languages>
    </Keyboard>
  </Keyboards>
</Package>
"""
    (out_dir / "azb_on7.kps").write_text(kps, encoding="utf-8")
    print("  [Keyman] Wrote dist/keyman/azb_on7.{kmn,keyman-touch-layout,kps}")


# ---------------------------------------------------------------------------
# 6. Corpus Extraction -> Hunspell (azb_IR) + HeliBoard/AOSP + Keyman TSV + Web Predict
# ---------------------------------------------------------------------------
def clean_token(w: str) -> str:
    w = STRIP_CTRL_RE.sub("", w.strip())
    w = w.replace("\u00ac", ZWNJ).replace("\u0640", "")
    w = w.replace("\u0643", "ک").replace("\u064a", "ی").replace("\u0649", "ی")
    w = re.sub(r"\u200c+", ZWNJ, w).strip(ZWNJ)
    out = []
    for ch in w:
        if ch in AZB_BASE or ch == ZWNJ:
            out.append(ch)
        elif ch == "\u0652" and out and out[-1] in ("و", "ی"):
            out.append(ch)
        elif ch == "\u064f" and out and out[-1] == "و":
            out.append(ch)
    res = "".join(out).strip(ZWNJ)
    return re.sub(r"\u200c+", ZWNJ, res)


def is_valid_word(w: str) -> bool:
    if not w or w[0] in AZB_MARKS:
        return False
    base_len = sum(1 for c in w if c in AZB_BASE)
    return 1 <= base_len <= 18 and all(c in AZB_BASE or c in AZB_MARKS or c == ZWNJ for c in w)


def to_tolerant(w: str) -> str:
    return OPT_MARKS_RE.sub("", w).replace("ؤ", "و").replace("ێ", "ی").replace("أ", "ا").replace("إ", "ا").replace(ZWNJ, "")


def detect_harmony(word: str) -> str:
    """
    Classify a South Azerbaijani Perso-Arabic word as Back ('B') or Front ('F')
    for Hunspell agglutinative suffix attachment (vowel harmony).
    """
    # Check rightmost explicit harmony cues first (last syllable governs Turkish/AZB suffix harmony!)
    for ch in reversed(word):
        if ch in ("ؤ", "ۆ", "ئ", "ێ", "گ", "ک"):
            return "F"
        if ch in ("ق", "غ", "آ", "ص", "ط", "ض", "ظ"):
            return "B"
    if "و\u0652" in word or "و\u064f" in word or "ا" in word:
        return "B"
    if "ه" in word or "ی" in word:
        return "F"
    return "B"


def build_dictionaries_and_predictors() -> dict:
    t0 = time.time()
    print("  [Corpus] Loading On7Sözlük (ada.sqlite src='sz')...")
    con = sqlite3.connect(str(ADA_DB))
    rows = con.execute("SELECT word, dictionary FROM entries WHERE src='sz'").fetchall()
    con.close()

    ada_roots: dict[str, int] = {}
    tol_to_canon: dict[str, str] = {}
    tol_rank: dict[str, tuple] = {}

    for raw_w, dictionary in rows:
        if not raw_w:
            continue
        head = re.sub(r"\s+[0-9۰-۹]+$", "", raw_w.strip())
        if any(sep in head for sep in (" ", "(", ")", "/", "–", "-")):
            continue
        w = clean_token(head)
        if not is_valid_word(w):
            continue
        is_qashqai = "قشقایی" in (dictionary or "")
        ada_roots[w] = ada_roots.get(w, 0) + (1 if is_qashqai else 3)
        tol = to_tolerant(w)
        has_mark = int(any(c in w for c in ("ؤ", "ئ", "ێ", "\u0652", "\u064f", ZWNJ)))
        rank = (0 if is_qashqai else 1, has_mark, ada_roots[w], -len(w))
        if tol not in tol_rank or rank > tol_rank[tol]:
            tol_rank[tol] = rank
            tol_to_canon[tol] = w

    print(f"  [Corpus] Loaded {len(ada_roots):,} cleaned On7Sözlük roots. Scanning azb Wikipedia + Shahriar for unigrams & bigrams...")
    unigrams: Counter[str] = Counter()
    bigrams: dict[str, Counter[str]] = defaultdict(Counter)

    zim = Archive(str(ZIM_PATH))
    total_entries = zim.all_entry_count
    stride = max(1, total_entries // 30000)
    articles = 0
    for idx in range(0, total_entries, stride):
        e = zim.get_entry_by_id(idx)
        if e.is_redirect:
            continue
        item = e.get_item()
        if item.mimetype != "text/html":
            continue
        raw_html = bytes(item.content).decode("utf-8", "ignore")
        paras = P_TAG_RE.findall(raw_html)
        if not paras:
            continue
        articles += 1
        for p in paras:
            txt = html.unescape(TAG_RE.sub(" ", p))
            toks = []
            for raw_t in TOKEN_RE.findall(txt):
                if "\u0643" in raw_t or "\u064a" in raw_t or "\u0629" in raw_t:
                    continue
                ct = clean_token(raw_t)
                if is_valid_word(ct):
                    # Upgrade to canonical On7Sözlük Varlıq form when unambiguous
                    canon = tol_to_canon.get(to_tolerant(ct))
                    w_final = canon if (canon and len(canon) <= len(ct) + 2) else ct
                    toks.append(w_final)
            for i, w in enumerate(toks):
                unigrams[w] += 1
                if i + 1 < len(toks):
                    bigrams[w][toks[i + 1]] += 1

    if SHAHRIAR_TXT.exists():
        txt = SHAHRIAR_TXT.read_text(encoding="utf-8", errors="ignore")
        sh_toks = [clean_token(t) for t in TOKEN_RE.findall(txt)]
        sh_toks = [t for t in sh_toks if is_valid_word(t)]
        for i, w in enumerate(sh_toks):
            canon = tol_to_canon.get(to_tolerant(w), w)
            unigrams[canon] += 10
            if i + 1 < len(sh_toks):
                nxt = tol_to_canon.get(to_tolerant(sh_toks[i + 1]), sh_toks[i + 1])
                bigrams[canon][nxt] += 10

    # Ensure every On7Sözlük root gets at least baseline frequency
    for w, wt in ada_roots.items():
        if w not in unigrams:
            unigrams[w] = wt

    ranked_words = unigrams.most_common()
    print(f"  [Corpus] Scanned {articles:,} azb Wikipedia articles; {len(ranked_words):,} ranked words in {time.time()-t0:.1f}s")

    # --- A. Hunspell (azb_IR.aff & azb_IR.dic) ---
    h_dir = DIST / "hunspell"
    h_dir.mkdir(parents=True, exist_ok=True)

    aff_content = """# Hunspell Affix File for South Azerbaijani (azb_IR / جنوبی آذربایجان تورکجه‌سی)
# Generated by ON7 / Yurdum from On7Sözlük + South Azerbaijani agglutinative morphology
# License: MIT / CC-BY-SA-4.0 (https://github.com/aminkh17/azb-language-pack)

SET UTF-8
LANG azb_IR
TRY ایولرمقنتکدسبشْهزچجگآغئخپؤفحعصطژضذثڭ
WORDCHARS \u200c\u0652\u064f

# Common South Azerbaijani keyboard & orthography typo replacements
REP 12
REP ي ی
REP ك ک
REP ى ی
REP ة ه
REP و وْ
REP و ؤ
REP و وُ
REP ی ێ
REP ی ئ
REP ا آ
REP گ ڭ
REP ن ڭ

# Flag B: Back-vowel harmony suffixes (kalın: a, ı, o, u)
SFX B Y 22
SFX B 0 لار .
SFX B 0 لاردا .
SFX B 0 لاردان .
SFX B 0 لارا .
SFX B 0 لاری .
SFX B 0 لارین .
SFX B 0 لاریندان .
SFX B 0 دا .
SFX B 0 دان .
SFX B 0 ا .
SFX B 0 ی .
SFX B 0 ین .
SFX B 0 نین .
SFX B 0 سی .
SFX B 0 سینی .
SFX B 0 لیق .
SFX B 0 لوق .
SFX B 0 لی .
SFX B 0 سیز .
SFX B 0 چی .
SFX B 0 دور .
SFX B 0 دورلار .

# Flag F: Front-vowel harmony suffixes (incə: e, ə, i, ö, ü)
SFX F Y 22
SFX F 0 لر .
SFX F 0 لرده .
SFX F 0 لردن .
SFX F 0 لره .
SFX F 0 لری .
SFX F 0 لرین .
SFX F 0 لریندن .
SFX F 0 ده .
SFX F 0 دن .
SFX F 0 ه .
SFX F 0 ی .
SFX F 0 ین .
SFX F 0 نین .
SFX F 0 سی .
SFX F 0 سینی .
SFX F 0 لیک .
SFX F 0 لوک .
SFX F 0 لی .
SFX F 0 سیز .
SFX F 0 چی .
SFX F 0 دیر .
SFX F 0 دیرلر .

# Flag Z: ZWNJ-attached suffixes for stems ending in vowel ه (e.g. اؤلکه -> اؤلکه‌لر، اؤلکه‌ده)
SFX Z Y 10
SFX Z 0 \u200cلر ه
SFX Z 0 \u200cلرده ه
SFX Z 0 \u200cلردن ه
SFX Z 0 \u200cلری ه
SFX Z 0 \u200cده ه
SFX Z 0 \u200cدن ه
SFX Z 0 \u200cسی ه
SFX Z 0 \u200cسینی ه
SFX Z 0 \u200cدیر ه
SFX Z 0 \u200cلیک ه
"""
    (h_dir / "azb_IR.aff").write_text(aff_content, encoding="utf-8")

    # Write Hunspell .dic (all cleaned On7Sözlük roots + top 12k high-freq corpus words)
    dic_entries = {}
    for w in sorted(ada_roots.keys()):
        flags = detect_harmony(w)
        if w.endswith("ه"):
            flags += "Z"
        dic_entries[w] = flags
    for w, freq in ranked_words[:12000]:
        if w not in dic_entries and freq >= 8:
            dic_entries[w] = ""  # Already inflected corpus word, no double-suffixing

    dic_lines = [str(len(dic_entries))] + [
        f"{w}/{flags}" if flags else w for w, flags in sorted(dic_entries.items())
    ]
    (h_dir / "azb_IR.dic").write_text("\n".join(dic_lines) + "\n", encoding="utf-8")
    print(f"  [Hunspell] Wrote dist/hunspell/azb_IR.dic ({len(dic_entries):,} stems) & azb_IR.aff")

    # --- B. Keyman Lexical Model Wordlist (TSV) ---
    km_dir = DIST / "keyman"
    top_35k = ranked_words[:35000]
    tsv_lines = [f"{w}\t{c}" for w, c in top_35k]
    (km_dir / "azb_wordlist.tsv").write_text("\n".join(tsv_lines) + "\n", encoding="utf-8")
    print(f"  [Keyman] Wrote dist/keyman/azb_wordlist.tsv ({len(top_35k):,} ranked words)")

    # --- C. AOSP / HeliBoard Combined Wordlist + Bigrams ---
    and_dir = DIST / "android"
    and_dir.mkdir(parents=True, exist_ok=True)
    max_log = math.log1p(top_35k[0][1]) if top_35k else 1.0
    date_ts = int(time.time())
    comb_lines = [
        f"dictionary=azb:main,locale=azb,description=South Azerbaijani (ON7 / On7Sözlük),date={date_ts},version=1"
    ]
    for w, c in top_35k:
        f_score = max(1, min(255, int(round((math.log1p(c) / max_log) * 255))))
        comb_lines.append(f" word={w},f={f_score},flags=,originalFreq={f_score}")
        if w in bigrams:
            top_next = [
                (nw, nc) for nw, nc in bigrams[w].most_common(4)
                if nc >= 4 and nw != w
            ]
            for nw, nc in top_next:
                bf = max(1, min(255, int(round((math.log1p(nc) / max_log) * 255))))
                comb_lines.append(f"  bigram={nw},f={bf}")
    (and_dir / "azb_wordlist.combined").write_text("\n".join(comb_lines) + "\n", encoding="utf-8")
    print(f"  [Android] Wrote dist/android/azb_wordlist.combined ({len(top_35k):,} words + bigrams)")

    # --- D. Compact Web Keyboard Predictive Model (JSON) ---
    web_dir = DIST / "web"
    web_dir.mkdir(parents=True, exist_ok=True)
    top_20k_words = [w for w, _ in ranked_words[:20000]]
    top_bigrams = {}
    for w, _ in ranked_words[:1800]:
        if w in bigrams:
            nxts = [nw for nw, nc in bigrams[w].most_common(6) if nc >= 3 and nw != w]
            if nxts:
                top_bigrams[w] = nxts[:5]

    # Curated classic South Azerbaijani bigrams so greetings & common phrases always shine!
    curated_bigrams = {
        "سلام": ["اوْلسون", "یوْلداش", "عزیز", "قارداش", "آذربایجان"],
        "ساغ": ["اوْلسون", "اوْل", "قارداش", "قال"],
        "آذربایجان": ["تورکجه‌سی", "تاریخی", "خلقی", "شاعیری", "دؤولتی"],
        "تورکجه": ["سؤزلوک", "دیلی", "شعر", "یازی", "کیتاب"],
        "گؤزل": ["یوُردوم", "تبریز", "آذربایجان", "سؤز", "گون"],
        "خوْش": ["گلدینیز", "گؤردوک", "اوْلسون", "خبر"],
        "اوْن": ["یئددی", "بیر", "ایکی", "ایل"],
        "چوْخ": ["ساغ", "گؤزل", "یاخشی", "بؤیوک", "تشککور"],
    }
    for k, vals in curated_bigrams.items():
        merged = list(dict.fromkeys(vals + top_bigrams.get(k, [])))
        top_bigrams[k] = merged[:5]

    web_payload = {
        "v": 1,
        "w": top_20k_words,
        "b": top_bigrams,
    }
    web_path = web_dir / "azb-predict.json"
    raw_bytes = json.dumps(web_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    web_path.write_bytes(raw_bytes)
    gz_len = len(gzip.compress(raw_bytes, compresslevel=6))
    print(f"  [Web] Wrote dist/web/azb-predict.json ({len(top_20k_words):,} words, {len(top_bigrams):,} bigram keys, {len(raw_bytes)/1024:.1f} KB raw / {gz_len/1024:.1f} KB gz)")

    return {
        "hunspell_stems": len(dic_entries),
        "keyman_words": len(top_35k),
        "android_words": len(top_35k),
        "web_words": len(top_20k_words),
        "web_bigrams": len(top_bigrams),
        "web_gz_kb": round(gz_len / 1024, 1),
    }


def main() -> None:
    spec = json.loads(LAYOUT_SPEC.read_text(encoding="utf-8"))
    print(f"Building {spec['name']} ({spec['id']}) v{spec['version']}...")
    build_cldr(spec)
    build_macos(spec)
    build_linux_xkb(spec)
    build_windows_klc(spec)
    build_keyman(spec)
    stats = build_dictionaries_and_predictors()
    (DIST / "pack_manifest.json").write_text(
        json.dumps({"spec": spec["id"], "version": spec["version"], "stats": stats}, indent=2),
        encoding="utf-8",
    )
    print("All 6 platform packs built successfully!")


if __name__ == "__main__":
    main()
