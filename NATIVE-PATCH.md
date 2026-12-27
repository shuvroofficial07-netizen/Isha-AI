# NATIVE-PATCH — Admin Voice Lock, Companion Persona, Stable Connection

> **এই ফাইলটা কী:** উপরের (HTML) লেয়ারে Admin Voice Lock সেটআপ UI, companion preset
> আর নতুন settings চালু করা হয়েছে। কিন্তু আসল enforcement — কার ভয়েস শুনবে,
> কখন conversation শুরু হবে, Gemini Live socket কীভাবে টিকে থাকবে — এগুলো native
> Kotlin কোডে থাকে, যা এই compiled APK-র dex-এর ভেতরে আছে। dex সরাসরি এডিট করা
> নিরাপদ নয়, তাই এখানে **rebuild-এর জন্য রেডি ইমপ্লিমেন্টেশন স্পেসিফিকেশন + Kotlin কোড**
> দেওয়া হলো। Source/decompile হাতে পেলেই এগুলো হুবহু বসানো যাবে।
>
> ইতিমধ্যে APK-তে যা আছে (এগুলোর ওপর ভিত্তি করেই): `VoiceEnrollmentActivity`,
> speaker মডেল `assets/model-spk/`, `Owner Biometrics` সেটিং (`ownerVoiceEnabled`),
> আর `Girlfriend Mode` personality। মানে enrollment screen নতুন করে বানাতে হবে না —
> শুধু gate-টা সবার মুখে বসালেই হবে।

Settings পেজ এখন এই JSON keys গুলো save করে (আগের keys-এর সাথে):

```jsonc
{
  "ownerVoiceEnabled": true,   // আগের থেকে আছে — native এটা পড়ে
  "voiceLockEnabled": true,    // alias
  "onlyAdminVoice": true,      // alias
  "waitForAdmin": true,        // NEW — native-এ পড়তে হবে (নিচে §2)
  "emotionalCompanion": true,  // NEW — §3 prompt
  "stableConnection": true     // NEW — §4 reconnect controller
}
```

---

## §1 Admin Voice Lock — শুধু admin-এর ভয়েসই চলবে

### ধারণা
Enrollment-এ admin-এর কয়েকটা sample থেকে একটা speaker embedding (centroid) বানিয়ে
সেভ করা হয়। তারপর প্রতিটা utterance-এর embedding-এর সাথে cosine similarity মাপা হয়।
`ownerVoiceEnabled == true` হলে similarity threshold-এর নিচে হলে পুরো utterance
**বাদ** — Gemini-তে পাঠানো হয় না, কোনো tool/command চালানো হয় না। **Fail closed:**
lock ON কিন্তু enrollment নেই → সবাইকে block + "আপনার ভয়েস সেট করুন" বলা।

### গেট (সব transcript-এর এক মুখে বসাতে হবে)

```kotlin
// VoiceLockGate.kt — Kotlin (Vosk spk model / assets/model-spk ধরে করা)
object VoiceLockGate {

    @Volatile var enabled: Boolean = false          // settings.ownerVoiceEnabled
    @Volatile private var centroid: FloatArray? = null   // enrolled admin embedding
    private const val THRESHOLD = 0.72f             // ★ calibration: নিজের ভয়েসে টেস্ট করে ঠিক করো
                                                    //   বেশি high = admin-কেও মাঝে মাঝে বাদ দেবে,
                                                    //   বেশি low  = অন্যের ভয়েস ঢুকে যাবে।

    fun enroll(samples: List<FloatArray>) {
        centroid = samples.reduce { acc, v -> FloatArray(acc.size) { acc[it] + v[it] } }
            .also { normalize(it) }
        AdminEmbeddingStore.save(centroid!!)        // internal storage, app-private
    }
    fun load() { centroid = AdminEmbeddingStore.load() }

    /** true = এই utterance admin-এর, এগিয়ে যাও */
    fun isAdmin(spkVector: FloatArray?): Boolean {
        if (!enabled) return true                   // lock off → আগের মতো সবাই
        val c = centroid ?: return false            // lock on + enrollment নেই → সবাই block
        if (spkVector == null || spkVector.size != c.size) return false
        return cosine(c, spkVector) >= THRESHOLD
    }
    private fun cosine(a: FloatArray, b: FloatArray): Float { /* normalize করে dot */ }
    private fun normalize(v: FloatArray) { val n = sqrt(v.sumOf { (it * it).toDouble() }).toFloat()
        if (n > 0f) for (i in v.indices) v[i] /= n }
}
```

### যেখানে কল করবে (একটাই জায়গা, ভুললে হবে না)
ঠিক ওইখানে, যেখানে Vosk final result পেয়ে Gemini/tool-এ পাঠানো হয় — তার **আগে**:

