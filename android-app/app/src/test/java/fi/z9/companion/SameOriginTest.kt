package fi.z9.companion

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SameOriginTest {
    private val server = "https://z9.example.test"

    @Test
    fun pagesOfTheServer() {
        assertTrue(sameOrigin(server, "https://Z9.example.test/mobile?embedded=1&q=a|b#x"))
        assertTrue(sameOrigin(server, "https://z9.example.test:443/mobile"))
        assertTrue(sameOrigin("http://192.0.2.5:8088", "http://192.0.2.5:8088/mobile"))
    }

    @Test
    fun pagesOfOthers() {
        for (other in listOf(
            "https://z9.example.test.evil.test/", "https://z9.example.test@evil.test/", "https://z9.example.test:8443/",
            "http://z9.example.test/", "javascript:alert(1)", "",
        )) {
            assertFalse(other, sameOrigin(server, other))
        }
    }
}
