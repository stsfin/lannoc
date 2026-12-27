package fi.z9.companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * JVM unit tests for Android Batch 2 security & data store logic:
 * - PinnedHttp cert/SPKI SHA-256 matching & normalization
 * - AppLockStore salted PIN hashing & monotonic 30 s lockout math
 * - AlertStore active-hours & overnight wrap-around mute evaluation
 */
class SecurityAndAlertStoreTest {

    @Test
    fun pinnedHttpMatchesSpkiAndCertAndRejectsMismatch() {
        val spki = "synthetic-spki-public-key".toByteArray()
        val cert = "synthetic-full-x509-cert".toByteArray()
        val spkiPin = PinnedHttp.sha256Hex(spki)
        val certPin = PinnedHttp.sha256Hex(cert)
        val colonUpperPin = spkiPin.uppercase().chunked(2).joinToString(":")

        assertTrue(PinnedHttp.matchesRaw(spki, cert, spkiPin))
        assertTrue(PinnedHttp.matchesRaw(spki, cert, certPin))
        assertTrue(PinnedHttp.matchesRaw(spki, cert, colonUpperPin))
        assertFalse(PinnedHttp.matchesRaw(spki, cert, "0".repeat(64)))
        assertFalse(PinnedHttp.matchesRaw(spki, cert, "not-a-valid-pin"))
        assertFalse(PinnedHttp.matchesRaw(spki, cert, ""))
    }

    @Test
    fun appLockStoreSaltedHashAndMonotonicLockout() {
        val h1 = AppLockStore.hashPin("0123456789abcdef0123456789abcdef", "2468")
        val h2 = AppLockStore.hashPin("0123456789abcdef0123456789abcdef", "2468")
        val hDiffPin = AppLockStore.hashPin("0123456789abcdef0123456789abcdef", "2469")
        val hDiffSalt = AppLockStore.hashPin("fedcba9876543210fedcba9876543210", "2468")

        assertEquals(64, h1.length)
        assertEquals(h1, h2)
        assertNotEquals(h1, hDiffPin)
        assertNotEquals(h1, hDiffSalt)

        // Fewer than 5 wrong tries -> no wait.
        assertEquals(0, AppLockStore.computeWaitSeconds(4, 100_000L, 101_000L))
        // 5 wrong tries, 5 s elapsed -> ~26 s remaining.
        assertEquals(26, AppLockStore.computeWaitSeconds(5, 100_000L, 105_000L))
        // 30 s elapsed -> unlocked again.
        assertEquals(0, AppLockStore.computeWaitSeconds(5, 100_000L, 130_000L))
        // After device reboot (nowMs < wrongAtMs) -> does not lock out forever.
        assertEquals(0, AppLockStore.computeWaitSeconds(5, 500_000L, 10_000L))
    }

    @Test
    fun alertStoreActiveHoursDaytimeAndOvernightWrapAround() {
        // Manual mute always wins.
        assertTrue(AlertStore.isMutedAt(true, false, "08:00", "18:00", 12 * 60))
        // Schedule disabled & not muted -> never muted.
        assertFalse(AlertStore.isMutedAt(false, false, "08:00", "18:00", 3 * 60))

        // Daytime window 08:00..18:00
        assertFalse(AlertStore.isMutedAt(false, true, "08:00", "18:00", 8 * 60))
        assertFalse(AlertStore.isMutedAt(false, true, "08:00", "18:00", 17 * 60 + 59))
        assertTrue(AlertStore.isMutedAt(false, true, "08:00", "18:00", 18 * 60))
        assertTrue(AlertStore.isMutedAt(false, true, "08:00", "18:00", 7 * 60 + 59))

        // Overnight window 22:00..07:00
        assertFalse(AlertStore.isMutedAt(false, true, "22:00", "07:00", 23 * 60))
        assertFalse(AlertStore.isMutedAt(false, true, "22:00", "07:00", 2 * 60))
        assertTrue(AlertStore.isMutedAt(false, true, "22:00", "07:00", 7 * 60))
        assertTrue(AlertStore.isMutedAt(false, true, "22:00", "07:00", 15 * 60))

        // Equal start and end -> 24h active (never muted).
        assertFalse(AlertStore.isMutedAt(false, true, "09:00", "09:00", 3 * 60))
    }
}