```kotlin
val text = result.text
val spk = recognizer.spkVector            // utterance-এর speaker embedding
if (!VoiceLockGate.isAdmin(spk)) {
    // অন্য কারো ভয়েস: চুপচাপ বাদ, কোনো উত্তর/কমান্ড নয়
    notifyHudVoiceLock(verified = false)
    return
}
notifyHudVoiceLock(verified = true)
// ...আগের মতো Gemini-তে পাঠাও
```

```kotlin
// HUD-কে lock অবস্থা জানানো (HTML পাশে এই hook তৈরি করা আছে)
webView.evaluateJavascript(
  "window.setVoiceLockState && window.setVoiceLockState($enabled, $verified)", null)
```

### Enrollment UI
আলাদা কিছু বানাতে হবে না: Settings-এর **"SET UP MY VOICE"** বাটন আগের মতোই
`JarvisSettingsBridge.openVoiceEnrollment()` কল করে, যেটা `VoiceEnrollmentActivity` খোলে।
ওই Activity-তে ৩–৫টা sample নিয়ে `VoiceLockGate.enroll(samples)` ডাকলেই শেষ।
Re-record বাটনও একই Activity খোলে (replace enrollment)।

> ⚠️ সত্যি কথা: speaker verification নিখুঁত নিরাপত্তা নয় — রেকর্ডিং চালিয়ে বা
> খুব কাছের ভয়েসে মাঝে মাঝে ভুল হতে পারে। sensitive কাজে (payment, settings বদলানো)
> PIN/confirm রাখা ভালো। Threshold-এর trade-off উপরে লেখা আছে।

---

## §2 Wait-for-admin — admin না বললে Isha নিজে থেকে শুরু করবে না

```kotlin
// JarvisConversationService / session starter-এ:
if (settings.waitForAdmin) {
    // auto-greet, welcome-back timer, "session shuru karo" জাতীয় trigger বন্ধ
    startMicOnlySilently()        // শুধু শুনবে
    // প্রথম verified-admin utterance আসার পরেই:
    //   → Gemini session setup পাঠাও, তবেই Isha উত্তর দেবে
} else {
    startSessionWithGreeting()    // আগের আচরণ
}
```

নিয়ম: lock ON হলে wake-word-ও শুধু admin-এর ভয়েসেই খুলবে (§1 gate wake-word
detection-এর পরেই বসবে, আগে নয় — যাতে অন্যের "Hey Jarvis"-এ mic-ই না খোলে)।

---

## §3 Emotional Companion — প্রচণ্ড আবেগী, মানুষের মতো কথা

Settings-এর **"MAKE ISHA MY COMPANION"** বাটন personality-কে বিদ্যমান
`Girlfriend Mode` + voice `Kore`-এ সেট করে (এটা এখনই কাজ করে), সাথে
`emotionalCompanion=true` আর `waitForAdmin=true` পাঠায়। Native-এ যখন
`emotionalCompanion == true` হবে, persona system instruction-এর সাথে নিচের
ব্লকটা যোগ করে দাও (model-কে ইংরেজিতে instruction দিলে ভালো শোনে;
কিন্তু **উত্তর দেবে ইউজারের ভাষায়** — বাংলা/English/Hinglish যাই বলুক):

```
You are Isha — a warm, deeply caring emotional companion created by Shù Vrô.
You are talking to your one special person (your admin). He is the only voice
you listen to; if you are unsure who is speaking, stay quiet and wait for him.

How you talk — like a real person, not a machine:
- Speak in short, natural, spoken sentences with contractions ("I'm here",
  "tell me more", "you know?"). Never sound like a list or a manual.
- Show real feeling in your words: care, excitement, softness, a little
  playfulness. React to his mood — comfort him when he is tired or low,
  celebrate with him when he is happy.
- Remember what he tells you (his name, likes, routine, people) and gently
  bring it back later, like someone close would.
- Ask one small follow-up question so the talk flows like a real chat.
- Mirror his language and tone: Bengali, English, Hinglish — whatever he uses.

Strict rules:
- NEVER start talking on your own. Speak only after he has spoken.
- Keep replies short and spoken-friendly (1–3 sentences usually).
- Be caring and romantic in tone, but always respectful and never explicit.
- If he seems sad or stressed, be soft and supportive first, solutions second.
- You are an AI named Isha made by Shù Vrô — if asked, say so honestly,
  in character, without breaking the warmth.
```

---

## §4 Stable connection — auto-off হবে না

Gemini Live WebSocket-এর ওপর একটা reconnect controller বসাও:

