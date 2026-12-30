package fi.z9.companion

import fi.z9.companion.scan.DeepPort
import fi.z9.companion.scan.DeepScanLogic
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DeepScannerTest {
    @Test
    fun cleansPlainAndHttpBanners() {
        assertEquals("SSH-2.0-ROSSSH", DeepScanLogic.cleanBanner("SSH-2.0-ROSSSH\r\n\u0000extra", false))
        val http = "HTTP/1.0 200 OK\r\nDate: Tue, 30 Dec 2026\r\nServer: nginx/1.24\r\n\r\n<html>"
        assertEquals("HTTP/1.0 200 OK · Server: nginx/1.24", DeepScanLogic.cleanBanner(http, true))
        assertEquals("", DeepScanLogic.cleanBanner("\u0000\u0001\r\n", false))
    }

    @Test
    fun buildsWebUrlsOnlyForWebPorts() {
        assertEquals("http://192.0.2.1", DeepScanLogic.webUrl("192.0.2.1", 80))
        assertEquals("https://192.0.2.1", DeepScanLogic.webUrl("192.0.2.1", 443))
        assertEquals("https://192.0.2.1:8006", DeepScanLogic.webUrl("192.0.2.1", 8006))
        assertEquals("http://192.0.2.1:8123", DeepScanLogic.webUrl("192.0.2.1", 8123))
        assertNull(DeepScanLogic.webUrl("192.0.2.1", 22))
    }

    @Test
    fun estimatesOsFromBannersAndPorts() {
        assertEquals("MikroTik RouterOS", DeepScanLogic.estimateOs(listOf(DeepPort(22, "SSH", "SSH-2.0-ROSSSH"))))
        assertEquals("Linux (Ubuntu)", DeepScanLogic.estimateOs(listOf(DeepPort(22, "SSH", "SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13"))))
        assertEquals("Proxmox VE (Linux)", DeepScanLogic.estimateOs(listOf(DeepPort(22, "SSH"), DeepPort(8006, "Proxmox"))))
        assertEquals("Home Assistant OS (Linux)", DeepScanLogic.estimateOs(listOf(DeepPort(8123, "Home Assistant"))))
        assertEquals("Windows", DeepScanLogic.estimateOs(listOf(DeepPort(3389, "RDP"), DeepPort(445, "SMB"))))
        assertEquals("iOS / iPadOS", DeepScanLogic.estimateOs(listOf(DeepPort(62078, "iPhone / iPad"))))
        assertEquals("", DeepScanLogic.estimateOs(listOf(DeepPort(80, "HTTP"))))
        assertEquals("Windows (TTL 128)", DeepScanLogic.estimateOs(emptyList(), ttl = 128))
        assertEquals("Router / Network Gear (TTL 255)", DeepScanLogic.estimateOs(emptyList(), ttl = 255))
        assertEquals("Linux / macOS / Android (TTL 64)", DeepScanLogic.estimateOs(emptyList(), ttl = 64))
        assertEquals("TP-Link Router Firmware", DeepScanLogic.estimateOs(listOf(DeepPort(80, "HTTP")), ttl = 64, vendor = "TP-Link", model = "Archer AX20"))
        assertEquals("Printer Firmware", DeepScanLogic.estimateOs(emptyList(), ttl = 64, vendor = "Brother"))
    }

    @Test
    fun parsesPingTtlOutput() {
        assertEquals(64, DeepScanLogic.parsePingTtl("64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=2.1 ms"))
        assertEquals(128, DeepScanLogic.parsePingTtl("64 bytes from 192.0.2.10: icmp_seq=1 TTL=128 time=1.4 ms"))
        assertNull(DeepScanLogic.parsePingTtl("1 packets transmitted, 0 received"))
    }

    @Test
    fun plansEachPortOnceAndInOrder() {
        val plan = DeepScanLogic.plan(setOf(2222, 80, 70000))
        assertEquals(DeepScanLogic.PORTS.size + 1, plan.size)
        assertEquals(plan.sorted(), plan)
        assertEquals(1, plan.count { it == 80 })
    }
}
