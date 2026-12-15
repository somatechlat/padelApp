import Flutter
import UIKit
import UserNotifications

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    // F1: system push presentation. Without this delegate the banner never
    // shows while the app is in the foreground on iOS.
    UNUserNotificationCenter.current().delegate = self
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  // F1: present the system banner/list/sound/badge for foreground pushes.
  //
  // FlutterAppDelegate already conforms to UNUserNotificationCenterDelegate
  // (via FlutterAppLifeCycleProvider) and already implements this method, so
  // this is an override. Do NOT call super here: the engine forwards to
  // registered plugins and firebase_messaging forwards back to the "original"
  // delegate (this class), which would recurse and deliver Messaging#onMessage
  // twice. firebase_messaging invokes onMessage before handing the callback to
  // us, so we are the terminal node that completes the presentation.
  override func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    willPresent notification: UNNotification,
    withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
  ) {
    completionHandler([.banner, .list, .sound, .badge])
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
  }
}
