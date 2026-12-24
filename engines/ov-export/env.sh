# Settings for the export environment. Usage: source env.sh   Everything stays inside this folder; no telemetry, no account.
here=$(cygpath -m "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)")
export UV_CACHE_DIR="$here/uv-cache" PIP_CACHE_DIR="$here/pip-cache" HF_HOME="$here/hf-home" TMP="$here/tmp" TEMP="$here/tmp" TMPDIR="$here/tmp"
export OPENVINO_TELEMETRY_OPTOUT=1 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONNOUSERSITE=1 UV_PYTHON_DOWNLOADS=never
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
