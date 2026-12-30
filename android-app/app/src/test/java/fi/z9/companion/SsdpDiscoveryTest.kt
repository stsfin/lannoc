package fi.z9.companion

import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.SsdpLogic
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SsdpDiscoveryTest {
    @Test
    fun extractsHttpLocationOnly() {
        val resp = "HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=120\r\nLOCATION: http://192.0.2.9:1900/igd.xml\r\nST: upnp:rootdevice\r\n\r\n"
        assertEquals("http://192.0.2.9:1900/igd.xml", SsdpLogic.locationFromResponse(resp))
        assertNull(SsdpLogic.locationFromResponse("HTTP/1.1 200 OK\r\nLOCATION: file:///etc/passwd\r\n\r\n"))
    }

    @Test
    fun parsesUpnpXmlAndClassifiesWithoutMac() {
        val xml = """
            <root xmlns="urn:schemas-upnp-org:device-1-0">
              <device>
                <deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType>
                <friendlyName>WPS Access Point</friendlyName>
                <manufacturer>TP-Link &amp; Co</manufacturer>
                <modelName>Archer AX20</modelName>
                <modelNumber>v1.2</modelNumber>
              </device>
            </root>
        """.trimIndent()
        val info = SsdpLogic.parseDescriptionXml(xml)
        assertEquals("WPS Access Point", info.friendlyName)
        assertEquals("TP-Link & Co", info.manufacturer)
        assertEquals("Archer AX20 v1.2", info.model)
        assertEquals("InternetGatewayDevice", info.deviceType)

        val host = LanHost("192.0.2.9", name = info.friendlyName, vendor = info.manufacturer, model = info.model, deviceHint = info.deviceType)
        assertEquals(HostKind.ROUTER, HostKind.classify(host))
        assertEquals(HostKind.MEDIA, HostKind.classify(LanHost("192.0.2.31", ports = setOf(8009))))
    }

    @Test
    fun extractsHtmlTitleCleanly() {
        assertEquals("Proxmox Virtual Environment", SsdpLogic.extractHtmlTitle("<html><head><TITLE>  Proxmox   Virtual Environment </TITLE></head></html>"))
        assertEquals("", SsdpLogic.extractHtmlTitle("<html><body>No title</body></html>"))
    }
}
