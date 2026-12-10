#!/usr/bin/env bash
set -euo pipefail

apk=$1
build_tools=$2
properties=android/gradle.properties
code=$(sed -n 's/^nexoraReleaseCode=//p' "$properties")
floor=$(sed -n 's/^nexoraVersionCodeFloor=//p' "$properties")
name=$(sed -n 's/^nexoraReleaseName=//p' "$properties")
[[ $code =~ ^[1-9][0-9]*$ && $floor =~ ^[1-9][0-9]*$ && $code -ge $floor && -n $name ]]

badging=$("$build_tools/aapt" dump badging "$apk")
package_line=${badging%%$'\n'*}
[[ $package_line == "package: name='com.nexora.app' versionCode='$code' versionName='$name'"* ]]
grep -Fx "sdkVersion:'26'" <<< "$badging"
grep -Fx "targetSdkVersion:'34'" <<< "$badging"

signature=$("$build_tools/apksigner" verify --min-sdk-version 31 --max-sdk-version 31 --print-certs "$apk")
printf '%s\n' "$signature"
fingerprints=$(sed -nE 's/^.*[Ss]igner[^[:cntrl:]]*certificate SHA-256 digest:[[:space:]]*([[:xdigit:]:]+)[[:space:]]*$/\1/p' <<< "$signature" |
    tr -d ':' | tr '[:upper:]' '[:lower:]' | sort -u)
expected=33aed552e87f6e4cf327f7a58e3da4bca685e062c1d1fe0ccd4065e78d3f8682
if [[ $fingerprints != "$expected" ]]; then
    printf 'Unexpected Android 12 signer fingerprint(s): %s\n' "$fingerprints" >&2
    exit 1
fi
sha256sum "$apk" | tee apk.sha256
