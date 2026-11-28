package com.directionalaudio.directional_audio

import android.annotation.TargetApi
import android.content.Context
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.media.audiofx.AudioEffect
import android.media.audiofx.BassBoost
import android.media.audiofx.DynamicsProcessing
import android.media.audiofx.Equalizer
import android.media.audiofx.LoudnessEnhancer
import android.media.audiofx.Virtualizer
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.flutter.plugin.common.EventChannel
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors

/**
 * Owns every live audio effect, so they outlive the activity and can be rebuilt after the sound output
 * changes (headphones plugged in or out, Bluetooth connecting) or after the service is restarted.
 *
 * Two equalizer back ends share one slot ([eqKind]):
 *  - "system": android.media.audiofx.Equalizer (few bands on most phones, works on old Android)
 *  - "dynamics": DynamicsProcessing, Android 9+, one real band per UI band plus a limiter
 * Whatever the user last asked for is kept in plain fields and saved to SharedPreferences, so
 * [rebuild] can recreate everything from scratch.
 */
object EngineHub {
    private const val PREFS = "engine_state"
    private val FX_NAMES = listOf("bass", "virt", "loud")

    /** The system's effect type UUIDs (what AudioEffect.queryEffects lists) for each of [FX_NAMES]. */
    private val FX_TYPES = mapOf(
        "bass" to "0634f220-ddd4-11db-a0fc-0002a5d5c51b",
        "virt" to "37cc2c00-dddd-11db-8577-0002a5d5c51b",
        "loud" to "fe3199be-aed0-413f-87bb-11260eb63cf1"
    )

    private var appCtx: Context? = null
    private val main = Handler(Looper.getMainLooper())

    @Volatile
    var sink: EventChannel.EventSink? = null

    // live effect objects
    private var eq: Equalizer? = null
    private var dp: DynamicsProcessing? = null
    private var bass: BassBoost? = null
    private var virt: Virtualizer? = null
    private var loud: LoudnessEnhancer? = null

    // what the user asked for (this is what gets saved and replayed)
    private var eqKind = "none" // "none" | "system" | "dynamics"
    private var eqEnabled = false
    private var sysSession = 0
    private var sysLevels: List<Int> = emptyList()
    private var dpCenters: List<Double> = emptyList()
    private var dpGains: List<Double> = emptyList()
    private var dpPreamp = 0.0
    private var fxActive = false
    private val fxOn = hashMapOf("bass" to false, "virt" to false, "loud" to false)
    private val fxVal = hashMapOf("bass" to 0, "virt" to 0, "loud" to 0)

    // rolling event log (see EventLog): evidence for tests on real phones
    private var log: EventLog? = null
    private val logIo = Executors.newSingleThreadExecutor { r -> Thread(r, "da-eventlog").also { it.isDaemon = true } }
    @Volatile
    private var loggedBypass: String? = null

    private var running = false
    private var wanted = false
    private var lastError: String? = null
    private var lastRebuildMs = 0L
    private var eqBands = 0

    // per-output profiles. The table lives here (not in Dart) because an output can change while the service
    // runs without any screen. Dart only edits it. "levels" are the millibel values for the system equalizer,
    // computed by Dart (it owns that maths), so a slot is applied without any calculation here.
    private class Slot(
        val key: String,
        val type: Int,
        val name: String,
        val profile: String,
        val gains: List<Double>,
        val preamp: Double,
        val levels: List<Int>
    )

    private val slots = LinkedHashMap<String, Slot>()
    private var profile = "" // name of the profile last applied ("" = never told)
    private var locked = false // manual lock: no automatic profile switch on output changes
    private var lastKey: String? = null // main output the last time we looked
    private var switchSeq = 0 // grows each time a profile was switched automatically (not saved)

    // bypass: the user wants processing but the sound is passing through untouched. What we know about each effect
    // (created / applied / controlled) lives in [health]; the bypass reason is derived from it, for the effects
    // the user actually wants, so one effect's trouble can neither hide nor fake another's.
    private val health = EffectHealth()
    private var retryAttempt = 0

    /** Set by the service so the notification can show the bypass state. Called on the main thread. */
    @Volatile
    var stateListener: ((String?) -> Unit)? = null

    // route watching
    private var watching = false
    private var watchStartedMs = 0L
    private var devCb: Any? = null
    private val routeRunnable = Runnable { onRouteChange() }
    private val retryRunnable = Runnable { rebuild() }

    fun init(c: Context) {
        if (appCtx == null) {
            appCtx = c.applicationContext
            try {
                log = EventLog(File(c.applicationContext.filesDir, "events.log"), io = { logIo.execute(it) })
            } catch (ignored: Exception) {
            }
            try {
                val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                wanted = p.getBoolean("wanted", false)
                loadAssignments(p.getString("state", null))
            } catch (ignored: Exception) {
            }
            logAdd("proc", "process started: wanted=$wanted slots=${slots.size} locked=$locked lastKey=${lastKey ?: "-"}")
        }
    }

