#!/usr/bin/env bash
# Sandbox only: unpack Tesseract (eng + nor) and zbar from Ubuntu packages into a user directory (no root) and print the environment to use them.
# On a real server install them with apt instead:  apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-nor zbar-tools
# Usage:  eval "$(scripts/accounting_ocr_sandbox.sh /path/to/dir)"
set -euo pipefail
DEST="${1:?target directory}"
mkdir -p "$DEST/debs" "$DEST/root"
cd "$DEST/debs"
apt-get download tesseract-ocr tesseract-ocr-eng tesseract-ocr-nor tesseract-ocr-osd libtesseract5 libleptonica6 zbar-tools libzbar0t64 \
  libgif7 libarchive13t64 libv4l-0t64 libv4lconvert0t64 libmagickwand-7.q16-10 libmagickcore-7.q16-10 liblqr-1-0 libltdl7 >&2
for f in *.deb; do dpkg -x "$f" "$DEST/root"; done
LIB="$DEST/root/usr/lib/x86_64-linux-gnu"
IM="$(ls -d "$LIB"/ImageMagick-7*/ | head -1)"
cat <<ENV
export PATH="$DEST/root/usr/bin:\$PATH"
export LD_LIBRARY_PATH="$LIB\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
export TESSDATA_PREFIX="$DEST/root/usr/share/tesseract-ocr/5/tessdata"
export MAGICK_CODER_MODULE_PATH="${IM}modules-Q16/coders"
export MAGICK_FILTER_MODULE_PATH="${IM}modules-Q16/filters"
export MAGICK_CONFIGURE_PATH="$DEST/root/etc/ImageMagick-7:$DEST/root/usr/share/ImageMagick-7"
ENV
