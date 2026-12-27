# Isha AI — ফাইনাল আউটপুট

**Isha AI BY Shù Vrô** — অ্যাপের সব দেখা যাওয়া UI এখন ইশা (Isha) নামে, প্রিমিয়াম লুকে,
আর সাথে Support Center। আপডেট করা ফাইলগুলো **`IshaAI-Final-UI.zip`**-এও দেওয়া আছে
(ভেতরে `assets/` ফোল্ডারসহ, সরাসরি ব্যবহারের জন্য)।

## V2 আপডেট — Admin Voice Lock, Companion, Liquid Glass

- **Admin Voice Lock সেটআপ** (Settings → *Admin Voice Lock*): ৩ ধাপের সহজ সেটআপ —
  "SET UP MY VOICE" চাপলে আগের native enrollment screen-ই খোলে, তারপর
  "Enforce owner voice biometrics" চালু করলে শুধু admin-এর ভয়েসই Isha-কে চালাবে,
  অন্য কারো ভয়েস ignore হবে। Status chip-এ অবস্থা দেখায়: `NOT SET UP` /
  `VOICE ENROLLED` / `ADMIN LOCK ON` / `LOCK ON — SETUP PENDING`।
- **Wait for my voice first**: admin না বললে Isha নিজে থেকে conversation শুরু করবে না।
- **Emotional Companion**: "MAKE ISHA MY COMPANION" এক ট্যাপে personality
  (Girlfriend Mode) + voice (Kore) সেট হয়ে যায়, wait-for-admin আর companion mode চালু হয় —
  উষ্ণ, আবেগী, মানুষের মতো কথা বলার persona। Native system prompt-এর রেডি ব্লক
  `NATIVE-PATCH.md` §3-তে দেওয়া আছে (rebuild-এর সময় বসাতে হবে)।
- **Stable connection**: Settings-এ "Stable connection mode" (default ON) +
  HUD-এ offline/online status আর best-effort Wake Lock (visible থাকলেই screen জ্বালিয়ে রাখে)।
  Socket auto-reconnect-এর Kotlin controller `NATIVE-PATCH.md` §4-তে।
- **Liquid Glass UI**: HUD, Settings, Orb, Gallery — সব জায়গায় frosted glass
  (blur+saturate, specular highlight, gradient border, ভাসমান রঙের blob)।

> ⚠️ সত্যটা পরিষ্কার করে বলা: enrollment screen ও speaker মডেল আগের APK-তেই ছিল;
> এই আপডেটে সেটআপ UI, toggles, preset, status আর HUD hook (`setVoiceLockState`)
> তৈরি করা হয়েছে। আসল ভয়েস-যাচাই gate, no-auto-start আর reconnect loop compiled
> dex-এর ভেতরে থাকে — সেগুলোর **রেডি Kotlin ইমপ্লিমেন্টেশন `NATIVE-PATCH.md`-এ**
> দেওয়া আছে, source rebuild-এর সময় হুবহু বসানো যাবে। নতুন settings keys
> (`waitForAdmin`, `emotionalCompanion`, `stableConnection`) এখন save হয়;
> বর্তমান dex সেগুলো না পড়লে সেগুলো ওই rebuild পর্যন্ত অপেক্ষা করবে।

## V3 আপডেট — সব বাগ ফিক্স + Social Media Autopilot + ক্লিন বিল্ড

**পূর্ণ অডিটের পর বাগ ফিক্স (এই রাউন্ডে):**
1. HUD-এ মৃত রেফারেন্স (`#settings-trigger-btn` element ছিলই না) সরানো হয়েছে।
2. Settings-এর ছোট লেখার contrast 3.57:1 → 6.59:1; zoom-lock খুলে দেওয়া হয়েছে
   (content পেজে pinch-zoom এখন কাজ করে), toggle switch-এ keyboard focus ring যোগ হয়েছে।
3. API-key input-এ autocomplete/autocapitalize বন্ধ (paste করা key ভাঙত না)।
4. খালি API key নিয়ে save করলে এখন সতর্কবার্তা দেখায় — নীরব fail নয়।
5. Granted permission badge tab-order থেকে বাদ (আগে ক্লিকযোগ্য মনে হতো)।
6. HUD-এ `setConnectionStatus` আর idle state এখন `ADMIN LOCK`/`OFFLINE` status
   overwrite করে না; hidden অবস্থায় clock timer ঘুমায়।
