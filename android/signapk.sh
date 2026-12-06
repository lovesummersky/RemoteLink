#!/usr/bin/env bash
# Sign and zipalign the release APK for direct installation.
set -e
cd "$(dirname "$0")/app/build/outputs/apk/release"
BUILD_TOOLS="${ANDROID_HOME:-/root/android-sdk}/build-tools/34.0.0"
KS="${ANDROID_HOME:-/root/android-sdk}/../remotelink/android/remotelink.jks"
KS="$(cd "$(dirname "$0")/.." && pwd)/remotelink.jks"

"$BUILD_TOOLS/zipalign" -f -v 4 app-release-unsigned.apk RemoteLink-aligned.apk
"$BUILD_TOOLS/apksigner" sign \
  --ks "$KS" \
  --ks-pass pass:remotelink123 \
  --key-pass pass:remotelink123 \
  --v1-signing-enabled true --v2-signing-enabled true \
  --out ../../../../../RemoteLink.apk RemoteLink-aligned.apk
"$BUILD_TOOLS/apksigner" verify ../../../../../RemoteLink.apk
echo "Signed APK: RemoteLink.apk"
