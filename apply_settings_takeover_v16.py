"""Phase 16 (v16): Settings takeover + version 2.1.2.
Run on an apktool decode of the v15 APK:
  java -jar apktool.jar d -f -o /tmp/dec16 IshaAI-arm64.apk
  python3 apply_settings_takeover_v16.py      # operates on /tmp/dec16
  java -jar apktool.jar b /tmp/dec16 -o /tmp/rebuilt16.apk
Then transplant into extracted-app/ and rebuild with build_apk.py.

Finding: the real Settings screen is the native SettingsFragment
(activity_settings.xml -> FragmentContainerView). settings.html was never
loaded by any code (no asset URL, no WebView in its layout) — the same
trap as the pre-v12 home screen. This patch makes SettingsFragment host
the (already built) settings.html WebView, mirroring the v12 home fix:

- SettingsFragment.onCreateView: builds a WebView (JS + DOM storage),
  registers "JarvisSettingsBridge", sets IshaSettingsClient, loads
  file:///android_asset/settings/settings.html
- onViewCreated / onResume / onHiddenChanged: neutralized to super+return
  (their native wiring expects the old binding views)
- NEW SettingsFragment$IshaSettingsWebBridge (the bridge settings.html
  already calls): saveSettings (persists raw JSON to prefs isha_settings),
  openUrl (ACTION_VIEW), onBackClicked (finish), viewMemories
  (MemoryActivity), pasteApiKey (clipboard -> JS setApiKey),
  clearMemories, openVoiceEnrollment (noop), requestPermission(type) lib
  (mic/notification/contacts/battery/accessibility/settings),
  requestAllPermissions
- NEW SettingsFragment$IshaSettingsClient: onPageFinished injects
  initSettings(saved JSON) and updatePermissions(real permission states)
- apktool.yml: versionCode 212, versionName 2.1.2
Layout params/types/IDs of SettingsFragment itself are untouched, so the
fragment contract with FragmentContainerView stays valid.
"""
import re
from pathlib import Path

DEC = Path("/tmp/dec16")
SETDIR = DEC / "smali_classes11/com/jarvis/assistant/ui/settings"
FRAG = SETDIR / "SettingsFragment.smali"
fails = []

t = FRAG.read_text(encoding="utf-8")


def replace_method(text, signature_head, new_block, name):
    pat = re.compile(r"\.method " + re.escape(signature_head) + r".*?\.end method", re.S)
    hits = pat.findall(text)
    if len(hits) != 1:
        fails.append(name)
        print("FAIL", name, "hits=", len(hits))
        return text
    print("OK  ", name)
    return pat.sub(lambda m: new_block.rstrip("\n"), text, count=1)


OCV = '''.method public onCreateView(Landroid/view/LayoutInflater;Landroid/view/ViewGroup;Landroid/os/Bundle;)Landroid/view/View;
    .locals 4
    .param p1, "inflater"    # Landroid/view/LayoutInflater;
    .param p2, "container"    # Landroid/view/ViewGroup;
    .param p3, "savedInstanceState"    # Landroid/os/Bundle;

    invoke-virtual {p0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    new-instance v1, Landroid/webkit/WebView;

    invoke-direct {v1, v0}, Landroid/webkit/WebView;-><init>(Landroid/content/Context;)V

    invoke-virtual {v1}, Landroid/webkit/WebView;->getSettings()Landroid/webkit/WebSettings;

    move-result-object v2

    const/4 v3, 0x1

    invoke-interface {v2, v3}, Landroid/webkit/WebSettings;->setJavaScriptEnabled(Z)V

    invoke-interface {v2, v3}, Landroid/webkit/WebSettings;->setDomStorageEnabled(Z)V

    new-instance v2, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;

    invoke-direct {v2, p0, v1}, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;-><init>(Lcom/jarvis/assistant/ui/settings/SettingsFragment;Landroid/webkit/WebView;)V

    const-string v3, "JarvisSettingsBridge"

    invoke-virtual {v1, v2, v3}, Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V

    new-instance v2, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsClient;

    invoke-direct {v2}, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsClient;-><init>()V

    invoke-virtual {v1, v2}, Landroid/webkit/WebView;->setWebViewClient(Landroid/webkit/WebViewClient;)V

    const-string v2, "file:///android_asset/settings/settings.html"

    invoke-virtual {v1, v2}, Landroid/webkit/WebView;->loadUrl(Ljava/lang/String;)V

    return-object v1
.end method'''

t = replace_method(t, "public onCreateView(Landroid/view/LayoutInflater;Landroid/view/ViewGroup;Landroid/os/Bundle;)Landroid/view/View;",
                   OCV, "onCreateView -> WebView(settings.html)")