    // ---------------------------------------------------------------- event log

    fun logAdd(tag: String, msg: String) {
        try {
            log?.add(tag, msg)
        } catch (ignored: Exception) {
        }
    }

    fun logText(): String = log?.text() ?: ""

    fun logClear() {
        log?.clear()
        logAdd("log", "cleared")
    }

    /** Who/what produced the log: app build, phone, Android version and CPU type. */
    fun logHeader(): String {
        val abi = if (Build.VERSION.SDK_INT >= 21) Build.SUPPORTED_ABIS.firstOrNull() ?: "?" else "?"
        return "${Build.MANUFACTURER} ${Build.MODEL} | Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT}) | $abi"
    }

    private fun desc(o: OutputRouting.Out) = "${o.type}:${o.name}"

    // ---------------------------------------------------------------- status for the UI

    fun markService(v: Boolean) {
        if (running != v) logAdd("svc", "service running=$v")
        running = v
        if (!v) maybeUnwatch()
        emit()
    }

    /** "The user wants the service running": survives process death so the app can restart it. */
    fun setWanted(v: Boolean) {
        if (wanted != v) logAdd("svc", "wanted=$v")
        wanted = v
        try {
            appCtx?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.edit()?.putBoolean("wanted", v)?.apply()
        } catch (ignored: Exception) {
        }
        emit()
    }

    /** Every output the system lists right now. */
    private fun currentOutputs(): List<OutputRouting.Out> {
        val out = ArrayList<OutputRouting.Out>()
        val c = appCtx
        if (c != null && Build.VERSION.SDK_INT >= 23) {
            try {
                val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
                for (d in am.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                    out.add(OutputRouting.Out(d.type, d.productName?.toString() ?: ""))
                }
            } catch (ignored: Exception) {
            }
        }
        return out
    }

    /** The effects the user wants processing from right now: "eq" and/or "bass", "virt", "loud". */
    private fun wantedEffects(): List<String> {
        val w = ArrayList<String>()
        if (eqKind != "none" && eqEnabled) w.add("eq")
        if (fxActive) for (k in FX_NAMES) if (fxOn[k] == true) w.add(k)
        return w
    }

    /** Why the sound is not being processed although the user wants it ("create_failed" / "control_lost"), or null. */
    private fun bypassReason(): String? = health.reason(wantedEffects())

    /** A successful operation: an old error message no longer describes the present (unless a bypass is still on). */
    private fun noteOk() {
        if (bypassReason() == null) lastError = null
    }

    /**
     * After the user switched something on/off or an effect came or went: start the return rule when the sound
     * should be processed but is not (and nothing is being retried yet), stop it when everything is fine.
     */
    private fun reviewBypass() {
        if (bypassReason() == null) {
            if (retryAttempt != 0) cancelRetry()
        } else if (retryAttempt == 0) {
            scheduleRetry()
        }
    }

    fun bypass(): String? = bypassReason()

    fun status(): Map<String, Any?> {
        val outs = currentOutputs()
        val cur = OutputRouting.primary(outs)
        val assigned = ArrayList<Map<String, Any>>()
        for (s in slots.values) {
            assigned.add(mapOf("key" to s.key, "type" to s.type, "name" to s.name, "profile" to s.profile))
        }
        return mapOf(
            "service" to running,
            "wanted" to wanted,
            "eqKind" to eqKind,
            "eqEnabled" to eqEnabled,
            "eqBands" to eqBands,
            "fxActive" to fxActive,
            "outputs" to outs.map { mapOf("type" to it.type, "name" to it.name) },
            "error" to lastError,
            "rebuiltAt" to lastRebuildMs,
            "profile" to profile,
            "switchSeq" to switchSeq,
            "locked" to locked,
            "bypass" to bypassReason(),
            "output" to (if (cur == null) null else mapOf(
                "key" to OutputRouting.key(cur), "type" to cur.type, "name" to cur.name
            )),
            "assignments" to assigned
        )
    }

    fun emit() {
        val m = status()
        val b = m["bypass"] as String?
        if (b != loggedBypass) {
            logAdd("bypass", "${loggedBypass ?: "none"} -> ${b ?: "none"} (${health.describe()})")
            loggedBypass = b
        }
        main.post {
            try {
                sink?.success(m)
            } catch (ignored: Exception) {
            }
            try {
                stateListener?.invoke(m["bypass"] as String?)
            } catch (ignored: Exception) {
            }
        }
    }

    // ---------------------------------------------------------------- system equalizer

