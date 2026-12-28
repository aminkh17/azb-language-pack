# South Azerbaijani (`azb`) Language Pack — Single Source → Every OS

**One open-source canonical repository generating South Azerbaijani (`azb-Arab-IR` · جنوبی آذربایجان تورکجه‌سی) keyboard layouts, Hunspell agglutinative spellcheck dictionaries, and mobile/web predictive lexicons for macOS, Linux, Windows, Android, iOS, Keyman, and Unicode CLDR.**

Part of the [ON7 / Yurdum](https://on7.kuara.dev/tools/keyboard) open Azerbaijani language infrastructure.

---

## Why One Canonical Source?

South Azerbaijani keyboard support across OS vendors (Samsung Keyboard, Gboard, Apple, Microsoft) is fragmented because `azb` / `az_Arab_IR` lacks a complete, clean upstream layout and predictive lexicon. This repository generates **all 6 platform targets** from one spec (`source/layout_spec.json`) and one cleaned corpus (`On7Sözlük` + South Azerbaijani Wikipedia + Shahriar's Turkic Divan):

| Platform / Standard | Output Artifact | Highlights |
| --- | --- | --- |
| **Unicode CLDR** | `dist/cldr/azb-Arab-IR.xml`, `azb_exemplars.json` | Official LDML Part 7 (`<keyboard3>`) XML + exemplar sets ready for upstream CLDR submission |
| **macOS** | `dist/macos/SouthAzerbaijani.bundle.zip` (`SouthAzerbaijani.keylayout`) | Native macOS `.bundle` (listed under **Azerbaijani** in System Settings) with XML 1.1, full Command QWERTY shortcuts, and **single-key** `وْ`, `ؤ`, `وُ`, `ئ`, `ێ`, `ڭ`, `ZWNJ` |
| **Linux (X11 / Wayland)** | `dist/linux/azb` | User-level XKB layout (`~/.config/xkb/symbols/azb`, no `sudo` needed) |
| **Windows** | `dist/windows/azb.klc` | UTF-16LE MSKLC layout source with `LIGATURE` table for single-keypress `وْ` and `وُ` |
| **iOS / Android / Desktop (Keyman)** | `dist/keyman/azb_on7.{kmn,keyman-touch-layout,kps}` + `azb_wordlist.tsv` | Mobile touch layout (long-press `و → وْ/ؤ/وُ/ۆ`, `ی → ێ/ئ`, `ک → گ/ڭ`, dedicated `ZWNJ`) + 35,000-word lexical model |
| **Hunspell (macOS / Linux / Firefox / LibreOffice)** | `dist/hunspell/azb_IR.dic`, `azb_IR.aff` | **83,711 stems** + vowel-harmony agglutinative suffix rules (`B` back / `F` front / `Z` ZWNJ) + Arabic `ي/ك` fix suggestions |
| **Android (HeliBoard / AOSP)** | `dist/android/azb_wordlist.combined` | Official AOSP combined wordlist (`dictionary=azb:main`) with 35,000 words + next-word bigrams |
| **Web Keyboard** | `dist/web/azb-predict.json` | 20,000 ranked words + 1,785 bigram keys (125 KB gzipped) powering [on7.kuara.dev/tools/keyboard](https://on7.kuara.dev/tools/keyboard) |

---

## Keyboard Layout Highlights (ISIRI 9141 + South Azerbaijani)

Preserves standard Persian ISIRI 9141 base positions so existing typists have zero learning curve, while placing every South Azerbaijani vowel directly on its parent key:

| Key Chord | Output | Sound |
| --- | --- | --- |
| `Shift + و` (`,`) or `Shift + O` | `وْ` | **o** (single keystroke!) |
| `Shift + V` or `Shift + P` | `ؤ` | **ö** |
| `Option/AltGr + و` (`,`) or `Shift + U` | `وُ` | **u** (single keystroke!) |
| `Option/AltGr + V` | `ۆ` | **ü / ö** |
| `Shift + ی` (`D`) or `Shift + M` | `ئ` | **e** |
| `Option/AltGr + ی` (`D`) or `Shift + I` | `ێ` | **ı** |
| `Shift + ن` (`K`) or `Option/AltGr + گ` (`'`) | `ڭ` | **ng / ŋ** |
| `Shift + Space` or `Shift + B` | `‌` (ZWNJ) | Zero-width non-joiner (`مقاله‌لر`) |
| `Shift + ا` (`H`) | `آ` | **a** |

---

## Installation Guides

### macOS (Native Keyboard Bundle + System-Wide Spellcheck!)
```sh
# 1. Install keyboard bundle (then log out/in -> System Settings -> Keyboard -> Input Sources -> + -> Azerbaijani)
mkdir -p ~/Library/"Keyboard Layouts"
unzip -o dist/macos/SouthAzerbaijani.bundle.zip -d ~/Library/"Keyboard Layouts"/

# 2. Install native Hunspell spellcheck (Safari, Notes, Mail, Pages!)
mkdir -p ~/Library/Spelling
cp dist/hunspell/azb_IR.dic dist/hunspell/azb_IR.aff ~/Library/Spelling/
```

### Linux (GNOME / KDE / Wayland / X11 — No `sudo`)
```sh
mkdir -p ~/.config/xkb/symbols
cp dist/linux/azb ~/.config/xkb/symbols/azb
# X11 immediate activation:
setxkbmap -layout azb
```

### Android (HeliBoard / Keyman) & iOS (Keyman)
- **HeliBoard / AOSP:** Compile `dist/android/azb_wordlist.combined` with AOSP `dicttool_aosp` to generate `main_azb.dict`, or import into HeliBoard's custom dictionary settings.
- **Keyman (iOS, Android, Windows, macOS):** Open `dist/keyman/azb_on7.kps` in Keyman Developer (or `kmc build`) to compile the `.kmp` keyboard + lexical model package from `azb_wordlist.tsv`.

### Windows
- Open `dist/windows/azb.klc` in **Microsoft Keyboard Layout Creator (MSKLC)** → *Project → Build DLL and Setup Package*.

---

## Rebuilding from Source

```sh
python3 scripts/build_pack.py
```

## License

- Keyboard layouts, build scripts, and Hunspell affix rules: **MIT License** (`LICENSE`).
- CLDR LDML XML & exemplars: dual-licensed **MIT / Unicode-3.0** for direct upstream Unicode CLDR submission.
- Frequency & bigram statistics derived from South Azerbaijani Wikipedia (`CC-BY-SA-4.0`) and `On7Sözlük`.
