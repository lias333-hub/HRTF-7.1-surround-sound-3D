# Directional Audio — MANIFEST (الهوية الثابتة للمشروع)

> **ما هذا الملف:** الوصف الثابت نسبياً للمشروع: ما هو، كيف هو مبني، كيف نبني ونختبر، وما الذي اتفقنا عليه. يتغير فقط عندما تتغير البنية أو القرارات أو طريقة العمل.
> **الملفات الشقيقة:** `CHECKPOINT.md` (أين وصلنا الآن وماذا بعد) · `NOTEBOOK.md` (الدفتر الزمني الكامل) · `IDEAS_REGISTRY.md` (سجل الأفكار وحكمنا على كل فكرة) · `AUDIT.md` (سجل التدقيق: كل ملاحظة بدليلها وحالتها) · `EXPERIMENTS.md` (سجل التجارب: فرضية → قراءة من السجل → قرار) · `RISKS.md` (سجل العوائق المتوقعة: كل عائق بدليله ومستوى الدليل وخطورته وما نفعله) · `HANDOFF.md` (مذكرة التسليم لمحادثة جديدة: **تُستبدل ولا يُلحَق بها**؛ أول ما يُقرأ في محادثة جديدة).
> **آخر تحديث:** 2026-12-05 · **الإصدار:** v0.5.1 (build 8) — `0.5.1+8` · **HEAD (كود) وقت الكتابة:** `e236fa6` (قد يتقدم بـcommits توثيق فقط)
> **قاعدة التحديث:** يُحدَّث هذا الملف عند أي تغيير في البنية أو القرارات أو الأدوات، ويُذكر التغيير في سطر بقسم «سجل تغييرات المانيفست» أسفله.

---

## 1. الهوية والهدف

- **الاسم:** Directional Audio.
- **الهدف (بكلمات صاحب المشروع):** تطبيق يجعل **أي سماعة Stereo** تعطي صوتاً محيطياً دقيقاً وقريباً من Surround 7.1، بإضافة **HRTF**.
- **المنصة:** أندرويد. واجهة Flutter (Dart) + طبقة أصلية Kotlin، ونواة DSP بـ C++ لاحقاً.
- **المستودع:** `https://github.com/lias333-hub/hrtf-7.1-surround-sound-3d` (عام Public). الفرع الرئيسي `main`. الإصدار الحالي v0.5.1 (`0.5.1+8`، آخر commit للكود `e236fa6`؛ `v0.5.0` = `214e7ce`).
- **اسم الحزمة:** `com.directionalaudio.directional_audio` · اسم مشروع Flutter: `directional_audio`.
- **لغة المستخدم:** العربية (لهجة لبنانية). يريد ردوداً مختصرة وعملية، ونقاشاً عميقاً عندما يطلبه أو عندما تُطرح أفكار جديدة.
- **المشروع في claude.ai:** Project باسم «Directional Audio». فيه مستند `claude/ideas-registry.md` ونسخ من هذه الملفات (بما فيها `claude/EXPERIMENTS.md` و`claude/AUDIT.md`).

## 2. قرارات ثابتة (أكدها صاحب المشروع)

1. **التطبيق غير مربوط بهاتف بعينه.** التصميم حسب **القدرات (capability-based)** وليس حسب الموديل. الهواتف عنده للاختبار فقط.
2. **المحرك يشمل كل المسارات:** تقنيات حديثة حيث يسمح الهاتف، وبدائل (fallbacks) للهواتف القديمة، كي يخسر المستخدم أقل ما يمكن من الميزات.
3. **خمس لغات للواجهة:** العربية `ar`، الإنجليزية `en`، الفرنسية `fr`، الإسبانية `es`، التركية `tr` + خيار «لغة النظام».
4. **الأساس أولاً:** EQ، الملفات (profiles)، استيراد/تصدير GraphicEQ، قبل الميزات المتقدمة.
5. **من محادثته مع Gemini:** وضع داكن + ثيمات + Dynamic Color (أندرويد 12+)؛ إدارة حالة بأسلوب Provider مع تخزين محلي؛ واجهة بأسلوب Wavelet (مفتاح رئيسي، منحنى EQ، ملفات) مع تبويبات إضافية للمكاني/HRTF؛ شريط حالة حي للخدمة (مع زر استثناء البطارية)؛ بلاطة Quick Settings لاحقاً؛ «بنك أفكار» يشمل الأفكار الصعبة وتُفلتر لاحقاً مع Claude/ChatGPT/Gemini.
7. **(2026-11-26) قرارات أُكدت دفعة واحدة:** أقل أندرويد **API 21**؛ ABI **armeabi-v7a + arm64-v8a** و**32-bit هو مرجع الأداء**؛ المكالمات والإشعارات خارج النطاق؛ Backend موحّد T1..T5 (النواة واحدة ومصدر الصوت يتغير)؛ HRTF عام أولاً؛ لا ادعاء Dolby؛ فحص ترخيص كل مجموعة HRTF/SOFA قبل تضمينها؛ **البدء بنواة C++ (T4) الآن بالتوازي مع تجارب الهاتف**.
8. **(2026-11-27) اتجاه الواجهة:** واجهة متطورة قريبة من Wavelet مع الميزات الأخرى، وأكبر تركيز على **منحنى المعادل وضبطه بدقة أكبر من السلايدات** (اتفاق المستخدم وGemini). التصميم كان سيُكتب في `docs/UI_SPEC.md` — **⏸ تأجّل بقرار 2026-11-27 13:23 (القرار 9)**.
9. **(2026-11-27 13:23) الجوهري أولاً:** الواجهة وكل المقترحات التي لا تؤثر على الصوت = **باكلوغ مؤجّل** (`CHECKPOINT.md` §5ب). الجوهري الآن: إصلاحات التدقيق (0.5.1) ← `DSP_SPEC.md` والنواة وأول مسار صوتي. ما يمس الصوت (عدد نطاقات EQ، auto-preamp، دقة التحكم) يبقى جوهرياً.
6. **Root ليس شرطاً.** يعرف Shizuku/ADB ويريد تجنب Root. (طبقة اختيارية لاحقاً — انظر مقترحات لم تُؤكد في `CHECKPOINT.md`.)

