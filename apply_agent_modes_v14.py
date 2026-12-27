"""Phase 14 (v14): agent-mode bridge (native persistence) + version 2.1.0.
Run on an apktool decode of the v13 APK:
  java -jar apktool.jar d -f -o /tmp/dec14 IshaAI-arm64.apk
  python3 apply_agent_modes_v14.py            # operates on /tmp/dec14
  java -jar apktool.jar b /tmp/dec14 -o /tmp/rebuilt14.apk
Then transplant into extracted-app/ and rebuild with build_apk.py.

Native changes:
- OrbHelper$OrbListener: + setAgentMode(String)
- OrbHelper$setup$1 bridge: + @JavascriptInterface setAgentMode(String)
- HomeFragment$IshaHudListener.setAgentMode: persists the mode to
  SharedPreferences ("isha_agent"/"mode") so native code can react to the
  Caring/Normal/Danger selection made in the HUD. Thread-safe (bridge
  threads call it), wrapped in try/catch.
- apktool.yml: versionCode 210, versionName 2.1.0
"""
from pathlib import Path

DEC = Path("/tmp/dec14")
ORB = "com/jarvis/assistant/ui/orb"
HOME = "com/jarvis/assistant/ui/home"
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


def a_iface(t):
    anchor = (".method public abstract openUrl(Ljava/lang/String;)V\n"
              ".end method")
    if t.count(anchor) != 1:
        return None
    return t.replace(anchor, anchor + """

.method public abstract setAgentMode(Ljava/lang/String;)V
.end method""", 1)


patch(f"smali_classes12/{ORB}/OrbHelper$OrbListener.smali", a_iface)

BRIDGE_METHOD = '''
.method public final setAgentMode(Ljava/lang/String;)V
    .locals 1
    .param p1, "mode"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/orb/OrbHelper$setup$1;->this$0:Lcom/jarvis/assistant/ui/orb/OrbHelper;

    invoke-static {v0}, Lcom/jarvis/assistant/ui/orb/OrbHelper;->access$getListener$p(Lcom/jarvis/assistant/ui/orb/OrbHelper;)Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-interface {v0, p1}, Lcom/jarvis/assistant/ui/orb/OrbHelper$OrbListener;->setAgentMode(Ljava/lang/String;)V

    :cond_0
    return-void
.end method
'''


def b_bridge(t):
    if "setAgentMode" in t or not t.rstrip().endswith(".end method"):
        return None
    return t.rstrip("\n") + "\n" + BRIDGE_METHOD


patch(f"smali_classes12/{ORB}/OrbHelper$setup$1.smali", b_bridge)

LISTENER_METHOD = '''
.method public final setAgentMode(Ljava/lang/String;)V
    .locals 2
    .param p1, "mode"    # Ljava/lang/String;

    if-eqz p1, :cond_0

    iget-object v0, p0, Lcom/jarvis/assistant/ui/home/HomeFragment$IshaHudListener;->this$0:Lcom/jarvis/assistant/ui/home/HomeFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    const-string v1, "isha_agent"

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    const-string v1, "mode"

    invoke-interface {v0, v1, p1}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V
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
    if "setAgentMode" in t or not t.rstrip().endswith(".end method"):
        return None
    return t.rstrip("\n") + "\n" + LISTENER_METHOD


patch(f"smali_classes14/{HOME}/HomeFragment$IshaHudListener.smali", c_listener)

yml = DEC / "apktool.yml"
yt = yml.read_text(encoding="utf-8")
if yt.count("versionCode: 200") == 1 and yt.count("versionName: 2.0.0") == 1:
    yt = yt.replace("versionCode: 200", "versionCode: 210")
    yt = yt.replace("versionName: 2.0.0", "versionName: 2.1.0")
    yml.write_text(yt, encoding="utf-8")
    print("OK   apktool.yml (210 / 2.1.0)")
else:
    fails.append("apktool.yml")
    print("FAIL apktool.yml")

if fails:
    print("\nFAILURES:", len(fails))
    raise SystemExit(1)
print("\nPATCH V14 NATIVE SUCCESS")