    fun eqMap(e: Equalizer): Map<String, Any> {
        val n = e.numberOfBands.toInt()
        val range = e.bandLevelRange
        val centers = ArrayList<Double>()
        val lows = ArrayList<Double>()
        val highs = ArrayList<Double>()
        for (i in 0 until n) {
            val b = i.toShort()
            centers.add(e.getCenterFreq(b) / 1000.0)
            val r = e.getBandFreqRange(b)
            lows.add(r[0] / 1000.0)
            highs.add(r[1] / 1000.0)
        }
        return mapOf(
            "bands" to n,
            "minLevel" to range[0].toInt(),
            "maxLevel" to range[1].toInt(),
            "centers" to centers,
            "lows" to lows,
            "highs" to highs
        )
    }

    /** The live system equalizer's bands, or null when none is running. */
    fun systemEqMap(): Map<String, Any>? {
        val e = eq ?: return null
        return eqMap(e)
    }

    fun startSystem(session: Int): Map<String, Any> {
        releaseEq()
        releaseDp()
        eqKind = "none"
        health.clear("eq")
        val e = try {
            Equalizer(0, session)
        } catch (t: Throwable) {
            logAdd("eq", "system create FAILED session=$session: ${t.message ?: t.javaClass.simpleName}")
            throw t
        }
        e.enabled = false
        eq = e
        health.created("eq", true)
        watchControl(e, "eq")
        eqKind = "system"
        eqEnabled = false
        sysSession = session
        eqBands = e.numberOfBands.toInt()
        lastError = null
        logAdd("eq", "system started session=$session bands=$eqBands")
        reviewBypass()
        persist()
        watchRoutes()
        emit()
        return eqMap(e)
    }

    /** [profileName]: which saved profile these levels come from, so the hub knows what is applied. */
    fun setSysLevels(levels: List<Int>, profileName: String? = null) {
        val errBefore = lastError
        val profBefore = profile
        sysLevels = levels
        noteProfile(profileName)
        try {
            applySysLevels()
            noteOk()
        } catch (e: Exception) {
            lastError = e.message ?: e.javaClass.simpleName
        }
        afterSliderApply(errBefore, profBefore)
    }

    /**
     * A slider tick (AU-26): saving the whole state and building the status (it asks AudioManager for the devices) on
     * every tick is wasteful, so the save is merged into one a moment later, and the status is only pushed when
     * something visible changed (the error text or the applied profile).
     */
    private fun afterSliderApply(errBefore: String?, profBefore: String) {
        persistSoon()
        if (lastError != errBefore || profile != profBefore) emit()
    }

    private val persistRunnable = Runnable { persist() }

    private fun persistSoon() {
        main.removeCallbacks(persistRunnable)
        main.postDelayed(persistRunnable, 300)
    }

    /** The user (Dart) says which profile is now applied; log only real changes, not every slider move. */
    private fun noteProfile(name: String?) {
        if (name == null) return
        if (name != profile) logAdd("profile", "'$profile' -> '$name' (by user)")
        profile = name
    }

    private fun applySysLevels() {
        val e = eq ?: return
        val range = e.bandLevelRange
        val n = e.numberOfBands.toInt()
        for ((i, l) in sysLevels.withIndex()) {
            if (i >= n) break
            e.setBandLevel(i.toShort(), l.coerceIn(range[0].toInt(), range[1].toInt()).toShort())
        }
    }

    // ---------------------------------------------------------------- dynamics processing equalizer

    /** One band per entry of [centers] (Hz). Never throws: the reason is returned so the UI can fall back. */
    fun startDynamics(centers: List<Double>): Map<String, Any> {
        releaseEq()
        releaseDp()
        eqKind = "none"
        health.clear("eq")
        if (Build.VERSION.SDK_INT < 28) return mapOf("ok" to false, "error" to "needs Android 9+")
        if (centers.isEmpty()) return mapOf("ok" to false, "error" to "no bands")
        return try {
            val d = createDp(centers)
            dp = d
            health.created("eq", true)
            watchControl(d, "eq")
            dpCenters = centers
            eqKind = "dynamics"
            eqEnabled = false
            eqBands = centers.size
            lastError = null
            logAdd("eq", "dynamics started bands=${centers.size}")
            reviewBypass()
            persist()
            watchRoutes()
            emit()
            mapOf("ok" to true, "bands" to centers.size)
        } catch (t: Throwable) {
            releaseDp()
            logAdd("eq", "dynamics create FAILED: ${t.message ?: t.javaClass.simpleName}")
            mapOf("ok" to false, "error" to (t.message ?: t.javaClass.simpleName))
        }
    }

