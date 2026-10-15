package org.netrascreen.patient_app

import android.content.Intent
import android.net.Uri
import android.os.Build
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterFragmentActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "org.netrascreen.patient_app/device"
        ).setMethodCallHandler { call, result ->
            if (call.method != "openHealthConnect") {
                result.notImplemented()
                return@setMethodCallHandler
            }

            val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                Intent("android.health.connect.action.HEALTH_HOME_SETTINGS")
            } else {
                Intent(
                    Intent.ACTION_VIEW,
                    Uri.parse("market://details?id=com.google.android.apps.healthdata&url=healthconnect%3A%2F%2Fonboarding")
                ).setPackage("com.android.vending")
            }
            runCatching { startActivity(intent) }
                .onSuccess { result.success(null) }
                .onFailure { result.error("health_connect_unavailable", it.message, null) }
        }
    }
}
