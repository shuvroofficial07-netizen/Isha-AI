"""Phase 15 (v15): WHITE SCREEN FIX + version 2.1.1.
Run on an apktool decode of the v14 APK:
  java -jar apktool.jar d -f -o /tmp/dec15 IshaAI-arm64.apk
  python3 apply_white_screen_fix_v15.py       # operates on /tmp/dec15
  java -jar apktool.jar b /tmp/dec15 -o /tmp/rebuilt15.apk
Then transplant into extracted-app/ and rebuild (arm64 only needed).

Root cause of the stuck white screen:
fragment_home.xml hierarchy was
  ScrollView#homeScroll (fills screen)
    > LinearLayout (layout_height="wrap_content")      <-- BUG
        > ... > FrameLayout#orbContainer (fill_parent)
            > WebView#orbWebView (fill_parent)
ScrollView measures a wrap_content child with UNSPECIFIED height, so the
match_parent children inside collapsed (WebView height ~0). With every
other home element visibility=gone (v12 takeover), the only thing visible
was the root's ?themeBg = the stuck white screen.

Fix (layout params only, binding-safe — no view types/IDs changed):
- homeScroll ScrollView: android:fillViewport="true"
- ScrollView's direct LinearLayout child: height wrap_content -> fill_parent
- orbWebView background: transparent -> #FF150826 (HUD dark, no white flash)
- apktool.yml: versionCode 211, versionName 2.1.1
"""
from pathlib import Path

DEC = Path("/tmp/dec15")
fails = []

fh = DEC / "res/layout/fragment_home.xml"
t = fh.read_text(encoding="utf-8")

# 1) fillViewport on homeScroll
anchor = '<ScrollView android:id="@id/homeScroll"'
if t.count(anchor) == 1 and "fillViewport" not in t:
    t = t.replace(anchor, '<ScrollView android:fillViewport="true" android:id="@id/homeScroll"', 1)
    print("OK   homeScroll fillViewport=true")
else:
    fails.append("fillViewport")
    print("FAIL fillViewport count=", t.count(anchor), "existing=", "fillViewport" in t)

# 2) ScrollView direct child LinearLayout: first wrap_content height after homeScroll
idx = t.find("@id/homeScroll")
needle = 'android:layout_height="wrap_content"'
pos = t.find(needle, idx)
if pos != -1:
    t = t[:pos] + 'android:layout_height="fill_parent"' + t[pos + len(needle):]
    print("OK   ScrollView child LinearLayout height=fill_parent")
else:
    fails.append("scroll child height")
    print("FAIL scroll child height not found after homeScroll")

# 3) orbWebView dark background
anchor3 = 'android:id="@id/orbWebView" android:background="@android:color/transparent"'
if t.count(anchor3) == 1:
    t = t.replace(anchor3, 'android:id="@id/orbWebView" android:background="#FF150826"', 1)
    print("OK   orbWebView background #FF150826")
else:
    fails.append("webview bg")
    print("FAIL webview bg count=", t.count(anchor3))

fh.write_text(t, encoding="utf-8")

yml = DEC / "apktool.yml"
yt = yml.read_text(encoding="utf-8")
if yt.count("versionCode: 210") == 1 and yt.count("versionName: 2.1.0") == 1:
    yt = yt.replace("versionCode: 210", "versionCode: 211")
    yt = yt.replace("versionName: 2.1.0", "versionName: 2.1.1")
    yml.write_text(yt, encoding="utf-8")
    print("OK   apktool.yml (211 / 2.1.1)")
else:
    fails.append("apktool.yml")
    print("FAIL apktool.yml")

if fails:
    print("\nFAILURES:", fails)
    raise SystemExit(1)
print("\nPATCH V15 NATIVE SUCCESS")