    /** Can a Dynamics Processing effect be created on the global mix here? (Does not prove it is audible.) */
    fun probeDynamics(): Map<String, Any> {
        if (Build.VERSION.SDK_INT < 28) return mapOf("ok" to false, "error" to "needs Android 9+")
        if (dp != null) return mapOf("ok" to true)
        return try {
            val d = createDp(listOf(100.0, 1000.0))
            d.release()
            mapOf("ok" to true)
        } catch (t: Throwable) {
            mapOf("ok" to false, "error" to (t.message ?: t.javaClass.simpleName))
        }
    }

    fun setDpGains(gains: List<Double>, preamp: Double, profileName: String? = null) {
        val errBefore = lastError
        val profBefore = profile
        dpGains = gains
        dpPreamp = preamp
        noteProfile(profileName)
        try {
            if (Build.VERSION.SDK_INT >= 28) applyDp()
            noteOk()
        } catch (t: Throwable) {
            lastError = t.message ?: t.javaClass.simpleName
        }
        afterSliderApply(errBefore, profBefore)
    }

    // Band i covers everything up to its cutoff; cutoffs sit halfway (geometric mean) between centres.
    private fun cutoffs(c: List<Double>): List<Float> {
        val out = ArrayList<Float>()
        for (i in c.indices) {
            val hi = if (i + 1 < c.size) Math.sqrt(c[i] * c[i + 1]) else 20000.0
            out.add(hi.toFloat().coerceAtMost(20000f))
        }
        return out
    }

    @TargetApi(28)
    private fun createDp(centers: List<Double>): DynamicsProcessing {
        val n = centers.size
        val cfg = DynamicsProcessing.Config.Builder(
            DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION,
            2,
            true, n,
            false, 0,
            false, 0,
            true
        ).build()
        val d = DynamicsProcessing(0, 0, cfg)
        val cut = cutoffs(centers)
        for (i in 0 until n) {
            d.setPreEqBandAllChannelsTo(i, DynamicsProcessing.EqBand(true, cut[i], 0f))
        }
        // A gentle limiter so boosted curves do not clip.
        d.setLimiterAllChannelsTo(DynamicsProcessing.Limiter(true, true, 0, 1f, 60f, 10f, -1f, 0f))
        d.setInputGainAllChannelsTo(0f)
        d.enabled = false
        return d
    }

    @TargetApi(28)
    private fun applyDp() {
        val d = dp ?: return
        val cut = cutoffs(dpCenters)
        for (i in dpGains.indices) {
            if (i >= cut.size) break
            val g = dpGains[i].coerceIn(-15.0, 15.0).toFloat()
            d.setPreEqBandAllChannelsTo(i, DynamicsProcessing.EqBand(true, cut[i], g))
        }
        d.setInputGainAllChannelsTo(dpPreamp.coerceIn(-24.0, 24.0).toFloat())
    }

    // ---------------------------------------------------------------- shared equalizer controls

    /** Turns whichever equalizer is active on or off; returns whether it is now on. */
    fun setEqEnabled(on: Boolean): Boolean {
        eqEnabled = on
        var effective = false
        var failure: String? = null
        try {
            val e = eq
            if (e != null) {
                e.enabled = on
                effective = e.enabled
            }
            effective = effective || setDpEnabled(on)
        } catch (t: Throwable) {
            failure = t.message ?: t.javaClass.simpleName
        }
        // Switching off always counts as done. Switching on that did not take (the effect is missing, dead or owned
        // by another app) is a fact the UI must see: it goes into the error text and the bypass reason.
        if (eqKind != "none") health.applied("eq", !on || effective)
        if (failure != null) {
            lastError = failure
            logAdd("eq", "enable=$on FAILED: $failure")
        } else if (on && !effective) {
            lastError = "the equalizer did not turn on (the effect is missing or another app controls it)"
        } else {
            noteOk()
        }
        logAdd("eq", "enabled=$on effective=$effective kind=$eqKind health=${health.describe()}")
        reviewBypass()
        persist()
        emit()
        return effective
    }

    private fun setDpEnabled(on: Boolean): Boolean {
        if (Build.VERSION.SDK_INT < 28) return false
        val d = dp ?: return false
        d.enabled = on
        return d.enabled
    }

    fun stopEq() {
        logAdd("eq", "stopped (was $eqKind)")
        releaseEq()
        releaseDp()
        eqKind = "none"
        eqEnabled = false
        eqBands = 0
        health.clear("eq")
        noteOk()
        reviewBypass()
        persist()
        maybeUnwatch()
        emit()
    }

    private fun releaseEq() {
        try {
            eq?.release()
        } catch (ignored: Exception) {
        }
        eq = null
    }

    private fun releaseDp() {
        try {
            dp?.release()
        } catch (ignored: Throwable) {
        }
        dp = null
    }

    // ---------------------------------------------------------------- bass boost / virtualizer / loudness

