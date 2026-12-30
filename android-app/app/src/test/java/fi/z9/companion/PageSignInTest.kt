package fi.z9.companion

import fi.z9.companion.service.PageSignIn
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PageSignInTest {
    @Test
    fun `finds the cookie that makes the page known`() {
        assertTrue(PageSignIn.hasCookie("z9_session=abc; z9_browser=synthetic"))
        assertTrue(PageSignIn.hasCookie("z9_browser=synthetic; Path=/; Max-Age=2592000; HttpOnly"))
    }

    @Test
    fun `none, an empty one and another name do not count`() {
        assertFalse(PageSignIn.hasCookie(null))
        assertFalse(PageSignIn.hasCookie("z9_browser=; Path=/"))
        assertFalse(PageSignIn.hasCookie("my_z9_browser=synthetic"))
    }
}
