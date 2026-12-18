#!/usr/bin/env bash
# One-command iOS release: validate versions against App Store Connect, bump
# what needs bumping -> build IPA -> upload to TestFlight -> (optionally) submit
# for review.
#
# VERSION POLICY (normative — docs/srs/10-versioning-release-policy.md):
#   PATCH  = fixes/polish ONLY (no new user-visible functionality)
#   MINOR  = new features, backward compatible
#   MAJOR  = breaking changes — requires ALLOW_MAJOR_BUMP=1 and
#            MAJOR_BUMP_REASON='why' (operator approval), see guard G1 below.
#
# Usage:
#   ASC_USER='info@loyallia.com' ASC_PASSWORD='xxxx-xxxx-xxxx-xxxx' ./tool/release_ipa.sh
#   ASC_SUBMIT=1 ...   # also create the train, attach the build and submit
#
# Why the pre-flight checks exist: on 2026-12-15 an upload was rejected with
#   90186 Invalid Pre-Release Train - the train version '1.0.0' is closed
#   90062 CFBundleShortVersionString must be higher than the approved version
# because 1.0 had already shipped. The script now queries the API before
# building, refuses to build a version Apple will reject, and auto-bumps the
# marketing version and the build number.
#
# Second and later runs are FAST: SwiftPM packages are cached under
# ~/Library/Caches/org.swift.swiftpm/ (the first run pays the download cost once).
set -euo pipefail

cd "$(dirname "$0")/.."   # -> mobile/

: "${ASC_USER:?Set ASC_USER (Apple ID, e.g. info@loyallia.com)}"
: "${ASC_PASSWORD:?Set ASC_PASSWORD (app-specific password from appleid.apple.com)}"

# --- App Store Connect API credentials (pre-flight + optional submit) ---------
# The .p8 key is the secret and lives outside the repo; the key/issuer ids only
# identify it and cannot sign anything without the file.
ASC_KEY_ID="${ASC_KEY_ID:-G45GJPR236}"
ASC_ISSUER_ID="${ASC_ISSUER_ID:-3c670c7a-de99-48bb-80d6-b9bbdef275ea}"
ASC_KEY_PATH="${ASC_KEY_PATH:-$HOME/Downloads/AuthKey_${ASC_KEY_ID}.p8}"
ASC_APP_ID="${ASC_APP_ID:-6806321664}"
ASC_API="https://api.appstoreconnect.apple.com"

[ -f "$ASC_KEY_PATH" ] || { echo "ERROR: App Store Connect API key not found at $ASC_KEY_PATH" >&2; exit 1; }

asc_token() {
  python3 - "$ASC_KEY_ID" "$ASC_ISSUER_ID" "$ASC_KEY_PATH" <<'PY'
import json, sys, time, base64, subprocess
key_id, issuer, p8 = sys.argv[1], sys.argv[2], sys.argv[3]
def b64url(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
h = b64url(json.dumps({"alg": "ES256", "kid": key_id, "typ": "JWT"}).encode())
p = b64url(json.dumps({"iss": issuer, "iat": int(time.time()),
                       "exp": int(time.time()) + 1200,
                       "aud": "appstoreconnect-v1"}).encode())
msg = f"{h}.{p}".encode()
der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", p8],
                     input=msg, capture_output=True).stdout
# JWT ES256 wants the raw 64-byte r||s signature; openssl emits DER.
def take(b, i):
    assert b[i] == 2
    ln = b[i + 1]
    return b[i + 2:i + 2 + ln], i + 2 + ln
r, i = take(der, 2)
s, i = take(der, i)
raw = r.rjust(32, b"\x00")[-32:] + s.rjust(32, b"\x00")[-32:]
print(f"{msg.decode()}.{b64url(raw)}")
PY
}

