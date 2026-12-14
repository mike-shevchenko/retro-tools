#!/usr/bin/env bash
# Build the Agat-7 NMIFREQ floppy images from a SuperDOS boot image.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONVERTER="${REPO_ROOT}/apple2_disk_converter.py"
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
    for candidate in /c/Retro/comps/agat/selected/SUPERDOS.hfe \
        C:/Retro/comps/agat/selected/SUPERDOS.hfe; do
      if [[ -f "${candidate}" ]]; then
        base_image="${candidate}"
        break
      fi
    done
  fi
  if [[ -z "${base_image}" || ! -f "${base_image}" ]]; then
    echo "Usage: $0 [SUPERDOS_IMAGE] [OUTPUT_DIR]" >&2
    echo "A SuperDOS boot image with ASSM.BIN is required (or set SUPERDOS_IMAGE)." >&2
    return 2
  fi

  mkdir -p "${out_dir}"
  WORK_DIR="$(mktemp -d)"
  trap cleanup EXIT
  local work="${WORK_DIR}"

  local base_copy="${work}/base.${base_image##*.}"
  cp "${base_image}" "${base_copy}"
  python "${CONVERTER}" unpack "${base_copy}"
  python "${SCRIPT_DIR}/build_nmifreq.py" prepare \
    --base "${base_copy}.files" \
    --out "${work}/NMIFREQ.hfe.files" \
    --build-dir "${out_dir}"
  rm -f "${out_dir}/NMIFREQ.dsk"
  python "${CONVERTER}" pack --tokenize agat7 \
    "${work}/NMIFREQ.hfe.files" "${out_dir}/NMIFREQ.dsk"
  python "${SCRIPT_DIR}/build_nmifreq.py" add-files \
    --dsk "${out_dir}/NMIFREQ.dsk" \
    --build-dir "${out_dir}" \
    --converter-dir "${REPO_ROOT}"
  rm -f "${out_dir}/NMIFREQ.hfe" "${out_dir}/NMIFREQ.nic"
  python "${CONVERTER}" "${out_dir}/NMIFREQ.dsk" "${out_dir}/NMIFREQ.hfe"
  python "${CONVERTER}" "${out_dir}/NMIFREQ.dsk" "${out_dir}/NMIFREQ.nic"
  cp "${SCRIPT_DIR}/NMIFREQ-README.txt" "${out_dir}/NMIFREQ-README.txt"
  echo "Built NMIFREQ.dsk, NMIFREQ.hfe and NMIFREQ.nic in ${out_dir}"
}

main "$@"