OVC = '''.method public onViewCreated(Landroid/view/View;Landroid/os/Bundle;)V
    .locals 0
    .param p1, "view"    # Landroid/view/View;
    .param p2, "savedInstanceState"    # Landroid/os/Bundle;

    return-void
.end method'''
t = replace_method(t, "public onViewCreated(Landroid/view/View;Landroid/os/Bundle;)V",
                   OVC, "onViewCreated neutralized")

ORES = '''.method public onResume()V
    .locals 0

    invoke-super {p0}, Landroidx/fragment/app/Fragment;->onResume()V

    return-void
.end method'''
t = replace_method(t, "public onResume()V", ORES, "onResume neutralized")

OHID = '''.method public onHiddenChanged(Z)V
    .locals 0
    .param p1, "hidden"    # Z

    invoke-super {p0, p1}, Landroidx/fragment/app/Fragment;->onHiddenChanged(Z)V

    return-void
.end method'''
t = replace_method(t, "public onHiddenChanged(Z)V", OHID, "onHiddenChanged neutralized")

FRAG.write_text(t, encoding="utf-8")

# ------------------------------------------------------------------ Bridge class
BRIDGE = "SettingsFragment$IshaSettingsWebBridge.smali"
assert not (SETDIR / BRIDGE).exists()
(SETDIR / BRIDGE).write_text('''.class final Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;
.super Ljava/lang/Object;
.source "SettingsFragment.kt"


# instance fields
.field final synthetic this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

.field final synthetic webView:Landroid/webkit/WebView;


# direct methods
.method public constructor <init>(Lcom/jarvis/assistant/ui/settings/SettingsFragment;Landroid/webkit/WebView;)V
    .locals 0

    iput-object p1, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    iput-object p2, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->webView:Landroid/webkit/WebView;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public final clearMemories()V
    .locals 3
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    const-string v1, "isha_settings"

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    const-string v1, "settings_json"

    invoke-interface {v0, v1}, Landroid/content/SharedPreferences$Editor;->remove(Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0

    return-void
.end method

.method public final onBackClicked()V
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->getActivity()Landroidx/fragment/app/FragmentActivity;

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-virtual {v0}, Landroid/app/Activity;->finish()V

    :cond_0
    return-void
.end method

.method public final openUrl(Ljava/lang/String;)V
    .locals 3
    .param p1, "url"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    if-eqz p1, :cond_0

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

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

.method public final openVoiceEnrollment()V
    .locals 0
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    return-void
.end method

.method public final pasteApiKey()V
    .locals 5
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    const-string v1, "clipboard"

    invoke-virtual {v0, v1}, Landroid/content/Context;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;

    move-result-object v1

    check-cast v1, Landroid/content/ClipboardManager;

    invoke-virtual {v1}, Landroid/content/ClipboardManager;->getPrimaryClip()Landroid/content/ClipData;

    move-result-object v1

    if-eqz v1, :cond_end

    const/4 v2, 0x0

    invoke-virtual {v1, v2}, Landroid/content/ClipData;->getItemAt(I)Landroid/content/ClipItem;

    move-result-object v1

    invoke-virtual {v1, v0}, Landroid/content/ClipItem;->coerceToText(Landroid/content/Context;)Ljava/lang/CharSequence;

    move-result-object v1

    if-eqz v1, :cond_end

    invoke-interface {v1}, Ljava/lang/CharSequence;->toString()Ljava/lang/String;

    move-result-object v1

    invoke-static {v1}, Lorg/json/JSONObject;->quote(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v1

    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    const-string v3, "typeof setApiKey==='function'&&setApiKey("

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    const-string v3, ")"

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v2

    iget-object v3, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->webView:Landroid/webkit/WebView;

    const/4 v4, 0x0

    invoke-virtual {v3, v2, v4}, Landroid/webkit/WebView;->evaluateJavascript(Ljava/lang/String;Landroid/webkit/ValueCallback;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    :cond_end
    return-void

    :catch_0
    move-exception v0

    return-void
.end method

.method public final requestAllPermissions()V
    .locals 4
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    const/4 v1, 0x6

    new-array v1, v1, Ljava/lang/String;

    const/4 v2, 0x0

    const-string v3, "android.permission.RECORD_AUDIO"

    aput-object v3, v1, v2

    const/4 v2, 0x1

    const-string v3, "android.permission.CAMERA"

    aput-object v3, v1, v2

    const/4 v2, 0x2

    const-string v3, "android.permission.POST_NOTIFICATIONS"

    aput-object v3, v1, v2

    const/4 v2, 0x3

    const-string v3, "android.permission.READ_CONTACTS"

    aput-object v3, v1, v2

    const/4 v2, 0x4

    const-string v3, "android.permission.ACCESS_FINE_LOCATION"

    aput-object v3, v1, v2

    const/4 v2, 0x5

    const-string v3, "android.permission.READ_EXTERNAL_STORAGE"

    aput-object v3, v1, v2

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroidx/fragment/app/Fragment;->requestPermissions([Ljava/lang/String;I)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0

    return-void
.end method

.method public final requestPermission(Ljava/lang/String;)V
    .locals 4
    .param p1, "type"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    if-eqz p1, :cond_end

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    const-string v1, "android.permission.RECORD_AUDIO"

    const-string v2, "notification"

    invoke-virtual {p1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v3

    if-nez v3, :check_contacts

    const-string v1, "android.permission.POST_NOTIFICATIONS"

    goto :do_request

    :check_contacts
    const-string v2, "contacts"

    invoke-virtual {p1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v3

    if-nez v3, :check_battery

    const-string v1, "android.permission.READ_CONTACTS"

    goto :do_request

    :check_battery
    const-string v2, "battery"

    invoke-virtual {p1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v3

    if-nez v3, :check_accessibility

    const-string v1, "android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS"

    goto :do_special_data

    :check_accessibility
    const-string v2, "accessibility"

    invoke-virtual {p1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v3

    if-nez v3, :check_settings

    const-string v1, "android.settings.ACCESSIBILITY_SETTINGS"

    goto :do_special_plain

    :check_settings
    const-string v2, "settings"

    invoke-virtual {p1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v3

    if-nez v3, :do_request

    const-string v1, "android.settings.APPLICATION_DETAILS_SETTINGS"

    goto :do_special_data

    :do_request
    const/4 v2, 0x1

    new-array v2, v2, Ljava/lang/String;

    const/4 v3, 0x0

    aput-object v1, v2, v3

    const/4 v3, 0x0

    invoke-virtual {v0, v2, v3}, Landroidx/fragment/app/Fragment;->requestPermissions([Ljava/lang/String;I)V

    goto :cond_end

    :do_special_plain
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    new-instance v2, Landroid/content/Intent;

    invoke-direct {v2, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V

    const/high16 v3, 0x10000000

    invoke-virtual {v2, v3}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;

    move-result-object v2

    invoke-virtual {v0, v2}, Landroid/content/Context;->startActivity(Landroid/content/Intent;)V

    goto :cond_end

    :do_special_data
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    invoke-virtual {v0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;

    move-result-object v2

    new-instance v3, Ljava/lang/StringBuilder;

    invoke-direct {v3}, Ljava/lang/StringBuilder;-><init>()V

    const-string v4, "package:"

    invoke-virtual {v3, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v3

    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v3

    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v4

    invoke-static {v4}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;

    move-result-object v4

    new-instance v2, Landroid/content/Intent;

    invoke-direct {v2, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V

    invoke-virtual {v2, v4}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;

    move-result-object v2

    const/high16 v4, 0x10000000

    invoke-virtual {v2, v4}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;

    move-result-object v2

    invoke-virtual {v0, v2}, Landroid/content/Context;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    :cond_end
    return-void

    :catch_0
    move-exception v0

    return-void
.end method

.method public final saveSettings(Ljava/lang/String;)V
    .locals 3
    .param p1, "json"    # Ljava/lang/String;
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    if-eqz p1, :cond_0

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    const-string v1, "isha_settings"

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    const-string v1, "settings_json"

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

.method public final viewMemories()V
    .locals 3
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation

    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    :try_start_0
    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    new-instance v1, Landroid/content/Intent;

    const-class v2, Lcom/jarvis/assistant/ui/memory/MemoryActivity;

    invoke-direct {v1, v0, v2}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V

    invoke-virtual {v0, v1}, Landroid/content/Context;->startActivity(Landroid/content/Intent;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0

    return-void
.end method
''', encoding="utf-8")
print("OK   new IshaSettingsWebBridge smali")