## 3. اتفاقيات العمل مع صاحب المشروع

- **ملاحظاته = عصف ذهني مع شريك مبدع، وليست أوامر.** أناقش وأعترض وأقترح.
- **أناقش أفكار ChatGPT وGemini بعمق**، لا أكتفي بالبناء. (صحّحني عندما تجاوزتها في المرة الأولى.)
- **عند الشك أو عدم الفهم لفكرة:** أكتب **رسالة باسمي** (من Claude) يرسلها هو إلى Gemini أو غيره، بدل أن أخمّن.
- **أفصل الحقائق المثبتة عن الفرضيات**، وأقول بصراحة ما لم يُختبر.
- **تعليمات الـProject (2026-11-24):** أعمل باحتراف وكأن المشروع مشروعي وأريده الأفضل؛ **واقعية وصراحة دائمة بلا مجاملة حتى في الصغائر**؛ **أخبره دائماً قبل إنشاء ملف حفظ جديد** (مثل الأربعة الأولى) حين أرى حاجة له؛ **ما يهمه دائماً: جودة الصوت وسرعة التطبيق** (فلا يدخل أي شيء في مسار الصوت بلا قياس، ولا تسجيل داخل خيط الصوت).
- **التوثيق المستمر:** يطلب تحديث هذه الملفات باستمرار «ولا شيء بدون تسجيل» تحسباً لفتح محادثة جديدة. يُحدَّث `CHECKPOINT.md` و`NOTEBOOK.md` عند **كل** إنجاز أو قرار أو نتيجة اختبار أو خطأ، ويُدفع إلى `main` ويُنسخ إلى الـProject.
- الحساب مجاني (Claude free plan): لا مهام مجدولة ولا تحكم بمتصفح/حاسوب. شبكة Bash مغلقة عن تثبيت الحزم (لا pip/npm محلياً).

## 4. المعمارية

### 4.1 طبقات الوصول إلى الصوت (Tiers)

| الطبقة | الوصف | الحالة |
|---|---|---|
| **T1** | مؤثرات النظام على الخلط العام (session 0): Equalizer, BassBoost, Virtualizer, LoudnessEnhancer, DynamicsProcessing. يعمل بحسب الجهاز. | **منفذ v0.3/v0.4** (سماع DP على الجهاز الحقيقي لم يُتحقق) |
| **T2** | مؤثرات على جلسة تطبيق محدد (audio session id). | مخطط |
| **T3** | التقاط صوت التطبيقات AudioPlaybackCapture (**أندرويد 10+ — J7 (أندرويد 9) لا يدعمه**، موافقة MediaProjection، بعض التطبيقات تمنع الالتقاط). مشكلة «الصوت المضاعف» (الأصلي لا يُكتم) غير محسومة. | تجربة لاحقة |
| **T4** | مشغّل داخل التطبيق + نواة C++ بمعالجتنا الخاصة. **الوحيد الذي يضمن HRTF حقيقياً.** | مخطط (القلب المستقبلي) |
| **T5** | Shizuku / Root. اختياري، خارج الأساس. | مؤجل |

> الخدمة الأمامية (Foreground Service) **تُبقي العملية حية فقط**؛ ليست التقاطاً للصوت.

### 4.2 طبقات اللغات والتقنيات

- **Flutter/Dart:** الواجهة، الحالة، التخزين (`shared_preferences`)، الترجمة، التقارير.
- **Kotlin:** الجسر الأصلي (`MainActivity`)، مركز المحرك (`EngineHub`)، الخدمة (`EngineService`).
- **C++ (منذ v0.5.0):** نواة DSP `libdacore.so` (`native/cpp`) — الآن biquad وFIR وأداة قياس؛ لاحقاً HRTF/convolution/limiter. تُبنى بـCMake عبر NDK لـ`armeabi-v7a` و`arm64-v8a` و`x86_64`. **Oboe** فقط عندما يناسب المسار. **Rust** مؤجل. قواعد النواة في §4.8.
- تفاصيل أخرى عن الطبقات في `IDEAS_REGISTRY.md` (مصدرها ملف ChatGPT).

### 4.3 EngineHub (Kotlin) — قلب v0.3

Singleton يملك كل المؤثرات الحية (وليس الـActivity)، فتستمر بعد إغلاق الشاشة.

