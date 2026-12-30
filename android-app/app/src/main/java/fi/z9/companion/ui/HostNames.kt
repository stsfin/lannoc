package fi.z9.companion.ui

import android.content.Context
import fi.z9.companion.R
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.MapInfo

/** What a device is called in the list and on its page. */
object HostNames {
    fun role(ctx: Context, host: LanHost): String = when (host.role) {
        LanHost.Role.THIS_PHONE -> ctx.getString(R.string.scan_this_phone)
        LanHost.Role.ROUTER -> ctx.getString(R.string.scan_router)
        LanHost.Role.NONE -> ""
    }

    /** The own name first, then the one on the map, then its own, its role, and its address. */
    fun of(ctx: Context, host: LanHost, info: MapInfo?): String =
        HostPrefsStore.getLabel(ctx, host.ip)
            .ifEmpty { info?.name.orEmpty() }
            .ifEmpty { host.name }
            .ifEmpty { role(ctx, host) }
            .ifEmpty { host.ip }
}
