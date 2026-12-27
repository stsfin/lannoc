package fi.z9.companion

import android.content.Context
import android.os.SystemClock
import java.security.MessageDigest
import java.security.SecureRandom

object AppLockStore {
    private const val PREFS = "z9_companion_lock"
    private const val KEY_ENABLED = "lock_enabled"
    private const val KEY_BIOMETRIC = "lock_biometric"
    private const val KEY_PIN_SALT = "lock_pin_salt"
    private const val KEY_PIN_HASH = "lock_pin_hash"
    private const val KEY_WRONG = "lock_wrong_pins"
    private const val KEY_WRONG_AT = "lock_wrong_at"
    private const val FREE_TRIES = 5
    private const val WAIT_MS = 30_000L

    fun isLockEnabled(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)

    fun setLockEnabled(ctx: Context, enabled: Boolean) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_ENABLED, enabled)
            .apply()
    }

    fun isBiometricEnabled(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_BIOMETRIC, true)

    fun setBiometricEnabled(ctx: Context, enabled: Boolean) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_BIOMETRIC, enabled)
            .apply()
    }

    fun hasPin(ctx: Context): Boolean {
        val h = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_PIN_HASH, "") ?: ""
        return h.length == 64
    }

    internal fun hashPin(saltHex: String, pin: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        var digest = md.digest("$saltHex:$pin".toByteArray(Charsets.UTF_8))
        // Stretch with 10,000 rounds of SHA-256
        for (i in 0 until 10_000) {
            md.reset()
            md.update(saltHex.toByteArray(Charsets.UTF_8))
            digest = md.digest(digest)
        }
        return digest.joinToString("") { "%02x".format(it) }
    }

    fun setPin(ctx: Context, pin: String) {
        val clean = pin.trim()
        if (clean.length < 4) return
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
            .joinToString("") { "%02x".format(it) }
        val hash = hashPin(salt, clean)
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_PIN_SALT, salt)
            .putString(KEY_PIN_HASH, hash)
            .apply()
    }

    fun clearPin(ctx: Context) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .remove(KEY_PIN_SALT)
            .remove(KEY_PIN_HASH)
            .apply()
    }

    internal fun computeWaitSeconds(wrongCount: Int, wrongAtMs: Long, nowMs: Long): Int {
        if (wrongCount < FREE_TRIES) return 0
        // Time since the phone started, which nobody can set. It is smaller than the saved one after a restart.
        val passed = nowMs - wrongAtMs
        return if (passed in 0 until WAIT_MS) ((WAIT_MS - passed) / 1000L).toInt() + 1 else 0
    }

    /** After 5 wrong PINs, every further one costs half a minute. */
    fun waitSeconds(ctx: Context): Int {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return computeWaitSeconds(
            prefs.getInt(KEY_WRONG, 0),
            prefs.getLong(KEY_WRONG_AT, 0L),
            SystemClock.elapsedRealtime()
        )
    }

    fun verifyPin(ctx: Context, pin: String): Boolean {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val salt = prefs.getString(KEY_PIN_SALT, "") ?: ""
        val expected = prefs.getString(KEY_PIN_HASH, "") ?: ""
        if (salt.isEmpty() || expected.length != 64) return false
        val actual = hashPin(salt, pin.trim())
        val ok = MessageDigest.isEqual(actual.toByteArray(Charsets.UTF_8), expected.toByteArray(Charsets.UTF_8))
        prefs.edit()
            .putInt(KEY_WRONG, if (ok) 0 else prefs.getInt(KEY_WRONG, 0) + 1)
            .putLong(KEY_WRONG_AT, SystemClock.elapsedRealtime())
            .apply()
        return ok
    }
}