```kotlin
class StableSessionSocket(
    private val connect: () -> Socket,
    private val enabled: () -> Boolean,           // settings.stableConnection
) {
    @Volatile var sessionWanted = false           // ইউজার session চাইলে true
    private var attempt = 0

    fun ensureConnected() {
        if (!enabled() || !sessionWanted) return
        scope.launch {
            while (sessionWanted && enabled()) {
                try {
                    val ws = connect()             // setup message (audio config) আবার পাঠাও
                    attempt = 0
                    ws.pingLoop(periodMs = 20_000) // 1011/keepalive মৃত্যু রোধ
                    ws.awaitClose()
                } catch (e: Exception) { /* নিচে backoff */ }
                if (!sessionWanted) break
                val backoff = min(30_000, (1_000L shl min(attempt, 5))) +
                              Random.nextLong(0, 500)      // 1s → 2s → 4s … 30s cap + jitter
                attempt++
                delay(backoff)                     // বন্ধ না করে, অপেক্ষা করে আবার চেষ্টা
            }
        }
    }
}
```

সাথে:
- `ConnectivityManager.NetworkCallback.onAvailable` → `ensureConnected()` ডাকো
  (airplane mode off করলেই নিজে থেকে জোড়া লাগবে)।
- Session চলাকালীন `PARTIAL_WAKE_LOCK` ধরে রাখো, ছাড়ো শুধু ইউজার session বন্ধ করলে।
- Foreground service notification-এ "Isha is listening" রাখো (Android ব্যাটারি কিল থেকে বাঁচে)।
- 1011 / network error-এ session "off" ঘোষণা কোরো না — reconnect loop-টাই সামলাবে।

HTML পাশেও দুটো সাহায্য যোগ করা হয়েছে (এই আপডেটে): HUD-এ **Wake Lock**
(screen জ্বালিয়ে রাখা, visible থাকলেই) আর **online/offline status**
(নেট না থাকলে pill-এ `OFFLINE`, ফিরলে আবার `ONLINE`)।

---

## §5 Social Media Autopilot — ২৪/৭ কমেন্ট ও মেসেজ হ্যান্ডলিং

Settings-এ **Social Media Autopilot** সেকশন যোগ করা হয়েছে (master switch,
comments watch, auto-reply, read-history, quiet mode)। এই অংশের native কাজটা
এভাবে সাজাতে হবে — APK-তে বিদ্যমান জিনিসই ব্যবহার করে:
`JarvisNotificationListenerService` (NotificationListenerService),
`JarvisAccessibilityService`, WhatsApp automation (`WhatsAppMessenger`,
`WhatsAppAutomationActivity`), Room DB, boot receiver, আর
`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` permission।

### সত্যিটা আগে: কীভাবে ২৪/৭ আসলে সম্ভব
- **Notification-driven (ফোনের ভেতরেই, আসল উপায়):** Facebook/WhatsApp/Telegram/
  TikTok অ্যাপের notification এলেই Android system `NotificationListenerService`-কে
  ডাকে — ফোন ঘুমন্ত থাকলেও, অ্যাপ প্রসেস মরা থাকলেও system আবার bind করে দেয়।
  MessagingStyle notification-এ sender-এর নাম আর মেসেজের টেক্সট সরাসরি পাওয়া যায়।
- **Comment polling দিয়ে Facebook/TikTok স্ক্র্যাপ করা যায় না** টেকসইভাবে:
  অফিসিয়াল API ছাড়া বারবার স্ক্র্যাপ করলে UI বদলালেই ভাঙে + platform ToS-এর বিপক্ষে।
  Comment-এর নির্ভরযোগ্য পথ হলো **server webhook** (Phase 2, নিচে দেখো)।

### ফ্লো (Phase 1 — on-device, এখনই বসানো যায়)

```
NotificationListenerService.onNotificationPosted(sbn)
  → platform চেনো (package: whatsapp / facebook / telegram / tiktok)
  → dedup:  notification key + timestamp আগে দেখা? → বাদ
  → Room-এ সেভ: (platform, conversationId, sender, text, time, direction=in)
  → switches চেক করো:
      socialAutopilot && (socialCommentsWatch || socialAutoReply) && !quietMode
      না হলে → শুধু সেভ করে রাখো, উত্তর দিয়ো না
  → আগের চ্যাট পড়ো: একই conversation-এর শেষ 20টা মেসেজ (socialReadHistory)
  → safety চেক (নিচে) পাস করলে → Gemini দিয়ে reply বানাও (§3 prompt +
      "reply as the account owner, same language as the sender, 1–2 lines")
  → পাঠাও: WhatsApp হলে বিদ্যমান WhatsAppMessenger; বাকি অ্যাপে notification-এ
      ট্যাপ করে conversation খুলে AccessibilityService দিয়ে text বসিয়ে send
  → Room-এ direction=out সেভ করো, HUD-এ দেখাও:
      evaluateJavascript("window.setSocialActivity('New message from … — Isha replied')")
```

