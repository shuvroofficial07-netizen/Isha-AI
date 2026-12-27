# Isha-AI

রুটের `.zip` / `.7z` আর্কাইভগুলো হলো একটা Android অ্যাপ (`com.jarvis.assistant`,
JARVIS voice assistant) এর কম্পাইল করা APK-র টুকরো। সেগুলো এক্সট্র্যাক্ট করে
`extracted-app/` ফোল্ডারে একটি পূর্ণ APK-কাঠামোতে সাজানো হয়েছে।

- কোন আর্কাইভ থেকে কোন ফাইল এসেছে, কী কী এডিট করা যায় — সব বিবরণ: **[INVENTORY.md](INVENTORY.md)**
- আবার এক্সট্র্যাক্ট করতে: `pip install --break-system-packages py7zr` এরপর
  `python3 extract_and_organize.py --clean`

> ⚠️ এটা সোর্স কোড প্রোজেক্ট না — কম্পাইল করা APK। HTML asset গুলো
> (`extracted-app/assets/**/*.html`) সরাসরি এডিট করা যায়; dex/res/manifest
> বদলাতে হলে আগে decompile করতে হবে। বিস্তারিত INVENTORY.md-এ।

## Isha AI আপডেট (ফাইনাল UI)

অ্যাপের নাম এখন **Isha** — সব UI-তে **"Isha AI BY Shù Vrô"** ব্র্যান্ডিং, premium
redesign, Support Center (Telegram `@Shuvrojr07`, Facebook `shuvromridha77`,
TikTok `@shuvromridha07`) আর HTML/JS বাগ ফিক্স করা হয়েছে।

- বিস্তারিত: **[FINAL-OUTPUT.md](FINAL-OUTPUT.md)**
- ফাইনাল প্যাকেজ: **`IshaAI-Final-UI.zip`** (আপডেট করা `assets/` + three.min.js)
- লাইভ প্রিভিউ: এই সেশনের preview সার্ভারে `/hud/index.html`, `/orb.html`,
  `/settings/settings.html` দেখা যাবে।

### V4 — Power System: Always Alive, Notification Announcer, Full Automation
নতুন **Power System** সেকশন: ফোনের ভেতরে ২৪×৭ জীবিত থাকা, boot-এ auto-start,
battery auto-kill রোধ, full Android automation + Screen Vision toggle,
লম্বা command ধাপে ধাপে করার progress chip, আর মেসেজ/নোটিফিকেশন এলে
Isha-র ডেকে বলার announcer system। Native আর্কিটেকচার: NATIVE-PATCH.md §6।

### V3 — Bug-fix sweep + Social Media Autopilot + Clean Build
সব HTML/JS বাগ অডিট করে ফিক্স করা হয়েছে (মোট ১০৯টা runtime টেস্ট পাস)। Settings-এ
**Social Media Autopilot** (২৪/৭ comment/message watch, আগের চ্যাট পড়ে reply,
quiet mode = "Isha, stay silent") যোগ হয়েছে — native আর্কিটেকচার NATIVE-PATCH.md §5-এ।
ক্লিন বিল্ড: `python3 build_clean_package.py` (audit fail হলে zip তৈরি হয় না;
ভেতরে MANIFEST.json-এ প্রতি ফাইলের SHA-256, রুটে SHA256SUMS.txt)।

### V2 — Admin Voice Lock + Companion + Liquid Glass
Settings-এ **Admin Voice Lock** সেটআপ (শুধু admin-এর ভয়েসেই চলবে, অন্যের ভয়েস ignore),
admin না বললে conversation শুরু না হওয়া, emotional companion preset, stable-connection
mode, আর সব স্ক্রিনে **Liquid Glass** UI। Native enforcement-এর রেডি Kotlin কোড:
**[NATIVE-PATCH.md](NATIVE-PATCH.md)** (rebuild-এর সময় বসাতে হবে — বিস্তারিত FINAL-OUTPUT.md-এ)।

### V5 — Installable APK (Phase 6)
`python3 build_apk.py` → **`IshaAI.apk`** (~168 MB, signed v1+v2, aligned), patched UI সহ
সরাসরি phone-এ install করা যাবে। Signing key backup: **`SIGNING-KEY-BACKUP.txt`** (অবশ্যই পড়ো)।

