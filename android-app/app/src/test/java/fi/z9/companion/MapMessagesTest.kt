package fi.z9.companion

import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.MapAnswer
import fi.z9.companion.scan.MapInfo
import fi.z9.companion.scan.MapMessages
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MapMessagesTest {
    @Test
    fun theQuestionHasTheOtherDevicesAndThePhonesAddress() {
        val hosts = listOf(LanHost("192.0.2.7", role = LanHost.Role.THIS_PHONE), LanHost("192.0.2.10", "synthetic-nas", setOf(445, 22)))
        val q = MapMessages.question(hosts, sure = false)
        assertEquals("192.0.2.7", q.getString("ownIp"))
        assertEquals(false, q.getBoolean("sure"))
        assertEquals(1, q.getJSONArray("hosts").length())
        val host = q.getJSONArray("hosts").getJSONObject(0)
        assertEquals("192.0.2.10 synthetic-nas [22,445]", "${host["ip"]} ${host["hostname"]} ${host["openPorts"]}")
    }

    @Test
    fun theAnswerIsReadByAddress() {
        val known = """{"ip":"192.0.2.10","known":true,"name":"NAS","maker":"Synthetic","mac":"02:00:00:00:00:10"}"""
        val answer = MapMessages.answer(JSONObject("""{"ok":true,"sameNetwork":true,"devices":[$known,{"ip":"192.0.2.11","known":false}]}"""))
        assertEquals(MapInfo(true, "NAS", "Synthetic", "02:00:00:00:00:10"), answer?.devices?.get("192.0.2.10"))
        assertEquals(MapInfo(false, "", "", ""), answer?.devices?.get("192.0.2.11"))
        assertNull(MapMessages.answer(JSONObject("""{"ok":true,"sameNetwork":false,"devices":[]}""")))
    }

    @Test
    fun aTechnicianReadsOnly() {
        fun read(more: String) = MapMessages.answer(JSONObject("""{"ok":true,"sameNetwork":true,"devices":[]$more}"""))
        assertEquals(MapAnswer(emptyMap(), mayAdd = false, limited = true), read(""","mayAdd":false,"limited":true"""))
        assertEquals("a server from before this", MapAnswer(emptyMap(), mayAdd = true, limited = false), read(""))
    }
}
