# Isha-AI — ফাইল ইনভেন্টরি ও অর্গানাইজেশন

> **আপডেট:** সব HTML UI এখন **Isha AI BY Shù Vrô** ব্র্যান্ডিংয়ে আপডেট করা —
> বিস্তারিত ও ফাইনাল প্যাকেজের জন্য দেখো [FINAL-OUTPUT.md](FINAL-OUTPUT.md) ও
> `IshaAI-Final-UI.zip`। নিচের ম্যাপিং/কাঠামো অপরিবর্তিত (শুধু ভেতরের লেখা ও ডিজাইন বদলেছে)।

## এটা কী অ্যাপ?

রুটে থাকা ৯টা `.zip` + ৯টা `.7z` মিলিয়ে **একটাই Android অ্যাপের কম্পাইল করা APK**-কে
টুকরো টুকরো করে ভাগ করা হয়েছে। সব টুকরো জোড়া লাগিয়ে `extracted-app/` ফোল্ডারে
একটা পূর্ণ APK-কাঠামোতে সাজানো হয়েছে।

- **Package:** `com.jarvis.assistant` (AndroidManifest.xml-এর string pool থেকে)
- **অ্যাপ:** JARVIS-স্টাইল voice assistant — wake word ("Hey Jarvis"), Vosk speech
  recognition, speaker model, OpenWakeWord, CameraX, overlay avatar/HUD, settings —
  dex-এর ভেতরের ক্লাস/স্ট্রিং থেকে এগুলো দেখা যায়
  (`com.jarvis.assistant.ui.settings.*`, `...background.JarvisConversationService`, ইত্যাদি)
- **Build:** Android Gradle Plugin 8.7.2
  (`META-INF/com/android/build/gradle/app-metadata.properties`)
- **Manifest-এ version স্ট্রিং:** `1.9.15`

## ⚠️ গুরুত্বপূর্ণ: এটা সোর্স কোড প্রোজেক্ট না

আর্কাইভগুলোতে কোনো `.kt` / `.java` / Gradle সোর্স ফাইল নেই। যা আছে তা হলো
**কম্পাইল করা APK-র ভেতরের অংশ**:

| অংশ | অবস্থা |
|---|---|
| `classes*.dex` (17টা) | কম্পাইল করা Kotlin/Java কোড — সরাসরি এডিট করা যায় না |
| `AndroidManifest.xml`, `res/**`, `resources.arsc` | Binary (compiled) XML/ARSC — সরাসরি পড়া/এডিট কঠিন |
| `assets/**/*.html` | **প্লেইন টেক্সট — সরাসরি এডিট করা যায়** ✅ |
| `lib/**/*.so`, `*.onnx`, `*.fst`, `*.mdl` | Native library / ML মডেল — বদলানো হয় না |
| সাইনিং ফাইল (`META-INF/*.SF`, `*.RSA`) | আর্কাইভগুলোতে **নেই** (step 4, 5, 8, 10 নামের কোনো আর্কাইভ নেই) |

মানে পরের ধাপে পরিবর্তন দুই রকম হতে পারে:

1. **HTML/asset পরিবর্তন** — `hud/index.html`, `orb.html`, `settings.html` ইত্যাদি
   সরাসরি এডিট করে দেওয়া যাবে।
2. **DEX/res/manifest পরিবর্তন** — এর জন্য আগে JADX/apktool দিয়ে decompile করে
   সোর্স বানাতে হবে, বদলে, আবার build + নতুন key দিয়ে sign করতে হবে।
   তুমি কোন পরিবর্তন চাও বললে সেটা দেখে ঠিক করা হবে কোন পথে করা যায়।

## আর্কাইভ → গন্তব্য ম্যাপিং

`python3 extract_and_organize.py --clean` চালালে এই ম্যাপিং অনুযায়ীই
`extracted-app/` পুনরায় তৈরি হয় (`.7z`-এর জন্য `py7zr` লাগবে)।