asc_get()   { curl -sf -g -H "Authorization: Bearer $(asc_token)" "$ASC_API$1"; }
asc_post()  { curl -sf -g -X POST -H "Authorization: Bearer $(asc_token)" -H "Content-Type: application/json" -d "$2" "$ASC_API$1"; }
asc_patch() { curl -sf -g -X PATCH -H "Authorization: Bearer $(asc_token)" -H "Content-Type: application/json" -d "$2" "$ASC_API$1"; }

PUBSPEC=pubspec.yaml

current=$(grep -E '^version:' "$PUBSPEC" | sed -E 's/^version: *([0-9.]+)\+([0-9]+)/\1 \2/')
name=$(echo "$current" | cut -d' ' -f1)
build=$(echo "$current" | cut -d' ' -f2)

# --- pre-flight 1: the marketing version must be open for new builds ----------
# Any version Apple has already released ("closed") rejects new uploads.
versions_json=$(asc_get "/v1/apps/$ASC_APP_ID/appStoreVersions?limit=200") \
  || { echo "ERROR: cannot reach the App Store Connect API to validate the version. Refusing to build blind." >&2; exit 1; }
released=$(echo "$versions_json" | python3 -c "
import json, sys
closed = {'READY_FOR_DISTRIBUTION', 'READY_FOR_SALE', 'PENDING_APPLE_RELEASE',
          'PREORDER_READY_FOR_SALE', 'ACCEPTED'}
print(' '.join(v['attributes']['versionString'] for v in json.load(sys.stdin)['data']
               if v['attributes']['appVersionState'] in closed))
")
name=$(python3 - "$name" $released <<'PY'
import sys
def tup(v):
    return tuple(int(x) for x in v.split("."))
cur = tup(sys.argv[1])
closed = [tup(v) for v in sys.argv[2:] if v]
if any(cur <= c for c in closed):
    nxt = (cur[0], cur[1] + 1, 0)          # features release: 1.0.0 -> 1.1.0
    while any(nxt <= c for c in closed):
        nxt = (nxt[0], nxt[1] + 1, 0)
    print(".".join(str(x) for x in nxt))
else:
    print(sys.argv[1])
PY
)
[ "$name" = "$(echo "$current" | cut -d' ' -f1)" ] || echo "==> Marketing version auto-bumped to ${name} (previous train is closed)"

# --- version policy guards (docs/srs/10-versioning-release-policy.md) --------
# Classify the bump against the highest version already released and enforce
# the policy: MAJOR bumps need explicit operator approval; PATCH bumps must not
# carry features.
bump_type=$(python3 - "$name" $released <<'PY'
import sys
def tup(v):
    return tuple(int(x) for x in v.split('.'))
cur = tup(sys.argv[1])
old = max((tup(v) for v in sys.argv[2:] if v), default=(0, 0, 0))
if cur <= old:
    print('INVALID')
elif cur[0] != old[0]:
    print('MAJOR')
elif cur[1] != old[1]:
    print('MINOR')
else:
    print('PATCH')
PY
)
max_released=$(python3 -c "
import sys
vs = [tuple(int(x) for x in v.split('.')) for v in sys.argv[1:] if v]
print('.'.join(map(str, max(vs))) if vs else '0.0.0')
" $released)
case "$bump_type" in
  INVALID)
    echo "ERROR: version ${name} is not higher than released ${max_released}." >&2
    exit 1
    ;;
  MAJOR)
    if [ "${ALLOW_MAJOR_BUMP:-0}" != "1" ] || [ -z "${MAJOR_BUMP_REASON:-}" ]; then
      echo "ERROR: ${name} is a MAJOR bump over released ${max_released}." >&2
      echo "       MAJOR = breaking changes only (policy SRS-PADEL-001-10 §10.4)." >&2
      echo "       If this is truly a breaking release, rerun with:" >&2
      echo "         ALLOW_MAJOR_BUMP=1 MAJOR_BUMP_REASON='<why it breaks>'" >&2
      exit 1
    fi
    echo "==> MAJOR bump ${name} approved by operator: ${MAJOR_BUMP_REASON}"
    ;;
  PATCH)
    feat_count=$(git log --oneline --grep='^feat' --since="$(git log -1 --format=%cI -G'^version:' -- pubspec.yaml)" -- . 2>/dev/null | wc -l | tr -d ' ')
    if [ "${feat_count:-0}" -gt 0 ]; then
      echo "WARNING: ${name} is a PATCH bump but ${feat_count} 'feat:' commit(s) exist since the" >&2
      echo "         last version change. Features ship as MINOR (policy SRS-PADEL-001-10 §10.4.1)." >&2
      echo "         Review the commit list; bump MINOR instead if it includes features." >&2
    fi
    ;;
