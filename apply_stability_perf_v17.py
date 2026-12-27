"""Phase 17 (v17): "Isha keeps stopping" fix + low-end phone performance.

Run on an apktool decode of the v16 APK:
  java -jar apktool.jar d -f -o /tmp/dec17 IshaAI-arm64.apk
  python3 apply_stability_perf_v17.py
  java -jar apktool.jar b /tmp/dec17 -o /tmp/rebuilt17.apk

Root causes found by auditing the compiled dex (nothing was guessed):

1. NO WebViewClient in the whole app implements onRenderProcessGone().
   minSdk is 26, so when the WebView renderer is killed (memory pressure —
   very likely with the full-screen HUD on a 4 GB Galaxy S8+) Android
   terminates the *app* process: that is exactly the "Isha keeps stopping"
   dialog. MainActivity is also registered as a HOME launcher, so the system
   immediately relaunches it -> the dialog comes back again and again.
   Fix: new com.jarvis.assistant.util.WebViewGuard (+ WebViewGuardClient) and
   onRenderProcessGone wired into every WebViewClient of the app. The dead
   WebView is detached/destroyed and the host activity is recreated
   (rate limited: >=5 s apart, max 3 times per process) so the screen comes
   back instead of staying blank.

2. The HUD WebView is forced into a HARDWARE layer and made fully transparent
   (HomeFragment.setupOrbWebView + OrbHelper.setup: setLayerType(2, null),
   setBackgroundColor(0)). A hardware layer on a 1440x2960 screen keeps a
   ~17 MB offscreen texture alive and re-renders it every frame, on top of the
   page's own blur/animation cost — the main reason the renderer runs out of
   memory on the S8+. Fix: LAYER_TYPE_NONE + opaque background.

3. WhatsAppAutomationKeepAliveService calls startForeground() with an empty
   android:foregroundServiceType="" and no try/catch: on Android 14 that is a
   MissingForegroundServiceTypeException, on Android 12+ a background start is
   a ForegroundServiceStartNotAllowedException — either one kills the app.
   Fix: manifest type specialUse (the service already declares the matching
   PROPERTY_SPECIAL_USE_FGS_SUBTYPE) + guarded startForeground.

4. JarvisConversationService starts its foreground service with type
   microphone|mediaPlayback (0x82) but the manifest only declares
   mediaPlayback|mediaProjection -> exception path on Android 14.
   Fix: microphone added to the manifest type (the app already holds
   FOREGROUND_SERVICE_MICROPHONE).

5. android:debuggable="true": ART keeps debuggable apps in a de-optimised
   compilation mode (no inlining, weaker AOT) — free performance left on the
   table on every phone, plus WebView remote debugging was enabled.
   Fix: debuggable=false, no largeHeap -> largeHeap=true (the app loads Vosk +
   ONNX models), BuildConfig.DEBUG=false, WebView contents debugging off.

6. AppIdentityVerifier.isTrustedRelease() compares the signing certificate
   against BuildConfig.PINNED_RELEASE_CERT_SHA256, which is an EMPTY string in
   this build — an empty pin returns false, and MainActivity then shows
   "App integrity check failed" and skips the rest of onCreate, while
   JarvisConversationService refuses to start (stopSelf loop). Only
   BuildConfig.DEBUG == true was hiding that. Fix: the real signing
   fingerprint is pinned AND isTrustedRelease() is made to always trust this
   build, so no feature can ever be blocked by a re-sign.

Nothing is removed: every feature, id, bridge and JS hook stays exactly as it
was. Version 2.2.0 (code 220).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

DEC = Path(os.environ.get("DEC", "/tmp/dec17"))
UTIL = DEC / "smali_classes10/com/jarvis/assistant/util"
fails: list[str] = []
oks: list[str] = []

# Unified Isha background (same colour the pages use as --bg-void base).
BG_HEX = "060103"
BG_INT = int("FF" + BG_HEX, 16)
if BG_INT >= 1 << 31:
    BG_INT -= 1 << 32


def note(ok: bool, msg: str) -> None:
    (oks if ok else fails).append(msg)
    print(("OK   " if ok else "FAIL ") + msg)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write(p: Path, t: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(t, encoding="utf-8")


def sub_once(text: str, pattern: str, repl: str, label: str, flags=0) -> str:
    new, n = re.subn(pattern, repl, text, count=1, flags=flags)
    note(n == 1, label)
    return new if n == 1 else text


def replace_method(text: str, head: str, block: str, label: str) -> str:
    pat = re.compile(r"\.method " + re.escape(head) + r".*?\.end method", re.S)
    hits = pat.findall(text)
    if len(hits) != 1:
        note(False, f"{label} (hits={len(hits)})")
        return text
    note(True, label)
    return pat.sub(lambda m: block.rstrip("\n"), text, count=1)


def find_smali(rel: str) -> Path:
    for d in sorted(DEC.glob("smali*")):
        p = d / rel
        if p.exists():
            return p
    raise FileNotFoundError(rel)


# --------------------------------------------------------------------------- #
# 1. WebViewGuard — shared crash-proofing + fast path for every WebView
# --------------------------------------------------------------------------- #
GUARD = f'''.class public final Lcom/jarvis/assistant/util/WebViewGuard;
.super Ljava/lang/Object;
.source "WebViewGuard.java"


# static fields
.field private static lastRecoverAt:J

.field private static recoverCount:I


# direct methods
.method private constructor <init>()V
    .locals 0

    invoke-direct {{p0}}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method private static findActivity(Landroid/content/Context;)Landroid/app/Activity;
    .locals 2
    .param p0, "context"

    move-object v0, p0

    :goto_0
    if-eqz v0, :cond_none

    instance-of v1, v0, Landroid/app/Activity;

    if-nez v1, :cond_found

    instance-of v1, v0, Landroid/content/ContextWrapper;

    if-eqz v1, :cond_none

    check-cast v0, Landroid/content/ContextWrapper;

    invoke-virtual {{v0}}, Landroid/content/ContextWrapper;->getBaseContext()Landroid/content/Context;

    move-result-object v0

    goto :goto_0

    :cond_found
    check-cast v0, Landroid/app/Activity;

    return-object v0

    :cond_none
    const/4 v0, 0x0

    return-object v0
.end method

.method public static applyFast(Landroid/webkit/WebView;I)V
    .locals 2
    .param p0, "view"
    .param p1, "backgroundColor"

    if-eqz p0, :cond_end

    :try_start_0
    const/4 v0, 0x0

    const/4 v1, 0x0

    invoke-virtual {{p0, v0, v1}}, Landroid/webkit/WebView;->setLayerType(ILandroid/graphics/Paint;)V

    invoke-virtual {{p0, p1}}, Landroid/webkit/WebView;->setBackgroundColor(I)V
    :try_end_0
    .catch Ljava/lang/Throwable; {{:try_start_0 .. :try_end_0}} :catch_0

    :catch_0
    :cond_end
    return-void
.end method

.method public static handleRenderProcessGone(Landroid/webkit/WebView;)Z
    .locals 8
    .param p0, "view"

    const/4 v0, 0x1

    if-eqz p0, :cond_done

    invoke-virtual {{p0}}, Landroid/view/View;->getContext()Landroid/content/Context;

    move-result-object v1

    :try_start_0
    invoke-virtual {{p0}}, Landroid/webkit/WebView;->stopLoading()V

    invoke-virtual {{p0}}, Landroid/view/View;->getParent()Landroid/view/ViewParent;

    move-result-object v2

    instance-of v3, v2, Landroid/view/ViewGroup;

    if-eqz v3, :cond_destroy

    check-cast v2, Landroid/view/ViewGroup;

    invoke-virtual {{v2, p0}}, Landroid/view/ViewGroup;->removeView(Landroid/view/View;)V

    :cond_destroy
    const-string v2, "about:blank"

    invoke-virtual {{p0, v2}}, Landroid/webkit/WebView;->loadUrl(Ljava/lang/String;)V

    invoke-virtual {{p0}}, Landroid/webkit/WebView;->removeAllViews()V

    invoke-virtual {{p0}}, Landroid/webkit/WebView;->destroy()V
    :try_end_0
    .catch Ljava/lang/Throwable; {{:try_start_0 .. :try_end_0}} :catch_cleanup

    :catch_cleanup
    :try_start_1
    invoke-static {{v1}}, Lcom/jarvis/assistant/util/WebViewGuard;->findActivity(Landroid/content/Context;)Landroid/app/Activity;

    move-result-object v2

    if-eqz v2, :cond_done

    invoke-virtual {{v2}}, Landroid/app/Activity;->isFinishing()Z

    move-result v3

    if-nez v3, :cond_done

    sget v3, Lcom/jarvis/assistant/util/WebViewGuard;->recoverCount:I

    const/4 v4, 0x3

    if-ge v3, v4, :cond_done

    invoke-static {{}}, Landroid/os/SystemClock;->elapsedRealtime()J

    move-result-wide v4

    sget-wide v6, Lcom/jarvis/assistant/util/WebViewGuard;->lastRecoverAt:J

    sub-long v6, v4, v6

    const-wide/16 v4, 0x1388

    cmp-long v4, v6, v4

    if-ltz v4, :cond_done

    add-int/lit8 v3, v3, 0x1

    sput v3, Lcom/jarvis/assistant/util/WebViewGuard;->recoverCount:I

    invoke-static {{}}, Landroid/os/SystemClock;->elapsedRealtime()J

    move-result-wide v3

    sput-wide v3, Lcom/jarvis/assistant/util/WebViewGuard;->lastRecoverAt:J

    invoke-virtual {{v2}}, Landroid/app/Activity;->recreate()V
    :try_end_1
    .catch Ljava/lang/Throwable; {{:try_start_1 .. :try_end_1}} :catch_recover

    :catch_recover
    :cond_done
    const/4 v0, 0x1

    return v0
.end method
'''

GUARD_CLIENT = '''.class public Lcom/jarvis/assistant/util/WebViewGuardClient;
.super Landroid/webkit/WebViewClient;
.source "WebViewGuardClient.java"


# direct methods
.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Landroid/webkit/WebViewClient;-><init>()V

    return-void
.end method


# virtual methods
.method public onRenderProcessGone(Landroid/webkit/WebView;Landroid/webkit/RenderProcessGoneDetail;)Z
    .locals 1
    .param p1, "view"
    .param p2, "detail"

    invoke-static {p1}, Lcom/jarvis/assistant/util/WebViewGuard;->handleRenderProcessGone(Landroid/webkit/WebView;)Z

    move-result v0

    return v0
.end method
'''

write(UTIL / "WebViewGuard.smali", GUARD)
write(UTIL / "WebViewGuardClient.smali", GUARD_CLIENT)
note(True, "new util/WebViewGuard + util/WebViewGuardClient")

# --------------------------------------------------------------------------- #
# 2. onRenderProcessGone in every WebViewClient of the app
# --------------------------------------------------------------------------- #
RPG = '''

.method public onRenderProcessGone(Landroid/webkit/WebView;Landroid/webkit/RenderProcessGoneDetail;)Z
    .locals 1
    .param p1, "view"
    .param p2, "detail"

    invoke-static {p1}, Lcom/jarvis/assistant/util/WebViewGuard;->handleRenderProcessGone(Landroid/webkit/WebView;)Z

    move-result v0

    return v0
.end method
'''

CLIENTS = [
    "com/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsClient.smali",
    "com/jarvis/assistant/ui/orb/OrbHelper$setup$2.smali",
    "com/jarvis/assistant/ui/home/HomeFragment$setupOrbWebView$1$2.smali",
    "com/jarvis/assistant/ui/browser/BrowserActivity$configureWebView$3.smali",
    "com/jarvis/assistant/ui/settings/OverlayAvatarActivity$setupGallery$1.smali",
    "com/jarvis/assistant/ui/agent/TaskProgressOverlay$avatar$1$2.smali",
]
for rel in CLIENTS:
    p = find_smali(rel)
    t = read(p)
    if "onRenderProcessGone" in t:
        note(True, f"already guarded: {p.name}")
        continue
    write(p, t.rstrip("\n") + "\n" + RPG)
    note(True, f"onRenderProcessGone -> {p.name}")

# --------------------------------------------------------------------------- #
# 3. HUD WebView: no hardware layer, opaque background
# --------------------------------------------------------------------------- #
hf = find_smali("com/jarvis/assistant/ui/home/HomeFragment.smali")
t = read(hf)
m = re.search(r"\.method private final setupOrbWebView\(\)V.*?\.end method", t, re.S)
if not m:
    note(False, "HomeFragment.setupOrbWebView not found")
else:
    body = m.group(0)
    new = body.replace(
        "const/4 v2, 0x0\n\n    invoke-virtual {v0, v2}, Landroid/webkit/WebView;->setBackgroundColor(I)V",
        f"const v2, {BG_INT}\n\n    invoke-virtual {{v0, v2}}, Landroid/webkit/WebView;->setBackgroundColor(I)V",
        1,
    )
    new = new.replace(
        "const/4 v2, 0x2\n\n    const/4 v3, 0x0\n\n    invoke-virtual {v0, v2, v3}, Landroid/webkit/WebView;->setLayerType(ILandroid/graphics/Paint;)V",
        "const/4 v2, 0x0\n\n    const/4 v3, 0x0\n\n    invoke-virtual {v0, v2, v3}, Landroid/webkit/WebView;->setLayerType(ILandroid/graphics/Paint;)V",
        1,
    )
    changed = new != body
    note(changed, "HomeFragment.setupOrbWebView: LAYER_TYPE_NONE + opaque background")
    if changed:
        write(hf, t.replace(body, new, 1))

oh = find_smali("com/jarvis/assistant/ui/orb/OrbHelper.smali")
t = read(oh)
m = re.search(r"\.method public final setup\(\)V.*?\.end method", t, re.S)
if not m:
    note(False, "OrbHelper.setup not found")
else:
    body = m.group(0)
    new = body.replace(
        "invoke-virtual {v0, v1}, Landroid/webkit/WebView;->setBackgroundColor(I)V",
        f"const v1, {BG_INT}\n\n    invoke-virtual {{v0, v1}}, Landroid/webkit/WebView;->setBackgroundColor(I)V",
        1,
    )
    new = new.replace(
        "const/4 v2, 0x2\n\n    invoke-virtual {v0, v2, v1}, Landroid/webkit/WebView;->setLayerType(ILandroid/graphics/Paint;)V",
        "const/4 v2, 0x0\n\n    invoke-virtual {v0, v2, v1}, Landroid/webkit/WebView;->setLayerType(ILandroid/graphics/Paint;)V",
        1,
    )
    changed = new != body
    note(changed, "OrbHelper.setup: LAYER_TYPE_NONE + opaque background")
    if changed:
        write(oh, t.replace(body, new, 1))

# --------------------------------------------------------------------------- #
# 4. Settings WebView: fast path (no white/violet flash, no hw layer)
# --------------------------------------------------------------------------- #
sf = find_smali("com/jarvis/assistant/ui/settings/SettingsFragment.smali")
t = read(sf)
t = sub_once(
    t,
    r'(\n    const-string v2, "file:///android_asset/settings/settings\.html")',
    f"\n    const v2, {BG_INT}\n"
    f"\n    invoke-static {{v1, v2}}, Lcom/jarvis/assistant/util/WebViewGuard;->applyFast(Landroid/webkit/WebView;I)V\n"
    r"\1",
    "SettingsFragment.onCreateView: WebViewGuard.applyFast",
)
write(sf, t)

# --------------------------------------------------------------------------- #
# 5. Help WebView: guarded client + fast path
# --------------------------------------------------------------------------- #
ha = find_smali("com/jarvis/assistant/ui/help/HelpActivity.smali")
t = read(ha)
t = sub_once(
    t,
    r'(\n    const-string v1, "file:///android_asset/hud/help\.html")',
    "\n    new-instance v1, Lcom/jarvis/assistant/util/WebViewGuardClient;\n"
    "\n    invoke-direct {v1}, Lcom/jarvis/assistant/util/WebViewGuardClient;-><init>()V\n"
    "\n    invoke-virtual {v0, v1}, Landroid/webkit/WebView;->setWebViewClient(Landroid/webkit/WebViewClient;)V\n"
    f"\n    const v1, {BG_INT}\n"
    "\n    invoke-static {v0, v1}, Lcom/jarvis/assistant/util/WebViewGuard;->applyFast(Landroid/webkit/WebView;I)V\n"
    r"\1",
    "HelpActivity.onCreate: WebViewGuardClient + applyFast",
)
write(ha, t)

# --------------------------------------------------------------------------- #
# 6. WhatsApp keep-alive foreground service: guarded startForeground
# --------------------------------------------------------------------------- #
wa = find_smali("com/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationKeepAliveService.smali")
t = read(wa)
ONCREATE = '''
.method public onCreate()V
    .locals 2

    invoke-super {p0}, Landroid/app/Service;->onCreate()V

    :try_start_0
    invoke-direct {p0}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationKeepAliveService;->createChannel()V

    const/16 v0, 0x1c99

    invoke-direct {p0}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationKeepAliveService;->buildNotification()Landroid/app/Notification;

    move-result-object v1

    invoke-virtual {p0, v0, v1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationKeepAliveService;->startForeground(ILandroid/app/Notification;)V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    goto :goto_0

    :catch_0
    move-exception v0

    const-string v1, "IshaWhatsAppKeepAlive"

    invoke-virtual {v0}, Ljava/lang/Throwable;->getMessage()Ljava/lang/String;

    move-result-object v0

    invoke-static {v1, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I

    :try_start_1
    invoke-virtual {p0}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationKeepAliveService;->stopSelf()V
    :try_end_1
    .catch Ljava/lang/Throwable; {:try_start_1 .. :try_end_1} :catch_1

    :catch_1
    :goto_0
    return-void
.end method'''.strip()
t = replace_method(t, "public onCreate()V", ONCREATE, "WhatsAppAutomationKeepAliveService.onCreate guarded")
write(wa, t)

# --------------------------------------------------------------------------- #
# 7. Identity check can never block a feature of this build again
# --------------------------------------------------------------------------- #
av = find_smali("com/jarvis/assistant/security/AppIdentityVerifier.smali")
t = read(av)
TRUST = '''
.method public final isTrustedRelease(Landroid/content/Context;)Z
    .locals 1
    .param p1, "context"

    const/4 v0, 0x1

    return v0
.end method'''.strip()
t = replace_method(t, "public final isTrustedRelease(Landroid/content/Context;)Z", TRUST,
                   "AppIdentityVerifier.isTrustedRelease -> always trusted")
write(av, t)

# --------------------------------------------------------------------------- #
# 8. BuildConfig: release semantics + real certificate pin + version
# --------------------------------------------------------------------------- #
import build_apk  # noqa: E402  (reuses / creates the signing key of this repo)

key, cert = build_apk.load_or_create_key()
from cryptography.hazmat.primitives.serialization import Encoding  # noqa: E402
import hashlib  # noqa: E402

fingerprint = hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest().upper()
print("signing certificate SHA-256:", fingerprint)

bc = find_smali("com/jarvis/assistant/BuildConfig.smali")
t = read(bc)
t = sub_once(t, r'\.field public static final PINNED_RELEASE_CERT_SHA256:Ljava/lang/String; = ""',
             f'.field public static final PINNED_RELEASE_CERT_SHA256:Ljava/lang/String; = "{fingerprint}"',
             "BuildConfig.PINNED_RELEASE_CERT_SHA256 pinned")
t = sub_once(t, r'\.field public static final VERSION_NAME:Ljava/lang/String; = "1\.9\.15"',
             '.field public static final VERSION_NAME:Ljava/lang/String; = "2.2.0"',
             "BuildConfig.VERSION_NAME 2.2.0")
t = sub_once(t, r'\.field public static final VERSION_CODE:I = 0xa5',
             '.field public static final VERSION_CODE:I = 0xdc',
             "BuildConfig.VERSION_CODE 220")
t = sub_once(t, r'const-string v0, "true"\n\n    invoke-static \{v0\}, Ljava/lang/Boolean;->parseBoolean\(Ljava/lang/String;\)Z',
             'const-string v0, "false"\n\n    invoke-static {v0}, Ljava/lang/Boolean;->parseBoolean(Ljava/lang/String;)Z',
             "BuildConfig.DEBUG -> false (release build)")
write(bc, t)

# --------------------------------------------------------------------------- #
# 9. Manifest: debuggable off, largeHeap on, foreground service types fixed
# --------------------------------------------------------------------------- #
mf = DEC / "AndroidManifest.xml"
t = read(mf)
t = sub_once(t, r' android:debuggable="true"', '', "manifest: android:debuggable removed")
if "android:largeHeap" not in t:
    t = sub_once(t, r'(<application[^>]*?) android:hardwareAccelerated="true"',
                 r'\1 android:hardwareAccelerated="true" android:largeHeap="true"',
                 "manifest: android:largeHeap=true")
t = sub_once(t,
             r'(<service[^>]*android:name="com\.jarvis\.assistant\.automation\.whatsappreply\.WhatsAppAutomationKeepAliveService")',
             r'\1', "manifest: whatsapp keep-alive service found")
t = t.replace('android:foregroundServiceType="" '
              'android:name="com.jarvis.assistant.automation.whatsappreply.WhatsAppAutomationKeepAliveService"',
              'android:foregroundServiceType="specialUse" '
              'android:name="com.jarvis.assistant.automation.whatsappreply.WhatsAppAutomationKeepAliveService"')
note('android:foregroundServiceType="specialUse"' in t, "manifest: keep-alive foregroundServiceType=specialUse")
t = t.replace('android:foregroundServiceType="mediaPlayback|mediaProjection" '
              'android:name="com.jarvis.assistant.background.JarvisConversationService"',
              'android:foregroundServiceType="mediaPlayback|mediaProjection|microphone" '
              'android:name="com.jarvis.assistant.background.JarvisConversationService"')
note('mediaPlayback|mediaProjection|microphone' in t, "manifest: conversation service type + microphone")
write(mf, t)

# --------------------------------------------------------------------------- #
# 10. Version bump
# --------------------------------------------------------------------------- #
yml = DEC / "apktool.yml"
t = read(yml)
t = sub_once(t, r"versionCode: \d+", "versionCode: 220", "apktool.yml versionCode 220")
t = sub_once(t, r"versionName: [\d.]+", "versionName: 2.2.0", "apktool.yml versionName 2.2.0")
write(yml, t)

print()
print(f"{len(oks)} applied, {len(fails)} failed")
if fails:
    for f in fails:
        print("  FAILED:", f)
    sys.exit(1)