7. সব বাটনে explicit `type="button"`, সব পেজে `theme-color` meta, mic unmute-এর
   gradient liquid-glass-এর সাথে মিলিয়ে দেওয়া।

**Social Media Autopilot (Settings-এ নতুন সেকশন):** master switch,
comments/mentions watch, message auto-reply, reply-এর আগে আগের চ্যাট পড়া,
আর **Quiet mode — "Isha, stay silent"** (চালু করলেই Isha চুপ, কিছুই পাঠাবে না;
native `silentExecutionMode`-এর সাথে sync করা)। Platform rows: WhatsApp,
Facebook, Telegram, TikTok। HUD-এ `setSocialActivity(text)` hook যোগ করা হয়েছে —
native নতুন comment/message জানালে ৬ সেকেন্ডের glass chip দেখাবে।

> ⚠️ বাস্তবতা: ২৪/৭ নজরদারির আসল ইঞ্জিন (notification listener → Room history →
> context পড়ে reply → send) native Kotlin-এ বসাতে হয়। বিদ্যমান APK-তেই
> `JarvisNotificationListenerService`, WhatsApp automation আর Room আছে —
> **রেডি আর্কিটেকচার + safety guardrail + Kotlin ফ্লো `NATIVE-PATCH.md` §5-এ** দেওয়া।
> Facebook/TikTok comment-এর নির্ভরযোগ্য পথ notification নয়, official webhook
> server (Phase 2) — ফোন একা সেটা করতে পারে না, ভুল আশা দেওয়া ঠিক নয়।

**ক্লিন বিল্ড:** `python3 build_clean_package.py` চালালে package-টা শূন্য থেকে
পরিষ্কারভাবে তৈরি হয় — আগের অডিট (duplicate ID, missing element, ভাঙা local ref)
+ সব inline script `node --check` (node থাকলে) পাস করা বাধ্যতামূলক, তারপর
deterministic zip + ভেতরে `MANIFEST.json` (প্রতি ফাইলের SHA-256) আর রুটে
`SHA256SUMS.txt` তৈরি হয়। কোনো চেক fail করলে build বন্ধ হয়ে যায় —
অর্থাৎ zip-টা মানেই verified ক্লিন প্যাকেজ।

## ব্র্যান্ডিং — কোথায় কোথায় "Isha AI BY Shù Vrô"

| জায়গা | কী আছে |
|---|---|
| HUD (মেইন স্ক্রিন) হেডার | **ISHA AI** / **BY SHÙ VRÔ** (gold gradient), নিচে credit line: `Isha AI BY Shù Vrô` |
| HUD স্ট্যাটাস | `ISHA ONLINE • TAP TO SPEAK`, `ISHA SPEAKING...` |
| Settings হিরো কার্ড | ISHA AI — BY SHÙ VRÔ, pulsing orb logo |
| Settings ক্রিয়েটর কার্ড | Creator: **Shù Vrô**, ব্যাজ: `Isha AI BY Shù Vrô` |
| Orb পেজ | টাইটেল "Isha AI Particle Orb", standalone-এ brand pill, ডিফল্ট persona এখন **isha** |
| Avatar Gallery | "Choose Isha's Avatar — ISHA AI BY SHÙ VRÔ" |
| Ghost / toy avatars | টাইটেল "… • Isha AI" |

## Support Center

দুই জায়গায় আছে — HUD-এর হেডারে support বাটন চাপলে sheet ওপেন হয়, আর
Settings-এ আলাদা **Support Center** সেকশন:

| প্ল্যাটফর্ম | হ্যান্ডল | লিংক |
|---|---|---|
| Telegram Support Center | `@Shuvrojr07` | https://t.me/Shuvrojr07 |
| Facebook Support Center | `shuvromridha77` | https://www.facebook.com/shuvromridha77 |
| TikTok | `@shuvromridha07` | https://www.tiktok.com/@shuvromridha07 |

## প্রিমিয়াম UI আপগ্রেড

- **HUD:** rose→pink→gold gradient ব্র্যান্ড টেক্সট, glass header/dock-এ gradient border ও glow,
  mic বাটনে pink-gold gradient ring, ছোট স্ক্রিনে responsive reactor core (আগে fixed 330px-এ
  ছোট ফোনে overflow হতো), keyboard (Enter/Space) সাপোর্ট, focus ring, reduced-motion সাপোর্ট।