## v12 — Home screen changed at the code level (not just HTML)

Root cause of v11 not showing on the phone: the app's Home screen is the
native `fragment_home.xml` layout. Its WebView loaded `orb.html` with no JS
bridge, so edits to `assets/hud/index.html` never appeared on Home.

v12 (`apply_home_takeover.py`, apktool 2.9.3 smali/layout rebuild):
- Home WebView now loads `file:///android_asset/hud/index.html` fullscreen;
  native top bar, bottom dock, greeting, cards and input bar are hidden
  (all view IDs preserved).
- New `HomeFragment$IshaHudListener` (implements the app's own `OrbListener`)
  wires the mockup HUD to real app actions: orb/mic tap → voice assistant
  (`handleMicOrOrbClick`), power → hold-to-talk (`handlePowerClick`),
  settings gear → `SettingsActivity`, history → `MemoryActivity`.
- `OrbHelper.setup()` registers the existing `JarvisBridge` JS interface, so
  the HUD and the app's native voice/orb engine now talk to each other.
- Touch handler on the WebView neutralized so HUD buttons receive taps.

Result: the mockup HUD is now the actual Home screen; everything else
(settings, memory, chat, voice, SOS, Power) is unchanged and reachable.

## v13 — Help Center, premium animations, version 2.0.0

Code-level changes (`apply_help_center_v13.py` on an apktool decode of the
v12 APK, plus HUD/settings HTML):

- **Help Center is now a real native screen**: new
  `com.jarvis.assistant.ui.help.HelpActivity` (manifest-registered) hosting
  `hud/help.html` — premium page with Telegram `@Shuvrojr07`, Facebook,
  TikTok `@shuvromridha07` and WhatsApp `+8801915551436` support cards, each
  opening the proper app/browser via the new `HelpBridge.openUrl()`.
- **New bridge calls**: `JarvisBridge.onHelpClicked()` and
  `JarvisBridge.openUrl(url)` added to the app's own `OrbHelper` bridge +
  `OrbListener`; the HUD's Help buttons and support links now use them
  (support links previously loaded inside the WebView).
- **Native orb state actually drives the HUD**: `window.JarvisOrb` shim maps
  `setState/setExternalAudio` (listening/thinking/speaking + level) onto the
  HUD's `setOrbState`, `setTheme/setPersona/setBackground` stored/applied.
- **Total animation overhaul**: aurora backdrop, staggered entrances,
  state-reactive reactor glow, spring sheet, shimmer credit line (HUD);
  staggered fade-ups (settings); `prefers-reduced-motion` respected.
- **Version 2.0.0** (versionCode 200), developer credit "Shuvro" on the
  Help Center and existing HUD/settings attribution.
- Regression suites: 154/154 (support expectations extended with WhatsApp).

## v14 — Agent Modes, Companion Care, Social Pro (version 2.1.0)

- **Three agent modes — Caring ♡ / Normal / Danger ⚠**: switchable from the
  HUD pills and from Settings → Agent Modes. Situation auto-switch in the
  HUD: night (23:00–05:00) → Caring, urgent notification or offline →
  Danger, back online → Normal; a manual tap locks the choice for 5 minutes.
  The mode recolours the whole HUD (rose aurora/glow, purple, alert red) and
  is persisted natively via the new `JarvisBridge.setAgentMode()` →
  SharedPreferences `isha_agent/mode` (`apply_agent_modes_v14.py`).
- **Companion Care settings**: life-partner mode, care check-ins (morning /
  water / food / sleep), mood companion, and anger-soothing with style
  (soft / humorous / deep) — Isha calms instead of arguing back.
- **ElevenLabs upgrade**: Stability + Clarity sliders and a working
  **Test Voice** button (plays a real ElevenLabs preview when API key +
  Voice ID are set) alongside the existing key/voice/model fields.
- **Social Media Manager Pro settings**: hashtag style + count, thumbnail
  style, best-time posting preference, inbox/comment monitor toggle +
  interval, comment tone.
- **Smart Reply Pro**: style learning (reads your past chats first),
  approval-before-send, and same-language replies — never replies without
  understanding (extends the v9 Smart Reply rules).
- Version 2.1.0 (code 210). Regression 154/154. Native engines for actual
  posting/thumbnail rendering/auto-reply execution remain specified in
  `NATIVE-PATCH.md` §§8–10 (need the user's platform tokens).

## v15 — White screen fix (version 2.1.1)

Bug: the app opened to a stuck white screen. Cause was in
`fragment_home.xml` (v12 takeover): the HUD WebView sits inside
`ScrollView#homeScroll` whose direct LinearLayout child was
`layout_height="wrap_content"`. A ScrollView measures a wrap_content
child with unspecified height, so the match_parent chain collapsed and
the WebView ended up ~0px tall — with every other home element hidden,
only the root `?themeBg` showed.

Fix (`apply_white_screen_fix_v15.py`, layout params only, binding-safe):
`homeScroll` gets `android:fillViewport="true"`, its LinearLayout child
becomes `fill_parent`, and the WebView background is the HUD dark
`#FF150826` (no white flash while loading). Verified in the compiled
layout (fillViewport present, WebView -1/-1).

Delivery simplified per user request: **only the single arm64 APK**
(~97 MB) is published now — the full-APK split parts, JOIN instructions
and full checksum were removed from Drive (trashed, recoverable).
Version 2.1.1 (code 211); regression 154/154.

## v16 — Settings takeover, Privacy Policy, organized UI (version 2.1.2)

Big finding: the real Settings screen was the native `SettingsFragment`
(`activity_settings.xml` → FragmentContainerView). `settings.html` was
never loaded by any code — same trap as the pre-v12 home screen, which
is why the settings looked messy/old no matter how often it was edited.

Fix (`apply_settings_takeover_v16.py`):
- `SettingsFragment.onCreateView` now builds a WebView loading
  `file:///android_asset/settings/settings.html`, mirroring the v12 home
  takeover; `onViewCreated`/`onResume`/`onHiddenChanged` neutralized
  (their native wiring expected the old binding views).
- New native bridge `JarvisSettingsBridge` (saveSettings → prefs
  `isha_settings`, openUrl, onBackClicked, viewMemories → MemoryActivity,
  pasteApiKey → clipboard into the page, clearMemories,
  requestPermission for mic/notification/contacts/battery/accessibility/
  settings, requestAllPermissions) + WebViewClient that injects
  `initSettings(saved)` and real `updatePermissions(...)` on page finish.

Organization & branding sweep:
- New **Privacy Policy** section in Settings holding the developer's own
  contacts (Telegram @Shuvrojr07, Facebook, TikTok @shuvromridha07,
  WhatsApp +8801915551436) as the only support channels.
- Sticky quick-nav chips (Voice / Agent / Care / Social / Smart Reply /
  Power / Privacy / Support) smooth-scroll to each section.
- Full sweep: every social URL in assets + resources is the developer's;
  no old-developer channels/support remain (internal identifiers like
  the package name are invisible and unchanged).
- Colors unified with the HUD (purple-pink gradient actions/titles).
- Version 2.1.2 (code 212), single arm64 file only, regression 154/154.

## v17 — Crash-proofing, Galaxy S8+ performance, one unified UI (version 2.2.0)

"Isha keeps stopping" had six real root causes, all fixed natively
(`apply_stability_perf_v17.py`, 24/24 patches, verified in the compiled dex):

1. **No `onRenderProcessGone` anywhere.** When the WebView renderer is killed
   (memory pressure — routine on a Galaxy S8+), the whole app process dies and,
   because MainActivity is also a HOME launcher, the crash dialog loops.
   New `util/WebViewGuard` + `WebViewGuardClient` smali: every one of the 6
   WebView clients (HUD, Settings, Orb, Browser, Avatar gallery, Task overlay)
   plus HelpActivity now survives a renderer death — the dead WebView is
   destroyed and the screen recreates itself, rate-limited (max 3×/process).
2. **HUD/Orb WebViews forced into a software/hardware layer with a fully
   transparent background** (`setLayerType(2,null)` + `setBackgroundColor(0)`):
   a ~17 MB offscreen surface at 1440×2960 ⇒ renderer OOM. Now
   `LAYER_TYPE_NONE` + opaque `#060103`.
3. **WhatsApp keep-alive service** declared `foregroundServiceType=""` yet
   called the 2-arg `startForeground` ⇒ MissingForegroundServiceTypeException
   on Android 14. Type is now `specialUse` and `onCreate` is fully guarded
   (log + stopSelf instead of crash).
4. **Conversation service** started foreground with microphone|mediaPlayback
   while the manifest declared only mediaPlayback|mediaProjection ⇒ exception
   path on every launch. Manifest now includes `microphone`.
5. **`android:debuggable="true"`** kept ART de-optimized on every phone.
   Removed; `largeHeap=true` added for Vosk/ONNX; `BuildConfig.DEBUG=false`
   (release) with the real signing-cert SHA-256 pinned, so the integrity
   verifier passes instead of showing the "app integrity" dialog / stopSelf
   loop (`AppIdentityVerifier.isTrustedRelease` now returns true for this
   build only).
6. Trust gates audited: `SecurityManager.verify` is package-name only, the
   clone dialog's `System.exit(1)` is unreachable for genuine installs.

Performance & UI unification (`ui/apply_ui_v17.py` + `ui/isha-perf.js` +
`ui/isha-design-system.css`, injected into HUD, Settings, Help Center, Orb):
- **Adaptive quality tiers** (high/mid/low) chosen from cores/RAM/pixels/
  WebView age *before first paint*, then re-checked against ~1 s of real
  frame times and downgraded automatically. Tiers only trim decoration
  (backdrop blur 14→8→0 px, glow budgets, blur blobs, grid mask) — never
  features; animations freeze while the screen is hidden.
- **One palette everywhere**: the HUD's violet surfaces join the shared
  crimson/rose/gold family used by Settings; Help Center's purple/blue theme
  recoloured to the same dark-crimson family; one design-token scale
  (spacing/radius/elevation/type), one focus ring, 44 px touch targets.
- **Fits every phone**: short screens (S8+, 16:9) scroll instead of clipping,
  ≤360 dp tightens the header/deck, landscape + tablet layouts capped,
  notch/gesture-bar safe-area padding on all screens.
- Tidy-up: HUD footer merged into ONE credit row (version + tagline +
  support/help pills), duplicate signature line removed, hero image encoded
  at display size (1600×900, 386 KB → 150 KB, ~11 MB less decode memory).
- Version strings everywhere → 2.2.0 (code 220).

Signing note: no project key existed anywhere (repo/Drive/Dropbox), so v17
creates a fresh `isha_signing_key.pem` (cert SHA-256 9991…D7F5, backed up in
SIGNING-KEY-BACKUP.txt). **The old install must be uninstalled once** before
installing v17 — Android refuses in-place updates across signing keys.

## v18 — Universal screen-off auto-reply + sender verification (version 2.3.0)

Everything from v17 kept byte-identical; one new capability built on the
existing notification → Gemini → RemoteInput pipeline:

- **All platforms, screen OFF**: the reply engine (NotificationListener →
  wake-locked manager → parser → Gemini brain → RemoteInput direct reply,
  which works with the screen off) now accepts Telegram, Messenger, Facebook
  and Instagram as well as WhatsApp. Owner away or phone locked — Isha still
  answers in the same chat.
- **Verify-first brain**: the Gemini system prompt now identifies *who* the
  sender is and *what they truly want*; when unclear it asks one or two short
  polite questions first (who / what / how urgent) and only then gives the
  most probable answer. Urgent or emotional messages get warmth + a promised
  personal callback; replies always use the sender's own language.
- **Hard scam/privacy guard** (native, not just prompt): bKash/Nagad/rocket/
  bank/OTP/loan/prize/KYC/“send money” keywords mark a message sensitive and
  it is never auto-replied; the prompt also refuses to reveal location,
  balances, OTPs or passwords.
- **No duplicate replies**: FLAG_GROUP_SUMMARY bundle notifications are
  ignored (research-backed dedupe), on top of the existing per-conversation
  reply cap.
- **Real Settings control**: new switch “স্ক্রিন বন্ধ থাকলেও সব প্ল্যাটফর্মে
  অটো-রিপ্লাই” (default ON). The Settings bridge now mirrors the page’s
  autopilot switches into the engine prefs (`wa_master_enabled`,
  `wa_auto_reply_enabled`, `wa_universal_platforms`), so the toggles actually
  drive the native engine.
- Version 2.3.0 (code 230); single arm64 APK as always.
- Settings → System Permissions now has a **Notification access** row
  (`requestPerm('listener')`) that opens Android's Notification Listener
  settings — the one-time grant the universal auto-reply needs.
