package fi.z9.companion

import fi.z9.companion.scan.SpeedState
import fi.z9.companion.scan.Z9SpeedLogic
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class Z9SpeedTestTest {
    private fun read(code: Int, json: String) = Z9SpeedLogic.answer(code, JSONObject(json), SpeedState())

    @Test
    fun readsTheNumbersOfTheServer() {
        val s = read(200, """{"ok":true,"source":"z9","downMbps":512.4,"upMbps":98.1,"latencyMs":7.5}""")
        assertEquals(512.4, s.downloadMbps!!, 0.01)
        assertEquals(98.1, s.uploadMbps!!, 0.01)
        assertEquals(7.5, s.latencyMs!!, 0.01)
        assertEquals("Cloudflare", s.server)
    }

    @Test
    fun aMissingNumberIsNoZero() {
        val s = read(200, """{"ok":true,"source":"speedtest-tracker","downMbps":80,"upMbps":null}""")
        assertNull(s.uploadMbps)
        assertNull(s.latencyMs)
        assertEquals("Speedtest Tracker", s.server)
    }

    @Test
    fun saysWhyThereIsNoResult() {
        val busy = assertThrows(IllegalStateException::class.java) { read(200, """{"ok":false,"error":"A speed test is already running."}""") }
        assertEquals("A speed test is already running.", busy.message)
        val old = assertThrows(IllegalStateException::class.java) { read(404, "{}") }
        assertTrue(old.message!!.contains("too old"))
        val older = assertThrows(IllegalStateException::class.java) { read(401, """{"ok":false,"requireLogin":true,"error":"Login required"}""") }
        assertTrue(older.message!!.contains("too old"))
        assertEquals("HTTP 502", assertThrows(IllegalStateException::class.java) { read(502, "{}") }.message)
    }
}
