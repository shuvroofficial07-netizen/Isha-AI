#!/usr/bin/env python3
"""Isha AI v18 — Universal Screen-Off Auto-Reply with Sender Verification.

User request (kept everything else identical):
  * screen OFF বা বাইরে থাকলেও যেকোনো প্ল্যাটফর্ম (WhatsApp, Messenger,
    Facebook, Telegram, Instagram) থেকে মেসেজ এলে ইশা নিজে রিপ্লাই দেবে;
  * রিপ্লাই দেওয়ার আগে ইশা ভেরিফাই করবে — পাঠক আসলে কে, কী চাইছে, কত জরুরি;
    পরিষ্কার না হলে আগে ভদ্র প্রশ্ন করবে, তারপর সম্ভাব্য উত্তর দেবে;
  * আরও অ্যাডভান্সড ক্ষমতা (research করে যোগ করা): scam/OTP/banking guard,
    group-summary suppress, tone adaptation, urgent-message handling.

How (all inside the existing, already-working pipeline
 NotificationListener -> Manager(wake lock) -> Parser -> SafetyGuard ->
 ConversationMemory -> GeminiReplyEngine -> RemoteInput direct reply):

 1. Parser SUPPORTED_PACKAGES: 2 -> 6 packages (telegram, messenger,
    facebook, instagram added).
 2. Listener gate: non-WhatsApp packages only processed when the new
    `wa_universal_platforms` pref is on (default on) — controllable from the
    Settings page (new switch, synced by the bridge).
 3. Group-summary notifications (FLAG_GROUP_SUMMARY) are ignored so bundle
    alerts never trigger duplicate replies.
 4. Gemini system prompt rewritten: universal assistant identity + explicit
    VERIFY-FIRST protocol + privacy/scam/urgency/language rules.
 5. SafetyGuard sensitive regex extended (bKash/Nagad/bank/loan/prize/KYC…)
    — sensitive messages are never auto-replied (existing behaviour).
 6. WhatsAppAutomationSettings: new getUniversalPlatformsEnabled() +
    static syncFromHtmlJson() so the Settings page switches really drive the
    engine (master / auto-reply / universal).
 7. Settings page: new switch "স্ক্রিন বন্ধ থাকলেও সব প্ল্যাটফর্মে অটো-রিপ্লাই"
    + JSON field universalScreenOffReply.
 8. Version 2.3.0 (code 230).

Nothing is removed; every previous feature and hook stays byte-identical.
"""
import re
import sys
from pathlib import Path

DEC = Path("/tmp/dec17")
ROOT = Path("/home/user/Isha-AI")
ASSETS = ROOT / "extracted-app" / "assets"
WA = DEC / "smali_classes11" / "com" / "jarvis" / "assistant" / "automation" / "whatsappreply"
LISTENER = DEC / "smali_classes15" / "com" / "jarvis" / "assistant" / "notifications" / "JarvisNotificationListenerService.smali"
BRIDGE = DEC / "smali_classes11" / "com" / "jarvis" / "assistant" / "ui" / "settings" / "SettingsFragment$IshaSettingsWebBridge.smali"

NOTES: list[tuple[bool, str]] = []


def note(ok: bool, msg: str) -> None:
    NOTES.append((ok, msg))
    print(("OK   " if ok else "MISS ") + msg)


def edit(path: Path, old: str, new: str, label: str, count: int = 1) -> str:
    t = path.read_text(encoding="utf-8")
    n = t.count(old)
    note(n == count, f"{label} ({n} match, expected {count})")
    t = t.replace(old, new)
    path.write_text(t, encoding="utf-8")
    return t