- **المؤثرات:** `eq` (Equalizer النظام) · `dp` (DynamicsProcessing) · `bass` · `virt` · `loud`.
- **الحالة:** `eqKind` = `none|system|dynamics`، `eqEnabled`، `sysSession`، `sysLevels`، `dpCenters`، `dpGains`، `dpPreamp`، `fxActive`، خرائط `fxOn/fxVal`، `running`، `wanted`، `lastError`، `lastRebuildMs`.
- **الدوال العامة:** `init`, `markService`, `setWanted`, `status()`, `emit()` (EventChannel), `eqMap`, `systemEqMap`, `startSystem(session)`, `setSysLevels`, `startDynamics(centers)`, `probeDynamics()`, `setDpGains(gains, preamp)`, `setEqEnabled`, `stopEq`, `fxStart/fxSet/fxStop`, `rebuild()`, `restoreIfEmpty()`, `watchRoutes()`.
- **DynamicsProcessing:** `Config.Builder(variant, channels, preEq, bands, mbc, mbcBands, postEq, postBands, limiter)`. نستخدم **pre-EQ بـ10 نطاقات** (القطع عند المتوسط الهندسي بين المراكز، آخر نطاق 20000 Hz) + **limiter** (`Limiter(true,true,0,1f,60f,10f,-1f,0f)`). **MBC وpost-EQ غير مستخدمين.** الكسب مقيّد ±15 dB، وinput gain ±24.
- **مراقبة المخارج:** `AudioDeviceCallback` مع تأخير debounce **700 ms**، ويُتجاهل أول **1500 ms** بعد البدء؛ عند التغيير `rebuild()`.
- **الاستمرارية:** يحفظ حالة المحرك JSON في SharedPreferences (`engine_state`، المفاتيح `state` و`wanted`) ويستعيدها في الخدمة (`restoreIfEmpty()`).
- **ملاحظة Kotlin:** `JSONObject(HashMap)` لا يُبنى في Kotlin القديم لـFlutter 3.22؛ تُبنى كائنات JSON يدوياً بحلقة `put`.

**إضافات v0.4 في EngineHub:**
- **جدول مخرج ← ملف (`slots`)** يعيش هنا لا في Dart (الخدمة قد تعمل بلا واجهة). الخانة: `{key "type|name", type, name, profile, gains[10], preamp, levels[]}`. `levels` (مللي بل للمعادل System) يحسبها Dart (`deviceLevels`) ويعيد إرسالها (`resync`) بعد كل بدء للمحرك وبعد حفظ/حذف ملف.
- **حالة أخرى محفوظة في `engine_state`:** `profile` (آخر ملف طُبّق)، `locked`، `lastKey` (آخر مخرج أساسي)، `slots`. (`switchSeq` في الذاكرة فقط.)
- **`decideProfile()`:** يحسب المخرج الأساسي (`OutputRouting.primary`) ويبدّل الملف **فقط** عند تغيّر المفتاح، وبلا قفل، ووجود خانة (`OutputRouting.shouldSwitch`). **مخرج بلا خانة ← يبقى الملف الحالي.** `syncOutput()` (يستدعيه Dart بعد بدء المعادل) و`onRouteChange()` (بعد debounce الجهاز، ثم `retryNow()`).
- **Bypass:** `bypassReason()` = `create_failed` (فشل `rebuild`) أو `control_lost` (`hasControl()`/`OnControlStatusChangeListener`) بشرط أن المستخدم يريد المعالجة. **قاعدة العودة:** `scheduleRetry()` بتأخير 5 ثم 15 ثم 45 ث (`OutputRouting.retryDelay`) ثم الانتظار؛ وتُعاد من البداية عند تغيّر المخرج (`onRouteChange`) أو عودة التطبيق للواجهة (`retryIfBypassed` في `HomeShell`) أو زر «إعادة المحاولة». `stateListener` يخبر الخدمة لتغيير نص الإشعار.
- **(0.5.1) حالة لكل مؤثر:** `EffectHealth` (`native/EffectHealth.kt`، منطق نقي بلا Android، 9 اختبارات JUnit): لكل مؤثر `eq|bass|virt|loud` ثلاث حقائق `created/applied/control`؛ `bypassReason()` يقرؤها **للمؤثرات المطلوبة فقط**، و`create_failed` يغلب `control_lost`، والمؤثر غير المُبلَّغ عنه يُعدّ سليماً. كل مكان ينشئ مؤثراً يجب أن يبلّغ `health.created(...)`. `setControlStatusListener` لكل مؤثر. `noteOk()` يمسح `lastError` عند أي نجاح. وهكذا صار كشف Bypass يغطي **الأربعة** (كان EQ فقط).
- **(0.5.1) إنشاء كسول:** `fxProbe()` يسأل النظام عن أنواع المؤثرات (`AudioEffect.queryEffects()`) دون إنشاء؛ `fxStart(names)` ينشئ المطلوب فقط ويُبقي ما أُنشئ؛ `rebuild()` يعيد إنشاء ما `fxOn==true` فقط. سطر السجل: `[fx] start want=… held: …` (`held` = ما أنشأه التطبيق فعلاً).
- **(0.5.1) Auto headroom:** `الفعلي = min(preamp, −max(gains))` في Dart (`headroomPreamp`، `deviceLevels`، `preampFor`) على مسار System وDP (input gain) ونسخ خانات المخارج؛ افتراضي مفعّل بمفتاح. **حدّه:** يعتمد على أعلى نطاق منفرد لا على مجموع النطاقات المتداخلة (E-13).
- **(0.5.1) Throttle:** `lib/throttle.dart` — إرسال 50 ms، حفظ 400 ms، تفريغ عند `onChangeEnd`؛ الأفعال المنفصلة فورية (`_edit`). Kotlin: `persistSoon()` 300 ms وبثّ عند تغيّر مرئي فقط.

### 4.4 EngineService (Kotlin)

