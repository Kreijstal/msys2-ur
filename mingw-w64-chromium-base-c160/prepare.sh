# Shared by the base SDK, Chromium, Electron and Qt WebEngine on UCRT64.
# Source this file in prepare(). Each application gets a private work tree.
_chromium_integration=$(dirname "$(realpath "${BASH_SOURCE[0]}")")

chromium_extract() (
  set -eo pipefail
  local archive=$1 dest=$2
  # The lite tar contains forward symlinks. MSYS2 copies them before the
  # target exists. Extract everything else first and materialize links last.
  mkdir -p "$dest"
  local excluded
  excluded=$(mktemp)
  trap 'rm -f -- "$excluded"' EXIT
  cut -f1 "${_chromium_integration}/links" | sed "s@^@chromium-160.0.8195.45/@" > "$excluded"
  bsdtar -xf "$archive" -C "$dest" --strip-components=1 \
    -X "$excluded"
  python "${_chromium_integration}/links.py" "$dest"
)

chromium_patch() (
  set -eo pipefail
  cd "$1"
  local fork dir
  [[ $(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g') == 160.0.8195.45 ]] ||
    { echo "Expected Chromium 160.0.8195.45" >&2; exit 1; }
  while IFS=: read -r fork dir; do
    patch --binary --batch -s -F0 -Np1 -d "$dir" -i "${_chromium_integration}/mingw-${fork}.patch"
  done < "${_chromium_integration}/forks"
)

# Apply product patches before this step. They may touch bundled code.
chromium_unbundle() (
  set -eo pipefail
  local tree=$1 crubit=$2 v8=$3
  cd "$tree"
  local -a libs
  mapfile -t libs < "${_chromium_integration}/system-libs"
  python build/linux/unbundle/replace_gn_files.py --system-libraries "${libs[@]}"
  printf '#include <vma/vk_mem_alloc.h>\n' > third_party/vulkan_memory_allocator/include/vk_mem_alloc.h
  # Chromium 160 includes Crubit annotations even when using system Rust.
  local support=third_party/rust-toolchain/lib/third_party/crubit
  install -Dm644 "$crubit"/{BUILD.gn,crubit.gni,LICENSE} -t "$support"
  cp -r "$crubit/support" "$support/"
  python -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import apply; apply.hide_bundled(".")' "$v8"
)

# Render the SDK's own settings in all consumer builds. Electron's GN defaults
# are imported first so that a Node upgrade cannot change the shared V8 ABI.
chromium_args() (
  set -eo pipefail
  local product=$1 prefix=$2
  if [[ $product == electron ]]; then
    echo 'import("//electron/build/args/all.gn")'
  fi
  sed -e "s|@PREFIX@|$prefix|g" -e "s|@RUSTC_VERSION@|$(rustc --version)|" \
    "${_chromium_integration}/args.gn" "${_chromium_integration}/consumer.gn"
  case $product in
    chromium) ;;
    electron) cat "$3" ;;
    qtwebengine) echo 'is_qtwebengine=true' ;;
    *) echo "Unsupported consumer $product" >&2; exit 1 ;;
  esac
)

