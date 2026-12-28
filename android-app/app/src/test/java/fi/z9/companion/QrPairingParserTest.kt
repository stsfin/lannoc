package fi.z9.companion

import fi.z9.companion.pairing.QrPairingParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** JVM unit tests for Android Batch 4 QR pairing payload parsing & validation. */
class QrPairingParserTest {

    @Test
    fun parsesValidHttpsAndHttpPayloads() {
        val pin = "a".repeat(64)
        val json = """{"v":1,"n":"Lab Z9","u":"https://192.0.2.10:8765/","p":"$pin","c":"PAIR123"}"""
        val res = QrPairingParser.parse(json)
        assertTrue(res is QrPairingParser.Result.Ok)
        val p = (res as QrPairingParser.Result.Ok).payload
        assertEquals("https://192.0.2.10:8765", p.url)
        assertEquals("Lab Z9", p.name)
        assertEquals(pin, p.pin)
        assertEquals("PAIR123", p.code)

        // Plain HTTP with empty pin is allowed (trusted/LAN mode)
        val res2 = QrPairingParser.parse("""{"u":"http://198.51.100.5:8765","c":"CODE2"}""")
        assertTrue(res2 is QrPairingParser.Result.Ok)
        assertEquals("Z9 Control Center", (res2 as QrPairingParser.Result.Ok).payload.name)
    }

    @Test
    fun rejectsMalformedOrUnsafePayloads() {
        val bad = listOf(
            "",
            "not json",
            """{"u":"","c":"CODE"}""",
            """{"u":"https://192.0.2.1","c":""}""",
            """{"u":"javascript:alert(1)","c":"CODE"}""",
            """{"u":"file:///etc/passwd","c":"CODE"}""",
            """{"u":"https://192.0.2.1","p":"deadbeef","c":"CODE"}""",
        )
        for (raw in bad) {
            val res = QrPairingParser.parse(raw)
            assertTrue("Expected error for: $raw", res is QrPairingParser.Result.Error)
        }
    }
}
