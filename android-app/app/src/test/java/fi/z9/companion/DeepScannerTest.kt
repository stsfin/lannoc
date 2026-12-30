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
    }
}