    private fun failure(e: Throwable): Map<String, Any> =
        mapOf("ok" to false, "error" to (e.message ?: e.javaClass.simpleName))

    /**
     * Creates the effects named in [want] that do not exist yet (an existing one is kept as it is) and reports on all
     * three. Effects that were not asked for are NOT created: creating one takes its control away from other equalizer
     * apps (only one app controls an effect type), so each is created only when the user wants it.
     *
     * Every outcome is reported to [health]: a creation that failed must be visible later (bypass), and an effect
     * that was created is watched for another app taking control of it.
     */
    private fun fxCreate(want: Collection<String>): Map<String, Any> {
        val out = HashMap<String, Any>()
        val have = fxQuery()

        fun report(name: String, fx: AudioEffect?, strength: Boolean): Map<String, Any> =
            if (fx != null) mapOf("ok" to true, "strengthSupported" to strength)
            else if (have.contains(FX_TYPES.getValue(name))) mapOf("ok" to true, "strengthSupported" to true)
            else mapOf("ok" to false)

        if (want.contains("bass") && bass == null) {
            try {
                val b = BassBoost(0, 0)
                bass = b
                b.enabled = false
                health.created("bass", true)
                watchControl(b, "bass")
            } catch (e: Throwable) {
                health.created("bass", false)
                out["bass"] = failure(e)
            }
        }
        if (want.contains("virt") && virt == null) {
            try {
                val v = Virtualizer(0, 0)
                virt = v
                v.enabled = false
                health.created("virt", true)
                watchControl(v, "virt")
            } catch (e: Throwable) {
                health.created("virt", false)
                out["virt"] = failure(e)
            }
        }
        if (want.contains("loud") && loud == null) {
            try {
                val l = LoudnessEnhancer(0)
                loud = l
                l.enabled = false
                health.created("loud", true)
                watchControl(l, "loud")
            } catch (e: Throwable) {
                health.created("loud", false)
                out["loud"] = failure(e)
            }
        }

        if (!out.containsKey("bass")) out["bass"] = report("bass", bass, bass?.strengthSupported ?: true)
        if (!out.containsKey("virt")) out["virt"] = report("virt", virt, virt?.strengthSupported ?: true)
        if (!out.containsKey("loud")) out["loud"] = report("loud", loud, true)
        return out
    }

    /** Type UUIDs (as text) of every effect this phone lists. Nothing is instantiated. */
    private fun fxQuery(): Set<String> {
        val have = HashSet<String>()
        try {
            AudioEffect.queryEffects()?.forEach { have.add(it.type.toString()) }
        } catch (ignored: Exception) {
        }
        return have
    }

    /**
     * Which of the three effects this phone lists, WITHOUT creating any of them: creating one takes its control away
     * from other equalizer apps (only one app controls an effect type), so we do it only when the user wants it.
     * Strength support is only known from a real instance, so it is reported as supported here.
     */
    fun fxProbe(): Map<String, Any> {
        val have = fxQuery()
        fun entry(name: String): Map<String, Any> =
            if (have.contains(FX_TYPES.getValue(name))) mapOf("ok" to true, "strengthSupported" to true) else mapOf("ok" to false)
        return mapOf("bass" to entry("bass"), "virt" to entry("virt"), "loud" to entry("loud"))
    }

    /** Creates the named effects that do not exist yet ([names] null = all three) and keeps the ones already held. */
    fun fxStart(names: List<String>? = null): Map<String, Any> {
        val want = (names ?: FX_NAMES).filter { FX_NAMES.contains(it) }
        val out = fxCreate(want)
        fxActive = true
        // "want" = what was asked to be created now; the health line says what this app really holds.
        logAdd("fx", "start want=${want.joinToString(",").ifEmpty { "-" }} held: ${health.describe()}")
        reviewBypass()
        persist()
        watchRoutes()
        emit()
        return out
    }

    // value: strength 0..1000 for bass/virt; gain in millibels for loud.
    fun fxSet(name: String, on: Boolean, value: Int) {
        if (!fxOn.containsKey(name)) return
        fxOn[name] = on
        fxVal[name] = value
        try {
            val ok = fxApply(name)
            health.applied(name, ok || !on)
            if (on && !ok) {
                lastError = "$name did not turn on (the effect is missing or another app controls it)"
            } else {
                noteOk()
            }
        } catch (e: Throwable) {
            health.applied(name, !on)
            lastError = e.message ?: e.javaClass.simpleName
        }
        reviewBypass()
        persist()
        emit()
    }

