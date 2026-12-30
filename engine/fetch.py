#!/usr/bin/env python3
"""Fetches libVLC, its plugins and the libraries that astraOS does not have, as Debian 13 publishes them, for the two
kinds of processors of astraOS, builds the window module (engine/window.c, with Zig as the compiler for both), and
makes build/vlc-x86_64.tar.gz, build/vlc-aarch64.tar.gz and build/LICENCES.txt.
engine/debs.txt holds the addresses and sums (SHA-256): `fetch.py --pin` writes it anew from the lists of Debian."""
import gzip, hashlib, io, lzma, os, re, shutil, subprocess, sys, tarfile, tempfile, urllib.error, urllib.request

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); ARCH = {"x86_64": "amd64", "aarch64": "arm64"}
WANT = """libvlc5 libvlccore9 libvlc-bin vlc-plugin-base vlc-plugin-video-output libaribb24-0t64 libcddb2 libdvbpsi10 libebml5 libidn12 libkate1
libmad0 libmatroska7 libnfs14 libopenmpt-modplug1 libprotobuf-lite32t64 libresid-builder0c2a libsidplay2 libspatialaudio0t64""".split()
HEADS = "libvlccore-dev libwayland-dev".split()          # only to build with, the same for both processors
MAIN, SAFE = "http://deb.debian.org/debian/", "http://security.debian.org/debian-security/"
# What needs an X server, another way in than this app, or hardware for remote controls stays out
OUT = re.compile(r"/plugins/(gui|control|services_discovery|lua|notify|visualization)/|xcb|x11|_xv_|lirc|mtp|glx_|vdpau|/libcaca|/libaa_|/libsdl_image|_fb_plugin|libupnp|chromecast|libdemux_chromecast|vlc/lua/|lua_plugin")


def get(u, n=3):
    for i in range(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "generic-client"}), timeout=60) as a: return a.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 or i == n - 1: raise
        except OSError:
            if i == n - 1: raise


def fetch(u, want):
    """Debian takes old versions away; its archive of everything (snapshot.debian.org) finds them by their SHA-1 only,
    so an address that is gone means: pin anew."""
    try: d = get(u)
    except urllib.error.HTTPError: raise SystemExit(u + " is gone: run fetch.py --pin, and try the app with the new version")
    if hashlib.sha256(d).hexdigest() != want: raise SystemExit(u + " is not what it should be")
    return d


def newer(a, b):
    """Whether version a is newer than b, by the rules of Debian."""
    def split(v): e, _, r = v.partition(":") if ":" in v else ("0", "", v); u, _, d = r.rpartition("-") if "-" in r else (r, "", "0"); return int(e), u, d
    def order(c): return -1 if c == "~" else 0 if not c else ord(c) if c.isalpha() else ord(c) + 256
    def cmp(x, y):
        while x or y:
            i = re.match(r"\D*", x)[0]; j = re.match(r"\D*", y)[0]; x, y = x[len(i):], y[len(j):]
            for k in range(max(len(i), len(j))):
                p, q = order(i[k:k + 1]), order(j[k:k + 1])
                if p != q: return p - q
            i = re.match(r"\d*", x)[0]; j = re.match(r"\d*", y)[0]; x, y = x[len(i):], y[len(j):]
            if int(i or 0) != int(j or 0): return int(i or 0) - int(j or 0)
        return 0
    p, q = split(a), split(b); return (p[0] - q[0] or cmp(p[1], q[1]) or cmp(p[2], q[2])) > 0


def pin():
    o = []
    for a, d in ARCH.items():
        best = {}
        for base, suite in ((MAIN, "trixie"), (MAIN, "trixie-updates"), (SAFE, "trixie-security")):
            for p in lzma.decompress(get("%sdists/%s/main/binary-%s/Packages.xz" % (base, suite, d))).decode().split("\n\n"):
                f = dict(l.split(": ", 1) for l in p.split("\n") if ": " in l and l[0] != " ")
                if f.get("Package") in WANT + HEADS and (f["Package"] not in best or newer(f["Version"], best[f["Package"]][0])): best[f["Package"]] = (f["Version"], f["SHA256"], base + f["Filename"])
        gone = [w for w in WANT + HEADS if w not in best]
        if gone: raise SystemExit("Debian has no " + " ".join(gone))
        o += ["%s %s %s %s" % (a, w, *best[w][1:]) for w in WANT]; o += ["heads %s %s %s" % (w, *best[w][1:]) for w in HEADS if a == "x86_64"]
    open("engine/debs.txt", "w").write("\n".join(o) + "\n")