- `ACTION_STOP` = `com.directionalaudio.directional_audio.STOP_ENGINE`، القناة `"engine"`، رقم الإشعار `42`.
- `startForeground` بنوع `mediaPlayback` على API 29+. النصوص (العنوان/النص/زر الإيقاف) تأتي من Dart وتُخزَّن في prefs ليعمل بعد إعادة التشغيل.
- عند البدء: `stateListener` ثم `markService(true)` ثم `restoreIfEmpty()` ثم `watchRoutes()`. نص الإشعار يتبدل إلى نص Bypass (مُترجَم من Dart، مخزّن في prefs `n_bypass`) أثناء Bypass. زر الإيقاف يستدعي `setWanted(false)`. `START_STICKY`.

### 4.8 النواة C++ (`native/cpp`، v0.5.0)

- **قواعد صارمة (قرار 2026-11-26):** لا تخصيص ذاكرة ولا أقفال ولا تسجيل ولا ملفات داخل مسار الصوت؛ **لا `-ffast-math`**؛ الإشارة float والحسابات والتصميم والمراجع double؛ **كل نواة لها مرجع ومتجهات golden** من Python/scipy (`tools/gen_golden.py` ← `test/golden.h`)؛ SIMD عبر vectors عامة لا inline asm (الاستثناء: ضبط flush-to-zero).
- **البنية:** `include/da_core.h` (الواجهة)، `src/kernels.cpp` (`sosProcess` float، `sosProcessD` double-state — **هو المعتمد للمعادل (F-01)**، `sosProcessRef`، `firRef`، `firSimd`)، `src/bench.cpp`، `src/da_core.cpp` (معلومات، `enableFlushToZero`)، `jni/da_jni.cpp` (`RegisterNatives` للصنف `com/directionalaudio/directional_audio/NativeCore`: `nativeInfo`، `nativeBench`)، `CMakeLists.txt` (على Android مكتبة مشتركة `dacore`؛ على المضيف مكتبة ساكنة + `da_tests`؛ دائماً `-O3` لأن AGP يبني release كـRelWithDebInfo — F-03).
- **32-bit:** NEON شرط أساسي (NDK يبنيه افتراضياً — F-02). `FPSCR` bit 24 لـFTZ.
- **الاختبارات:** `bash ci/cpp_tests.sh` (g++ وclang++ Release + sanitizers حيث تتوفر) = 53 فحصاً، تعمل في `build.yml` وعلى الصندوق.
- **الجسر:** `NativeCore.kt` (لا يرمي: الأخطاء ترجع `ok=0;error=…`) والصيغة `k=v;k=v` تُحلَّل في Dart (`parseKv`).
- **الأداء:** `coreBench` يعمل على خيط خلفي بأولوية `URGENT_AUDIO`، وقياس واحد في الوقت. **قياس J7 (جولة 1، E-09):** FIR 4 فلاتر ≈ 840–850 MMAC/s؛ 256 tap ≈ 6.5% من نواة (تقدير 7.1 ≈ 26%)؛ المعادل 10 نطاقات ≈ 3.5–4.7%. **القرار (بعد جولتين): FIR مباشر حتى 256 tap لـ4 فلاتر؛ 7.1 الكامل يبدأ بـ128 tap (طور أدنى + ITD)؛ 512 لا؛ FFT-مقسّم يُؤجَّل لمحاكاة الغرفة.** المعادل بحالة double. **المقياس:** الزمن المتواصل (مستقر ±1%) هو الموثوق؛ `paced cpu%` يتأرجح حتى ×2 بسبب تردد المعالج. **قاعدة المشغّل:** ring buffer ≥ 50–100 م ث بين خيط المعالجة ونداء الإخراج.

### 4.5 الجسر Flutter ↔ Kotlin

- **MethodChannel `directional/eq`:** `start, setLevels(+profile), dpProbe, dpStart, dpGains(+profile), setEnabled, stop, deviceInfo, fxStart, fxSet, fxStop, svcStart(+bypass), svcStop, status, notifStatus, notifRequest, batteryIgnored, batteryRequest, tone, toneStop` و**(v0.4)** `outAssign, outUnassign, outSync, lockSet, retry` و**(v0.4.1)** `logGet` (يعيد `{header, text}`)، `logClear`، `logAdd(tag,msg)`، و**(v0.5.0)** `coreInfo` (يعيد `{raw, abis}`) و`coreBench(kernel,taps,block,rtMs)` (يعيد نصاً `k=v;…`)، و`retry` يقبل `reason` (`manual` / `app resume` / `output changed` / `restored after process restart`).
- **EventChannel `directional/status`:** يبث حالة المحرك من `EngineHub.emit()` إلى `EngineApi.stream()`. حقول الحالة (v0.4): `profile, switchSeq, locked, bypass, output{key,type,name}, assignments[]` إضافة للحقول السابقة؛ و`outSync` يضيف `switched`.
- **سجل الأحداث (v0.4.1):** وسوم: `proc` (بدء العملية/استعادة)، `svc`، `device` (إضافة/إزالة جهاز صوت)، `route` (المخرج الأساسي + القرار + قائمة المخارج)، `switch`، `profile`، `slot`، `lock`، `eq`، `fx`، `rebuild`، `control`، `bypass`، `retry`، `app`، `log`. **لا يُكتب شيء من مسار الصوت** (أحداث نادرة فقط) فلا أثر على السرعة؛ كتابة الملف على خيط خلفي واحد.
- **أخطاء:** الأخطاء تعود كـ `PlatformException('EQ_ERROR', …)`؛ فشل Dynamics الصريح يعود `DP_FAILED`.

### 4.6 صلاحيات AndroidManifest (`native/AndroidManifest.xml`)

`MODIFY_AUDIO_SETTINGS`، `FOREGROUND_SERVICE`، `FOREGROUND_SERVICE_MEDIA_PLAYBACK`، `POST_NOTIFICATIONS` (API 33+، طلب وقت التشغيل)، `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`. الخدمة `.EngineService` بنوع `mediaPlayback`، `exported=false`.

