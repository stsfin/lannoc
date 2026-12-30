package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.os.Handler
import android.os.Looper
import fi.z9.companion.R
import fi.z9.companion.appText
import fi.z9.companion.explain
import java.io.IOException
import java.net.Inet4Address
import java.net.InetAddress
import java.net.UnknownHostException
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Finds the routers between this phone and an address: a ping that may pass only n of them comes back from the n-th.
 * Android has a ping program for that, so no special rights are needed. The names come from the DNS server that the phone uses anyway.
 */
object Traceroute {
    enum class Step { IDLE, RUNNING, DONE, STOPPED, FAILED }

    data class State(
        val step: Step = Step.IDLE,
        val target: String = "",
        val hops: List<Hop> = emptyList(),
        val error: String = "",
    ) {
        val running get() = step == Step.RUNNING
        val end get() = hops.lastOrNull()?.end ?: Hop.End.NONE
    }

    private const val AT_ONCE = 5
    private const val SILENT_ROUNDS = 2 // ten stations without an answer: nothing more comes

    private val main = Handler(Looper.getMainLooper())
    private var stop = AtomicBoolean(true)

    @Volatile
    var state = State()
        private set
    var onChange: (() -> Unit)? = null

    fun start(ctx: Context, target: String) {
        if (state.running) return
        val app = ctx.applicationContext
        val mine = AtomicBoolean(false)
        stop = mine
        state = State(Step.RUNNING, target)
        onChange?.invoke()
        Thread({
            try {
                trace(app, target, mine)
            } catch (_: UnknownHostException) {
                update(mine) { it.copy(step = Step.FAILED, error = app.appText(R.string.trace_no_address, target)) }
            } catch (e: Exception) {
                update(mine) { it.copy(step = Step.FAILED, error = e.explain(app)) }
            }
        }, "z9-trace").start()
    }

    fun stop() = stop.set(true)

    @Synchronized
    private fun update(mine: AtomicBoolean, change: (State) -> State) {
        if (stop !== mine) return // a newer trace has begun
        state = change(state)
        main.post { onChange?.invoke() }
    }

    private fun trace(app: Context, target: String, stop: AtomicBoolean) {
        val address = InetAddress.getAllByName(target).firstOrNull { it is Inet4Address } ?: throw UnknownHostException(target)
        val ip = address.hostAddress.orEmpty()
        val router = gateway(app)
        val found = HashMap<Int, Hop>()
        fun note(hop: Hop) = synchronized(found) {
            found[hop.number] = hop
            val way = TraceLogic.way(found.values)
            update(stop) { it.copy(hops = way) }
        }

        val pool = Executors.newFixedThreadPool(AT_ONCE)
        val names = Executors.newFixedThreadPool(AT_ONCE)
        try {
            var silentRounds = 0
            for (round in (1..TraceLogic.MAX_HOPS).chunked(AT_ONCE)) {
                val answers = pool.invokeAll(round.map { number ->
                    Callable<Pair<Hop?, String>> {
                        if (stop.get()) return@Callable null to ""
                        val output = ping(ip, number)
                        val answer = TraceLogic.read(output)
                        val hop = when {
                            answer == null -> Hop(number)
                            answer.end == Hop.End.TARGET -> Hop(number, ip, if (target == ip) "" else target, answer.ms, answer.end)
                            else -> Hop(number, answer.ip, if (answer.ip == router) app.appText(R.string.scan_router) else "", ping(answer.ip).let { TraceLogic.read(it)?.ms }, answer.end)
                        }
                        note(hop)
                        hop to TraceLogic.problem(output)
                    }
                }).map { it.get() }
                if (stop.get()) break
                val hops = answers.mapNotNull { it.first }
                for (hop in hops) if (hop.ip.isNotEmpty() && hop.name.isEmpty()) names.execute {
                    val name = InetAddress.getByName(hop.ip).canonicalHostName
                    if (name != hop.ip) note(hop.copy(name = name))
                }
                if (hops.any { it.end != Hop.End.NONE }) break
                silentRounds = if (hops.all { it.ip.isEmpty() }) silentRounds + 1 else 0
                val problem = answers.firstOrNull { it.second.isNotEmpty() }?.second.orEmpty()
                if (silentRounds > 0 && problem.isNotEmpty()) throw IOException(problem)
                if (silentRounds == SILENT_ROUNDS) break
            }
        } finally {
            pool.shutdownNow()
            names.shutdown() // the last names may still come in
        }
        update(stop) { it.copy(step = if (stop.get()) Step.STOPPED else Step.DONE) }
    }

    private fun gateway(app: Context): String? {
        val cm = app.getSystemService(ConnectivityManager::class.java)
        return cm.getLinkProperties(cm.activeNetwork)?.routes?.firstOrNull { it.isDefaultRoute && it.gateway is Inet4Address }?.gateway?.hostAddress
    }

    /** Two tries. [passes]: how many routers may pass it on, all of them without it. [ip] is always a checked address, never typed text. */
    private fun ping(ip: String, passes: Int? = null): String {
        val limit = if (passes == null) emptyList() else listOf("-t", "$passes")
        val process = ProcessBuilder(listOf("/system/bin/ping", "-n", "-c", "2", "-i", "0.3", "-W", "1") + limit + ip).redirectErrorStream(true).start()
        return process.inputStream.bufferedReader().use { it.readText() }.also { process.waitFor() }
    }
}
