#!/usr/bin/env python3
"""Phase 12: codebase-level takeover of the app's home screen.
On an apktool-decoded tree (/tmp/fulldec):
Reproduction: (1) build the Phase-11 APK from extracted-app (build_apk.py);
(2) download apktool 2.4.1+ jar — no Android SDK needed: the npm package
`@postar/apktool-node` bundles apktool 2.9.3 (lib/apktool.jar) and npm
registry access is enough: java -jar apktool.jar d -f -o /tmp/fulldec IshaAI-arm64.apk
(3) run this script; (4) if ~/.local/share/apktool/framework has a stale
1.apk from an older apktool, delete it so 2.9.3 installs its own framework;
(5) java -jar apktool.jar b /tmp/fulldec -o /tmp/rebuilt.apk (aapt2);
(6) transplant classes*.dex + AndroidManifest.xml + resources.arsc + res/
from rebuilt.apk into extracted-app/; (7) python3 build_apk.py (+ --abis arm64-v8a).
 A. HomeFragment.smali: orb URL -> hud URL; insert OrbHelper setup with a new
    listener (JarvisBridge on the home WebView); touch lambda no longer feeds
    the GestureDetector (HUD buttons receive touches).
 B. New HomeFragment$IshaHudListener.smali delegating to MainActivity handlers
    (handleMicOrOrbClick / handlePowerClick) + Settings/Memory activity intents.
 C. fragment_home.xml: full-screen WebView, native greeting/orb/cards/input hidden.
 D. activity_main.xml: native top bar + bottom dock hidden, container full-screen.
All-or-nothing asserts, like previous patches.
"""
import xml.etree.ElementTree as ET
from pathlib import Path

DEC = Path("/tmp/fulldec")
fails = []

def rep(s, old, new, label):
    n = s.count(old)
    if n != 1:
        fails.append(f"{label}: found {n} (expected 1)")
        return s
    print(f"OK {label}")
    return s.replace(old, new, 1)

HOME = DEC / "smali_classes14/com/jarvis/assistant/ui/home/HomeFragment.smali"
s = HOME.read_text(encoding="utf-8")

s = rep(s, 'const-string v3, "file:///android_asset/orb.html?embedded=1"',
        'const-string v3, "file:///android_asset/hud/index.html"', "home URL -> hud")

TOUCH_OLD = """    .line 204
    invoke-virtual {p0, p2}, Landroid/view/GestureDetector;->onTouchEvent(Landroid/view/MotionEvent;)Z

    .line 205
    invoke-virtual {p1, p2}, Landroid/view/View;->onTouchEvent(Landroid/view/MotionEvent;)Z

    move-result v0

    return v0"""
s = rep(s, TOUCH_OLD, """    const/4 v0, 0x0

    return v0""", "touch lambda pass-through")

INSERT = """    new-instance v2, Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;

    invoke-direct {v2, p0}, Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;-><init>(Lcom/jarvis/assistant/ui/home/HomeFragment;)V

    new-instance v3, Lcom/jarvis/assistant/ui/orb/OrbHelper;

    invoke-direct {v3, v0, v2}, Lcom/jarvis/assistant/ui/orb/OrbHelper;-><init>(Landroid/webkit/WebView;Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;)V

    invoke-virtual {v3}, Lcom/jarvis/assistant/ui/orb/OrbHelper;->setup()V

"""
s = rep(s, '    .line 208\n    const-string v3, "file:///android_asset/hud/index.html"',
        INSERT + '    .line 208\n    const-string v3, "file:///android_asset/hud/index.html"',
        "OrbHelper setup inserted")

HOME.write_text(s, encoding="utf-8")

# ---------------------------------------------------------------- B listener
ME = "Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;"
HF = "Lcom/jarvis/assistant/ui/home/HomeFragment;"
MA = "Lcom/jarvis/assistant/ui/home/MainActivity;"
def delegated(name, target):
    return f"""
.method public final {name}()V
    .locals 1

    invoke-direct {{p0}}, {ME}->mainActivity(){MA}

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-virtual {{v0}}, {MA}->{target}()V

    :cond_0
    return-void
.end method
"""
def intent_to(name, cls):
    return f"""
.method public final {name}()V
    .locals 1

    const-class v0, {cls}

    invoke-direct {{p0, v0}}, {ME}->openActivity(Ljava/lang/Class;)V

    return-void
.end method
"""
LISTENER = f""".class public final {ME}
.super Ljava/lang/Object;
.source "HomeFragment.kt"

.implements Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;

.field final synthetic this$0:{HF}

.method public constructor <init>({HF})V
    .locals 0

    iput-object p1, p0, {ME}->this$0:{HF}

    invoke-direct {{p0}}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method private final mainActivity(){MA}
    .locals 2

    iget-object v0, p0, {ME}->this$0:{HF}

    invoke-virtual {{v0}}, Landroidx/fragment/app/Fragment;->getActivity()Landroidx/fragment/app/FragmentActivity;

    move-result-object v0

    instance-of v1, v0, {MA}

    if-eqz v1, :cond_0

    check-cast v0, {MA}

    return-object v0

    :cond_0
    const/4 v0, 0x0

    return-object v0
.end method

.method private final openActivity(Ljava/lang/Class;)V
    .locals 2

    iget-object v0, p0, {ME}->this$0:{HF}

    invoke-virtual {{v0}}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    new-instance v1, Landroid/content/Intent;

    invoke-direct {{v1, v0, p1}}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V

    invoke-virtual {{v0, v1}}, Landroid/content/Context;->startActivity(Landroid/content/Intent;)V

    return-void
.end method
""" + delegated("onOrbClicked", "handleMicOrOrbClick") \
  + delegated("onMicClicked", "handleMicOrOrbClick") \
  + delegated("onPowerClicked", "handlePowerClick") \
  + intent_to("onSettingsClicked", "Lcom/jarvis/assistant/ui/settings/SettingsActivity;") \
  + intent_to("onHistoryClicked", "Lcom/jarvis/assistant/ui/memory/MemoryActivity;") + """
.method public final onScreenShareClicked()V
    .locals 0

    return-void
.end method
"""
lp = DEC / "smali_classes14/com/jarvis/assistant/ui/home/HomeFragment$IshaHudListener.smali"
lp.write_text(LISTENER, encoding="utf-8")
print("OK listener smali written")