# Application-only tools. The SDK and Qt URL check use neither WebUI nor Blink.
chromium_browser_tools() (
  set -eo pipefail
  cd "$1"
  local _ts=third_party/typescript/windows-amd64
  install -Dm755 "${MINGW_PREFIX}/lib/typescript-go/tsgo.exe" "${_ts}/src/lib/tsc.exe"
  install -m644 "${MINGW_PREFIX}"/lib/typescript-go/*.d.ts -t "${_ts}/src/lib"
  patch --binary -F0 -Np1 -s -d "${_ts}/src" -i ../3pp/patches/typescript_native_preview.patch
  install -Dm755 "${MINGW_PREFIX}/bin/esbuild.exe" \
    third_party/devtools-frontend/src/third_party/esbuild/esbuild.exe
  local dep
  for dep in multimedia-redirection webauthn; do
    local dst="third_party/microsoft_${dep//-/_}/src"
    mkdir -p "$dst"
    git -C "${srcdir}/$dep" archive HEAD | tar -xf - -C "$dst"
  done
  _regen_flatbuffers
)

# Checked-in flatbuffers headers pin the flatc that made them; redo them
# with the system flatc (options as in TensorFlow's Bazel rules).
_regen_flatbuffers() {
  local _r _d _f
  for _r in third_party/tflite/src/tensorflow/compiler/mlir/lite \
            third_party/litert/src/tflite/converter; do
    for _f in schema conversion_metadata; do
      flatc --cpp --gen-object-api --no-union-value-namespacing \
        -o "${_r}/schema" "${_r}/schema/${_f}.fbs"
    done
  done
  for _d in third_party/tflite/src/tensorflow/lite/acceleration/configuration \
            third_party/litert/src/tflite/acceleration/configuration; do
    flatc --proto -o "${_d}" "${_d}/configuration.proto"
    sed -i 's/tflite\.proto/tflite/g' "${_d}/configuration.fbs"
    flatc --cpp --gen-object-api --gen-compare -o "${_d}" "${_d}/configuration.fbs"
    rm "${_d}/configuration.fbs"
  done
  for _r in third_party/tflite/src:tensorflow/lite third_party/litert/src:tflite; do
    _d="${_r%%:*}/${_r#*:}/delegates/gpu"
    _r="${_r%%:*}"
    flatc --cpp -I "${_r}" -o "${_d}/cl" "${_d}/cl/compiled_program_cache.fbs"
    flatc --cpp -I "${_r}" -o "${_d}/common" "${_d}/common/gpu_model.fbs"
    flatc --cpp --scoped-enums -I "${_r}" -o "${_d}/cl" "${_d}/cl/serialization.fbs"
    flatc --cpp --scoped-enums -I "${_r}" \
      -o "${_d}/common/task" "${_d}/common/task/tflite_serialization_base.fbs"
  done
}

# Use the product's GN root and validate the inputs before starting a build.
chromium_configure() {
  set -eo pipefail
  local tree=$1 out=$2 target=$3 settings=$4
  local prefix root out_win
  prefix=$(cygpath -m "${MINGW_PREFIX}")
  root=$(cygpath -m "$tree")
  out_win=$(cygpath -m "$out")
  local -a opts=()
  export NINJAFLAGS="${NINJAFLAGS:--j$(nproc)}"
  export RUSTC_BOOTSTRAP=1 NODEJS_EXECUTABLE="$prefix/bin/node.exe"
  mkdir -p "$out"
  chromium_args "$target" "$prefix" "$settings" > "$out/args.gn"
  if declare -F check_buildoption >/dev/null && check_buildoption "ccache" "y"; then
    echo 'cc_wrapper="ccache"' >> "$out/args.gn"
  fi
  case $target in
    electron)
      opts+=(--root-target=//electron)
      export ELECTRON_V8_EMBEDDER_STRING
      ELECTRON_V8_EMBEDDER_STRING=$(sed -n 's/^v8_embedder_string="\(.*\)"/\1/p' "$out/args.gn")
      ;;
    qtwebengine)
      case "$settings" in
        qt_url_probe|qt_mojo_probe) opts+=("--root-target=//$settings") ;;
        QtWebEngineCore) opts+=(--root-target=//qtcore:QtWebEngineCore) ;;
        *) echo "Unknown Qt target $settings" >&2; exit 1 ;;
      esac
      ;;
  esac
  MSYS2_ARG_CONV_EXCL='*' gn gen "$out_win" --root="$root" "${opts[@]}" \
    --script-executable="$prefix/bin/python.exe"
  MSYS2_ARG_CONV_EXCL='*' python "$prefix/share/chromium-base-c160/integration/shims.py" \
    --source "$root" --out "$out_win"
  MSYS2_ARG_CONV_EXCL='*' python "$prefix/share/chromium-base-c160/integration/gate.py" \
    --manifest "$prefix/share/chromium-base-c160/manifest.json" \
    --source "$root" --out "$out_win" --allow base/generated_build_date.h \
    --allow base/version_info/version_info_values.h
}

chromium_build() (
  set -eo pipefail
  local tree=$1 out=$2 target=$3 settings=$4
  local -a jobs
  read -ra jobs <<< "${NINJAFLAGS:--j$(nproc)}"
  chromium_configure "$tree" "$out" "$target" "$settings"
  case $target in
    chromium) target=chrome ;;
    qtwebengine) target=$settings ;;
  esac
  ninja "${jobs[@]}" -C "$out" "$target"
)

# Keep the hook with its application. Older applications in the same MSYS2
# prefix must not be modified just because a new development SDK is installed.
chromium_sandbox_hook() (
  set -e
  local product=$1 dir="${pkgdir}/usr/share/libalpm/hooks"
  local -a paths
  case "$product" in
    chromium|electron) paths=("lib/$product/*") ;;
    qt6-webengine) paths=(bin/QtWebEngineProcess.exe 'share/qt6/resources/qtwebengine*'
                          'share/qt6/translations/qtwebengine_locales/*') ;;
    *) echo "Unsupported sandbox application $product" >&2; exit 1 ;;
  esac
  mkdir -p "$dir"
  {
    printf '%s\n' '[Trigger]' 'Operation = Install' 'Operation = Upgrade' 'Type = Path'
    local file
    for file in 'bin/*.dll' "share/chromium-base-c160/bin/sandbox-access.exe" "${paths[@]}"; do
      printf 'Target = %s/%s\n' "${MINGW_PREFIX#/}" "$file"
    done
    cat <<HOOK

[Action]
Description = Granting the Chromium sandbox access to the $product runtime...
When = PostTransaction
Exec = ${MINGW_PREFIX}/share/chromium-base-c160/bin/sandbox-access.exe $product
HOOK
  } > "$dir/${MINGW_PACKAGE_PREFIX}-$product-sandbox-c160.hook"
)
