package fi.z9.companion

import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.MapInfo
import org.junit.Assert.assertEquals
import org.junit.Test

class HostKindTest {
    @Test
    fun rolesAlwaysWin() {
        assertEquals(HostKind.PHONE, HostKind.classify(LanHost("192.0.2.36", name = "server-box", role = LanHost.Role.THIS_PHONE)))
        assertEquals(HostKind.ROUTER, HostKind.classify(LanHost("192.0.2.1", name = "desktop", role = LanHost.Role.ROUTER)))
    }

    @Test
    fun classifiesByOpenPorts() {
        assertEquals(HostKind.PHONE, HostKind.classify(LanHost("192.0.2.8", ports = setOf(62078))))
        assertEquals(HostKind.PRINTER, HostKind.classify(LanHost("192.0.2.20", ports = setOf(9100, 80))))
        assertEquals(HostKind.CAMERA, HostKind.classify(LanHost("192.0.2.21", ports = setOf(554, 80))))
        assertEquals(HostKind.MEDIA, HostKind.classify(LanHost("192.0.2.22", ports = setOf(32400))))
        assertEquals(HostKind.SMART_HOME, HostKind.classify(LanHost("192.0.2.23", ports = setOf(8123))))
        assertEquals(HostKind.SERVER, HostKind.classify(LanHost("192.0.2.24", ports = setOf(8006, 22))))
        assertEquals(HostKind.COMPUTER, HostKind.classify(LanHost("192.0.2.25", ports = setOf(3389))))
        assertEquals(HostKind.SERVER, HostKind.classify(LanHost("192.0.2.26", ports = setOf(22))))
    }

    @Test
    fun classifiesByHostnameAndMapMaker() {
        assertEquals(HostKind.PHONE, HostKind.classify(LanHost("192.0.2.36", name = "CPH2647"), MapInfo(true, "CPH2647", "OnePlus", "")))
        assertEquals(HostKind.ROUTER, HostKind.classify(LanHost("192.0.2.9", name = "WPS Access Point"), MapInfo(true, "", "TP-Link", "")))
        assertEquals(HostKind.SWITCH, HostKind.classify(LanHost("192.0.2.11", name = "usw-lite-8-poe")))
        assertEquals(HostKind.MEDIA, HostKind.classify(LanHost("192.0.2.31", name = "Living-Room-Sonos")))
        assertEquals(HostKind.SMART_HOME, HostKind.classify(LanHost("192.0.2.40", name = "Airthings Hub")))
        assertEquals(HostKind.SERVER, HostKind.classify(LanHost("192.0.2.50", name = "pi4-master")))
        assertEquals(HostKind.COMPUTER, HostKind.classify(LanHost("192.0.2.60", name = "Jonnes-MacBook-Air.local")))
    }

    @Test
    fun shortWordsInsideOtherWordsDoNotCount() {
        assertEquals(HostKind.SERVER, HostKind.classify(LanHost("192.0.2.80", name = "monitoring-server")))
        assertEquals(HostKind.COMPUTER, HostKind.classify(LanHost("192.0.2.81", name = "engineering-laptop")))
        assertEquals(HostKind.CAMERA, HostKind.classify(LanHost("192.0.2.82", name = "spring-ring-door")))
        assertEquals(HostKind.CAMERA, HostKind.classify(LanHost("192.0.2.83", name = "RingDoorbell")))
    }

    @Test
    fun mapCategoryAndLocalOverrideWork() {
        assertEquals(HostKind.PRINTER, HostKind.classify(LanHost("192.0.2.70"), MapInfo(true, "Office", "", "", category = "printer")))
        assertEquals(HostKind.CAMERA, HostKind.classify(LanHost("192.0.2.71"), MapInfo(true, "Gate", "", "", category = "camera")))
        assertEquals(HostKind.MEDIA, HostKind.classify(LanHost("192.0.2.1", role = LanHost.Role.ROUTER), override = HostKind.MEDIA))
    }

    @Test
    fun fallsBackToGenericDevice() {
        assertEquals(HostKind.DEVICE, HostKind.classify(LanHost("192.0.2.99")))
        assertEquals(HostKind.DEVICE, HostKind.classify(LanHost("192.0.2.100", name = "MAC-08F94C", ports = setOf(80))))
    }
}
