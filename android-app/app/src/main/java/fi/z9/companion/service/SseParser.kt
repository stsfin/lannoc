package fi.z9.companion.service

import java.io.BufferedReader

/** One dispatched Server-Sent Event from `/api/v64/android-companion/stream`. */
data class SseEvent(
    val event: String,
    val id: String,
    val data: String,
)

/**
 * Pure-Kotlin Server-Sent Events (SSE) stream reader and reconnect backoff helper.
 * Kept free of Android framework types so it can be unit-tested directly on the JVM.
 */
object SseParser {
    const val INITIAL_BACKOFF_MS = 2_000L
    const val MAX_BACKOFF_MS = 60_000L

    fun nextBackoffMs(currentMs: Long): Long =
        (currentMs * 2).coerceIn(INITIAL_BACKOFF_MS, MAX_BACKOFF_MS)

    /**
     * Reads SSE frames from [reader] until EOF, [shouldContinue] returns false,
     * or [onEvent] returns true (indicating the caller wants to stop the stream, e.g. revoked).
     */
    fun readStream(
        reader: BufferedReader,
        shouldContinue: () -> Boolean,
        onEvent: (SseEvent) -> Boolean,
    ) {
        var evName = "message"
        var evId = ""
        val dataBuf = StringBuilder()
        while (shouldContinue()) {
            val line = reader.readLine() ?: break
            when {
                line.startsWith(":") -> Unit // comment / ": ping" heartbeat
                line.startsWith("event:") -> evName = line.removePrefix("event:").trim()
                line.startsWith("id:") -> evId = line.removePrefix("id:").trim()
                line.startsWith("data:") -> {
                    if (dataBuf.isNotEmpty()) dataBuf.append('\n')
                    val chunk = line.removePrefix("data:")
                    dataBuf.append(if (chunk.startsWith(" ")) chunk.substring(1) else chunk)
                }
                line.isEmpty() -> {
                    if (dataBuf.isNotEmpty()) {
                        val stop = onEvent(SseEvent(evName, evId, dataBuf.toString().trim()))
                        if (stop) return
                    }
                    evName = "message"
                    evId = ""
                    dataBuf.setLength(0)
                }
            }
        }
    }
}