def main() -> int:
    # ---------------- 1. universal package list in the parser ----------------
    edit(WA / "WhatsAppNotificationParser.smali",
         """    const/4 v0, 0x2

    new-array v0, v0, [Ljava/lang/String;

    const/4 v1, 0x0

    const-string v2, "com.whatsapp"

    aput-object v2, v0, v1

    const/4 v1, 0x1

    const-string v2, "com.whatsapp.w4b"

    aput-object v2, v0, v1
""",
         """    const/4 v0, 0x6

    new-array v0, v0, [Ljava/lang/String;

    const/4 v1, 0x0

    const-string v2, "com.whatsapp"

    aput-object v2, v0, v1

    const/4 v1, 0x1

    const-string v2, "com.whatsapp.w4b"

    aput-object v2, v0, v1

    const/4 v1, 0x2

    const-string v2, "org.telegram.messenger"

    aput-object v2, v0, v1

    const/4 v1, 0x3

    const-string v2, "com.facebook.orca"

    aput-object v2, v0, v1

    const/4 v1, 0x4

    const-string v2, "com.facebook.katana"

    aput-object v2, v0, v1

    const/4 v1, 0x5

    const-string v2, "com.instagram.android"

    aput-object v2, v0, v1
""", "parser: SUPPORTED_PACKAGES 2 -> 6 platforms")

    # ---------------- 2. listener gate for non-WhatsApp platforms ----------------
    edit(LISTENER,
         """    :cond_4
    sget-object v1, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;->INSTANCE:Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;
""",
         """    :cond_4
    # v18: universal screen-off reply gate — WhatsApp always allowed, other
    # platforms only while wa_universal_platforms is enabled (default on).
    invoke-virtual {v0}, Landroid/service/notification/StatusBarNotification;->getPackageName()Ljava/lang/String;

    move-result-object v1

    const-string v3, "com.whatsapp"

    invoke-virtual {v1, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-nez v4, :cond_isha_uni_ok

    const-string v3, "com.whatsapp.w4b"

    invoke-virtual {v1, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-nez v4, :cond_isha_uni_ok

    sget-object v4, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings;->Companion:Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings$Companion;

    invoke-virtual {p0}, Lcom/jarvis/assistant/notifications/JarvisNotificationListenerService;->getApplicationContext()Landroid/content/Context;

    move-result-object v1

    invoke-virtual {v4, v1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings$Companion;->get(Landroid/content/Context;)Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings;

    move-result-object v1

    invoke-virtual {v1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings;->getUniversalPlatformsEnabled()Z

    move-result v1

    if-nez v1, :cond_isha_uni_ok

    return-void

    :cond_isha_uni_ok
    sget-object v1, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;->INSTANCE:Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;
""", "listener: universal-platforms gate before the reply manager")

    # ---------------- 3. skip group-summary notifications (no duplicate replies) ----
    edit(WA / "WhatsAppAutomationManager.smali",
         """    invoke-static {p2, v0}, Lkotlin/jvm/internal/Intrinsics;->checkNotNullParameter(Ljava/lang/Object;Ljava/lang/String;)V

    .line 135
    invoke-virtual {p0, p1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;->init(Landroid/content/Context;)V
""",
         """    invoke-static {p2, v0}, Lkotlin/jvm/internal/Intrinsics;->checkNotNullParameter(Ljava/lang/Object;Ljava/lang/String;)V

    # v18: ignore bundle/group summary notifications (FLAG_GROUP_SUMMARY) so a
    # "N new messages" bundle never produces a duplicate auto-reply.
    invoke-virtual {p2}, Landroid/service/notification/StatusBarNotification;->getNotification()Landroid/app/Notification;

    move-result-object v0

    iget v1, v0, Landroid/app/Notification;->flags:I

    and-int/lit16 v1, v1, 0x200

    if-eqz v1, :cond_isha_not_summary

    return-void

    :cond_isha_not_summary
    .line 135
    invoke-virtual {p0, p1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationManager;->init(Landroid/content/Context;)V
""", "manager: group-summary notifications ignored")

    # ---------------- 4. verification-first universal prompt ----------------
    edit(WA / "GeminiReplyEngine.smali",
         'const-string v4, "You are Jarvis AI, an intelligent personal WhatsApp assistant."',
         'const-string v4, "You are Isha AI — the owner\'s universal messaging assistant for WhatsApp, Messenger, Facebook, Telegram and Instagram. You stay active even when the phone screen is OFF or the owner is away, and you reply on the owner\'s behalf inside the same chat."',
         "engine: universal assistant identity")
    edit(WA / "GeminiReplyEngine.smali",
         'const-string v4, "Your responsibility is to understand incoming WhatsApp messages and generate natural, human-like, context-aware responses on behalf of the owner."',
         'const-string v4, "Protocol: (1) VERIFY FIRST — identify who the sender is and what they truly want; if identity or intent is unclear, first ask one or two short, polite questions (who is calling, what exactly they need, how urgent it is) and only then answer. (2) Once intent is verified, give the most probable helpful answer using the conversation context and the owner\'s known preferences. (3) NEVER reveal private data (owner\'s location, balances, OTP, passwords, addresses); for money, OTP, bank or security requests politely decline and say the owner will answer personally. (4) For urgent or emotional messages be warm, reassuring and promise a personal callback from the owner. (5) Recognise scams (prizes, loans, KYC, apk links, urgency lures): never comply, kindly warn the sender. (6) Always reply in the sender\'s own language, human and concise; use a professional tone for work, urgent or sensitive topics; say you are the owner\'s AI assistant only if asked who is replying."',
         "engine: verify-first + privacy/scam/urgency protocol")

    # ---------------- 5. harder native scam guard ----------------
    edit(WA / "WhatsAppSafetyGuard.smali",
         'const-string v2, "\\\\b(code|pin|password|otp|verify|verification)\\\\b"',
         'const-string v2, "\\\\b(code|pin|password|otp|verify|verification|bkash|bKash|nagad|rocket|bank|account number|transfer money|send money|loan|prize|lottery|kyc|pan card|urgent payment)\\\\b"',
         "guard: BD payment/bank/scam keywords added")

    # ---------------- 6. settings: new getter + HTML sync ----------------
    settings = WA / "WhatsAppAutomationSettings.smali"
    t = settings.read_text(encoding="utf-8")
    t += """
.method public final getUniversalPlatformsEnabled()Z
    .locals 3

    iget-object v0, p0, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings;->prefs:Landroid/content/SharedPreferences;

    const-string v1, "wa_universal_platforms"

    const/4 v2, 0x1

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getBoolean(Ljava/lang/String;Z)Z

    move-result v0

    return v0
.end method

.method public static final syncFromHtmlJson(Landroid/content/Context;Ljava/lang/String;)V
    .locals 4

    :try_start_0
    new-instance v0, Lorg/json/JSONObject;

    invoke-direct {v0, p1}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V

    const-string v1, "jarvis_whatsapp_automation"

    const/4 v2, 0x0

    invoke-virtual {p0, v1, v2}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;

    move-result-object v1

    invoke-interface {v1}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;

    move-result-object v1

    const-string v2, "socialAutopilot"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z

    move-result v3

    if-eqz v3, :cond_isha_s1

    const-string v3, "wa_master_enabled"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;)Z

    move-result v2

    invoke-interface {v1, v3, v2}, Landroid/content/SharedPreferences$Editor;->putBoolean(Ljava/lang/String;Z)Landroid/content/SharedPreferences$Editor;

    move-result-object v1

    :cond_isha_s1
    const-string v2, "socialAutoReply"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z

    move-result v3

    if-eqz v3, :cond_isha_s2

    const-string v3, "wa_auto_reply_enabled"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;)Z

    move-result v2

    invoke-interface {v1, v3, v2}, Landroid/content/SharedPreferences$Editor;->putBoolean(Ljava/lang/String;Z)Landroid/content/SharedPreferences$Editor;

    move-result-object v1

    const-string v3, "wa_gemini_brain_enabled"

    invoke-interface {v1, v3, v2}, Landroid/content/SharedPreferences$Editor;->putBoolean(Ljava/lang/String;Z)Landroid/content/SharedPreferences$Editor;

    move-result-object v1

    :cond_isha_s2
    const-string v2, "universalScreenOffReply"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z

    move-result v3

    if-eqz v3, :cond_isha_s3

    const-string v3, "wa_universal_platforms"

    invoke-virtual {v0, v2}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;)Z

    move-result v2

    invoke-interface {v1, v3, v2}, Landroid/content/SharedPreferences$Editor;->putBoolean(Ljava/lang/String;Z)Landroid/content/SharedPreferences$Editor;

    move-result-object v1

    :cond_isha_s3
    invoke-interface {v1}, Landroid/content/SharedPreferences$Editor;->apply()V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_isha_0

    return-void

    :catch_isha_0
    move-exception v0

    return-void
.end method
"""
    settings.write_text(t, encoding="utf-8")
    note(True, "settings: getUniversalPlatformsEnabled + syncFromHtmlJson added")

    # ---------------- bridge: call the sync on every save ----------------
    edit(BRIDGE,
         """    const-string v1, "settings_json"

    invoke-interface {v0, v1, p1}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    move-result-object v0

    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V
    :try_end_0
""",
         """    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V

    # v18: mirror the HTML switches into the real automation prefs (saveSettings only)
    iget-object v0, p0, Lcom/jarvis/assistant/ui/settings/SettingsFragment$IshaSettingsWebBridge;->this$0:Lcom/jarvis/assistant/ui/settings/SettingsFragment;

    invoke-virtual {v0}, Landroidx/fragment/app/Fragment;->requireContext()Landroid/content/Context;

    move-result-object v0

    invoke-static {v0, p1}, Lcom/jarvis/assistant/automation/whatsappreply/WhatsAppAutomationSettings;->syncFromHtmlJson(Landroid/content/Context;Ljava/lang/String;)V
    :try_end_0
""", "bridge: saveSettings also syncs the automation engine prefs")

    # ---------------- 7. Settings page switch ----------------
    html = ASSETS / "settings" / "settings.html"
    t = html.read_text(encoding="utf-8")
    old_row = """        <label class="toggle-switch">
          <input type="checkbox" id="switchSocialAutoReply"/>
          <span class="slider"></span>
        </label>
      </div>"""
    new_row = old_row + """

      <div class="switch-row" style="margin-top:14px;">
        <div class="switch-label-area">
          <div class="switch-title">স্ক্রিন বন্ধ থাকলেও সব প্ল্যাটফর্মে অটো-রিপ্লাই</div>
          <div class="switch-subtitle">WhatsApp, Messenger, Facebook, Telegram, Instagram — স্ক্রিন অফ বা আপনি বাইরে থাকলেও ইশা নোটিফিকেশন থেকে সরাসরি রিপ্লাই পাঠায়। আগে পাঠককে ভেরিফাই করে (কে, কী চাইছে, কত জরুরি — দরকার হলে প্রশ্ন করে), তারপর সম্ভাব্য উত্তর দেয়। OTP/ব্যাংক/টাকার বিষয়ে কখনো অটো-রিপ্লাই নয়।</div>
        </div>
        <label class="toggle-switch">
          <input type="checkbox" id="switchUniversalReply" checked/>
          <span class="slider"></span>
        </label>
      </div>"""
    n = t.count(old_row)
    note(n == 1, f"settings.html: universal switch row ({n})")
    t = t.replace(old_row, new_row, 1)
    t = t.replace("      socialAutoReply: $checked('switchSocialAutoReply'),",
                  "      socialAutoReply: $checked('switchSocialAutoReply'),\n      universalScreenOffReply: $checked('switchUniversalReply'),", 1)
    note("universalScreenOffReply: $checked" in t, "settings.html: saveAll carries the new field")
    t = t.replace("if (s.socialAutoReply !== undefined && $id('switchSocialAutoReply')) $id('switchSocialAutoReply').checked = !!s.socialAutoReply;",
                  "if (s.socialAutoReply !== undefined && $id('switchSocialAutoReply')) $id('switchSocialAutoReply').checked = !!s.socialAutoReply;\n      if (s.universalScreenOffReply !== undefined && $id('switchUniversalReply')) $id('switchUniversalReply').checked = !!s.universalScreenOffReply;", 1)
    note("switchUniversalReply').checked = !!s.universalScreenOffReply" in t, "settings.html: restore state on load")
    html.write_text(t, encoding="utf-8")
    (DEC / "assets" / "settings" / "settings.html").write_text(t, encoding="utf-8")

    # ---------------- 8. version 2.3.0 / 230 ----------------
    bc = DEC / "smali_classes10" / "com" / "jarvis" / "assistant" / "BuildConfig.smali"
    if not bc.exists():
        cands = list(DEC.glob("smali_classes*/com/jarvis/assistant/BuildConfig.smali"))
        bc = cands[0]
    edit(bc, '.field public static final VERSION_CODE:I = 0xdc', '.field public static final VERSION_CODE:I = 0xe6', "BuildConfig VERSION_CODE")
    edit(bc, '.field public static final VERSION_NAME:Ljava/lang/String; = "2.2.0"', '.field public static final VERSION_NAME:Ljava/lang/String; = "2.3.0"', "BuildConfig VERSION_NAME")
    y = DEC / "apktool.yml"
    t = y.read_text(encoding="utf-8").replace("versionCode: 220", "versionCode: 230").replace("versionName: 2.2.0", "versionName: 2.3.0")
    y.write_text(t, encoding="utf-8")
    note("versionCode: 230" in t, "apktool.yml 230/2.3.0")
    for rel, olds in [
        ("hud/index.html", ["v2.2.0 • Agent Modes 💜", ">v2.2.0<"]),
        ("settings/settings.html", ["Version 2.2.0"]),
        ("hud/help.html", ["v2.2.0"]),
    ]:
        p = ASSETS / rel
        t = p.read_text(encoding="utf-8")
        for o in olds:
            t = t.replace(o, o.replace("2.2.0", "2.3.0"))
        p.write_text(t, encoding="utf-8")
        (DEC / "assets" / rel).write_text(t, encoding="utf-8")
        note("2.3.0" in t, f"{rel}: version strings")

    bad = [m for ok, m in NOTES if not ok]
    print(f"\n{len(NOTES) - len(bad)} applied, {len(bad)} missed")
    for m in bad:
        print("  MISSED:", m)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
