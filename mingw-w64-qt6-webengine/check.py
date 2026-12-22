"""Replay the Qt adapter patch and compile selected Chromium 160 signatures."""

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from check_generated import EXTENSION_HEADERS

PATCH = Path(__file__).with_name("0001-adapt-core-apis.patch")
COOKIE_PATCH = PATCH.with_name("0005-cookie-filter.patch")
VERSION = "160.0.8195.45"


def declaration(header, name):
    text = header.read_text()
    match = re.search(rf"\b(?:void|bool)\s+{name}\s*\([^;{{}}]*?\)", text)
    if not match:
        raise ValueError(f"{name} missing in {header}")
    return match[0]


def check_cert_policy(core, chrome, out, compiler):
    """Run Qt's policy with deterministic fingerprints and real net error codes."""
    header = (core / "net/ssl_host_state_delegate_qt.h").read_text()
    source = (core / "net/ssl_host_state_delegate_qt.cpp").read_text()
    policy = header[
        header.index("class CertPolicy") : header.index("class SSLHostStateDelegateQt")
    ]
    methods = source[
        source.index("CertPolicy::CertPolicy()") : source.index(
            "SSLHostStateDelegateQt::SSLHostStateDelegateQt()"
        )
    ]
    test = (
        """
#include <array>
#include <cassert>
#include <map>
#include <set>
#include <utility>
namespace net {
enum Error {
#define NET_ERROR(label, value) ERR_##label = value,
#include "net/base/net_error_list.h"
#undef NET_ERROR
};
using SHA256HashValue = std::array<unsigned char, 32>;
struct X509Certificate {
    SHA256HashValue fingerprint;
    SHA256HashValue CalculateChainFingerprint256() const { return fingerprint; }
};
}
"""
        + policy
        + methods
        + """
int main() {
    net::X509Certificate a{{1}}, b{{2}};
    CertPolicy policy;
    assert(!policy.HasAllowException());
    policy.Allow(a, net::ERR_CERT_DATE_INVALID);
    assert(policy.HasAllowException());
    assert(policy.Check(a, net::ERR_CERT_DATE_INVALID));
    assert(!policy.Check(b, net::ERR_CERT_DATE_INVALID));
    assert(!policy.Check(a, net::ERR_CERT_AUTHORITY_INVALID));
    policy.Allow(a, net::ERR_CERT_AUTHORITY_INVALID);
    assert(policy.Check(a, net::ERR_CERT_AUTHORITY_INVALID));
    assert(policy.Check(a, net::ERR_CERT_DATE_INVALID));
    assert(!policy.Check(a, net::ERR_CERT_COMMON_NAME_INVALID));
}
"""
    )
    exe = out / "cert_policy"
    subprocess.run(
        [compiler, "-std=c++20", "-I", chrome, "-x", "c++", "-", "-o", exe],
        input=test,
        text=True,
        check=True,
    )
    subprocess.run([exe], check=True)
    print("PASS Qt certificate exceptions match the chain fingerprint and net error")


def check(qt, chrome, out, compiler):
    version = dict(
        line.split("=") for line in (chrome / "chrome/VERSION").read_text().splitlines()
    )
    if ".".join(version[k] for k in ("MAJOR", "MINOR", "BUILD", "PATCH")) != VERSION:
        raise ValueError(f"Expected Chromium {VERSION}")
    files = re.findall(r"^--- a/(src/core/\S+)$", PATCH.read_text(), re.MULTILINE)
    for name in files:
        dest = out / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(qt / name, dest)
    subprocess.run(
        ["patch", "-s", "-F0", "-Np1", "--batch", "--binary", "-i", PATCH.resolve()],
        cwd=out,
        check=True,
    )
    new_interfaces = set(
        re.findall(r"^\+\+\+ b/(\S+\.mojom)$", COOKIE_PATCH.read_text(), re.MULTILINE)
    )
    for section in PATCH.read_text().split("diff --git ")[1:]:
        filename = section.split()[0].removeprefix("a/")
        roots = [chrome, qt / "src/core", qt / "src/core/api", (qt / filename).parent]
        for header in re.findall(r'^\+#include "([^"]+)"', section, re.MULTILINE):
            if header.endswith(".mojom.h") and header[:-2] in new_interfaces:
                continue
            if header in EXTENSION_HEADERS:
                # The GN check requires these headers and the renderer pack.
                continue
            if not any((root / header).is_file() for root in roots):
                raise ValueError(f"New include {header} missing in {filename}")
    print(f"PASS patch applied to {len(files)} Qt files and added headers exist")
    core = out / "src/core"
    check_cert_policy(core, chrome, out, compiler)
    public = chrome / "content/public"
    browser = "ShouldTreatAsFirstPartyWhenTopLevel"
    workers = [
        "DidStartServiceWorkerContextOnWorkerThread",
        "WillDestroyServiceWorkerContextOnWorkerThread",
    ]
    methods = [
        (browser, "browser/content_browser_client.h", "content_browser_client_qt.h")
    ]
    methods.extend(
        (
            name,
            "renderer/content_renderer_client.h",
            "renderer/content_renderer_client_qt.h",
        )
        for name in workers
    )

    # Compile real declarations in isolation. No generated Chromium headers or
    # Qt libraries are needed. This checks override signatures, not the ABI.
    src = """
#include <cstdint>
class GURL;
namespace blink { class ServiceWorkerToken; }
namespace v8 { class Context; template<class> class Local; }
namespace url { class Origin; }
struct Chromium {
"""
    for name, base, _ in methods:
        src += "virtual " + declaration(public / base, name) + " = 0;\n"
    src += "};\nstruct QtAdapter : Chromium {\n"
    for name, _, adapter in methods:
        src += declaration(core / adapter, name) + " override;\n"
    src += "};\nstruct Dispatcher : Chromium {\n"
    for name in workers:
        src += (
            declaration(chrome / "extensions/renderer/dispatcher.h", name)
            + " override;\n"
        )
    src += "};\n"
    subprocess.run(
        [compiler, "-std=c++20", "-fsyntax-only", "-x", "c++", "-"],
        input=src,
        text=True,
        check=True,
    )
    print(
        "PASS first-party and service worker signatures including dispatcher callbacks"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qt", required=True, type=Path)
    parser.add_argument("--chromium", required=True, type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as name:
        check(args.qt, args.chromium, Path(name), args.cxx)


if __name__ == "__main__":
    main()
