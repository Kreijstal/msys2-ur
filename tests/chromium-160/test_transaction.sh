#!/usr/bin/env bash
# Install and upgrade a tiny package with a private pacman database and root.
# Use the hook and helper from the same package build as the applications.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
export MINGW_PREFIX=/ucrt64 MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
tool=$(realpath "${1:-$MINGW_PREFIX/share/chromium-base-c160/bin/sandbox-access.exe}")
source "$(dirname "$(realpath "$0")")/../../mingw-w64-chromium-base-c160/prepare.sh"
scratch=$(realpath "$(mktemp -d)")
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
root="$scratch/isolated"
mkdir -p "$root"/{var/lib/pacman,var/log,usr/share/libalpm/hooks,etc/pacman.d/hooks,var/cache/pacman/pkg}
cat >pacman.conf <<EOF
[options]
Architecture = auto
EOF
cat > main.c <<'EOF'
int main(void) {return 0;}
EOF
pkgdir=$scratch/package
mkdir -p "$pkgdir"/ucrt64/{lib/chromium,bin,share/chromium-base-c160/bin}
gcc main.c -o "$pkgdir/ucrt64/lib/chromium/chrome.exe"
gcc -shared main.c -o "$pkgdir/ucrt64/lib/chromium/chrome.dll"
install -m755 "$tool" "$pkgdir/ucrt64/share/chromium-base-c160/bin/sandbox-access.exe"
chromium_sandbox_hook chromium
for rev in 1 2; do
 cd "$pkgdir"
 cat > .PKGINFO <<EOF
pkgname = c160-test
pkgver = 1-$rev
pkgdesc = local c160 pacman hook test
arch = any
size = 4000000
EOF
 /usr/bin/bsdtar -cf "$scratch/c160-test-1-$rev-any.pkg.tar" .PKGINFO ucrt64 usr
 cd "$scratch"
 /usr/bin/pacman --config "$scratch/pacman.conf" --root "$root" \
     --dbpath "$root/var/lib/pacman" --logfile "$root/var/log/pacman.log" \
     --hookdir "$root/etc/pacman.d/hooks" -U --noconfirm "$scratch/c160-test-1-$rev-any.pkg.tar"
 MSYS2_ARG_CONV_EXCL='*' icacls.exe "$(cygpath -aw "$root/ucrt64/lib/chromium/chrome.exe")" > acl.txt
 grep -Fq 'S-1-15-3-1024-2302894289-' acl.txt
 grep -Fq 'S-1-15-3-1024-3424233489-' acl.txt
done
echo 'PASS isolated install and upgrade'
