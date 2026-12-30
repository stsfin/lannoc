package fi.z9.companion

import fi.z9.companion.scan.DeviceLabel
import fi.z9.companion.scan.LabelledDevice
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DeviceLabelTest {
    private fun server(url: String) = Z9Instance(id = url, name = "Synthetic", url = url, certSha256 = "", token = "", deviceId = "")

    @Test
    fun bothKindsOfLabelsAreRead() {
        assertEquals(DeviceLabel("https://z9.example.com", "gw-1"), DeviceLabel.parse("https://z9.example.com/mobile?device=gw-1"))
        assertEquals(DeviceLabel("http://192.0.2.5:8088", "rack 1/ä+b&c"), DeviceLabel.parse(" http://192.0.2.5:8088/?node=rack%201%2F%C3%A4%2Bb%26c "))
        assertEquals(DeviceLabel("http://[2001:db8::5]:8088", "sw"), DeviceLabel.parse("http://[2001:db8::5]:8088/network-map.html?lang=fi&node=sw"))
        assertEquals("before 5.35", DeviceLabel("https://z9.example.com", "gw-1"), DeviceLabel.parse("https://z9.example.com/#focus=gw-1"))
    }

    @Test
    fun otherCodesAreNoLabels() {
        for (raw in listOf(
            "", "hello", "https://z9.example.com/", "https://z9.example.com/?node=", "https://z9.example.com/?node=%zz", "https:///?node=a", "javascript:alert(1)?node=a",
            "https://z9.example.com@evil.example/?node=a", """{"v":1,"n":"Z9","u":"https://z9.example.com","c":"z9p_x"}""", "https://z9.example.com/?node=" + "a".repeat(2000),
        )) assertNull(raw, DeviceLabel.parse(raw))
    }

    @Test
    fun theServerOfTheLabelIsAskedFirst() {
        val home = server("https://z9.example.com")
        val work = server("http://192.0.2.5:8088")
        assertEquals(listOf(work), DeviceLabel("http://192.0.2.5:8088", "a").candidates(listOf(home, work)))
        assertEquals(listOf(home), DeviceLabel("https://z9.example.com:443", "a").candidates(listOf(home, work)))
        assertEquals("printed under another address", listOf(home, work), DeviceLabel("https://z9.local", "a").candidates(listOf(home, work)))
    }

    @Test
    fun theAnswerIsRead() {
        val full = """{"name":"Switch","category":"switch","ips":["192.0.2.2"],"macs":["02:00:00:00:00:02"],"floor":"2","rack":"R1","online":false,
            "links":[{"name":"Router","port":"3","otherPort":"eth0","label":"Cat6"}],"endpoint":{"name":"SRV","os":"Linux","online":true}}"""
        val d = LabelledDevice.from(JSONObject(full))
        assertEquals(listOf("2", "R1"), d.place)
        assertEquals(false, d.online)
        assertEquals(listOf(LabelledDevice.Cable("Router", "3", "eth0", "Cat6")), d.cables)
        assertEquals(LabelledDevice.Endpoint("SRV", "Linux", true), d.endpoint)
        val little = LabelledDevice.from(JSONObject("""{"name":"Lamp","online":null,"endpoint":null}"""))
        assertNull(little.online)
        assertNull(little.endpoint)
        assertEquals(emptyList<String>(), little.ips + little.place)
    }
}