    /** Sets the remembered state of one effect. True when the effect exists and now reads back as requested. */
    private fun fxApply(name: String): Boolean {
        val on = fxOn[name] ?: false
        val value = fxVal[name] ?: 0
        val fx: AudioEffect? = when (name) {
            "bass" -> bass
            "virt" -> virt
            "loud" -> loud
            else -> null
        }
        when (name) {
            "bass" -> {
                val b = bass
                if (b != null) {
                    if (b.strengthSupported) b.setStrength(value.coerceIn(0, 1000).toShort())
                    b.enabled = on
                }
            }
            "virt" -> {
                val v = virt
                if (v != null) {
                    if (v.strengthSupported) v.setStrength(value.coerceIn(0, 1000).toShort())
                    v.enabled = on
                }
            }
            "loud" -> {
                val l = loud
                if (l != null) {
                    l.setTargetGain(value.coerceIn(0, 1500))
                    l.enabled = on
                }
            }
        }
        return fx != null && fx.enabled == on
    }

    fun fxStop() {
        logAdd("fx", "stopped")
        fxRelease()
        fxActive = false
        noteOk()
        reviewBypass()
        persist()
        maybeUnwatch()
        emit()
    }

    private fun fxRelease() {
        try {
            bass?.release()
        } catch (ignored: Exception) {
        }
        try {
            virt?.release()
        } catch (ignored: Exception) {
        }
        try {
            loud?.release()
        } catch (ignored: Exception) {
        }
        bass = null
        virt = null
        loud = null
        for (n in FX_NAMES) health.clear(n)
    }

    // ---------------------------------------------------------------- bypass (state + return rule)

    /**
     * Another app may take over the effect (only one app controls an effect type at a time). The system tells us;
     * the sound is then unprocessed, which must be visible and must come back by itself when possible.
     */
    private fun watchControl(e: AudioEffect, name: String) {
        val has = try {
            e.hasControl()
        } catch (ignored: Exception) {
            true
        }
        health.control(name, has)
        if (!has) logAdd("control", "$name created WITHOUT control (another app owns this effect)")
        try {
            e.setControlStatusListener { _, granted ->
                logAdd("control", "$name control ${if (granted) "GRANTED" else "LOST"}")
                health.control(name, granted)
                if (bypassReason() != null) scheduleRetry() else cancelRetry()
                emit()
            }
        } catch (ignored: Exception) {
        }
    }

    private fun scheduleRetry() {
        main.removeCallbacks(retryRunnable)
        val d = OutputRouting.retryDelay(retryAttempt)
        if (d == null) {
            logAdd("retry", "gave up after $retryAttempt tries; waits for output change, app resume or the retry button")
            return
        }
        retryAttempt++
        logAdd("retry", "try #$retryAttempt in ${d / 1000}s")
        main.postDelayed(retryRunnable, d)
    }

    private fun cancelRetry() {
        retryAttempt = 0
        main.removeCallbacks(retryRunnable)
    }

    /** User pressed "retry", the app came back to the screen, or the output changed: start the return rule over. */
    fun retryNow(reason: String = "manual") {
        logAdd("retry", "now ($reason)")
        cancelRetry()
        rebuild()
    }

    // ---------------------------------------------------------------- rebuild after route change / restart

    /** Throws everything away and recreates it from the remembered settings. */
    fun rebuild() {
        var err: String? = null
        try {
            if (eqKind == "system") {
                releaseEq()
                health.clear("eq")
                val e = Equalizer(0, sysSession)
                eq = e
                health.created("eq", true)
                watchControl(e, "eq")
                applySysLevels()
                e.enabled = eqEnabled
                health.applied("eq", !eqEnabled || e.enabled)
                eqBands = e.numberOfBands.toInt()
            } else if (eqKind == "dynamics" && Build.VERSION.SDK_INT >= 28) {
                releaseDp()
                health.clear("eq")
                val d = createDp(dpCenters)
                dp = d
                health.created("eq", true)
                watchControl(d, "eq")
                if (dpGains.isNotEmpty()) applyDp()
                d.enabled = eqEnabled
                health.applied("eq", !eqEnabled || d.enabled)
                eqBands = dpCenters.size
            }
        } catch (t: Throwable) {
            health.created("eq", false)
            err = t.message ?: t.javaClass.simpleName
        }
        if (fxActive) {
            fxRelease()
            // Only the effects the user has switched on come back: the others are left to other apps.
            val made = fxCreate(FX_NAMES.filter { fxOn[it] == true }) // reports each effect to [health]; never throws
            for (k in FX_NAMES) {
                val wantsIt = fxOn[k] == true
                try {
                    val ok = fxApply(k)
                    health.applied(k, ok || !wantsIt)
                } catch (t: Throwable) {
                    health.applied(k, !wantsIt)
                    err = err ?: "$k: ${t.message ?: t.javaClass.simpleName}"
                }
                val m = made[k] as? Map<*, *>
                if (wantsIt && m?.get("ok") != true) err = err ?: "$k: ${m?.get("error") ?: "could not be created"}"
            }
        }
        lastError = err
        lastRebuildMs = System.currentTimeMillis()
        logAdd(
            "rebuild",
            "kind=$eqKind enabled=$eqEnabled fx=$fxActive -> ${if (err == null) "ok" else "ERROR $err"} | ${health.describe()}"
        )
        // The return rule: while the sound is unprocessed, try again by itself (5 s, 15 s, 45 s), then wait for
        // the next output change, app resume or the user's retry button.
        if (bypassReason() != null) scheduleRetry() else cancelRetry()
        emit()
    }

