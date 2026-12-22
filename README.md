# Afterlight

Afterlight turns one selected photo into a living foreground subject made from glowing particles. The Android app is built with Vite, WebGL and Capacitor. Subject isolation uses a locally bundled U²-Net small model through ONNX Runtime Web; photos are processed on-device and are not uploaded.

## Build an Android APK

1. Open the **Actions** tab.
2. Select **Build Afterlight APK** and open the latest run.
3. When the run succeeds, download the `afterlight-debug-apk` artifact.
4. Extract the artifact ZIP and install `app-debug.apk` on your Android phone.

The workflow reconstructs the source archive from the checked-in, segmented source parts and verifies its Git object hash before building. It installs Node.js and Java, sets up Android SDK 36, downloads the U²-Net model with SHA-256 verification, bundles ONNX Runtime WASM assets, generates the Capacitor Android project, and assembles a debug APK.

[Open the latest APK build](https://github.com/uKg-gta/afterlight/actions).

## Included behaviour

- Android system Photo Picker for selecting an image.
- Local salient-subject detection, transparent background and subject-focused crop.
- GPU particle assembly in about 5.25 seconds, with adaptive particle count.
- Ongoing shimmer, breathing and touch repulsion.
- Replay, New photo and Save image controls.
- Offline rendering and no photo-upload backend.

## Known limitations and test status

U²-Net is a salient-subject detector, not a perfect portrait-matting model. It works best with one clear foreground subject. Hair, transparent petals, cluttered scenes and multiple overlapping subjects may produce imperfect masks; uncertain results fall back to the unsegmented image.

The current save target is the app-scoped Documents/Afterlight folder, not automatically the public Photos gallery. A successful build does not establish real-device GPU performance or segmentation quality: those still require testing on an Android device with portraits, flowers and difficult backgrounds.

## Privacy and licenses

No account, analytics or photo-upload service is included. The model and ONNX Runtime assets are packaged locally for offline inference. Third-party notices and the U²-Net license are included in the app source bundle.
