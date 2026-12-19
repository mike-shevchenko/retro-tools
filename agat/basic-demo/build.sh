#!/usr/bin/env bash
# Build the Agat-7 BASIC demo synchronized by NMI.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONVERTER="${REPO_ROOT}/apple2_conv.py"
WORK_DIR=""

cleanup() {
  if [[ -n "${WORK_DIR}" ]]; then
    rm -rf "${WORK_DIR}"
  fi
}

main() {
  local base_image="${1:-${SUPERDOS_IMAGE:-}}"
  local out_dir="${2:-${SCRIPT_DIR}/build}"
  if [[ -z "${base_image}" ]]; then
    local candidate
    for candidate in \
        /c/Retro/comps/agat/Software/ya_sd/Collections/Frolov/superdos.NIC \
        C:/Retro/comps/agat/Software/ya_sd/Collections/Frolov/superdos.NIC; do
      if [[ -f "${candidate}" ]]; then
        base_image="${candidate}"
        break
      fi
    done
  fi
  if [[ -z "${base_image}" || ! -f "${base_image}" ]]; then
    echo "Usage: $0 [SUPERDOS_IMAGE] [OUTPUT_DIR]" >&2
    echo "A SuperDOS boot image is required (or set SUPERDOS_IMAGE)." >&2
    return 2
  fi

  mkdir -p "${out_dir}"
  WORK_DIR="$(mktemp -d)"
  trap cleanup EXIT
  local work="${WORK_DIR}"
  local base_copy="${work}/base.${base_image##*.}"
  cp "${base_image}" "${base_copy}"
  python "${CONVERTER}" unpack "${base_copy}"

  cp -r "${base_copy}.files" "${work}/prepared.files"
  cp "${SCRIPT_DIR}/demo.bas" "${work}/prepared.files/files/AUTOEXEC.A.txt"
  python "${CONVERTER}" pack --tokenize agat7 \
    "${work}/prepared.files" "${work}/tokenized.dsk"
  python "${CONVERTER}" unpack "${work}/tokenized.dsk"
  python "${SCRIPT_DIR}/build_demo.py" "${work}/tokenized.dsk.files"

  rm -f "${out_dir}/BASICNMI.dsk" "${out_dir}/BASICNMI.hfe"
  python "${CONVERTER}" pack "${work}/tokenized.dsk.files" "${out_dir}/BASICNMI.dsk"
  python "${CONVERTER}" "${out_dir}/BASICNMI.dsk" "${out_dir}/BASICNMI.hfe"
  echo "Built BASICNMI.dsk and BASICNMI.hfe in ${out_dir}"
}

main "$@"