def inside(deb):
    """The files of a package of Debian: an archive of ar with data.tar.xz in it."""
    at = 8
    while at < len(deb):
        n, size = deb[at:at + 16].decode().strip().rstrip("/"), int(deb[at + 48:at + 58]); at += 60
        if n.startswith("data.tar"): return tarfile.open(fileobj=io.BytesIO(deb[at:at + size]), mode="r:*")
        at += size + size % 2
    raise SystemExit("no data in the package")


def window(d, a):
    """The module that gives VLC 3 a window on today's desktops: engine/window.c for the processor a. It is linked with
    libvlccore from the package and with an empty stand-in for libwayland-client, which astraOS has."""
    t = ["zig", "cc", "-target", a + "-linux-gnu.2.36", "-shared", "-fPIC"]; o = "%s/window-%s.so" % (d, a); w = "%s/%s" % (d, a); open(d + "/none.c", "w").write("void nothing(void) {}\n")
    subprocess.run(t + ["-Wl,-soname,libwayland-client.so.0", "-o", w + "/libwayland-client.so.0", d + "/none.c"], check=True)
    subprocess.run(t + ["-O2", "-s", "-Wall", "-Wextra", "-std=gnu11", "-I" + d + "/heads/usr/include", "-I" + d + "/heads/usr/include/vlc/plugins", "-o", o, "engine/window.c", "-Wl,--no-as-needed", w + "/libvlccore.so.9", w + "/libwayland-client.so.0", "-Wl,--allow-shlib-undefined"], check=True)
    return open(o, "rb").read()


if __name__ == "__main__":
    if "--pin" in sys.argv: pin()
    os.makedirs("build", exist_ok=True); seen = {}; tmp = tempfile.mkdtemp()
    for l in open("engine/debs.txt"):
        b, name, want, u = l.split()
        if b == "heads":
            with inside(fetch(u, want)) as d: d.extractall(tmp + "/heads", filter="data")
    for a in ARCH:
        out = io.BytesIO(); lib = "./usr/lib/%s-linux-gnu/" % a
        with tarfile.open(fileobj=out, mode="w") as t:
            for l in open("engine/debs.txt"):
                b, name, want, u = l.split()
                if b != a: continue
                with inside(fetch(u, want)) as d:
                    v = u.split("/")[-1].split("_")[1]
                    for m in d:
                        if m.name.endswith("/copyright") and m.isfile(): c = d.extractfile(m).read().decode("utf-8", "replace"); seen.setdefault(c, set()).add("%s %s" % (name, v.replace("%3a", ":")))
                        if not m.name.startswith(lib) or m.isdir() or OUT.search(m.name): continue
                        n = m.name[len(lib):]
                        if not (n.startswith("vlc/") or re.match(r"[^/]+\.so[.\d]*$", n)): continue
                        x = tarfile.TarInfo(n); x.mode, x.mtime, x.type, x.linkname = m.mode & 0o755, m.mtime, m.type, m.linkname
                        if m.isfile():
                            x.size = m.size; t.addfile(x, d.extractfile(m))
                            if n.startswith("libvlccore.so"): os.makedirs(tmp + "/" + a, exist_ok=True); open("%s/%s/libvlccore.so.9" % (tmp, a), "wb").write(d.extractfile(m).read())
                        elif m.issym() and "/" not in m.linkname: t.addfile(x)
            w = window(tmp, a); x = tarfile.TarInfo("vlc/plugins/video_output/libastra_window_plugin.so"); x.mode, x.size, x.mtime = 0o644, len(w), int(os.path.getmtime("engine/window.c")); t.addfile(x, io.BytesIO(w))
        with open("build/vlc-%s.tar.gz" % a, "wb") as f, gzip.GzipFile("", "wb", 9, f, 0) as g: g.write(out.getvalue())
        print(a, os.path.getsize("build/vlc-%s.tar.gz" % a))
    with open("build/LICENCES.txt", "w") as f:
        f.write("The window module libastra_window_plugin.so is by ryzen's tech! (GNU LGPL 2.1 or later); its source is engine/window.c in\nhttps://github.com/tsryzenstech/vlc-for-astraos. libVLC, its plugins and these libraries are in this app as Debian has published them, unchanged. Their source, with\nwhat Debian adds, is at https://sources.debian.org and https://snapshot.debian.org under the names and versions below.\n\n\n")
        f.write("\n\n\n".join("======== %s ========\n\n%s" % (", ".join(sorted(n)), c) for c, n in sorted(seen.items(), key=lambda x: sorted(x[1]))))
    shutil.rmtree(tmp)