- **Settings:** নতুন brand hero card (pulsing orb), সব কার্ডে subtle gradient+glow,
  section icon-এ pink gradient, inputs-এ focus ring ও 16px ফন্ট (mobile zoom সমস্যা দূর),
  save/pill/toggle বাটনে rose→pink gradient, premium creator card।
- **Orb:** ডিফল্ট persona Isha; standalone preview-তে brand pill
  (native app-এ `?embedded=1` থাকলে pill দেখায় না — অ্যাপের নিজের UI-এর সাথে clash হবে না)।
- **Gallery:** premium avatar কার্ড (gradient, hover lift, selected ring), heading।
- **সব জায়গায়:** `prefers-reduced-motion` রেসপেক্ট করা হয়েছে (animation বন্ধ হয়)।

## যে বাগগুলো ঠিক করা হয়েছে

1. **HUD clock flicker** — দুটো আলাদা timer একই clock element-এ দুই format
   (`HH:MM:SS` আর `AM/PM`) লিখছিল, প্রতি সেকেন্ডে format পাল্টাত। একটাই timer রাখা হয়েছে।
2. **HUD audio level** — `audioLevel || 0.3` বলে level 0 হলে ভুল pulse হতো; NaN/negative-ও
   clamp করা হয়নি। এখন `Number.isFinite` + 0–1 clamp।
3. **Orb WebGL fail crash** — WebGL না থাকলে কোড অস্তিত্বহীন `#err` element ধরতে গিয়ে
   `Cannot read properties of null` error ফেলত। এখন সুন্দর fallback মেসেজ দেখায়।
4. **Orb Isha persona theme lock** — persona "isha" হলে theme বদলানো যেত না
   (শুধু "jarvis" অনুমতি পেত)। Signature persona গুলো এখন শুধু native explicitly
   select করলেই lock হয়; ডিফল্ট Isha theme বদলানো যায়, পুরনো "jarvis" persona-ও আগের মতোই কাজ করে।
5. **Ghost/toy avatar internet ছাড়া ভাঙা** — ১৮টা avatar-ই esm.sh CDN থেকে React লোড করত;
   internet না থাকলে error text দেখাত। এখন প্রতিটাতে built-in SVG fallback —
   internet ছাড়াও avatar দেখায়, error text নেই। BotAvatar লোড না হলেও fallback-এ পড়ে।
6. **Settings toast আগেভাগে হারিয়ে যেত** — আগের timeout cancel করা হতো না, দ্রুত পরপর
   toast এলে প্রথমটার timer দ্বিতীয়টাকে মাঝপথে লুকিয়ে দিত। এখন cancel করা হয়।
7. **Settings granted permission badge-এ ভুল ক্লিক** — ACTIVE badge-এ ক্লিক করলেও আবার
   permission request যেত। এখন granted হলে ক্লিক ignore করে।
8. **Settings select blank হয়ে যাওয়া** — native থেকে অজানা model/language এলে
   `<select>` খালি হয়ে save-এ খালি value যেত। এখন শুধু পরিচিত value সেট হয়।
9. **Settings dead buttons (browser/preview-তে)** — bridge না থাকলে paste/save/enrollment/
   memories/permissions বাটন চুপচাপ কিছু করত না। এখন paste clipboard থেকে পড়ে, বাকিগুলো
   toast দিয়ে জানায়। (অ্যাপের ভেতরে bridge থাকলে আগের মতোই কাজ করে।)
10. **Accessibility** — pill/badge/reactor/brand এখন keyboard দিয়ে চালানো যায়
    (tabindex, role, aria-pressed, Enter/Space), API-key visibility বাটনে aria state বদলায়।

## যাচাই (verification)

- JS syntax: সব ২২টা inline script `node --check` পাস (module গুলোও)।
- Runtime smoke test (jsdom): **47/47 পাস** — HUD/settings/orb/gallery-র সব ইন্টারঅ্যাকশন,
  native bridge (`JarvisBridge`, `JarvisSettingsBridge`, `JarvisAvatarPicker`) এখনো আগের মতো
  কল করা হচ্ছে কিনা, support লিংকগুলো ঠিক আছে কিনা, বাগ-ফিক্সগুলো কাজ করছে কিনা।