### 4.7 معرّفات المؤثرات (UUIDs)

| المؤثر | UUID |
|---|---|
| Equalizer | `0bed4300-ddd6-11db-8f34-0002a5d5c51b` |
| BassBoost | `0634f220-ddd4-11db-a0fc-0002a5d5c51b` |
| Virtualizer | `37cc2c00-dddd-11db-8577-0002a5d5c51b` |
| LoudnessEnhancer | `fe3199be-aed0-413f-87bb-11260eb63cf1` |
| DynamicsProcessing | `7261676f-6d75-7369-6364-28e2fd3ac39e` |

(Virtualizer UUID صُحِّح بعد فحصه على المحاكي — انظر الدفتر.)

## 5. خريطة المستودع

```
lib/                      واجهة Flutter (≈3,000 سطر)
  main.dart               نقطة الدخول، الثيم، اللغة
  shell.dart              التنقل السفلي (EQ / Effects / Tools / Settings) + resumeIfWanted
  eq_screen.dart          شاشة EQ: 10 نطاقات، ملفات، منتقي النوع System/Dynamics/Auto، بطاقة المخرج والتعيين والقفل، شريط Bypass
  eq_model.dart           EqProfile، kBandFreqs (31.25…16000 Hz)، ±12 dB، ملفات builtin، استيراد/تصدير GraphicEQ
  effects_screen.dart     Bass / Virtualizer / Loudness
  tools_screen.dart       أدوات: اختبار القنوات (tone)، بطاقة المحرك، تقرير الجهاز
  engine.dart             EqEngine (apply/assign/resync), FxEngine, EngineApi, EngineStatus (+OutputRef/Assignment), ToneEngine, DeviceInfo
  engine_screen.dart      شاشة المحرك: مفتاح الخدمة + حالة حية (ملف/قفل/Bypass) + قائمة التعيينات + إشعارات + بطارية
  device_report.dart      تقرير القدرات (yes/no/needs N)
  device_info_screen.dart شاشة معلومات الجهاز مع التقرير القابل للنسخ
  settings_screen.dart / language_sheet.dart
  throttle.dart           (0.5.1) throttle للإرسال والحفظ أثناء سحب السلايدر
  store.dart              تخزين SharedPreferences (user, working, selected, enabled, backend, lang, fx)
  strings.dart            L10n: جداول 5 لغات + fallback إنجليزي (≈ 900 سطر)
  app_info.dart           kAppVersion = '0.5.1'
  core_bench.dart         نماذج `CoreInfo`/`BenchResult`/`BenchCase`، `parseKv`، `CoreApi` (info/bench)، `kBenchSuite`
  core_bench_card.dart    بطاقة «اختبار سرعة النواة» في تبويب الأدوات
  event_log_card.dart     بطاقة سجل الأحداث (عرض آخر 40 سطراً، نسخ الكل مع ترويسة الجهاز، تحديث، مسح)
native/                   ملفات Kotlin والـManifest (تُنسخ إلى android/ عند البناء)
  EngineHub.kt · EngineService.kt · MainActivity.kt · AndroidManifest.xml
  EffectHealth.kt         (0.5.1) حالة لكل مؤثر created/applied/control وسبب Bypass؛ بلا Android (اختُبر JUnit)
  NativeCore.kt           جسر JNI (تحميل `dacore` مرة واحدة، لا يرمي استثناءً)
  cpp/                    نواة C++ (انظر §4.8) تُنسخ إلى android/app/src/main/cpp عند البناء، وتُبنى بـCMake لـ3 معماريات
  EventLog.kt             سجل أحداث دائري (300 سطر) بملف files/events.log يبقى بعد قتل العملية؛ بلا Android (اختُبر JUnit)؛ الكتابة على خيط خلفي
  OutputRouting.kt        منطق نقي بلا Android: أولوية المخرج، المفتاح، متى يُبدَّل الملف، جدول إعادة المحاولة
  test/OutputRoutingTest.kt (10) · test/EventLogTest.kt (7) · test/NativeCoreTest.kt (2) · test/EffectHealthTest.kt (9)   اختبارات JUnit (28) (تُنسخ إلى android/app/src/test عند البناء)
test/                     9 ملفات اختبار Dart، 101 اختبار كلها تنجح (منها `throttle_test.dart` الجديد)
tools/gen_golden.py       يولّد متجهات golden (scipy) إلى native/cpp/test/golden.h
tools/fetch_sadie.sh      يحمّل مجموعتَي SADIE II (D1 KU100 وD2 KEMAR) عند الطلب. Apache-2.0، البيانات غير مخزَّنة بالمستودع
tools/hrtf_render.py      مرجع Python لاستماع HRTF (يصبح golden لنواة HRTF): جولة 1 جاف، `--round2` غرفة محاكاة، `--round3` محتوى مألوف + مجال 6 مكبرات + غرفة مصلَّحة (+DF-EQ: بلا أثر على KEMAR D2)، `--selftest` بلا بيانات
tools/check_ext.py        فحص موضوعي لملفات tour المُسلَّمة (IACC بين الأذنين، الإزاحة، محتوى الترددات العالية)؛ لا يقيس الخروج من الرأس
tools/check_round3.py     فحص موضوعي لملفات الجولة 3 قبل تسليمها (مستويات، قص، توازن L/R، إشارات الطرق لكل اتجاه، توازن الأطياف)؛ شرط التسليم
tools/box_round3.sh       سكربت الصندوق: `--selftest` ثم `--round3` ويضع الملفات بـ`$DS_ART` (`client.sh run -t 560 -f tools/box_round3.sh`)
tools/loudness.py          قياس الشدة BS.1770-4 (LUFS) + true-peak + limiter + مطابقة شدة عائلة ملفات الاستماع؛ `--selftest` (EBU 3341)؛ مرجع Python لنواة C++ لاحقاً
ci/
  prepare_android.sh      يولّد android/ (غير مُلتزَم به) ويُسقط native/*.kt فوقه، وينسخ مفتاح التوقيع الثابت إلى ~/.android/debug.keystore، وينسخ native/cpp ويضيف كتلة CMake إلى build.gradle (تُحذف وتُضاف من جديد كل مرة؛ ABIs محصورة بـ3)
  check_signing.sh        يفشل إن لم يكن الـAPK موقّعاً بالمفتاح التجريبي الثابت (يُشغَّل في build.yml)
  check_native_libs.sh    يفشل إن غاب `libdacore.so` لـarmeabi-v7a أو arm64-v8a من الـAPK
  check_apk_manifest.sh   (0.5.1) `aapt dump badging`: minSdk=21 والصلاحيات الخمس بالضبط (لا زيادة ولا نقص)
  check_docs_version.sh   (0.5.1) يفشل إن لم يذكر CHECKPOINT/MANIFEST النص الكامل `X.Y.Z+N` من pubspec.yaml أو لم يطابق kAppVersion
  cpp_tests.sh            يبني ويشغّل اختبارات C++ على المضيف (gcc/clang، Release + sanitizers)
  test-signing/debug.keystore   مفتاح تجريبي **علني** (alias androiddebugkey، كلمة السر android) — للتجارب فقط، لا للنشر
  devshell/               صندوق البناء التفاعلي (client.sh, loop.sh, bin/emu, bin/dsync …)
.github/workflows/
  build.yml               CI على push إلى main: analyze + test + build APK
  dev-shell.yml           الصندوق التفاعلي على فرع dev-shell
docs/                     هذه الملفات (MANIFEST، CHECKPOINT، NOTEBOOK، IDEAS_REGISTRY، EXPERIMENTS، AUDIT، RISKS، HANDOFF)
pubspec.yaml              الاسم directional_audio، 0.5.1+8، تبعية وحيدة: shared_preferences ^2.2.3
```

