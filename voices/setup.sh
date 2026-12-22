#!/bin/sh
# From the repository root, prepare the read-only model mount outside the repo.
set -eu
dir=${1:-../voice-models}
mkdir -p "$dir"
cd "$dir"
fetch_model() {
  if ! echo "$2  $1" | sha256sum -c - >/dev/null 2>&1; then
    curl --fail --location --retry 3 --output "$1.tmp" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$1"
    echo "$2  $1.tmp" | sha256sum -c -
    mv "$1.tmp" "$1"
  fi
  chmod 644 "$1"
}
fetch_model kokoro-v1.0.onnx 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
fetch_model voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d