    /** After the process was killed and the service restarted: read the saved settings and rebuild. */
    fun restoreIfEmpty() {
        if (eqKind != "none" || fxActive) return
        val c = appCtx ?: return
        try {
            val raw = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("state", null) ?: return
            val o = JSONObject(raw)
            eqKind = o.optString("kind", "none")
            eqEnabled = o.optBoolean("enabled", false)
            sysSession = o.optInt("session", 0)
            sysLevels = ints(o.optJSONArray("sysLevels"))
            dpCenters = doubles(o.optJSONArray("centers"))
            dpGains = doubles(o.optJSONArray("gains"))
            dpPreamp = o.optDouble("preamp", 0.0)
            fxActive = o.optBoolean("fxActive", false)
            val on = o.optJSONObject("fxOn")
            val v = o.optJSONObject("fxVal")
            for (k in fxOn.keys.toList()) {
                fxOn[k] = on?.optBoolean(k, false) ?: false
                fxVal[k] = v?.optInt(k, 0) ?: 0
            }
            profile = o.optString("profile", "")
            loadAssignments(raw)
            logAdd("proc", "restored saved state: kind=$eqKind enabled=$eqEnabled fx=$fxActive profile='$profile'")
            // The output may have changed while the process was dead: pick the profile for it, then rebuild.
            if (eqKind != "none" || fxActive) onRouteChange("restored after process restart")
        } catch (ignored: Exception) {
        }
    }

