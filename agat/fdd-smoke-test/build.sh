#!/usr/bin/env bash
# Build the Agat-7 FDDTEST monitor binary and optional SuperDOS floppy images.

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
    for candidate in /c/Retro/comps/agat/selected/SUPERDOS.hfe \
        C:/Retro/comps/agat/selected/SUPERDOS.hfe; do
      if [[ -f "${candidate}" ]]; then
        base_image="${candidate}"
        break
      fi
    done
  fi

  mkdir -p "${out_dir}"
  if [[ -z "${base_image}" ]]; then
    python "${SCRIPT_DIR}/build_fddtest.py" build --build-dir "${out_dir}"
    echo "Built FDDTEST.bin, FDDTEST.lst, FDDTEST.sym and FDDTEST.txt in ${out_dir}"
    echo "Pass a SuperDOS image to also build FDDTEST.dsk/.hfe/.nic"
    return 0
  fi
  if [[ ! -f "${base_image}" ]]; then
    echo "SuperDOS image not found: ${base_image}" >&2
    return 2
  fi

  WORK_DIR="$(mktemp -d)"
  trap cleanup EXIT
  local work="${WORK_DIR}"

  local base_copy="${work}/base.${base_image##*.}"
  cp "${base_image}" "${base_copy}"
  python "${CONVERTER}" unpack "${base_copy}"
  python "${SCRIPT_DIR}/build_fddtest.py" prepare \
    --base "${base_copy}.files" \
    --out "${work}/FDDTEST.hfe.files" \
    --build-dir "${out_dir}"
  rm -f "${out_dir}/FDDTEST.dsk"
  python "${CONVERTER}" pack --tokenize agat7 \
    "${work}/FDDTEST.hfe.files" "${out_dir}/FDDTEST.dsk"
  python "${SCRIPT_DIR}/build_fddtest.py" add-files \
    --dsk "${out_dir}/FDDTEST.dsk" \
    --build-dir "${out_dir}" \
    --converter-dir "${REPO_ROOT}"
  rm -f "${out_dir}/FDDTEST.hfe" "${out_dir}/FDDTEST.nic"
  python "${CONVERTER}" "${out_dir}/FDDTEST.dsk" "${out_dir}/FDDTEST.hfe"
  python "${CONVERTER}" "${out_dir}/FDDTEST.dsk" "${out_dir}/FDDTEST.nic"
  echo "Built FDDTEST.bin, FDDTEST.txt, FDDTEST.dsk, FDDTEST.hfe and FDDTEST.nic in ${out_dir}"
}

main "$@"