> مجلد `android/` **غير موجود في المستودع**؛ يُولَّد في كل بناء بـ `ci/prepare_android.sh`.

## 6. البناء والاختبار والنشر

### 6.1 لا Flutter في بيئة Claude
البناء والاختبار يجريان على صندوق GitHub Actions («dev-shell») أو على CI.

### 6.2 Dev-shell
```
ci/devshell/client.sh start [branch]            يبدأ جلسة (يدفع فرع dev-shell) وينتظر الجاهزية
ci/devshell/client.sh run [-t secs] 'cmd'       ينفذ أمراً على الصندوق (مهلة افتراضية 900 ث)
ci/devshell/client.sh run [-t secs] -f file.sh  نفس الشيء من ملف
ci/devshell/client.sh wait <seq> [secs]         ينتظر نتيجة أمر ما زال يعمل
ci/devshell/client.sh art <seq> [dir]           ينزّل ما تركه الأمر في $DS_ART  (يهبط في <dir>/art/<000seq>/)
ci/devshell/client.sh status | stop
```
- يعمل عبر فرعي git `shell-in`/`shell-out`. **الصندوق يستنسخ فرعاً مدفوعاً**، لذا يجب عمل commit وpush أولاً.
- الصندوق يخمل ويُغلق بعد **720 ثانية**. انسخ الـAPK إلى `$DS_ART` (= `/tmp/ds-art`) **في نفس الأمر** ثم نزّله بـ `art`.
- متغير `DS_TRAILERS` يضيف أسطر trailers لرسائل commit التي ينشئها السكربت.
- **المستودع عام:** لا تضع أسراراً في أوامر dev-shell أبداً (الأوامر والمخرجات علنية).
- الأداة `emu` على الصندوق: `emu start 34` (محاكي أندرويد 14)، `install`, `launch`, `shot NAME`, `ui`, `tap X Y`, `tapt 'text'`, `key BACK`, `sh`, `crash`, `logclear`. أخطاء Kotlin تُقرأ من `/tmp/kotlin-daemon*.log`.
- **لتحديث الصندوق بآخر ما دُفع:** `git fetch -q origin main && git reset -q --hard origin/main` (`git pull` يفشل: «divergent branches»). JDK 17: `export JAVA_HOME=$JAVA_HOME_17_X64`.
- `emu`: `emu tapt 'System'` قد يضغط عنصراً خاطئاً (يطابق الوصف الكامل)؛ استعمل إحداثيات المنتقي. العناصر خارج الشاشة لا تظهر في `emu ui` فيلزم التمرير بـ`emu sh 'input swipe ...'`.
- Flutter **3.22.0** / Dart **3.4**. الزمن: بناء ≈ 20–135 ث (أول بناء بالنواة ≈ 3.5 د لتنزيل NDK 23.1 وCMake 3.18.1). يلزم **JDK 17** لـGradle 7.x (الافتراضي على الصندوق JDK 25 ويفشل).
- بعد تغيير في إعداد NDK/CMake/ABIs على صندوق فيه بناء سابق: `rm -rf build android/app/build android/app/.cxx` قبل البناء، وإلا بقيت مخرجات قديمة في الـAPK (مثلاً مكتبة x86).
- فحص التفكيك: استعمل مكتبة **غير مجرّدة** من `android/app/.cxx/**/obj/<abi>/libdacore.so` مع `llvm-objdump` من NDK؛ المكتبة داخل الـAPK مجرّدة وتعطي تفكيكاً مشوّهاً.