| আর্কাইভ | ভেতরে যা আছে | `extracted-app/`-এ কোথায় যায় |
|---|---|---|
| `step 2.7z` | binary `AndroidManifest.xml`, `classes.dex` | রুটে |
| `step 1.7z` | `classes2.dex` … `classes17.dex`, `resources.arsc`, `DebugProbesKt.bin` | রুটে |
| `res.zip` | compiled `res/` (layout, drawable, anim, color…, 1020 ফাইল) | `res/` |
| `step 6.7z` | `lib/arm64-v8a`, `armeabi`, `armeabi-v7a` (`.so`) | `lib/` |
| `lib.7z` | `lib/mips`, `mips64`, `x86`, `x86_64` (`.so`) | `lib/` |
| `step 3.7z` | `orb.html`, `ghost-avatar-v2.html`, `three.min.js`, `embedding_model.onnx`, `melspectrogram.onnx` | `assets/` |
| `step 7.7z` | `overlay-toys/*.html`, `settings/settings.html`, `org/apache/commons/math3/...` | `assets/` |
| `step 9.7z` | `model-spk/`, `openwakeword/hey_jarvis_v0.1.onnx` | `assets/` |
| `hud.zip` | `hud/index.html` | `assets/hud/` |
| `am.zip` | `am/final.mdl` (Vosk acoustic model) | `assets/model-en-us/am/` |
| `conf.zip` | `mfcc.conf`, `model.conf` | `assets/model-en-us/conf/` |
| `graph.zip` | `Gr.fst`, `HCLr.fst`, … (Vosk graph) | `assets/model-en-us/graph/` |
| `ivector.zip` | `final.dubm`, `final.ie`, `final.mat`, … | `assets/model-en-us/ivector/` |
| `model-en-us.7z` | `README`, `uuid` | `assets/model-en-us/` |
| `okhttp3.zip` | `okhttp3/internal/publicsuffix/publicsuffixes.gz` | `okhttp3/` (classpath resource, assets না) |
| `com.zip` | `app-metadata.properties` | `META-INF/com/android/build/gradle/` |
| `services.zip` | kotlinx.coroutines service ফাইল ২টা | `META-INF/services/` |
| `step 11.7z` | `*.version` ফাইল 62টা, `AL2.0`, `LGPL2.1` | `META-INF/` |

গন্তব্য ঠিক করার প্রমাণ dex-এর স্ট্রিংয়ে আছে, যেমন:

- `file:///android_asset/hud/index.html`
- `file:///android_asset/orb.html?embedded=1`
- `https://appassets.androidplatform.net/assets/overlay-toys/gallery.html`
- `/assets/org/apache/commons/math3/random/new-joe-kuo-6.1000`
- okhttp-র `"Unable to load publicsuffixes.gz resource from the classpath."`

## `extracted-app/`-এর কাঠামো

```
extracted-app/
├── AndroidManifest.xml        (binary)
├── classes.dex … classes17.dex
├── resources.arsc
├── DebugProbesKt.bin
├── res/                       (1020 compiled ফাইল: layout/drawable/anim/…)
├── lib/                       (arm64-v8a, armeabi, armeabi-v7a, mips, mips64, x86, x86_64)
├── okhttp3/internal/publicsuffix/
├── META-INF/                  (*.version, services/, com/android/build/gradle/…)
└── assets/
    ├── hud/index.html             JARVIS — Mark 85 Arc Core
    ├── orb.html                   JARVIS Particle Orb (three.min.js ব্যবহার করে)
    ├── ghost-avatar-v2.html       Ghost Avatar
    ├── three.min.js
    ├── embedding_model.onnx, melspectrogram.onnx
    ├── settings/settings.html     JARVIS Settings
    ├── overlay-toys/              gallery.html + 17টা toy html (alien, blob, cat, …)
    ├── org/apache/commons/math3/  (classpath resource, assets-এর নিচে)
    ├── model-en-us/               Vosk US English মডেল (am/conf/graph/ivector)
    ├── model-spk/                 speaker model
    └── openwakeword/              hey_jarvis_v0.1.onnx
```

মোট: **1180 ফাইল, ~212 MB** (uncompressed)।

## Git-এ কী রাখা হয়েছে, কী রাখা হয়নি

বড় binary গুলো (dex, `.so`, `.onnx`, `.fst`, `.mdl`, compiled `res/`) git-এ রাখা হয়নি —
`.gitignore`-এ বাদ দেওয়া আছে। এগুলো রুটের আসল আর্কাইভ থেকে যেকোনো সময়
`extract_and_organize.py` দিয়ে আবার তৈরি করা যায়; আর্কাইভগুলো অপরিবর্তিত আছে।

Git-এ রাখা হয়েছে ছোট টেক্সট ফাইলগুলো: HTML asset গুলো, `META-INF/*.version`,
service ফাইল, এই ইনভেন্টরি, আর এক্সট্র্যাকশন স্ক্রিপ্ট।

## আবার এক্সট্র্যাক্ট করতে

```bash
pip install --break-system-packages py7zr   # .7z খোলার জন্য (একবারই)
python3 extract_and_organize.py --clean
```

## পরের ধাপ

এবার তুমি বলো কোন কোন পরিবর্তন চাও — যেমন কোন HTML স্ক্রিনের রং/লেখা/লেআউট বদলাতে চাও,
থিম, অ্যানিমেশন, নতুন কোনো পেজ যোগ করা, ইত্যাদি। বললেই সেই ফাইলগুলো বদলে দেব।