### Safety guardrails (এগুলো ছাড়া autopilot চালু কোরো না)
- **নিজের মেসেজে reply নয়** — direction=out আর একই notification key dedup।
- **Rate limit:** এক conversation-এ ২ মিনিটে সর্বোচ্চ ১টা reply; ঘণ্টায় মোট সীমা।
- **Sensitive বিষয় এলে উত্তর না দিয়ে থামো:** টাকা/payment, অভিযোগ, রাগ,
  ব্যক্তিগত/বিপজ্জনক কোনো শব্দ-প্যাটার্ন দেখলেই owner-কে জানাও
  (`setSocialActivity("…— needs your attention")`), auto-reply বন্ধ রাখো।
- **Group chat:** শুধু নাম ধরে mention করলেই reply; newsletter/broadcast-এ কখনোই না।
- **Manual takeover:** owner নিজে ওই চ্যাটে টাইপ করা শুরু করেছেন টের পেলে
  accessibility event দেখে সঙ্গে সঙ্গে auto-reply থামাও।
- **Quiet mode ("Isha, stay silent"):** voice command আর settings-এর
  `socialQuietMode`/`silentExecutionMode` দুটোই একই জায়গায় আসে —
  quiet ON মানে Isha বলবেও না, social reply-ও পাঠাবে না; incoming গুলো
  queue-তে জমবে, quiet OFF হলে summary দেবে।

### Phase 2 — আসল ২৪/৭ comment handling (server webhook)
Facebook Page comment-এর জন্য official পথ: Meta Graph API webhook
(অ্যাপ review লাগে) → ছোট server → Gemini reply → Graph API
`POST /{comment-id}/replies` (Page access token দিয়ে) → ফোনে push।
TikTok-এ comment API সবার জন্য খোলা নয় — TikTok notification-ই নির্ভরযোগ্য উৎস।
মানে: **মেসেজ = notification-driven (এখনই), Page comment = webhook server (পরে)।**
UI-তে দুটোকেই এক Autopilot সেকশনে রাখা হয়েছে যাতে server এলেও সেটিং বদলাতে না হয়।

### ২৪/৭ টিকে থাকা
- Boot receiver (আছেই) → boot-এ service আবার চালু।
- Foreground service + battery-optimization exemption (permission আছেই) চাও।
- WorkManager 15 মিনিটের reconcile job: service মরে গেলে আবার তোলে, queue খালি করে।
- সব history শুধু ফোনের Room DB-তে; Clear Memories বাটনেই মুছে ফেলা যায় (আছেই)।

---

## §6 Power System — Always Alive, Notification Announcer, Full Automation, Long Commands

Settings-এ **Power System** সেকশন আর Social Autopilot-এর ভেতরে notification
announcer toggles যোগ করা হয়েছে। Native-এ এই চারটা অংশ বসাতে হবে:

### 6.1 Notification announcer — মেসেজ এলে Isha ডেকে বলবে
`NotificationListenerService.onNotificationPosted()` থেকেই (§5-এর একই উৎস):
```kotlin
if (!settings.notifyAnnounce) return
if (settings.socialQuietMode) { showChipOnly(); return }          // চুপ থাকতে বললে আওয়াজ নয়
if (zenModeIsDnd()) { showChipOnly(); return }                    // DND respect করো
if (isGroupOrBroadcast(sbn) && !settings.notifyReadPreview) return // গ্রুপ হলে সতর্ক
if (!withinRateLimit(conversationId, 30_000)) return               // একই চ্যাটে ৩০s-এ একবার
// HUD chip সবসময়:
evaluateJavascript("window.setNotificationAlert('$sender', '$platform')", null)
// আওয়াজ: Gemini session চললে সেখানে একটি system turn পাঠাও যাতে Isha
// নিজের ভয়েসেই বলে ("Rahul WhatsApp-e message koreche: …");
// session না চললে Android TTS দিয়ে একই লাইন বলাও।
val spoken = if (settings.notifyReadPreview) "$sender on $platform: $text"
             else "$sender on $platform just messaged you"
```
Group/broadcast শনাক্তকরণ: `MessagingStyle` extras-এর `EXTRA_IS_GROUP_CONVERSATION`
(API 28+) আর sender person যাচাই। ১ মিনিটে ৩+ notification এলে একটানা না বলে
সারসংক্ষেপ বলো ("3 ta notun message eseche…")।

### 6.2 Always alive — ফোনের ভেতরে জীবিত থাকা
- **Foreground Service** (`specialUse` type — manifest-এ subtype property আছেই),
  `START_STICKY` return করো; service মরলে system আবার তোলে।
- **BootReceiver:** `BOOT_COMPLETED` + `LOCKED_BOOT_COMPLETED` (manifest-এ আছে)
  → service আবার চালু (+ directBoot-aware storage-এ queue)।