    /** The per-output table, the lock and the last seen main output (all survive a process restart). */
    private fun loadAssignments(raw: String?) {
        if (raw == null) return
        try {
            val o = JSONObject(raw)
            locked = o.optBoolean("locked", false)
            val lk = o.optString("lastKey", "")
            lastKey = if (lk.isEmpty()) null else lk
            slots.clear()
            val arr = o.optJSONArray("slots")
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val so = arr.optJSONObject(i) ?: continue
                    val key = so.optString("key", "")
                    if (key.isEmpty()) continue
                    slots[key] = Slot(
                        key,
                        so.optInt("type", 0),
                        so.optString("name", ""),
                        so.optString("profile", ""),
                        doubles(so.optJSONArray("gains")),
                        so.optDouble("preamp", 0.0),
                        ints(so.optJSONArray("levels"))
                    )
                }
            }
        } catch (ignored: Exception) {
        }
    }

    private fun ints(a: JSONArray?): List<Int> {
        val l = ArrayList<Int>()
        if (a != null) for (i in 0 until a.length()) l.add(a.optInt(i))
        return l
    }

    private fun doubles(a: JSONArray?): List<Double> {
        val l = ArrayList<Double>()
        if (a != null) for (i in 0 until a.length()) l.add(a.optDouble(i))
        return l
    }

    private fun persist() {
        val c = appCtx ?: return
        try {
            val o = JSONObject()
            o.put("kind", eqKind)
            o.put("enabled", eqEnabled)
            o.put("session", sysSession)
            o.put("sysLevels", JSONArray(sysLevels))
            o.put("centers", JSONArray(dpCenters))
            o.put("gains", JSONArray(dpGains))
            o.put("preamp", dpPreamp)
            o.put("fxActive", fxActive)
            val on = JSONObject()
            val v = JSONObject()
            for (k in fxOn.keys) {
                on.put(k, fxOn[k] ?: false)
                v.put(k, fxVal[k] ?: 0)
            }
            o.put("fxOn", on)
            o.put("fxVal", v)
            o.put("profile", profile)
            o.put("locked", locked)
            o.put("lastKey", lastKey ?: "")
            val arr = JSONArray()
            for (sl in slots.values) {
                val so = JSONObject()
                so.put("key", sl.key)
                so.put("type", sl.type)
                so.put("name", sl.name)
                so.put("profile", sl.profile)
                so.put("gains", JSONArray(sl.gains))
                so.put("preamp", sl.preamp)
                so.put("levels", JSONArray(sl.levels))
                arr.put(so)
            }
            o.put("slots", arr)
            c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("state", o.toString()).apply()
        } catch (ignored: Exception) {
        }
    }

    // ---------------------------------------------------------------- per-output profiles

    fun assignOutput(
        key: String, type: Int, name: String, profileName: String,
        gains: List<Double>, preamp: Double, levels: List<Int>
    ) {
        if (key.isEmpty()) return
        slots[key] = Slot(key, type, name, profileName, gains, preamp, levels)
        logAdd("slot", "assign $key -> '$profileName'")
        persist()
        emit()
    }

    fun unassignOutput(key: String) {
        slots.remove(key)
        logAdd("slot", "remove $key")
        persist()
        emit()
    }

    fun setLocked(v: Boolean) {
        val was = locked
        if (was != v) logAdd("lock", "locked=$v")
        locked = v
        persist()
        if (was && !v) {
            // The output may have changed while locked: look at it again now, instead of waiting for the next change.
            lastKey = null
            onRouteChange("unlocked")
        } else {
            emit()
        }
    }

    private fun applySlot(s: Slot) {
        switchSeq++
        logAdd("switch", "profile '$profile' -> '${s.profile}' for ${s.key}")
        profile = s.profile
        dpGains = s.gains
        dpPreamp = s.preamp
        if (s.levels.isNotEmpty()) sysLevels = s.levels
    }

    /**
     * Looks at the main output now and, when the rules in [OutputRouting.shouldSwitch] allow it, loads the profile
     * assigned to it into the remembered settings (the effects are updated by the caller). True when it switched.
     */
    private fun decideProfile(): Boolean {
        val outs = currentOutputs()
        val cur = OutputRouting.primary(outs)
        val curKey = if (cur == null) null else OutputRouting.key(cur)
        val slot = if (curKey == null) null else slots[curKey]
        var switched = false
        if (slot != null && OutputRouting.shouldSwitch(lastKey, curKey, locked, true)) {
            applySlot(slot)
            switched = true
        }
        logAdd(
            "route",
            "main=${curKey ?: "none"} prev=${lastKey ?: "none"} locked=$locked slot=${if (slot == null) "none" else "'${slot.profile}'"} " +
                "-> ${if (switched) "SWITCHED" else "kept '$profile'"} | outputs=[${outs.joinToString(", ") { desc(it) }}]"
        )
        lastKey = curKey
        persist()
        return switched
    }

    /**
     * Dart calls this right after it started the equalizer: if the main output changed since last time (or the
     * process was restarted), the assigned profile is applied now. Returns the new status.
     */
    fun syncOutput(): Map<String, Any?> {
        val switched = decideProfile()
        if (switched) {
            try {
                if (eqKind == "system") {
                    applySysLevels()
                } else if (eqKind == "dynamics" && Build.VERSION.SDK_INT >= 28) {
                    applyDp()
                }
            } catch (t: Throwable) {
                lastError = t.message ?: t.javaClass.simpleName
            }
        }
        emit()
        return status() + mapOf("switched" to switched)
    }

    // ---------------------------------------------------------------- output (route) changes

    /** The debounced reaction to a device being added or removed. */
    fun onRouteChange(reason: String = "output changed") {
        decideProfile()
        retryNow(reason)
    }

    // Only the API 23 device callbacks call this (found by lint: AudioDeviceInfo.type/productName are API 23).
    @TargetApi(23)
    private fun routeChanged(what: String, devs: Array<out AudioDeviceInfo>?) {
        // Registering the callback reports every existing device once: ignore that burst.
        if (System.currentTimeMillis() - watchStartedMs < 1500) return
        logAdd("device", "$what ${devs?.joinToString(", ") { "${it.type}:${it.productName}" } ?: "?"}")
        main.removeCallbacks(routeRunnable)
        main.postDelayed(routeRunnable, 700)
    }

    @TargetApi(23)
    fun watchRoutes() {
        val c = appCtx ?: return
        if (watching || Build.VERSION.SDK_INT < 23) return
        try {
            val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            val cb = object : AudioDeviceCallback() {
                override fun onAudioDevicesAdded(addedDevices: Array<out AudioDeviceInfo>?) {
                    routeChanged("added", addedDevices)
                }

                override fun onAudioDevicesRemoved(removedDevices: Array<out AudioDeviceInfo>?) {
                    routeChanged("removed", removedDevices)
                }
            }
            watchStartedMs = System.currentTimeMillis()
            am.registerAudioDeviceCallback(cb, main)
            devCb = cb
            watching = true
        } catch (ignored: Exception) {
        }
    }

    @TargetApi(23)
    private fun maybeUnwatch() {
        if (!watching || running || eqKind != "none" || fxActive) return
        val c = appCtx ?: return
        try {
            val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            val cb = devCb as? AudioDeviceCallback
            if (cb != null) am.unregisterAudioDeviceCallback(cb)
        } catch (ignored: Exception) {
        }
        devCb = null
        watching = false
        main.removeCallbacks(routeRunnable)
    }
}
