package fi.z9.companion.scan

import java.net.IDN

/** One station on the way. Without [ip] it did not answer. [ms] is missing when it does not answer a ping of its own. */
data class Hop(
    val number: Int,
    val ip: String = "",
    val name: String = "",
    val ms: Double? = null,
    val end: End = End.NONE,
) {
    /** TARGET: here is the address itself. REFUSED: this router says that the way ends here. */
    enum class End { NONE, TARGET, REFUSED }
}

/** Reads what the ping program of Android prints, without Android. */
object TraceLogic {
    const val MAX_HOPS = 30

    data class Answer(val ip: String, val ms: Double?, val end: Hop.End)

    private const val IP = "(\\d{1,3}(?:\\.\\d{1,3}){3})"
    private val HOST = Regex("[A-Za-z0-9_](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?")
    private val REPLY = Regex("bytes from (?:[^\\n(]*\\()?$IP\\)?:[^\\n]*time[=<]([0-9.]+) ?ms")
    private val NOTICE = Regex("From (?:[^\\n(]*\\()?$IP\\)?:? icmp_seq=\\d+ ([^\\n]+)")

    /** The name or address in what somebody typed or pasted, also from a web address, or null. */
    fun cleanTarget(raw: String): String? {
        val host = raw.trim().substringAfter("://").substringBefore('/').substringBefore('?').substringAfterLast('@')
        val bare = (if (host.count { it == ':' } == 1) host.substringBefore(':') else host).trimEnd('.')
        val ascii = try {
            IDN.toASCII(bare)
        } catch (_: IllegalArgumentException) {
            return null
        }
        return ascii.takeIf { HOST.matches(it) }
    }

    /** Who has answered, or null when nobody did. */
    fun read(output: String): Answer? {
        val replies = REPLY.findAll(output).toList()
        if (replies.isNotEmpty()) {
            return Answer(replies.first().groupValues[1], replies.mapNotNull { it.groupValues[2].toDoubleOrNull() }.minOrNull(), Hop.End.TARGET)
        }
        for (notice in NOTICE.findAll(output)) {
            val (ip, says) = notice.destructured
            if (says.contains("exceeded", ignoreCase = true)) return Answer(ip, null, Hop.End.NONE)
            if (Regex("unreachable|prohibited|filtered", RegexOption.IGNORE_CASE).containsMatchIn(says)) return Answer(ip, null, Hop.End.REFUSED)
        }
        return null
    }

    /** What the ping program itself complains about, such as a missing right or no network. */
    fun problem(output: String): String =
        output.lineSequence().map { it.trim() }.firstOrNull { it.startsWith("ping:") || it.startsWith("connect:") }?.substringAfter(':')?.trim().orEmpty()

    /** Ends the list at the target, and leaves out the silent stations at its end. */
    fun way(hops: Collection<Hop>): List<Hop> {
        val sorted = hops.sortedBy { it.number }
        val end = sorted.indexOfFirst { it.end != Hop.End.NONE }
        return if (end >= 0) sorted.take(end + 1) else sorted.dropLastWhile { it.ip.isEmpty() }
    }

    /**
     * The station that adds the most time, and how much. Some routers answer a ping late although they pass everything on at once:
     * only what all later stations have too counts as a delay of the way.
     */
    fun largestStep(hops: List<Hop>): Pair<Int, Double>? {
        val timed = hops.filter { it.ms != null }
        if (timed.size < 2) return null
        var before = 0.0
        var best: Pair<Int, Double>? = null
        timed.forEachIndexed { i, hop ->
            val real = timed.drop(i).minOf { it.ms ?: 0.0 }
            if (real - before >= WORTH_NAMING_MS && real - before > (best?.second ?: 0.0)) best = hop.number to real - before
            before = real
        }
        return best
    }

    private const val WORTH_NAMING_MS = 5.0
}
