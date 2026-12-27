"""Phase 13 (v13): Help Center navigation + bridge openUrl + version 2.0.0.
Run on an apktool decode of the v12 APK (i.e. AFTER apply_home_takeover.py
has been applied and built once):
  java -jar apktool.jar d -f -o /tmp/dec13 IshaAI-arm64.apk
  python3 apply_help_center_v13.py            # operates on /tmp/dec13
  java -jar apktool.jar b /tmp/dec13 -o /tmp/rebuilt13.apk
Then transplant classes*.dex + AndroidManifest.xml + resources.arsc + res/
into extracted-app/ and rebuild with build_apk.py (same as v12).

Native changes:
- OrbHelper$OrbListener: + onHelpClicked(), + openUrl(String)
- OrbHelper$setup$1 (the JarvisBridge JS interface): + onHelpClicked(),
  + openUrl(String) delegating straight to the listener (bridge thread;
  starting an Activity with an Activity context is safe off the UI thread)
- HomeFragment$IshaHudListener: onHelpClicked -> HelpActivity;
  openUrl -> ACTION_VIEW intent (try/catch)
- NEW com.jarvis.assistant.ui.help.HelpActivity (AppCompatActivity hosting a
  WebView on hud/help.html) + HelpActivity$HelpBridge ("HelpBridge" JS
  interface: close(), openUrl(String))
- AndroidManifest: HelpActivity entry (exported=false, portrait)
- apktool.yml: versionCode 200, versionName 2.0.0
"""
from pathlib import Path

DEC = Path("/tmp/dec13")
ORB = "com/jarvis/assistant/ui/orb"
HOME = "com/jarvis/assistant/ui/home"
HELP = "com/jarvis/assistant/ui/help"
fails = []


def patch(rel, fn):
    p = DEC / rel
    t = p.read_text(encoding="utf-8")
    t2 = fn(t)
    if t2 is None:
        fails.append(str(rel))
        print("FAIL", rel)
        return
    p.write_text(t2, encoding="utf-8")
    print("OK  ", rel)


# ---------------------------------------------------------------- A interface
def a_iface(t):
    anchor = (".method public abstract onScreenShareClicked()V\n"
              ".end method")
    if t.count(anchor) != 1:
        return None
    add = anchor + """

.method public abstract onHelpClicked()V
.end method

.method public abstract openUrl(Ljava/lang/String;)V
.end method"""
    return t.replace(anchor, add, 1)


patch(f"smali_classes12/{ORB}/OrbHelper$OrbListener.smali", a_iface)

# ---------------------------------------------------------------- B bridge
BRIDGE_METHODS = '''
.method public final onHelpClicked()V
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/orb/OrbHelper$setup$1;->this$0:Lcom/jarvis/assistant/ui/orb/OrbHelper;

    invoke-static {v0}, Lcom/jarvis/assistant/ui/orb/OrbHelper;->access$getListener$p(Lcom/jarvis/assistant/ui/orb/OrbHelper;)Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-interface {v0}, Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;->onHelpClicked()V

    :cond_0
    return-void
.end method

.method public final openUrl(Ljava/lang/String;)V
    .locals 1
    .param p1, "url"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/orb/OrbHelper$setup$1;->this$0:Lcom/jarvis/assistant/ui/orb/OrbHelper;

    invoke-static {v0}, Lcom/jarvis/assistant/ui/orb/OrbHelper;->access$getListener$p(Lcom/jarvis/assistant/ui/orb/OrbHelper;)Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-interface {v0, p1}, Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;->openUrl(Ljava/lang/String;)V

    :cond_0
    return-void
.end method
'''


def b_bridge(t):
    if "onHelpClicked" in t or not t.rstrip().endswith(".end method"):
        return None
    return t.rstrip("\n") + "\n" + BRIDGE_METHODS


patch(f"smali_classes12/{ORB}/OrbHelper$setup$1.smali", b_bridge)

# ---------------------------------------------------------------- C HUD listener
LISTENER_METHODS = '''
.method public final onHelpClicked()V
    .locals 1

    const-class v0, Lcom/jarvis/assistant/ui/help/HelpActivity;

    invoke-direct {p0, v0}, Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;->openActivity(Ljava/lang/Class;)V

    return-void
.end method

.method public final openUrl(Ljava/lang/String;)V
    .locals 3
    .param p1, "url"    # Ljava/lang/String;

    if-eqz p1, :cond_0

    iget-object v0, p0, Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;->this$0:Lcom/jarvis/assistant/ui/home/HomeFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    new-instance v1, Landroid/content/Intent;

    const-string v2, "android.intent.action.VIEW"

    invoke-direct {v1, v2}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V

    invoke-static {p1}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;

    move-result-object v2

    invoke-virtual {v1, v2}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;

    move-result-object v1

    const/high16 v2, 0x10000000

    invoke-virtual {v1, v2}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;

    move-result-object v1

    invoke-virtual {v0, v1}, Landroid/content/Context;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    :cond_0
    return-void

    :catch_0
    move-exception v0

    return-void
.end method
'''


def c_listener(t):
    if "onHelpClicked" in t or not t.rstrip().endswith(".end method"):
        return None
    return t.rstrip("\n") + "\n" + LISTENER_METHODS


patch(f"smali_classes14/{HOME}/HomeFragment$IshaHudListener.smali", c_listener)