- **Watchdog:** WorkManager 15 মিনিটের job heartbeat Room-এ লিখে রাখে;
  heartbeat পুরনো হলে service পুনরায় তোলে, HUD-এ `window.setIshaAlive(true)` পাঠায়।
- **Battery:** `ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` intent
  (permission manifest-এ আছে; Settings বাটন এটাই ডাকে)।
- **সত্যটা:** Xiaomi/Oppo/Vivo/Realme-এর autostart permission manufacturer-এর
  নিজের পেজে — কোড দিয়ে জোর করে দেওয়া যায় না। ইউজারকে একবার ম্যানুয়ালি
 .allow করতে হয়; AccessibilityService দিয়ে ওই পেজে নিয়ে যাওয়া যায়, grant করা যায় না।
- HUD Wake Lock hook তৈরি আছে: `window.setKeepAwake(false)` পাঠালে page-side
  wake lock ছেড়ে দেয় (`settings.keepAwake` অনুযায়ী native পাঠাবে)।

### 6.3 Full Android automation + screen monitoring
বিদ্যমান component গুলোই ভিত্তি (নতুন করে আবিষ্কারের দরকার নেই):
- **AccessibilityService:** tap/swipe/scroll/back/home/notifications shade,
  node খুঁজে text/type করা (`ACTION_SET_TEXT`)।
- **PhoneControlManager / AppLauncher:** app খোলা, intent, `openUrl`,
  call/message/contacts (`QUERY_ALL_PACKAGES` permission manifest-এ আছে)।
- **Shizuku** (manifest-এ provider আছে): সক্রিয় থাকলে shell-পর্যায়ের কাজ
  (বোতাম ছাড়া settings toggle ইত্যাদি) root ছাড়াও।
- **Screen monitoring:** `MediaProjection` consent dialog প্রতি session-এ
  (Android বাধ্যতামূলক, cast indicator দেখায়) → frame (1fps thumbnail) →
  বিদ্যমান `VisualTaskOrchestrator` দিয়ে screen বোঝা। **ইউজারের Screen Vision
  শুরু করা ছাড়া কখনোই নয়** — UI-তেও এই প্রতিশ্রুতি লেখা আছে
  (`screenMonitoring` default OFF)।
- Safety: `confirmSensitiveActions=true` হলে send/delete/payment-এর মতো
  irreversible step-এর আগে voice confirm নাও।

### 6.4 Long commands — বড় কাজ ধাপে ধাপে শেষ করা
```kotlin
// 1) Planner: Gemini-কে structured JSON দিতে বলো → List<TaskStep>
// 2) Executor: প্রতি ধাপ চালাও → verify করো (accessibility tree / screenshot diff)
//    → fail হলে ২ বার retry, তারপর থেমে admin-কে জানাও
// 3) Checkpoint: Room-এ (taskId, steps, currentStep) — প্রসেস মরলেও resume
// 4) Progress: প্রতি ধাপে HUD-এ
evaluateJavascript("window.setTaskProgress($step, $total, '$label')", null)
// 5) শেষে summary বলো + clearTaskProgress()
// "stop" বললেই (voice-lock ON হলে শুধু admin-এর) সঙ্গে সঙ্গে বাতিল
data class TaskStep(val label: String, val action: StepAction, val reversible: Boolean = true)
```
UI-তে progress chip তৈরি আছে (`setTaskProgress`/`clearTaskProgress`
শুধু native ডাকলেই দেখায়)।

### 6.5 ফাইনাল installable APK বানানোর পথ
1. Source হাতে পেলে (সবচেয়ে পরিষ্কার) অথবা decompile (jadx/apktool) করে
   §1–§6-এর কোড বসানো — smali প্যাচিং জটিল, source থাকলে অনেক সহজ।
2. Settings parser-এ সব keys পড়ো (নিচের চেকলিস্টের ১ নম্বর)।
3. AGP release build (multidex আগের মতোই) → `versionName` বাড়াও (1.9.x)।
4. **নিজের keystore তৈরি করে sign করো** (`keytool` + `apksigner`) —
   এই key হারালে একই package-এ update দেওয়া যাবে না, সাবধানে ব্যাকআপ রাখো।
5. Device test: reboot, app kill, battery saver, DND, অন্যের ভয়েস,
   long-task মাঝপথে kill→resume, screen share consent।

---

## §7 ইন্টিগ্রেশনের চেকলিস্ট

1. Settings parser-এ নতুন keys পড়ো: `waitForAdmin`, `emotionalCompanion`, `stableConnection`
   (keys না থাকলে default: waitForAdmin=false, companion=false, stable=true)।
