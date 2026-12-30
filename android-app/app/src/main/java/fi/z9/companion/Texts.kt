package fi.z9.companion

import android.content.Context
import androidx.core.content.ContextCompat
import java.security.cert.CertificateException

/** An error that the app can explain in the language of the user. */
interface Explained {
    val textRes: Int
    val args: List<Any>
}

/** Thrown where there is no language yet, and turned into text by [explain]. */
class TextError(override val textRes: Int, override val args: List<Any> = emptyList()) : IllegalStateException("text $textRes $args"), Explained {
    constructor(textRes: Int, arg: Any) : this(textRes, listOf(arg))
}

class WrongCertificate(override val textRes: Int) : CertificateException("text $textRes"), Explained {
    override val args = emptyList<Any>()
}

/** In the language chosen for this app, also in the service and in notifications: before Android 13 only windows get it by themselves. */
fun Context.appText(textRes: Int, vararg args: Any): String = ContextCompat.getContextForLanguage(this).getString(textRes, *args)

/** What went wrong. Messages of Android itself and of the server stay as they are. */
fun Throwable.explain(ctx: Context): String {
    val known = generateSequence(this) { it.cause }.take(8).firstNotNullOfOrNull { it as? Explained }
    return if (known != null) ctx.appText(known.textRes, *known.args.toTypedArray()) else message ?: javaClass.simpleName
}
