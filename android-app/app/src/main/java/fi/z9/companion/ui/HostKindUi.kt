package fi.z9.companion.ui

import fi.z9.companion.R
import fi.z9.companion.scan.HostKind

/** The icon and the name of each [HostKind]. */
object HostKindUi {
    fun iconRes(kind: HostKind): Int = when (kind) {
        HostKind.PHONE -> R.drawable.ic_host_phone
        HostKind.TABLET -> R.drawable.ic_host_tablet
        HostKind.COMPUTER -> R.drawable.ic_host_computer
        HostKind.LAPTOP -> R.drawable.ic_host_laptop
        HostKind.SERVER -> R.drawable.ic_host_server
        HostKind.NAS -> R.drawable.ic_host_nas
        HostKind.RASPBERRY_PI -> R.drawable.ic_host_raspberry
        HostKind.ROUTER -> R.drawable.ic_host_router
        HostKind.ACCESS_POINT -> R.drawable.ic_host_ap
        HostKind.SWITCH -> R.drawable.ic_host_switch
        HostKind.PRINTER -> R.drawable.ic_host_printer
        HostKind.PRINTER_3D -> R.drawable.ic_host_printer3d
        HostKind.CAMERA -> R.drawable.ic_host_camera
        HostKind.MEDIA -> R.drawable.ic_host_media
        HostKind.SPEAKER -> R.drawable.ic_host_speaker
        HostKind.GAME_CONSOLE -> R.drawable.ic_host_console
        HostKind.SMART_HOME -> R.drawable.ic_host_smarthome
        HostKind.LIGHT -> R.drawable.ic_host_light
        HostKind.PLUG -> R.drawable.ic_host_plug
        HostKind.SENSOR -> R.drawable.ic_host_sensor
        HostKind.UPS -> R.drawable.ic_host_ups
        HostKind.DEVICE -> R.drawable.ic_host_device
    }

    fun labelRes(kind: HostKind): Int = when (kind) {
        HostKind.PHONE -> R.string.host_kind_phone
        HostKind.TABLET -> R.string.host_kind_tablet
        HostKind.COMPUTER -> R.string.host_kind_computer
        HostKind.LAPTOP -> R.string.host_kind_laptop
        HostKind.SERVER -> R.string.host_kind_server
        HostKind.NAS -> R.string.host_kind_nas
        HostKind.RASPBERRY_PI -> R.string.host_kind_pi
        HostKind.ROUTER -> R.string.host_kind_router
        HostKind.ACCESS_POINT -> R.string.host_kind_access_point
        HostKind.SWITCH -> R.string.host_kind_switch
        HostKind.PRINTER -> R.string.host_kind_printer
        HostKind.PRINTER_3D -> R.string.host_kind_printer_3d
        HostKind.CAMERA -> R.string.host_kind_camera
        HostKind.MEDIA -> R.string.host_kind_media
        HostKind.SPEAKER -> R.string.host_kind_speaker
        HostKind.GAME_CONSOLE -> R.string.host_kind_console
        HostKind.SMART_HOME -> R.string.host_kind_smart_home
        HostKind.LIGHT -> R.string.host_kind_light
        HostKind.PLUG -> R.string.host_kind_plug
        HostKind.SENSOR -> R.string.host_kind_sensor
        HostKind.UPS -> R.string.host_kind_ups
        HostKind.DEVICE -> R.string.host_kind_device
    }
}
