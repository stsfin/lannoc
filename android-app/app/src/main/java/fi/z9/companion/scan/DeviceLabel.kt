package fi.z9.companion.scan

import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import fi.z9.companion.TextError
import fi.z9.companion.Z9Instance
import fi.z9.companion.sameOrigin
import org.json.JSONArray
import org.json.JSONObject
import java.net.URI
import java.net.URLDecoder

/**
 * A printed QR label: a link to a device of the map, `/mobile?device=<id>` on cable and rack labels and `/?node=<id>` on stickers.
 * [server] is only compared with the paired servers. The app never opens it: anybody can print a label.
 */
data class DeviceLabel(val server: String, val id: String) {
    /** The paired servers that the label can be from: those with its address, or all when none has it. */
    fun candidates(paired: List<Z9Instance>): List<Z9Instance> = paired.filter(::isOf).ifEmpty { paired }

    fun isOf(server: Z9Instance): Boolean = sameOrigin(server.url, this.server)

    companion object {
        private const val MAX_LENGTH = 2000

        fun parse(raw: String): DeviceLabel? {
            val text = raw.trim()
            if (text.length > MAX_LENGTH) return null
            val uri = try { URI(text) } catch (_: Exception) { return null }
            if (uri.scheme?.lowercase() !in setOf("http", "https") || uri.host.isNullOrEmpty() || uri.rawUserInfo != null) return null
            // stickers from before 5.35 have #focus=<id>
            val pairs = (uri.rawQuery.orEmpty().split('&') + uri.rawFragment.orEmpty().split('&')).associate { it.substringBefore('=') to it.substringAfter('=', "") }
            val raws = listOf("device", "node", "focus").firstNotNullOfOrNull { pairs[it]?.takeIf(String::isNotEmpty) } ?: return null
            val id = try { URLDecoder.decode(raws, "UTF-8") } catch (_: IllegalArgumentException) { return null }
            return DeviceLabel("${uri.scheme.lowercase()}://${uri.rawAuthority}", id)
        }
    }
}

/** What the server knows about the device of a label. */
data class LabelledDevice(
    val name: String,
    val category: String,
    val ips: List<String>,
    val macs: List<String>,
    val maker: String,
    val model: String,
    val customer: String,
    val site: String,
    /** Building, floor, room and rack, as far as they are known. */
    val place: List<String>,
    val notes: String,
    val serial: String,
    val warrantyEnd: String,
    /** Null: the server does not know. */
    val online: Boolean?,
    val cables: List<Cable>,
    val endpoint: Endpoint?,
) {
    data class Cable(val name: String, val port: String, val otherPort: String, val label: String)

    data class Endpoint(val name: String, val os: String, val online: Boolean)

    companion object {
        fun from(o: JSONObject): LabelledDevice {
            val cables = o.optJSONArray("links") ?: JSONArray()
            return LabelledDevice(
                name = o.optString("name"),
                category = o.optString("category"),
                ips = texts(o.optJSONArray("ips")),
                macs = texts(o.optJSONArray("macs")),
                maker = o.optString("maker"),
                model = o.optString("model"),
                customer = o.optString("customer"),
                site = o.optString("site"),
                place = listOf("building", "floor", "room", "rack").map { o.optString(it) }.filter { it.isNotEmpty() },
                notes = o.optString("notes"),
                serial = o.optString("serial"),
                warrantyEnd = o.optString("warrantyEnd"),
                online = if (o.isNull("online")) null else o.optBoolean("online"),
                cables = (0 until cables.length()).map { cables.getJSONObject(it) }.map {
                    Cable(it.optString("name"), it.optString("port"), it.optString("otherPort"), it.optString("label"))
                },
                endpoint = o.optJSONObject("endpoint")?.let { Endpoint(it.optString("name"), it.optString("os"), it.optBoolean("online")) },
            )
        }

        private fun texts(list: JSONArray?): List<String> = (0 until (list?.length() ?: 0)).map { list!!.optString(it) }

        /** Asks a paired server. Not on the main thread. */
        fun ask(server: Z9Instance, id: String): LabelledDevice {
            val (code, res) = PinnedHttp.postJson("${server.url}/api/v64/android-companion/device", server.certSha256, JSONObject().put("id", id), server.token)
            if (res.optBoolean("notFound")) throw TextError(R.string.label_unknown, server.name)
            // a server that does not know this address asks for a sign-in
            if (code == 404 || res.optBoolean("requireLogin")) throw TextError(R.string.error_server_old)
            val device = res.optJSONObject("device")
            if (code !in 200..299 || device == null) error(res.optString("error").ifBlank { "HTTP $code" })
            return from(device)
        }
    }
}
