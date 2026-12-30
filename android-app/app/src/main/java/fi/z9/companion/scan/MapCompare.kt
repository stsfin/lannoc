package fi.z9.companion.scan

import android.os.Handler
import android.os.Looper
import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import fi.z9.companion.TextError
import fi.z9.companion.Z9Instance
import org.json.JSONArray
import org.json.JSONObject

/** What the map of a Z9 server says about an address. */
data class MapInfo(
    val known: Boolean,
    val name: String,
    val maker: String,
    val mac: String,
    val category: String = "",
    val model: String = "",
    val room: String = "",
    val notes: String = "",
)

/** The answer to a comparison. Older servers say nothing about [mayAdd]: only administrators could ask them. */
data class MapAnswer(
    val devices: Map<String, MapInfo>,
    val mayAdd: Boolean,
    /** The account sees only some customers or sites, so an unknown device may be on the map all the same. */
    val limited: Boolean,
)

/** The questions to the server and its answers, without Android. */
object MapMessages {
    /** [sure]: the owner says that the map is about this network. */
    fun question(hosts: List<LanHost>, sure: Boolean): JSONObject {
        val list = JSONArray()
        for (h in hosts.filter { it.role != LanHost.Role.THIS_PHONE }) {
            list.put(JSONObject().put("ip", h.ip).put("hostname", h.name).put("openPorts", JSONArray(h.ports.sorted())))
        }
        val own = hosts.firstOrNull { it.role == LanHost.Role.THIS_PHONE }?.ip.orEmpty()
        return JSONObject().put("ownIp", own).put("sure", sure).put("hosts", list)
    }

    /** Null when the server can't tell whether the phone is in the network of its map. */
    fun answer(res: JSONObject): MapAnswer? {
        if (!res.optBoolean("sameNetwork", false)) return null
        val devices = res.optJSONArray("devices") ?: JSONArray()
        val byAddress = (0 until devices.length()).map { devices.getJSONObject(it) }.associate {
            it.optString("ip") to MapInfo(
                known = it.optBoolean("known"),
                name = it.optString("name"),
                maker = it.optString("maker"),
                mac = it.optString("mac"),
                category = it.optString("category"),
                model = it.optString("model"),
                room = it.optString("room"),
                notes = it.optString("notes"),
            )
        }
        return MapAnswer(byAddress, res.optBoolean("mayAdd", true), res.optBoolean("limited", false))
    }
}

/** Compares the scan with the map of a paired server. Only when the user asks for it: until then nothing leaves the phone. */
object MapCompare {
    enum class Step { NOT_ASKED, ASKING, OTHER_NETWORK, SHOWN, FAILED }

    data class State(
        val step: Step = Step.NOT_ASKED,
        val server: Z9Instance? = null,
        val sure: Boolean = false,
        val devices: Map<String, MapInfo> = emptyMap(),
        val mayAdd: Boolean = false,
        val limited: Boolean = false,
        val added: Int = 0,
        val problem: Exception? = null,
    )

    private val main = Handler(Looper.getMainLooper())

    /** Read and changed on the main thread only. */
    var state = State()
        private set
    var onChange: (() -> Unit)? = null

    private fun show(next: State) {
        state = next
        onChange?.invoke()
    }

    fun forget() = show(State())

    fun ask(server: Z9Instance, hosts: List<LanHost>, sure: Boolean) = send(State(server = server, sure = sure), hosts, emptyList())

    /** Puts the devices that the map does not know on it, and compares again. */
    fun addNew(hosts: List<LanHost>) = send(state, hosts, newOnes(hosts))

    /** Puts one single discovered device on the map and refreshes the comparison. */
    fun addOne(hosts: List<LanHost>, host: LanHost) = send(state, hosts, listOf(host))

    fun newOnes(hosts: List<LanHost>): List<LanHost> =
        hosts.filter { it.role != LanHost.Role.THIS_PHONE && state.devices[it.ip]?.known == false }

    private fun send(from: State, hosts: List<LanHost>, add: List<LanHost>) {
        val server = from.server ?: return
        if (state.step == Step.ASKING) return
        val asking = from.copy(step = Step.ASKING, problem = null)
        show(asking)
        Thread({
            val next = try {
                val added = if (add.isEmpty()) 0 else {
                    val own = hosts.filter { it.role == LanHost.Role.THIS_PHONE }
                    post(server, "/scan/add", MapMessages.question(own + add, from.sure)).optInt("added")
                }
                when (val a = MapMessages.answer(post(server, "/scan", MapMessages.question(hosts, from.sure)))) {
                    null -> asking.copy(step = Step.OTHER_NETWORK)
                    else -> asking.copy(step = Step.SHOWN, devices = a.devices, mayAdd = a.mayAdd, limited = a.limited, added = added)
                }
            } catch (e: Exception) {
                asking.copy(step = Step.FAILED, problem = e)
            }
            main.post { if (state === asking) show(next) } // a new scan has made this answer worthless
        }, "z9-map-compare").start()
    }

    private fun post(server: Z9Instance, path: String, body: JSONObject): JSONObject {
        val (code, res) = PinnedHttp.postJson("${server.url}/api/v64/android-companion$path", server.certSha256, body, server.token)
        // a server that does not know this address asks for a sign-in
        if (code == 404 || res.optBoolean("requireLogin")) throw TextError(R.string.error_server_old)
        if (code !in 200..299 || !res.optBoolean("ok", false)) error(res.optString("error").ifBlank { "HTTP $code" })
        return res
    }
}