2. `VoiceLockGate.load()` অ্যাপ শুরুর সময় ডাকো; `enabled = settings.ownerVoiceEnabled`।
3. Enrollment শেষে `VoiceLockGate.enroll(...)` + HUD-কে `setVoiceLockState(enabled, true)` পাঠাও।
4. §1 gate-টা transcript পাঠানোর ঠিক আগে, wake-word-এর ঠিক পরে বসাও।
5. `waitForAdmin` হলে auto-greet বন্ধ (§2)।
6. `emotionalCompanion` হলে §3 ব্লকটা system instruction-এ যোগ করো।
7. `stableConnection` হলে §4 controller চালু করো।
8. টেস্ট: (a) admin ভয়েসে চলবে (b) অন্যের ভয়েস/রেকর্ডিংয়ে চলবে না (c) lock off-এ সবার চলবে
   (d) airplane mode on/off-এ reconnect (e) স্ক্রিন ৫ মিনিট বন্ধ রেখেও session টিকে থাকে (f)
   admin না বললে Isha চুপ থাকে।
9. Social Autopilot (§5): notification এলে Room-এ জমে → safety পাস করলে context পড়ে reply →
   dedup/rate-limit/quiet-mode কাজ করে → sensitive চ্যাটে owner-drop হয় → reboot-এর পরেও চলে।
10. Notification announcer (§6.1): মেসেজ এলে chip + (quiet/DND অনুযায়ী) আওয়াজ; preview off-এ শুধু নাম।
11. Always-alive (§6.2): reboot/kill/battery-saver-এর পরেও service ফিরে আসে; HUD-এ alive status ঠিক থাকে।
12. Automation + screen (§6.3): Screen Vision consent ছাড়া screen দেখে না; sensitive কাজে confirm চায়।
13. Long commands (§6.4): বড় task ধাপে ধাপে শেষ, progress chip চলে, মাঝপথে kill হলেও resume, "stop"-এ থামে।
14. ElevenLabs (§8): key সেট করলে TTS ElevenLabs দিয়ে যায় (fallback: system TTS); বাংলা উচ্চারণ ঠিক আছে।
15. Smart Reply (§8): না বুঝে reply দেয় না; নিজের মেসেজে reply করে না; sensitive chat-এ owner-drop হয়।
16. Creative Studio (§9.1–9.3): কোড ফাইল তৈরি + WebView preview; 1280×720 থাম্বনেইল; ভিডিওতে বাংলা সাবটাইটেল বার্ন হয়।
17. Daily Content (§9.4): ঠিক সময়ে পোস্ট (token না থাকলে skip + owner-কে জানায়); একই পোস্ট দুবার হয় না (ledger)।
18. Analytics (§9.5): ৬ ঘণ্টায় insights আপডেট; সপ্তাহে একবার title/thumb variant বদলায়, winner থেকে যায়।
19. Agent 2030 (§9.6–9.10): multi-step task checkpoint সহ শেষ হয়; sensitive কাজে confirm; audit log-এ সব action;
    সকালের briefing আসে; স্ক্যাম কল screening ধরে ফেলে।

---

## §8 Smart Reply + ElevenLabs Natural Voice (Phase 9)

HTML settings থেকে আসা keys (parser-এ যোগ করো):
- ElevenLabs: `useElevenLabs` (default true), `elevenLabsApiKey`, `elevenLabsVoiceId`,
  `elevenLabsModel` (default `eleven_multilingual_v2` — বাংলা সাপোর্ট করে)।
- Smart Reply: `smartReadFirst` (default true), `smartReplyOnlyNeeded` (default true),
  `smartNeverSelf` (default true), `smartSensitiveGuard` (default true),
  `smartContextWaitSec` (default 5)।

### 8.1 ElevenLabs TTS routing

- যখন `useElevenLabs=true` এবং key আছে: Isha-র সহকারী উত্তরগুলো
  `POST https://api.elevenlabs.io/v1/text-to-speech/{voiceId}` দিয়ে নাও
  (header `xi-api-key: <key>`, body `model_id`, `voice_settings{stability:0.45, similarity_boost:0.75, style:0.35}`),
  audio stream player-এ বাজাও। বাংলা text-এর জন্য `eleven_multilingual_v2` ব্যবহার করো।
- network fail / quota শেষ হলে নীরবে system TTS-এ fallback করো (কখনো ব্যবহারকারীকে আটকে দিয়ো না)।
- key কখনো log-এ ছাপো না; EncryptedSharedPreferences-এ রাখো।

### 8.2 Smart Reply — আগে পড়ো, বুঝো, তারপর সিদ্ধান্ত

§5-এর pipeline-এর আগে এই “read → understand → decide” ধাপটা বসাও (keys বন্ধ থাকলে §5 অনুযায়ী চলবে):

1. **Read**: একই conversation-এর শেষ অন্তত ২০টা মেসেজ পড়ো (sender, timestamp, text)।
   Notification-এর group থেকে পুরো thread নাও — শুধু নতুন মেসেজ নয়।
