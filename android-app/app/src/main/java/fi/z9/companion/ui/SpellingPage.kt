package fi.z9.companion.ui

import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R

/** *Settings → Help and about → Spelling alphabet*. The code words are the same in every language: that is their purpose. */
object SpellingPage {
    const val KEY = "spelling"

    private val WORDS = listOf(
        "Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo", "Lima", "Mike",
        "November", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango", "Uniform", "Victor", "Whiskey", "X-ray", "Yankee", "Zulu",
    )
    private val DIGITS = listOf("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Niner")

    fun open(activity: AppCompatActivity, pages: PageHost) {
        val view = pages.open(KEY, R.layout.page_rows)
        view.findViewById<TextView>(R.id.pageTitle).setText(R.string.help_spelling)
        val list = view.findViewById<LinearLayout>(R.id.pageRows)
        val all = WORDS.map { it.take(1) to it } + DIGITS.mapIndexed { n, word -> "$n" to word }
        all.forEach { (sign, word) ->
            val line = list.addLine(R.layout.item_spelling)
            line.findViewById<TextView>(R.id.spellingSign).text = sign
            line.findViewById<TextView>(R.id.spellingWord).text = word
        }
    }
}