### 6.3 CI (`build.yml`)
يعمل على push إلى `main` (إلا إن احتوت الرسالة `[skip ci]`): JDK 17 + Flutter 3.22.0 → `prepare_android.sh` → **اختبارات C++ على المضيف** → `flutter analyze` → `flutter test` → **اختبارات Kotlin** (`cd android && ./gradlew :app:testDebugUnitTest`) → `flutter build apk --release` → **`ci/check_native_libs.sh`** (المكتبة لـv7a وarm64) → **`ci/check_signing.sh`** (التحقق من بصمة المفتاح الثابت) → **`ci/check_apk_manifest.sh`** (minSdk 21 + الصلاحيات) → **`ci/check_docs_version.sh`** (إصدار الوثائق؛ يعمل قبل البناء) → **Lint NewApi** (`:app:lintDebug`؛ يفشل على أي استدعاء API أعلى من 21 بلا حارس. تنبيه: `@TargetApi` يكتم الفحص عن المستدعين). `prepare_android.sh` يثبّت `minSdk = 21` صراحةً (افتراض Flutter 3.22.0 كان 21 أصلاً) → رفع الـAPK كـartifact. **حالياً كل الـcommits تحمل `[skip ci]`** والبناء يجري على dev-shell.

### 6.4 اصطلاح الـcommit
- نهاية الرسالة: `[skip ci]`.
- ثم السطران:
  ```
  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01WnhsQLhoQH9u8qQj3g3MMd
  ```
- نص الـcommit بالإنجليزية.
- **(منذ 2026-11-27، من AU-02)** وثائق الإصدار تُرفع **في commit الإصدار نفسه** (لا بعده)، وكل إصدار يُوسَم `vX.Y.Z` على commit الإصدار.

### 6.5 تسليم الـAPK للمستخدم
يُبنى على dev-shell، يُنسخ إلى `$DS_ART`، يُنزَّل، ويُرسل عبر `SendUserFile`. اسم الملف: `directional-audio-vX.Y.Z.apk`.
- **التوقيع (منذ 0.4.1):** كل البناءات توقَّع بالمفتاح التجريبي الثابت، فتُثبَّت النسخ فوق بعضها. قبل 0.4.1 كان لكل صندوق مفتاح مختلف. **لا تُغيّر `ci/test-signing/debug.keystore`** وإلا انكسر التحديث على هاتف المستخدم. المفتاح علني؛ النشر الحقيقي بمفتاح سري لاحقاً.
- `emu launch` يحتاج اسم الحزمة: `emu launch com.directionalaudio.directional_audio`. لقتل العملية على المحاكي: `emu sh 'su 0 kill -9 $(pidof com.directionalaudio.directional_audio)'`.

## 7. اصطلاحات الكود

- **L10n:** الجداول الثابتة للغات الخمس، fallback إنجليزي. الاختبارات تفرض تطابق **المفاتيح** و**العناصر النائبة** `{x}` بين اللغات. في العربية تُكتب عزلات bidi كـ `⁦ … ⁩` (LTR isolate) حول الأرقام ونطاقات الترددات.
- **كل قراءة من التخزين دفاعية:** البيانات التالفة ترجع إلى الافتراضي.
- **الاختبارات تحاكي القنوات:** `directional/eq` (MethodChannel) و`directional/status` (قناة الطرق الخاصة بالـEventChannel).
- في الاختبارات: نافذة طويلة (tall viewport) لقائمة EQ الكسولة؛ `pump(500ms)` ثم `settle` بعد تأخير 400 ms في تشغيل الخدمة.
- Kotlin: اسم وسيط `catch` يجب ألا يكون `_`؛ `release()` يتعارض مع `FlutterActivity.release()` فسُمّي `releaseEq()`.

## 8. أجهزة الاختبار (للاختبار فقط، لا ارتباط)

| الجهاز | المواصفات | الحالة |
|---|---|---|
| Samsung Galaxy J7 Pro (SM-J730F) | أندرويد 9 (API 28)، **armeabi-v7a فقط (32-bit)**، مخرج 48000 Hz / 240 إطار، Equalizer النظام **5 نطاقات** ±15 dB، 23 مؤثراً منها Samsung SoundAlive+/MySpace/MySound/SoundBoosterPlus/VR360Audio وAOSP Dynamics Processing | الجهاز الرئيسي للاختبار (استماع E-14 عليه بسلك 3.5 ملم مع FX-03، 2026-12-01) |
| POCO C71 | أندرويد 15 Go (بحسب ملف ChatGPT) | تقرير الجهاز لم يصل بعد |
| محاكي أندرويد 14 (API 34) على dev-shell | لا يمكنه محاكاة توصيل سماعة | للتحقق من البناء والواجهة والخدمة |
| سماعة FX-03 (ألعاب، ≈ $8) | 3.5mm + USB-A، ستيريو، 40mm | سماعته الأساسية. يعدّلها بنفسه في Wavelet (Legacy FX) |

الأدوات الأخرى عنده: Samsung Sound Assistant (فيه خيار Dolby Atmos)، Wavelet. لاحظ تسرّباً بين القنوات (يعزو السبب للهاتف لا للسماعة).

## 9. المصادر الخارجية

