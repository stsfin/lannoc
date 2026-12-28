package fi.z9.companion

import fi.z9.companion.service.SseEvent
import fi.z9.companion.service.SseParser
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.BufferedReader
import java.io.StringReader

/** JVM unit tests for Android Batch 3 SSE stream parsing and reconnect backoff. */
class SseParserTest {

    @Test
    fun parsesCommentsSingleAndMultilineEventsAndStopsWhenRequested() {
        val stream = """
            : ping

            event: hello
            id: 1
            data: {"instanceName":"Lab"}

            event: alert
            id: 2
            data: {"title":"Disk full",
            data: "body":"95%"}

            event: revoked
            data: {}

            event: alert
            data: {"title":"Should not be read after stop"}

        """.trimIndent() + "\n"

        val got = mutableListOf<SseEvent>()
        SseParser.readStream(
            reader = BufferedReader(StringReader(stream)),
            shouldContinue = { true },
            onEvent = { ev ->
                got.add(ev)
                ev.event == "revoked"
            }
        )

        assertEquals(3, got.size)
        assertEquals(SseEvent("hello", "1", """{"instanceName":"Lab"}"""), got[0])
        assertEquals(SseEvent("alert", "2", "{\"title\":\"Disk full\",\n\"body\":\"95%\"}"), got[1])
        assertEquals(SseEvent("revoked", "", "{}"), got[2])
    }

    @Test
    fun truncatedEventWithoutBlankLineIsNotDispatched() {
        val stream = "event: alert\ndata: {\"partial\":true}"
        val got = mutableListOf<SseEvent>()
        SseParser.readStream(
            reader = BufferedReader(StringReader(stream)),
            shouldContinue = { true },
            onEvent = { got.add(it); false }
        )
        assertEquals(0, got.size)
    }

    @Test
    fun backoffDoublesAndCapsAtSixtySeconds() {
        var b = SseParser.INITIAL_BACKOFF_MS
        b = SseParser.nextBackoffMs(b)
        assertEquals(4_000L, b)
        assertEquals(60_000L, SseParser.nextBackoffMs(40_000L))
        assertEquals(60_000L, SseParser.nextBackoffMs(60_000L))
    }
}