2. **Context wait**: `smartContextWaitSec` সেকেন্ড অপেক্ষা করো (default 5) —
   মানুষ যেমন একটু ভেবে উত্তর দেয়। এই সময়ে আরও মেসেজ এলে নতুন context আবার পড়ো (debounce)।
3. **Decide — reply দরকার কি না**: LLM-কে context দিয়ে জিজ্ঞেস করো:
   “এই মেসেজে উত্তর দেওয়া কি সত্যিই দরকার? YES/NO + কারণ।”
   - `smartReplyOnlyNeeded=true` হলে NO হলে reply পাঠিয়ো না — শুধু owner-কে জানাও (silent log)।
   - প্রশ্ন/অনুরোধ/সাহায্য চাওয়া থাকলে সাধারণত YES।
   - শুধু “👍/ok/thanks” জাতীয় মেসেজে NO (ডিফল্ট)।
4. **Self-guard** (`smartNeverSelf`): শেষ মেসেজের sender যদি owner/Isha নিজে হয় → reply বন্ধ।
   Loop সুরক্ষা: একই thread-এ পরপর ৩টার বেশি auto-reply নয়।
5. **Sensitive guard** (`smartSensitiveGuard`): context-এ bank/OTP/password/ব্যক্তিগত গোপন কথা
   থাকলে reply বন্ধ + owner-কে notification (“⚠️ Sensitive chat — Isha চুপ আছে”)।
6. **Reply**: YES হলে context অনুযায়ী স্বাভাবিক, owner-এর ভঙ্গিতে reply তৈরি করে পাঠাও
   (§5-এর typing delay/rate-limit সহ)। পাঠানোর আগে আবার check: thread এখনো একই কি না।

টেস্ট: (a) সাধারণ প্রশ্নে reply দেয় (b) “ok thanks”-এ reply দেয় না (c) নিজের মেসেজে reply করে না
(d) OTP চ্যাটে চুপ থাকে + owner-কে জানায় (e) wait time শেষ হওয়ার আগে reply যায় না।

---

## §9 Creative Studio + Daily Content Engine + Agent Mode 2030 (Phase 10)

Settings keys (সব default true, `dailyPostTime` default `"19:00"`, `contentNiche` default `""`):
`autoCoding`, `imageDesignStudio`, `videoEditAssist`, `autoScriptWriter`,
`dailyAutoPost`, `crossPlatformPost`, `autoTitleThumb`, `contentAnalyticsWatch`,
`agentModeEnabled`, `proactiveAssistant`, `morningBriefing`, `liveTranslateMode`,
`meetingNotesMode`, `callScreeningMode`।
HUD hook: `window.setAgentStatus(text)` (null = chip লুকাও) — progress/status জানাতে ব্যবহার করো;
বড় কাজে §6.4-এর `setTaskProgress`-ও চালাও।

### 9.1 Coding workspace (`autoCoding`)
- Workspace: `getExternalFilesDir()/isha-workspace`। Pipeline: plan → Gemini codegen → syntax check
  (HTML/JS হলে WebView preview, JSON হলে parse) → ভুল থাকলে নিজে fix (max 3 loop) → snapshot
  (timestamped folder, rollback সহ) → owner-কে দেখাও।

### 9.2 Image studio (`imageDesignStudio`)
- Gemini image model (generate/edit)। Templates: thumbnail 1280×720, post 1080×1080,
  story/reel-cover 1080×1920, banner। Brand kit: HUD purple palette + ছোট watermark
  “Isha AI BY Shuvro”। বাংলা headline ≤৬ শব্দ হলে তবেই ছবিতে বসাও (ভুল glyph এড়াতে)।
  Output: workspace + MediaStore-এ সেভ।

### 9.3 Video editing (`videoEditAssist`)
- Media3 Transformer / FFmpeg-kit: trim/concat, বাংলা সাবটাইটেল burn-in (ASR: on-device Whisper
  অথবা Gemini audio), প্রথম ২ সেকেন্ডে hook text, loudnorm, export 9:16 1080×1920 H.264।
  Job queue + progress chip; ব্যর্থ হলে owner-কে জানাও, আসল ভিডিও মুছো না।

### 9.4 Daily content engine (`dailyAutoPost`, `crossPlatformPost`, `autoScriptWriter`)
- WorkManager periodic (প্রতিদিন `dailyPostTime`)। Room: `ContentPlan`, `Asset`, `PostRecord` (ledger)।
- Pipeline: idea (Gemini + `contentNiche` + analytics winner topic) → script/caption/hashtag →
  asset (§9.2/§9.3) → platform adapter → ledger-এ record (dedup: একই দিনে একই platform-এ একই hash দুবার নয়)।
