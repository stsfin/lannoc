package fi.z9.companion.ui

import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import java.util.Locale

/** The language of the app: the one of the phone, unless another is chosen in the settings. Android 13 and newer show the same choice in the settings of the phone. */
object AppLanguage {
    /** Each has its own folder of texts, and its line in res/xml/locales_config.xml. */
    val TAGS = listOf(
        "en", "ar", "bg", "cs", "da", "de", "el", "es", "et", "fi", "fil", "fr", "ga", "hi", "hr", "hu", "id", "is", "it", "ja", "ko",
        "lt", "lv", "mt", "nb", "nl", "pl", "pt", "pt-BR", "ro", "sk", "sl", "sq", "sr-Latn", "sv", "th", "tr", "uk", "ur", "zh-CN", "zh-TW",
    )

    /** Chinese is named by its writing, not by a country. */
    private val SHOWN_AS = mapOf("zh-CN" to "zh-Hans", "zh-TW" to "zh-Hant")

    /** In the language itself, so that everybody finds their own. */
    fun nameOf(tag: String): String {
        val locale = Locale.forLanguageTag(SHOWN_AS[tag] ?: tag)
        val name = if (tag == "sr-Latn") locale.getDisplayLanguage(locale) else locale.getDisplayName(locale)
        return name.replaceFirstChar { it.titlecase(locale) }
    }

    /** "" follows the phone. */
    fun chosen(): String {
        val locale = AppCompatDelegate.getApplicationLocales().get(0) ?: return ""
        return match(locale)
    }

    /** Portuguese and Chinese are there twice: the country decides. */
    fun match(locale: Locale): String {
        val same = TAGS.filter { Locale.forLanguageTag(it).language == locale.language }
        return (same.firstOrNull { Locale.forLanguageTag(it).country == locale.country } ?: same.firstOrNull()).orEmpty()
    }

    fun choose(tag: String) = AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))
}