- **ملف ChatGPT:** `AUDIO_ENGINE_MASTER_LOGNEW.md` (مُرفق من المستخدم). يتضمن طبقات البرمجة، خطة المسارات، مسار «الهندسة العكسية السلوكية» (DSP فقط، ليس هندسة شرائح).
- **محادثة Gemini:** 84 صفحة PDF (نسخة نظيفة محفوظة في scratchpad الجلسة السابقة). سجل Gemini النهائي أسقط عدة أفكار وردت في المحادثة (موسومة «مسقطة من سجل Gemini» في السجل). Gemini اعترف بأن سياقه لا يتضمن الـPDF كاملاً.

## 10. مصطلحات

- **HRTF:** Head-Related Transfer Function — دوال تحاكي كيف تعدّل الرأس والأذن الصوت حسب الاتجاه.
- **DP:** DynamicsProcessing (API 28+).
- **MBC:** Multiband Compressor داخل DP.
- **Tier / T1…T5:** طبقة الوصول إلى الصوت (القسم 4.1).
- **Session 0:** الخلط العام للنظام (مؤثرات تُطبَّق على كل الصوت إن سمح الجهاز).
- **Golden vectors:** متجهات مرجعية تُقارن بها نواة C++ خارج الجهاز.
- **Bypass:** تجاوز المعالجة (حماية عند فشل الـDSP).
- **EngineParams / AudioSource:** عقد مقترح بين طبقة التحكم والنواة (انظر السجل والـCHECKPOINT).

## 11. سجل تغييرات المانيفست

- 2026-11-21: إنشاء الملف (v0.3.0).
- 2026-11-24: تحديث لـv0.4.0 (OutputRouting، جدول المخرجات، Bypass، قنوات جديدة، اختبارات Kotlin في CI، ملاحظات الصندوق).
- 2026-11-25: تحديث لـv0.4.1 (التوقيع الثابت، EventLog، قنوات `logGet/logClear/logAdd` و`retry(reason)`، `EXPERIMENTS.md`).
- 2026-11-26: تحديث لـv0.5.0 (النواة C++ §4.8، `NativeCore.kt`، `coreInfo/coreBench`، بطاقة القياس، خطوات CI الجديدة، قرارات 2026-11-26 مؤكدة، ملاحظات الصندوق F-02…F-04).
- 2026-11-27 (13:23): القرار 9 «الجوهري أولاً»؛ باكلوغ الواجهة مؤجّل (`CHECKPOINT` §5ب)؛ تجربتان جديدتان E-11 وE-12 في `EXPERIMENTS.md`.
- 2026-11-27: ملف جديد `AUDIT.md` (سجل التدقيق) بعد فحص مراجعة ChatGPT لـv0.5.0 على الكود؛ قاعدة «وثائق الإصدار مع commit الإصدار + وسم الإصدار» (§6.4)؛ E-08 ثبت وE-10 جديدة في `EXPERIMENTS.md`.
- 2026-11-29: تحديث لـv0.5.1+8 (EffectHealth، إنشاء FX كسول، Auto headroom، throttle، بوابات CI: lint/minSdk/صلاحيات/إصدار الوثائق، `pubspec.lock` مُلتزَم به). أُزيل التقييد «Bypass يغطي EQ فقط». وسم الإصدار بانتظار المستخدم (403).
- 2026-11-30: أداتان جديدتان `tools/fetch_sadie.sh` و`tools/hrtf_render.py` (استماع HRTF، لا تغيير بالتطبيق)؛ تجربة جديدة E-14 (HRTF جاف لم يُخرج الصوت من الرأس)؛ «Room Simulation» ترتفع من ⏸ إلى 🔬 في `IDEAS_REGISTRY`.
- 2026-12-01: أداة `tools/check_ext.py`؛ **ملف جديد `docs/RISKS.md`** (سجل العوائق المتوقعة، 27 بنداً)؛ E-14 يُضاف له بحث الأسباب وقياس IACC للملفات المُسلَّمة؛ لا تغيير بالكود ولا بالتطبيق.
- 2026-12-01 (15:40): **ملف جديد `docs/HANDOFF.md`** بطلب المستخدم (مذكرة التسليم لمحادثة جديدة، تُستبدل كل مرة، فيها متى أقول «افتح محادثة جديدة» والجملة الجاهزة)؛ `CHECKPOINT.md` §8 يبدأ بها.
- 2026-12-04: أداتان `tools/check_round3.py` و`tools/box_round3.sh`؛ `hrtf_render.py` يضيف `--round3` (باب + EDM اصطناعي، 6 مكبرات افتراضية، `HrirSet(symmetrize=False)`، `HrirSet.df_equalized()`، `Room(tail_hp_hz, equal_ears)`)؛ `RISKS.md` صار 29 عائقاً (R-28/R-29). **14:10:** commit `b9c3eca` يربط الإصلاحات بـ`round3()`؛ الجولة 3 ب سُلِّمت (7 ملفات)؛ DF-EQ بلا أثر على KEMAR D2 فسُحبت ملفاتها؛ بانتظار حكم استماعه.
- 2026-12-05: أداة جديدة `tools/loudness.py` (قياس الشدة والـlimiter بمعيار BS.1770-4؛ مرجع Python لنواة C++)؛ سُلِّمت نسخة `_loud` (S0..S4 عند −14 LUFS، K2 +6.67 dB) بعد حكم المستخدم: S2/K2 «أسطورية»؛ `RISKS.md` صار 31 عائقاً (R-30 الشدة، R-31 وعد «أي ستيريو تكفي»، تحديث R-07)؛ أفكاره الست بـIDEAS §2؛ لا ملف حفظ جديد.