- Ghost/toy fallback: ১৮টা avatar-ই CDN block করে চালিয়ে দেখা — সবগুলোতে SVG fallback রেন্ডার হয়।
- V2 টেস্ট: Admin Voice Lock সেটআপ/companion preset/save payload, HUD voice-lock chip hook,
  offline↔online status, wake-lock request/release — **31/31 পাস**, আগের 47টা টেস্টও regression-ছাড়াই পাস।
  JS syntax: সব ২২টা script আবার `node --check` পাস।
- V3+V4 টেস্ট: bug-fix sweep, Social Autopilot, Power System, notification alert,
  task-progress chip (3/12 → 25% bar সহ), keep-awake gate, alive status —
  **31/31 + 27/27 পাস**; মোট runtime টেস্ট **136টা**, ghost fallback 18, syntax 22 — সব সবুজ।
- Live preview: এই সেশনে চালু সার্ভারে `/hud/index.html`, `/orb.html`,
  `/settings/settings.html`, `/overlay-toys/gallery.html` দেখা যাবে।

## একটি সীমাবদ্ধতা (সত্যি কথা)

এই প্রোজেক্টটা কম্পাইল করা APK — **দেখা যাওয়া সব UI (HTML) পুরোপুরি Isha করা হয়েছে**,
কিন্তু compiled dex-এর ভেতরে থাকা native জিনিস (যেমন voice engine-এর wake-word মডেলের
ফাইলের নাম `hey_jarvis_v0.1.onnx`, ভেতরের voice prompt টেক্সট) বদলাতে হলে
JADX/apktool দিয়ে decompile করে আবার build + নতুন key দিয়ে sign করতে হয় —
এখানে Java/Android SDK নেই বলে installable APK এই সেশনে তৈরি করা হয়নি।
ভেতরের bridge নামগুলো (`JarvisBridge` ইত্যাদি) ইচ্ছাকৃতভাবে অপরিবর্তিত —
এগুলো ইউজারের দেখা যায় না, বদলালে native অ্যাপের সাথে যোগাযোগ ভেঙে যেত।

চাইলে পরের ধাপে decompile→rebuild→sign পদ্ধতিতে পুরো installable APK বানানোর কাজও
শুরু করা যাবে — সেক্ষেত্রে native স্ক্রিনের লেখা (app name, permission label ইত্যাদি)-ও
Isha করা যাবে।

## ফাইনাল আউটপুট কীভাবে ব্যবহার করবে

`IshaAI-Final-UI.zip` খুললে `assets/` ফোল্ডার পাবে (hud, orb, settings, ghost, overlay-toys,
three.min.js)। `extracted-app/assets/`-এর উপর এগুলো বসালেই অ্যাপের UI আপডেট হয়ে যাবে —
repo-তে `extracted-app/`-এর এই ফাইলগুলোই ইতিমধ্যে আপডেট করা অবস্থায় আছে।

## V5 — Installable APK (Phase 6)

`python3 build_apk.py` চালালে `extracted-app/` (patched HTML সহ পুরো অ্যাপ) থেকে
**`IshaAI.apk`** (~168 MB) তৈরি হয় — aligned (`.so` page-aligned,
`resources.arsc` 4-byte aligned), v1 (JAR) + v2 (APK Signature Scheme v2,
RSA-PSS/SHA-256) দুইভাবেই signed, `X-Android-APK-Signed: 2` stripping-protection সহ।

- **Verification (সব pass):** নিজের v2 digest+signature self-check; androguard
  `is_signed_v1/v2 = True`; MANIFEST digests 1180/1180; SF section digests
  1180/1180; openssl PKCS7 verify OK; zip CRC OK; 1183 entries।
- **Signing key:** নতুন RSA key তৈরি হয়েছে (`isha_signing_key.pem`, password নেই) —
  **backup রাখো!** বিস্তারিত: `SIGNING-KEY-BACKUP.txt`। Key হারালে update অসম্ভব হবে।
- প্যাকেজ: `com.jarvis.assistant`, version `1.9.15` (165), minSdk 26, targetSdk 34।
- সীমাবদ্ধতা আগের মতোই: dex/native কোড original-এর; নতুন UI (Phase 2–5) HTML assets-এ
  আছে। Voice-lock/auto-reply/always-alive-এর native আচরণের জন্য NATIVE-PATCH.md অনুযায়ী
  source rebuild লাগবে (Phase 7)।
