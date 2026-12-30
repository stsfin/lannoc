package fi.z9.companion

import fi.z9.companion.scan.Hop
import fi.z9.companion.scan.TraceLogic
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TraceLogicTest {
    @Test
    fun readsWhoAnswered() {
        val hop = "PING 203.0.113.80 (203.0.113.80) 56(84) bytes of data.\nFrom 192.0.2.1: icmp_seq=1 Time to live exceeded\nFrom 192.0.2.1: icmp_seq=2 Time to live exceeded\n"
        assertEquals(TraceLogic.Answer("192.0.2.1", null, Hop.End.NONE), TraceLogic.read(hop))
        assertEquals("192.0.2.1", TraceLogic.read("From gw.example.net (192.0.2.1): icmp_seq=1 Time to live exceeded")?.ip)
        assertEquals("192.0.2.1", TraceLogic.read("From 192.0.2.1 icmp_seq=1 Time to live exceeded")?.ip)
        val target = "64 bytes from 203.0.113.80: icmp_seq=1 ttl=55 time=33.9 ms\n64 bytes from 203.0.113.80: icmp_seq=2 ttl=55 time=33.1 ms\n"
        assertEquals(TraceLogic.Answer("203.0.113.80", 33.1, Hop.End.TARGET), TraceLogic.read(target))
        assertEquals("203.0.113.80", TraceLogic.read("64 bytes from example.com (203.0.113.80): icmp_seq=1 ttl=55 time=33.9 ms")?.ip)
        assertEquals(Hop.End.REFUSED, TraceLogic.read("From 198.51.100.1: icmp_seq=1 Destination Host Unreachable")?.end)
        assertNull(TraceLogic.read("PING 203.0.113.80 (203.0.113.80) 56(84) bytes of data.\n\n--- 203.0.113.80 ping statistics ---\n2 packets transmitted, 0 received, 100% packet loss, time 301ms\n"))
    }

    @Test
    fun saysWhatThePingProgramComplainsAbout() {
        assertEquals("Network is unreachable", TraceLogic.problem("connect: Network is unreachable\n"))
        assertEquals("", TraceLogic.problem("PING 203.0.113.80 (203.0.113.80) 56(84) bytes of data.\n"))
    }

    @Test
    fun takesTheNameOutOfAWebAddress() {
        assertEquals("example.com", TraceLogic.cleanTarget(" https://example.com/page?x=1 "))
        assertEquals("192.0.2.10", TraceLogic.cleanTarget("http://192.0.2.10:8080"))
        assertEquals("xn--exmple-cua.com", TraceLogic.cleanTarget("exämple.com"))
        for (bad in listOf("", "-c 5", "two words", "example.com;ls", "$(id)")) assertNull(bad, TraceLogic.cleanTarget(bad))
    }

    @Test
    fun endsAtTheTargetWithoutTheSilentRest() {
        val target = Hop(3, "203.0.113.80", ms = 9.0, end = Hop.End.TARGET)
        assertEquals(listOf(1, 2, 3), TraceLogic.way(listOf(target, Hop(1, "192.0.2.1"), Hop(2), target.copy(number = 4))).map { it.number })
        assertEquals(listOf(1), TraceLogic.way(listOf(Hop(1, "192.0.2.1"), Hop(2), Hop(3))).map { it.number })
    }

    @Test
    fun findsTheLargestStep() {
        fun way(vararg ms: Double?) = ms.mapIndexed { i, t -> Hop(i + 1, if (t == null) "" else "192.0.2.${i + 1}", ms = t) }
        assertEquals(5 to 19.0, TraceLogic.largestStep(way(2.0, 9.0, null, 12.0, 31.0, 33.0)))
        // hop 2 only answers late itself: what comes after it is fast
        assertEquals(4 to 20.0, TraceLogic.largestStep(way(2.0, 80.0, 5.0, 25.0)))
        assertNull(TraceLogic.largestStep(way(1.0, 2.0, 3.0)))
        assertNull(TraceLogic.largestStep(way(50.0)))
    }
}
