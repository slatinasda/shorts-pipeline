#!/usr/bin/env bash
# Portable local Whisper wrapper.
#
# Usage:
#   ./transcribe.sh media.mp4 -l en -m 1
#   ./transcribe.sh media.mp4 -l bg -m 1
#   ./transcribe.sh media.mp4 -l en -t          # translate (forces medium model)
#
# It looks for ./venv, ../venv or ~/.venvs/whisper (a real venv or a symlink
# to one), then `whisper` on PATH. Override the binary with WHISPER_BIN.
# Device defaults to CUDA when nvidia-smi is available, otherwise CPU.
# Override with WHISPER_DEVICE=cpu|cuda, WHISPER_MODEL=turbo|medium|...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_whisper() {
  if [ -n "${WHISPER_BIN:-}" ]; then
    printf '%s\n' "$WHISPER_BIN"
    return
  fi
  # Common local installs. Add your own path here or set WHISPER_BIN.
  for candidate in \
    "$SCRIPT_DIR/venv/bin/whisper" \
    "$SCRIPT_DIR/../venv/bin/whisper" \
    "$HOME/.venvs/whisper/bin/whisper"; do
    if [ -x "$candidate" ]; then
      printf '%s\n' "$candidate"
      return
    fi
  done
  if command -v whisper >/dev/null 2>&1; then
    command -v whisper
    return
  fi
  return 1
}

WHISPER="$(find_whisper)" || {
  echo "Error: whisper not found."
  echo "Create a venv and install requirements:"
  echo "  python3 -m venv venv && source venv/bin/activate"
  echo "  python -m pip install -r requirements.txt"
  echo "Or symlink an existing venv (venv is gitignored):"
  echo "  ln -s /path/to/whisper/venv venv"
  echo "Or point at a specific binary with WHISPER_BIN=/path/to/whisper."
  exit 1
}

LANGUAGE=""
MAX_WORDS="None"
TRANSLATE=0
DEBUG=0
POSITIONAL=()

while [ $# -gt 0 ]; do
  case "$1" in
    -l|--language)
      LANGUAGE="$2"
      shift 2
      ;;
    -m|--max-words)
      MAX_WORDS="$2"
      shift 2
      ;;
    -t|--translate)
      TRANSLATE=1
      shift
      ;;
    -d|--debug)
      DEBUG=1
      shift
      ;;
    -h|--help)
      echo "Usage: $0 <file> [-l LANG] [-m MAX_WORDS] [-t] [-d]"
      exit 0
      ;;
    --)
      shift
      POSITIONAL+=("$@")
      break
      ;;
    -*)
      echo "Error: unsupported option $1"
      exit 1
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done

if [ ${#POSITIONAL[@]} -lt 1 ]; then
  echo "Error: please specify a media file."
  exit 1
fi

FILE="${POSITIONAL[0]}"
if [ ! -f "$FILE" ]; then
  echo "Error: file not found: $FILE"
  exit 1
fi

MODEL="${WHISPER_MODEL:-turbo}"
if [ "$TRANSLATE" -eq 1 ]; then
  MODEL="medium"
fi

DEVICE="${WHISPER_DEVICE:-auto}"
if [ "$DEVICE" = "auto" ]; then
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    DEVICE="cuda"
  else
    DEVICE="cpu"
  fi
fi

COMMAND=(
  "$WHISPER"
  "$FILE"
  --device "$DEVICE"
  --word_timestamps True
  --model "$MODEL"
)

if [ "$MAX_WORDS" != "None" ]; then
  COMMAND+=(--max_words_per_line "$MAX_WORDS")
fi
if [ -n "$LANGUAGE" ]; then
  COMMAND+=(--language "$LANGUAGE")
fi
if [ "$TRANSLATE" -eq 1 ]; then
  COMMAND+=(--task translate)
fi

printf 'Model: %s | Task: %s | Language: %s | Device: %s\n' \
  "$MODEL" \
  "$([ "$TRANSLATE" -eq 1 ] && echo translate || echo transcribe)" \
  "${LANGUAGE:-auto}" \
  "$DEVICE"

if [ "$DEBUG" -eq 1 ]; then
  printf '%q ' "${COMMAND[@]}"
  printf '\n'
  exit 0
fi

"${COMMAND[@]}"