# ------------------------------------------------------------------ Client class
CLIENT = "SettingsFragment$IshaSettingsClient.smali"
assert not (SETDIR / CLIENT).exists()
(SETDIR / CLIENT).write_text('''.class public final Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsClient;
.super Landroid/webkit/WebViewClient;
.source "SettingsFragment.kt"


# direct methods
.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Landroid/webkit/WebViewClient;-><init>()V

    return-void
.end method


# virtual methods
.method public onPageFinished(Landroid/webkit/WebView;Ljava/lang/String;)V
    .locals 7
    .param p1, "view"    # Landroid/webkit/WebView;
    .param p2, "url"    # Ljava/lang/String;

    invoke-super {p0, p1, p2}, Landroid/webkit/WebViewClient;->onPageFinished(Landroid/webkit/WebView;Ljava/lang/String;)V

    :try_start_0
    invoke-virtual {p1}, Landroid/webkit/WebView;->getContext()Landroid/content/Context;

    move-result-object v0

    const-string v1, "isha_settings"

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;

    move-result-object v1

    const-string v2, "settings_json"

    const-string v3, "{}"

    invoke-interface {v1, v2, v3}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v1

    invoke-static {v1}, Lorg/json/JSONObject;->quote(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v1

    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    const-string v3, "window.initSettings&&window.initSettings("

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    const-string v3, ")"

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v2

    const/4 v3, 0x0

    invoke-virtual {p1, v2, v3}, Landroid/webkit/WebView;->evaluateJavascript(Ljava/lang/String;Landroid/webkit/ValueCallback;)V

    new-instance v1, Lorg/json/JSONObject;

    invoke-direct {v1}, Lorg/json/JSONObject;-><init>()V

    const-string v2, "mic"

    const-string v3, "android.permission.RECORD_AUDIO"

    invoke-virtual {v0, v3}, Landroid/content/Context;->checkSelfPermission(Ljava/lang/String;)I

    move-result v4

    if-eqz v4, :mic_true

    const/4 v5, 0x0

    goto :mic_put

    :mic_true
    const/4 v5, 0x1

    :mic_put
    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    const-string v2, "notification"

    const-string v3, "android.permission.POST_NOTIFICATIONS"

    invoke-virtual {v0, v3}, Landroid/content/Context;->checkSelfPermission(Ljava/lang/String;)I

    move-result v4

    if-eqz v4, :notif_true

    const/4 v5, 0x0

    goto :notif_put

    :notif_true
    const/4 v5, 0x1

    :notif_put
    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    const-string v2, "contacts"

    const-string v3, "android.permission.READ_CONTACTS"

    invoke-virtual {v0, v3}, Landroid/content/Context;->checkSelfPermission(Ljava/lang/String;)I

    move-result v4

    if-eqz v4, :contacts_true

    const/4 v5, 0x0

    goto :contacts_put

    :contacts_true
    const/4 v5, 0x1

    :contacts_put
    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    const-string v2, "battery"

    const-string v3, "power"

    invoke-virtual {v0, v3}, Landroid/content/Context;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;

    move-result-object v3

    check-cast v3, Landroid/os/PowerManager;

    invoke-virtual {v0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;

    move-result-object v4

    invoke-virtual {v3, v4}, Landroid/os/PowerManager;->isIgnoringBatteryOptimizations(Ljava/lang/String;)Z

    move-result v5

    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    const-string v2, "accessibility"

    invoke-virtual {v0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;

    move-result-object v3

    const-string v4, "enabled_accessibility_services"

    invoke-static {v3, v4}, Landroid/provider/Settings$Secure;->getString(Landroid/content/ContentResolver;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v3

    if-eqz v3, :acc_false

    invoke-virtual {v0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;

    move-result-object v4

    invoke-virtual {v3, v4}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z

    move-result v5

    goto :acc_put

    :acc_false
    const/4 v5, 0x0

    :acc_put
    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    const-string v2, "settings"

    invoke-static {v0}, Landroid/provider/Settings;->canDrawOverlays(Landroid/content/Context;)Z

    move-result v5

    invoke-virtual {v1, v2, v5}, Lorg/json/JSONObject;->put(Ljava/lang/String;Z)Lorg/json/JSONObject;

    move-result-object v1

    invoke-virtual {v1}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object v3

    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    const-string v4, "window.updatePermissions&&window.updatePermissions("

    invoke-virtual {v2, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    const-string v3, ")"

    invoke-virtual {v2, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v2

    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v2

    const/4 v3, 0x0

    invoke-virtual {p1, v2, v3}, Landroid/webkit/WebView;->evaluateJavascript(Ljava/lang/String;Landroid/webkit/ValueCallback;)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0

    return-void
.end method
''', encoding="utf-8")
print("OK   new IshaSettingsClient smali")

# ------------------------------------------------------------------ version
yml = DEC / "apktool.yml"
yt = yml.read_text(encoding="utf-8")
if yt.count("versionCode: 211") == 1 and yt.count("versionName: 2.1.1") == 1:
    yt = yt.replace("versionCode: 211", "versionCode: 212")
    yt = yt.replace("versionName: 2.1.1", "versionName: 2.1.2")
    yml.write_text(yt, encoding="utf-8")
    print("OK   apktool.yml (212 / 2.1.2)")
else:
    fails.append("apktool.yml")
    print("FAIL apktool.yml")

if fails:
    print("\nFAILURES:", fails)
    raise SystemExit(1)
print("\nPATCH V16 NATIVE SUCCESS")
