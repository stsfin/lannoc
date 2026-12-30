package fi.z9.companion

import fi.z9.companion.ui.AppLanguage
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import java.util.Locale
import javax.xml.parsers.DocumentBuilderFactory

/** Every language has every text, with the same places for names and numbers. A wrong place would end the app when the text is shown. */
class TranslationsTest {
    private val res = listOf(File("src/main/res"), File("app/src/main/res")).first { it.isDirectory }

    private fun elements(file: File, tag: String): List<Element> {
        val nodes = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun places(text: String): List<String> = Regex("%\\d\\$[-0-9.]*[a-z]").findall(text)

    private fun Regex.findall(text: String) = findAll(text).map { it.value }.sorted().toList()

    /** Android still names Indonesian by its old code. */
    private fun folder(tag: String) = File(res, when {
        tag == "en" -> "values"
        tag == "id" -> "values-in"
        tag == "fil" || tag == "sr-Latn" -> "values-b+" + tag.replace("-", "+")
        else -> "values-" + tag.replace("-", "-r")
    })

    @Test
    fun theListOfLanguagesIsTheSameEverywhere() {
        val offered = elements(File(res, "xml/locales_config.xml"), "locale").map { it.getAttribute("android:name") }
        assertEquals(AppLanguage.TAGS, offered)
        val folders = res.listFiles().orEmpty().filter { it.name.startsWith("values") && File(it, "strings.xml").isFile }.map { it.name }.sorted()
        assertEquals(AppLanguage.TAGS.map { folder(it).name }.sorted(), folders)
    }

    @Test
    fun aChosenLanguageIsFoundAgain() {
        for (tag in AppLanguage.TAGS) assertEquals(tag, AppLanguage.match(Locale.forLanguageTag(tag)))
        assertEquals("pt", AppLanguage.match(Locale.forLanguageTag("pt-PT")))
        assertEquals("zh-TW", AppLanguage.match(Locale.forLanguageTag("zh-Hant-TW")))
        assertEquals("", AppLanguage.match(Locale.forLanguageTag("xx")))
    }

    @Test
    fun everyTextIsTranslated() {
        val english = elements(File(folder("en"), "strings.xml"), "string").filter { it.getAttribute("translatable") != "false" }
        val plurals = elements(File(folder("en"), "strings.xml"), "plurals").map { it.getAttribute("name") }
        for (tag in AppLanguage.TAGS - "en") {
            val file = File(folder(tag), "strings.xml")
            val texts = elements(file, "string").associate { it.getAttribute("name") to it.textContent }
            assertEquals(tag, english.map { it.getAttribute("name") }.sorted(), texts.keys.sorted())
            for (text in english) {
                val name = text.getAttribute("name")
                assertTrue("$tag $name is empty", texts.getValue(name).isNotBlank())
                assertEquals("$tag $name", places(text.textContent), places(texts.getValue(name)))
            }
            assertEquals(tag, plurals, elements(file, "plurals").map { it.getAttribute("name") })
            for (item in elements(file, "item")) assertTrue("$tag: ${item.textContent}", places(item.textContent) == listOf("%1\$d"))
        }
    }
}
