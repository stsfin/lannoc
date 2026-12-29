package fi.z9.companion.scan

import java.io.ByteArrayOutputStream

/** The packets that the scan sends and reads, without Android. Answers come from unknown devices, so nothing in them is trusted. */
object ScanPackets {
    private const val TYPE_PTR = 12
    private const val MAX_NAME = 60

    // --- ping ---

    /** An echo request. The kernel fills in id and checksum of a ping socket. */
    fun echoRequest(sequence: Int): ByteArray =
        byteArrayOf(8, 0, 0, 0, 0, 0, (sequence shr 8).toByte(), sequence.toByte()) + "z9-scan!".toByteArray()

    /** The sequence number of an echo reply, or null for anything else. */
    fun echoReply(packet: ByteArray, length: Int): Int? =
        if (length >= 8 && packet[0].toInt() == 0) u16(packet, 6) else null

    // --- names over DNS and mDNS ---

    fun reverseName(ip: String): String = ip.split(".").reversed().joinToString(".") + ".in-addr.arpa"

    /** Asks for the name of an address. */
    fun nameQuery(id: Int, ip: String): ByteArray {
        val out = ByteArrayOutputStream()
        for (v in listOf(id, 0x0100, 1, 0, 0, 0)) out.put16(v)
        for (label in reverseName(ip).split(".")) {
            out.write(label.length)
            out.write(label.toByteArray(Charsets.US_ASCII))
        }
        out.write(0)
        out.put16(TYPE_PTR)
        out.put16(1)
        return out.toByteArray()
    }

    /** The names in an answer, by the reverse name that was asked for. Empty when the packet is no such answer or is damaged. */
    fun nameAnswers(packet: ByteArray): Map<String, String> = try {
        readAnswers(packet)
    } catch (_: IndexOutOfBoundsException) {
        emptyMap()
    }

    private fun readAnswers(p: ByteArray): Map<String, String> {
        if (u16(p, 2) and 0x8000 == 0) return emptyMap() // a question
        val found = LinkedHashMap<String, String>()
        var pos = 12
        repeat(u16(p, 4)) { pos = readName(p, pos).second + 4 }
        repeat(u16(p, 6)) {
            val (owner, after) = readName(p, pos)
            val data = after + 10
            if (u16(p, after) == TYPE_PTR) {
                val name = clean(readName(p, data).first.removeSuffix(".local"))
                if (name.isNotEmpty()) found.putIfAbsent(owner.lowercase(), name)
            }
            pos = data + u16(p, after + 8)
        }
        return found
    }

    /** A name and the position after it. */
    private fun readName(p: ByteArray, start: Int): Pair<String, Int> {
        val labels = ArrayList<String>()
        var pos = start
        var after = -1
        var jumps = 0
        while (true) {
            val len = u8(p, pos)
            when {
                len == 0 -> return labels.joinToString(".") to (if (after >= 0) after else pos + 1)
                len >= 0xC0 -> { // the rest of the name is somewhere else in the packet
                    if (++jumps > 20) throw IndexOutOfBoundsException("name in a circle")
                    if (after < 0) after = pos + 2
                    pos = u16(p, pos) and 0x3FFF
                }
                else -> {
                    if (labels.size > 60 || pos + 1 + len > p.size) throw IndexOutOfBoundsException("name too long")
                    labels.add(String(p, pos + 1, len, Charsets.UTF_8))
                    pos += 1 + len
                }
            }
        }
    }

    // --- names of Windows and Samba (NetBIOS) ---

    fun netbiosQuery(id: Int): ByteArray {
        val out = ByteArrayOutputStream()
        for (v in listOf(id, 0, 1, 0, 0, 0)) out.put16(v)
        out.write(32)
        out.write(("CK" + "A".repeat(30)).toByteArray(Charsets.US_ASCII)) // the name "*"
        out.write(0)
        out.put16(0x21)
        out.put16(1)
        return out.toByteArray()
    }

    /** The computer's name in the answer, or "". */
    fun netbiosName(p: ByteArray): String {
        val table = 12 + 34 + 10
        if (p.size <= table || u16(p, 2) and 0x8000 == 0) return ""
        for (i in 0 until u8(p, table)) {
            val at = table + 1 + i * 18
            if (at + 18 > p.size) return ""
            val group = u16(p, at + 16) and 0x8000 != 0
            if (u8(p, at + 15) == 0 && !group) return clean(String(p, at, 15, Charsets.ISO_8859_1))
        }
        return ""
    }

    private fun clean(name: String): String = name.filter { !it.isISOControl() && it.category != CharCategory.FORMAT }.trim().take(MAX_NAME)

    private fun u8(p: ByteArray, at: Int): Int = p[at].toInt() and 255
    private fun u16(p: ByteArray, at: Int): Int = (u8(p, at) shl 8) or u8(p, at + 1)
    private fun ByteArrayOutputStream.put16(v: Int) {
        write(v shr 8)
        write(v)
    }
}
