package fi.z9.companion

import fi.z9.companion.scan.MlabLogic
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class MlabSpeedTestTest {
    @Test
    fun parsesMlabLocateV2Response() {
        val json = """
            {
              "results": [
                {
                  "machine": "ndt-mlab1-hel01.mlab-oti.measurement-lab.org",
                  "location": { "city": "Helsinki", "country": "FI" },
                  "urls": {
                    "wss:///ndt/v7/download": "wss://ndt-mlab1-hel01.example/ndt/v7/download?access_token=abc",
                    "wss:///ndt/v7/upload": "wss://ndt-mlab1-hel01.example/ndt/v7/upload?access_token=abc"
                  }
                }
              ]
            }
        """.trimIndent()
        val srv = MlabLogic.parseLocate(json)
        assertNotNull(srv)
        assertEquals("Helsinki, FI", srv!!.location)
        assertEquals("wss://ndt-mlab1-hel01.example/ndt/v7/download?access_token=abc", srv.downloadUrl)
        assertEquals("wss://ndt-mlab1-hel01.example/ndt/v7/upload?access_token=abc", srv.uploadUrl)
        assertNull(MlabLogic.parseLocate("{}"))
    }

    @Test
    fun saysWhenTheTestsOfADayAreUsedUp() {
        assertNull(MlabLogic.refusal(200))
        assertEquals(R.string.error_mlab_limit, MlabLogic.refusal(204)?.textRes)
        assertEquals(listOf<Any>(503), MlabLogic.refusal(503)?.args)
    }

    @Test
    fun parsesNdt7TcpInfoMeasurements() {
        val dlMsg = """{"TCPInfo":{"BytesAcked":12500000,"ElapsedTime":1000000,"MinRTT":14500}}"""
        val (dlRate, dlRtt) = MlabLogic.parseMeasurement(dlMsg, isDownload = true)
        assertEquals(100.0, dlRate!!, 0.01)
        assertEquals(14.5, dlRtt!!, 0.01)

        val ulMsg = """{"TCPInfo":{"BytesReceived":6250000,"ElapsedTime":1000000,"MinRTT":15000}}"""
        val (ulRate, ulRtt) = MlabLogic.parseMeasurement(ulMsg, isDownload = false)
        assertEquals(50.0, ulRate!!, 0.01)
        assertEquals(15.0, ulRtt!!, 0.01)
    }
}
