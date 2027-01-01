package fi.z9.companion.ui

import android.view.View
import com.journeyapps.barcodescanner.CaptureActivity
import com.journeyapps.barcodescanner.DecoratedBarcodeView
import fi.z9.companion.R

/**
 * The QR scanner as a small window over the app. The one of the library fills the screen and has its own orientation;
 * this one turns with the phone (see the manifest).
 */
class QrPopupActivity : CaptureActivity() {
    override fun initializeContent(): DecoratedBarcodeView {
        setContentView(R.layout.popup_qr)
        findViewById<View>(R.id.qrClose).setOnClickListener { finish() }
        return findViewById(R.id.qrCamera)
    }
}