# ---------------------------------------------------------------- D new HelpActivity
help_dir = DEC / f"smali_classes14/{HELP}"
help_dir.mkdir(parents=True, exist_ok=True)

(help_dir / "HelpActivity.smali").write_text('''.class public final Lcom/jarvis/assistant/ui/help/HelpActivity;
.super Landroidx/appcompat/app/AppCompatActivity;
.source "HelpActivity.kt"


# direct methods
.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Landroidx/appcompat/app/AppCompatActivity;-><init>()V

    return-void
.end method


# virtual methods
.method protected onCreate(Landroid/os/Bundle;)V
    .locals 3
    .param p1, "savedInstanceState"    # Landroid/os/Bundle;

    invoke-super {p0, p1}, Landroidx/appcompat/app/AppCompatActivity;->onCreate(Landroid/os/Bundle;)V

    new-instance v0, Landroid/webkit/WebView;

    invoke-direct {v0, p0}, Landroid/webkit/WebView;-><init>(Landroid/content/Context;)V

    invoke-virtual {v0}, Landroid/webkit/WebView;->getSettings()Landroid/webkit/WebSettings;

    move-result-object v1

    const/4 v2, 0x1

    invoke-interface {v1, v2}, Landroid/webkit/WebSettings;->setJavaScriptEnabled(Z)V

    invoke-interface {v1, v2}, Landroid/webkit/WebSettings;->setDomStorageEnabled(Z)V

    new-instance v1, Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;

    invoke-direct {v1, p0}, Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;-><init>(Lcom/jarvis/assistant/ui/help/HelpActivity;)V

    const-string v2, "HelpBridge"

    invoke-virtual {v0, v1, v2}, Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V

    const-string v1, "file:///android_asset/hud/help.html"

    invoke-virtual {v0, v1}, Landroid/webkit/WebView;->loadUrl(Ljava/lang/String;)V

    invoke-virtual {p0, v0}, Landroid/app/Activity;->setContentView(Landroid/view/View;)V

    return-void
.end method
''', encoding="utf-8")

(help_dir / "HelpActivity$HelpBridge.smali").write_text('''.class final Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;
.super Ljava/lang/Object;
.source "HelpActivity.kt"


# instance fields
.field final synthetic this$0:Lcom/jarvis/assistant/ui/help/HelpActivity;


# direct methods
.method public constructor <init>(Lcom/jarvis/assistant/ui/help/HelpActivity;)V
    .locals 0

    iput-object p1, p0, Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;->this$0:Lcom/jarvis/assistant/ui/help/HelpActivity;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public final close()V
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;->this$0:Lcom/jarvis/assistant/ui/help/HelpActivity;

    invoke-virtual {v0}, Landroid/app/Activity;->finish()V

    return-void
.end method

.method public final openUrl(Ljava/lang/String;)V
    .locals 2
    .param p1, "url"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    if-eqz p1, :cond_0

    :try_start_0
    new-instance v0, Landroid/content/Intent;

    const-string v1, "android.intent.action.VIEW"

    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V

    invoke-static {p1}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;

    move-result-object v1

    invoke-virtual {v0, v1}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;

    move-result-object v0

    const/high16 v1, 0x10000000

    invoke-virtual {v0, v1}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;

    move-result-object v0

    iget-object v1, p0, Lcom/jarvis/assistant/ui/help/HelpActivity$HelpBridge;->this$0:Lcom/jarvis/assistant/ui/help/HelpActivity;

    invoke-virtual {v1, v0}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    :cond_0
    return-void

    :catch_0
    move-exception v0

    return-void
.end method
''', encoding="utf-8")
print("OK   new HelpActivity + HelpBridge smali")

# ---------------------------------------------------------------- E manifest + version
man = DEC / "AndroidManifest.xml"
lines = man.read_text(encoding="utf-8").split("\n")
hits = [i for i, ln in enumerate(lines) if "com.jarvis.assistant.ui.settings.SettingsActivity" in ln]
if len(hits) == 1 and not any("ui.help.HelpActivity" in ln for ln in lines):
    entry = ('        <activity android:exported="false" '
             'android:name="com.jarvis.assistant.ui.help.HelpActivity" '
             'android:screenOrientation="portrait" '
             'android:windowSoftInputMode="adjustResize"/>')
    lines.insert(hits[0] + 1, entry)
    man.write_text("\n".join(lines), encoding="utf-8")
    print("OK   AndroidManifest.xml (+HelpActivity)")
else:
    fails.append("AndroidManifest.xml")
    print("FAIL AndroidManifest.xml")

yml = DEC / "apktool.yml"
yt = yml.read_text(encoding="utf-8")
if yt.count("versionCode: 165") == 1 and yt.count("versionName: 1.9.15") == 1:
    yt = yt.replace("versionCode: 165", "versionCode: 200")
    yt = yt.replace("versionName: 1.9.15", "versionName: 2.0.0")
    yml.write_text(yt, encoding="utf-8")
    print("OK   apktool.yml (200 / 2.0.0)")
else:
    fails.append("apktool.yml")
    print("FAIL apktool.yml")

if fails:
    print("\nFAILURES:", len(fails))
    raise SystemExit(1)
print("\nPATCH V13 NATIVE SUCCESS")