esac

# --- pre-flight 2: the build number must be unused and strictly increasing ---
maxbuild=$(asc_get "/v1/builds?filter[app]=$ASC_APP_ID&sort=-version&limit=1" | python3 -c "
import json, sys
d = json.load(sys.stdin)['data']
print(d[0]['attributes']['version'] if d else 0)
")
[ "$build" -gt "$maxbuild" ] || build=$((maxbuild + 1))

next=$build
sed -i '' -E "s/^version: .*/version: ${name}+${next}/" "$PUBSPEC"
echo "==> Version ${name} (build ${next}; highest uploaded build was ${maxbuild})"

FLUTTER="${FLUTTER:-/usr/local/bin/flutter}"

# The API host the shipped app talks to. There is no safe default: a release
# binary pointing at loopback installs as an app that cannot reach any API, and
# that is only discoverable by a user who downloaded it. Override deliberately
# only for a staging build.
API_BASE_URL="${API_BASE_URL:-https://app.andespadelclub.com/api}"
export API_BASE_URL

case "$API_BASE_URL" in
  *127.0.0.1*|*localhost*|*10.0.2.2*)
    echo "ERROR: refusing to release against '$API_BASE_URL' — that is the device itself." >&2
    exit 1
    ;;
esac

echo "==> flutter pub get"
"$FLUTTER" pub get

echo "==> flutter build ipa --release (SPM packages cached from first run)"
# Never let a stale IPA from a previous run get uploaded: remove it first.
rm -f build/ios/ipa/padel_app.ipa
"$FLUTTER" build ipa --release --export-options-plist ios/ExportOptions.plist \
  --dart-define=API_BASE_URL="$API_BASE_URL"

IPA=build/ios/ipa/padel_app.ipa
test -f "$IPA" || { echo "ERROR: $IPA was not produced (export failed). Not uploading."; exit 1; }

echo "==> Uploading $IPA to TestFlight as ${ASC_USER} (API: ${API_BASE_URL})"
xcrun altool --upload-app --type ios -f "$IPA" -u "$ASC_USER" -p "$ASC_PASSWORD"

echo ""
echo "==> DONE. Build ${next} (${name}) is uploading. It appears in App Store Connect > TestFlight after Apple processes it (~5-15 min)."