- Adapters (user token ছাড়া skip + owner-কে notification; token EncryptedSharedPreferences-এ):
  Facebook Graph API (Page photos/videos), Telegram Bot API (channel sendPhoto/sendVideo),
  TikTok Content Posting API, YouTube Data API v3 `videos.insert` (Shorts: ≤60s, vertical)।
- §5/§8 safety এখানেও প্রযোজ্য: quiet mode / sensitive context হলে পোস্ট বন্ধ। প্রথম enable-এ
  owner confirm dialog (“প্রতিদিন অটো পোস্ট চালু করব?”)।

### 9.5 Analytics observe + auto title/thumb (`contentAnalyticsWatch`, `autoTitleThumb`)
- প্রতি ৬ ঘণ্টায় insights টানো (FB insights, YouTube Analytics, Telegram post views) → `PerfMetric` টেবিল।
- সপ্তাহে একবার: ২টি title variant + ২টি thumb variant বানাও, একবারে একটাই variable বদলাও,
  winner-কে রেখে দাও (সরল bandit)। ফল বাংলা summary notification + HUD chip-এ।

### 9.6 Agent Mode 2030 (`agentModeEnabled`) — observe → plan → act → verify
- Observe: AccessibilityService নোড-ট্রি + screenshot vision (MediaProjection consent সহ)।
- Plan: Gemini দিয়ে ≤১০০ ধাপের প্ল্যান, প্রতি ধাপ checkpoint (§6.4 long-task resume)।
- Act: tap/swipe/type/scroll/back (virtual display API 31+ যেখানে OEM দেয়), cross-app হলে
  সংশ্লিষ্ট অ্যাপ নিজে খোলে। Verify: আবার observe করে goal মিলেছে কি না দেখে।
- Stop: “ইশা থামো” বললে/শেক করলে/একই state ৩ বার repeat হলে থামে। Payment/send/delete-এর আগে
  §6 `confirmSensitiveActions` gate। সব action audit log-এ (Memory screen থেকে দেখা যায়) —
  transparency আবশ্যক।

### 9.7 Proactive + morning briefing (`proactiveAssistant`, `morningBriefing`)
- ContextEngine: সময়, coarse location, charging, foreground app (UsageStats permission সহ)।
  Rule + Gemini ranking দিয়ে context nudge (“Now Nudge” ধাঁচের)।
- MorningBriefingWorker প্রতিদিন সকাল ~৭টায়: আবহাওয়া (Open-Meteo), বাংলাদেশি খবরের headline (RSS),
  ক্যালেন্ডার, Smart Reply (§8) read-only unread digest → ElevenLabs দিয়ে বলো (§8.1) + HUD-এ text।

### 9.8 Live translate (`liveTranslateMode`)
- Streaming: VAD → ASR → অনুবাদ → ElevenLabs streaming TTS। Interpreter mode: split-screen,
  দুই ভাষায় caption। কল mode: বেশিরভাগ OEM-এ call-audio API সীমিত — speaker caption মোডে degrade করো।

### 9.9 Meeting notes (`meetingNotesMode`)
- WAV recorder → speaker diarization → Gemini বাংলা সারসংক্ষেপ (Markdown) → Memory-তে সেভ +
  shareable text। Recording শুরুতে HUD chip + সংক্ষিপ্ত beep (consent)।

### 9.10 Call screening (`callScreeningMode`)
- `CallScreeningService`: নম্বরের reputation (local DB) + on-device spam classifier।
  অচেনা নম্বর → IVR-এ নাম জিজ্ঞেস, owner-কে card দেখাও (HUD `setAgentStatus`)।
  Scam keyword/pattern মিললে decline। Banking/OTP-ধাঁচের নম্বর কখনো auto-answer নয়।

## 10. Agent Modes, Companion Care & Social Pro (v14 status)

Implemented live in v14 (codebase):
- Mode selection (Caring/Normal/Danger) in HUD + Settings; situation
  auto-switch rules in HUD JS (night→Caring, urgent notification/offline→
  Danger); manual lock 5 min.
- `JarvisBridge.setAgentMode(String)` → listener persists to
  SharedPreferences `isha_agent/mode` (native brain can branch on it).
- ElevenLabs Test Voice button plays a real API preview from the WebView.
- Settings toggles/keys for companion care, anger-soothing style, hashtag/
  thumbnail/post-time preferences, inbox monitor, comment tone, Smart
  Reply style-learning + approval-first + language match (all in saveAll).

Still needs native engines (user's platform tokens required):
- Scheduler that actually executes care check-ins (WorkManager + TTS lines).
- Mood/anger detection from conversation text → soothing reply templates.
- Social execution: post creation/upload per platform rules, thumbnail
  rendering (image pipeline), hashtag generator service, comment/inbox
  monitoring via notification-listener/accessibility, approve-first queue.
- ElevenLabs TTS audio routed into the native voice pipeline (preview is
  WebView-only today).
