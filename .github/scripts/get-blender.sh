#!/bin/bash
# Downloads the same Blender version as the Mac (5.2.3 LTS) from Blender's official mirrors into ./blender,
# and refuses it unless the checksum matches.
set -euo pipefail

VERSION=5.2.3
MIRRORS=(
  https://mirrors.dotsrc.org/blender/release/Blender5.2
  https://ftp.nluug.nl/pub/graphics/blender/release/Blender5.2
  https://mirror.clarkson.edu/blender/release/Blender5.2
)

if [[ "$(uname)" == Darwin ]]; then
  FILE="blender-$VERSION-macos-arm64.dmg"
  SHA=acc05374485a272342d4b323c15ac01953e7f697da2f1bad8af9c3bf087267a4
else
  FILE="blender-$VERSION-linux-x64.tar.xz"
  SHA=78486c018b4443efe5e75ab54c290ed8c15abafd249b862c2c9ce2530a918eec
fi

[[ -d blender ]] && { echo "Blender is already here (from the cache)."; exit 0; }

for mirror in "${MIRRORS[@]}"; do
  curl -fL --retry 2 --connect-timeout 20 -sS -o "$FILE" "$mirror/$FILE" && break
  echo "$mirror did not work, trying the next one"
done
echo "$SHA  $FILE" | shasum -a 256 -c -

mkdir blender
if [[ "$(uname)" == Darwin ]]; then
  volume=$(hdiutil attach -nobrowse -readonly "$FILE" | grep -o '/Volumes/.*' | tail -1)
  cp -R "$volume/Blender.app" blender/
  hdiutil detach "$volume" -quiet || true
else
  tar -xJf "$FILE" -C blender --strip-components=1
fi
rm "$FILE"