# ---------------------------------------------------------------- C/D layouts
ANDROID = "http://schemas.android.com/apk/res/android"
APPNS = "http://schemas.android.com/apk/res-auto"
ET.register_namespace("android", ANDROID)
ET.register_namespace("app", APPNS)
A = lambda n: f"{{{ANDROID}}}{n}"
P = lambda n: f"{{{APPNS}}}{n}"

def by_id(root, idval):
    hits = [e for e in root.iter() if e.get(A("id")) == idval]
    assert len(hits) == 1, f"id {idval}: {len(hits)} hits"
    return hits[0]

def gone(el):
    el.set(A("visibility"), "gone")

# fragment_home
fh_path = DEC / "res/layout/fragment_home.xml"
tree = ET.parse(fh_path); root = tree.getroot()
gone(by_id(root, "@id/techBackdrop"))
scroll = by_id(root, "@id/homeScroll")
scroll.attrib.pop(P("layout_constraintBottom_toTopOf"), None)
scroll.set(P("layout_constraintBottom_toBottomOf"), "parent")
outer = list(scroll)[0]
outer.set(A("paddingStart"), "0.0dip"); outer.set(A("paddingEnd"), "0.0dip")
outer.set(A("paddingTop"), "0.0dip"); outer.set(A("paddingBottom"), "0.0dip")
orb = by_id(root, "@id/orbContainer")
for child in list(outer):
    if child is not orb:
        gone(child)
orb.set(A("layout_height"), "fill_parent")
orb.attrib.pop(A("layout_marginTop"), None)
for child in list(orb):
    cid = child.get(A("id"))
    if cid == "@id/orbWebView":
        child.set(A("layout_width"), "fill_parent")
        child.set(A("layout_height"), "fill_parent")
    elif cid == "@id/cardLiveError":
        pass  # API-error card stays available, hidden by default as before
    else:
        gone(child)
gone(by_id(root, "@id/homeInputBar"))
tree.write(fh_path, encoding="utf-8", xml_declaration=True)
print("OK fragment_home.xml transformed")

# activity_main
am_path = DEC / "res/layout/activity_main.xml"
tree = ET.parse(am_path); root = tree.getroot()
gone(by_id(root, "@id/topBar"))
gone(by_id(root, "@id/bottomDock"))
fc = by_id(root, "@id/fragmentContainer")
fc.attrib.pop(P("layout_constraintTop_toBottomOf"), None)
fc.set(P("layout_constraintTop_toTopOf"), "parent")
tree.write(am_path, encoding="utf-8", xml_declaration=True)
print("OK activity_main.xml transformed")

# ---------------------------------------------------------------- E palette refs
# Apktool 2.9.3's bundled framework lacks the private Material palette
# colors (@android:color/*_700/*_800, GM2_grey_800, ...) that values-v31
# references; substitute the standard Material hex values so aapt2 links.
PALETTE = {
    "@android:color/Red_700": "#D32F2F", "@android:color/Red_800": "#C62828",
    "@android:color/Pink_700": "#C2185B", "@android:color/Pink_800": "#AD1457",
    "@android:color/Purple_700": "#7B1FA2", "@android:color/Purple_800": "#6A1B9A",
    "@android:color/Indigo_700": "#303F9F", "@android:color/Indigo_800": "#283593",
    "@android:color/Blue_700": "#1976D2", "@android:color/Blue_800": "#1565C0",
    "@android:color/Teal_700": "#00796B", "@android:color/Teal_800": "#00695C",
    "@android:color/GM2_grey_800": "#424242",
    "@android:color/accessibility_focus_highlight": "#33B5E5",
    "@android:color/background_leanback_light": "#EEEEEE",
}
for _p in (DEC / "res").rglob("*.xml"):
    try:
        _t = _p.read_text(encoding="utf-8")
    except Exception:
        continue
    _orig = _t
    for _k, _v in PALETTE.items():
        _t = _t.replace(_k, _v)
    if _t != _orig:
        _p.write_text(_t, encoding="utf-8")
print("OK framework palette refs replaced with hex (aapt2 link fix)")

if fails:
    print("\nFAILURES:", len(fails))
    for f in fails:
        print(" -", f)
    raise SystemExit(1)
print("\nPATCH V12 (smali+layouts) SUCCESS")