# --- optional: create the train, attach the build, submit for review ---------
if [ "${ASC_SUBMIT:-0}" = "1" ]; then
  echo "==> ASC_SUBMIT=1: waiting for the build to process, then submitting ${name}"
  build_id=""
  for _ in $(seq 1 60); do
    sleep 30
    build_id=$(asc_get "/v1/builds?filter[app]=$ASC_APP_ID&sort=-version&limit=5" | python3 -c "
import json, sys
for b in json.load(sys.stdin)['data']:
    if b['attributes']['version'] == '$next' and b['attributes']['processingState'] == 'VALID':
        print(b['id']); break
" 2>/dev/null || echo "")
    [ -n "$build_id" ] && break
  done
  [ -n "$build_id" ] || { echo "ERROR: build $next did not reach VALID in 30 min." >&2; exit 1; }

  version_id=$(echo "$versions_json" | python3 -c "
import json, sys
for v in json.load(sys.stdin)['data']:
    if v['attributes']['versionString'] == '$name':
        print(v['id']); break
" | head -1)
  if [ -z "$version_id" ]; then
    version_id=$(asc_post "/v1/appStoreVersions" "{\"data\":{\"type\":\"appStoreVersions\",\"attributes\":{\"platform\":\"IOS\",\"versionString\":\"$name\"},\"relationships\":{\"app\":{\"data\":{\"type\":\"apps\",\"id\":\"$ASC_APP_ID\"}}}}}" \
      | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['id'])")
  fi

  asc_post "/v1/appStoreVersionBuilds" "{\"data\":{\"type\":\"appStoreVersionBuilds\",\"relationships\":{\"appStoreVersion\":{\"data\":{\"type\":\"appStoreVersions\",\"id\":\"$version_id\"}},\"build\":{\"data\":{\"type\":\"builds\",\"id\":\"$build_id\"}}}}}" > /dev/null

  # "What's New" from the store release notes (locked only before the FIRST
  # release). The metadata folder is es-ES but the ASC store locale is es-MX.
  for pair in "en-US:en-US" "es-ES:es-MX"; do
    loc="${pair%%:*}"; asc_loc="${pair##*:}"
    notes="../store/apple-app-store/metadata/$loc/release_notes.txt"
    [ -f "$notes" ] || continue
    whats_new=$(python3 -c "import json; print(json.dumps(open('$notes').read()))")
    loc_id=$(asc_get "/v1/appStoreVersions/$version_id/appStoreVersionLocalizations?limit=50" | python3 -c "
import json, sys
for l in json.load(sys.stdin)['data']:
    if l['attributes']['locale'] == '$asc_loc':
        print(l['id']); break
" | head -1)
    if [ -n "$loc_id" ]; then
      asc_patch "/v1/appStoreVersionLocalizations/$loc_id" "{\"data\":{\"type\":\"appStoreVersionLocalizations\",\"id\":\"$loc_id\",\"attributes\":{\"whatsNew\":$whats_new}}}" > /dev/null
    else
      # A NEW localization also needs the required store attributes; reuse the
      # ones already approved on the previous train locale instead of creating
      # an incomplete entity that blocks review.
      echo "ERROR: no $asc_loc localization on version $name — create it in App Store Connect first (an incomplete localization blocks review)." >&2
      exit 1
    fi
  done

  sub_id=$(asc_get "/v1/reviewSubmissions?filter[app]=$ASC_APP_ID&filter[state]=READY_FOR_REVIEW" | python3 -c "
import json, sys
d = json.load(sys.stdin)['data']
print(d[0]['id'] if d else '')
" | head -1)
  if [ -z "$sub_id" ]; then
    sub_id=$(asc_post "/v1/reviewSubmissions" "{\"data\":{\"type\":\"reviewSubmissions\",\"attributes\":{\"platform\":\"IOS\"},\"relationships\":{\"app\":{\"data\":{\"type\":\"apps\",\"id\":\"$ASC_APP_ID\"}}}}}" \
      | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['id'])")
  fi
  asc_post "/v1/reviewSubmissionItems" "{\"data\":{\"type\":\"reviewSubmissionItems\",\"relationships\":{\"reviewSubmission\":{\"data\":{\"type\":\"reviewSubmissions\",\"id\":\"$sub_id\"}},\"appStoreVersion\":{\"data\":{\"type\":\"appStoreVersions\",\"id\":\"$version_id\"}}}}}" > /dev/null
  asc_patch "/v1/reviewSubmissions/$sub_id" "{\"data\":{\"type\":\"reviewSubmissions\",\"id\":\"$sub_id\",\"attributes\":{\"submitted\":true}}}" > /dev/null
  echo "==> SUBMITTED for review: version ${name}, build ${next}."
fi
