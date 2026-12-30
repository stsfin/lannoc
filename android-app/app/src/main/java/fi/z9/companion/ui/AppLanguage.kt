package fi.z9.companion.ui

import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import java.util.Locale

/** The language of the app: the one of the phone, unless another is chosen in the settings. Android 13 and newer show the same choice in the settings of the phone. */
object AppLanguage {
    /** Each has its own folder of texts, and its line in res/xml/locales_config.xml. */
    val TAGS = listOf(
        "en", "bg", "cs", "da", "de", "el", "es", "et", "fi", "fr", "ga", "hi", "hu", "is", "it", "ja",
        "ko", "lt", "lv", "mt", "nb", "nl", "pl", "pt", "sk", "sl", "sq", "sr-Latn", "sv", "th", "uk",
    )

    /** In the language itself, so that everybody finds their own. */
    fun nameOf(tag: String): String {
        val locale = Locale.forLanguageTag(tag)
        return locale.getDisplayLanguage(locale).replaceFirstChar { it.titlecase(locale) }
    }

    /** "" follows the phone. */
    fun chosen(): String {
        val locale = AppCompatDelegate.getApplicationLocales().get(0) ?: return ""
        return TAGS.firstOrNull { Locale.forLanguageTag(it).language == locale.language }.orEmpty()
    }

    fun choose(tag: String) = AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))
}
