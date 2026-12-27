package fi.z9.companion

import android.content.Context
import java.security.MessageDigest
import java.security.SecureRandom

object AppLockStore {
    private const val PREFS = "z9_companion_lock"
    private const val KEY_ENABLED = "lock_enabled"
    private const val KEY_BIOMETRIC = "lock_biometric"
    private const val KEY_PIN_SALT = "lock_pin_salt"
    private const val KEY_PIN_HASH = "lock_pin_hash"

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

    private fun hashPin(saltHex: String, pin: String): String {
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

    fun verifyPin(ctx: Context, pin: String): Boolean {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val salt = prefs.getString(KEY_PIN_SALT, "") ?: ""
        val expected = prefs.getString(KEY_PIN_HASH, "") ?: ""
        if (salt.isEmpty() || expected.length != 64) return false
        val actual = hashPin(salt, pin.trim())
        return MessageDigest.isEqual(actual.toByteArray(Charsets.UTF_8), expected.toByteArray(Charsets.UTF_8))
    }
}
