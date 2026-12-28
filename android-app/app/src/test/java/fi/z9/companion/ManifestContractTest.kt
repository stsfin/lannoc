package fi.z9.companion

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Contract test guarding AndroidManifest.xml component names, exported flags,
 * backup policy, and zero-FCM dependency guarantees across refactors.
 */
class ManifestContractTest {

    private fun appFile(rel: String): File {
        val candidates = listOf(File(rel), File("app/$rel"))
        return candidates.firstOrNull { it.isFile }
            ?: error("Could not locate $rel from ${File(".").absolutePath}")
    }

    @Test
    fun manifestPreservesComponentsAndSecurityFlags() {
        val xml = appFile("src/main/AndroidManifest.xml").readText()
        assertTrue("allowBackup must stay false", xml.contains("""android:allowBackup="false""""))
        assertTrue("MainActivity must stay launcher", xml.contains("""android:name=".MainActivity""""))
        for (comp in listOf(".ApprovalConfirmActivity", ".CompanionService", ".ActionReceiver", ".BootReceiver")) {
            val idx = xml.indexOf("""android:name="$comp"""")
            assertTrue("Missing component $comp", idx >= 0)
            val snippet = xml.substring(idx, minOf(xml.length, idx + 180))
            assertTrue("$comp must keep android:exported=\"false\"", snippet.contains("""android:exported="false""""))
        }
        assertTrue(
            "CompanionService must stay specialUse (Android 15 dataSync has a 6h cap)",
            xml.contains("""android:foregroundServiceType="specialUse"""")
        )
    }

    @Test
    fun gradleHasZeroOutsidePushDependencies() {
        val gradle = appFile("build.gradle.kts").readText().lowercase()
        assertFalse("Must not add Firebase", gradle.contains("firebase"))
        assertFalse("Must not add Google Play Services", gradle.contains("play-services"))
    }
}
