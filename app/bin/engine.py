#!/usr/bin/env python3
"""The work behind VLC (for astraOS): libVLC, as Debian builds it, plays; this file starts it and speaks with the windows.
engine.py HOME PACK [NAME]: every line that comes in is a question {"id", "do", …}, every line that goes out an answer
{"id", "is"} or {"id", "wrong"}, or something that happened by itself {"on", …}. The picture is a window of its own with
the name astra.live.NAME, which the desktop shows inside the window of the app."""
import ctypes as C, json, os, queue, shutil, subprocess, sys, threading, time
from urllib.parse import quote, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__)); HOME = sys.argv[1]; LIVE = sys.argv[3] if len(sys.argv) > 3 else "vlc"


def laid(pack):
    """libVLC came with the app in one piece; it is laid out beside this file once, with the list of its plugins."""
    to = os.path.join(HERE, "vlc-%d" % os.path.getsize(pack))
    if not os.path.isdir(to):
        import tarfile
        t = to + ".%d" % os.getpid()
        with tarfile.open(pack) as f: f.extractall(t, filter="data")
        try: subprocess.run([t + "/vlc/vlc-cache-gen", t + "/vlc/plugins"], env=dict(os.environ, LD_LIBRARY_PATH=t + ":" + t + "/vlc"), stdout=2, timeout=60)
        except (OSError, subprocess.SubprocessError): pass
        try: os.rename(t, to)
        except OSError: shutil.rmtree(t, ignore_errors=True)
    return to


ROOT = os.environ.get("VLC_TRY") or laid(sys.argv[2])
if os.environ.get("VLC_PLUGIN_PATH") != ROOT + "/vlc/plugins":
    e = dict(os.environ, VLC_PLUGIN_PATH=ROOT + "/vlc/plugins", LD_LIBRARY_PATH=ROOT + ":" + ROOT + "/vlc"); e.pop("DISPLAY", None)
    os.execve(sys.executable, [sys.executable] + sys.argv, e)
os.environ.pop("LD_LIBRARY_PATH")
os.makedirs(HOME, exist_ok=True); lock = threading.Lock(); P, S, I, F, L = C.c_void_p, C.c_char_p, C.c_int, C.c_float, C.c_int64


def out(m):
    with lock: sys.stdout.write(json.dumps(m, ensure_ascii=False) + "\n"); sys.stdout.flush()


class Wrong(Exception): pass
class Named(C.Structure): pass
Named._fields_ = [("id", I), ("name", S), ("next", C.POINTER(Named))]
class Chapter(C.Structure): _fields_ = [("at", L), ("long", L), ("name", S)]
class Title(C.Structure): _fields_ = [("long", L), ("name", S), ("flags", C.c_uint)]
class Sound(C.Structure): _fields_ = [("channels", C.c_uint), ("rate", C.c_uint)]
class Picture(C.Structure): _fields_ = [("h", C.c_uint), ("w", C.c_uint), ("sn", C.c_uint), ("sd", C.c_uint), ("fn", C.c_uint), ("fd", C.c_uint)]
class Kind(C.Union): _fields_ = [("sound", C.POINTER(Sound)), ("picture", C.POINTER(Picture))]
class Track(C.Structure): _fields_ = [("codec", C.c_uint32), ("orig", C.c_uint32), ("id", I), ("type", I), ("profile", I), ("level", I), ("u", Kind), ("rate", C.c_uint), ("lang", S), ("about", S)]

lib = C.CDLL(ROOT + "/libvlc.so.5"); f = lib.libvlc_new; f.restype = P; f.argtypes = [I, C.POINTER(S)]
SAYS = {
    P: "media_new_path media_new_location media_player_new media_player_get_media media_subitems media_list_item_at_index audio_equalizer_new audio_equalizer_new_from_preset",
    S: "errmsg get_version audio_equalizer_get_preset_name media_get_codec_description video_get_aspect_ratio video_get_crop_geometry",
    L: "media_player_get_time media_player_get_length media_get_duration video_get_spu_delay audio_get_delay",
    F: "media_player_get_rate audio_equalizer_get_band_frequency audio_equalizer_get_preamp audio_equalizer_get_amp_at_index video_get_adjust_float video_get_scale"}
for r, l in SAYS.items():
    for n in l.split(): getattr(lib, "libvlc_" + n).restype = r
for n in "audio_get_track_description video_get_spu_description".split(): getattr(lib, "libvlc_" + n).restype = C.POINTER(Named)
lib.libvlc_media_get_meta.restype = P


def V(n, *a):
    """Calls libvlc_n: numbers that are not whole go as they are said to go, words as UTF-8."""
    return getattr(lib, "libvlc_" + n)(*[P(x) if isinstance(x, Ptr) else x.encode() if isinstance(x, str) else x for x in a])


class Ptr(int): pass


words = ["vlc", "--no-xlib", "--quiet", "--no-video-title-show", "--no-snapshot-preview", "--no-keyboard-events", "--no-mouse-events", "--no-metadata-network-access", "--no-lua", "--no-osd",
         "--sub-autodetect-file", "--sub-text-scale=" + str(max(50, min(200, int(os.environ.get("VLC_SUBS") or 100))))] + (os.environ.get("VLC_MORE") or "").split()
inst = lib.libvlc_new(len(words), (S * len(words))(*[w.encode() for w in words]))
if not inst: out({"on": "gone", "why": "libVLC does not start here"}); sys.exit(1)
inst = Ptr(inst); V("set_app_id", inst, "astra.live." + LIVE, "1.0", "vlc"); V("set_user_agent", inst, "VLC (for astraOS)", "VLC/" + (V("get_version") or b"3").decode().split(" ")[0])
mp = Ptr(V("media_player_new", inst)); now = {"m": None, "path": "", "n": 0, "a": None, "b": None, "eq": None, "sheet": None, "begin": 0.0, "told": None, "over": True}
STATE = ["none", "opens", "waits", "plays", "rests", "stops", "ends", "wrong"]


def text(p, free=True):
    if not p: return ""
    s = C.cast(p, S).value.decode("utf-8", "replace")
    if free: lib.libvlc_free(P(p))
    return s


def names(what):
    head = V(what, mp); o = []; p = head
    while p: o.append({"id": p.contents.id, "name": (p.contents.name or b"").decode("utf-8", "replace")}); p = p.contents.next
    if head: lib.libvlc_track_description_list_release(head)
    return [x for x in o if x["id"] != -1]


def parts(what, kind, *a):
    p = C.POINTER(C.POINTER(kind))(); n = V(what, mp, *a, C.byref(p)); o = []
    for i in range(max(0, n)): x = p[i].contents; o.append({"name": (x.name or b"").decode("utf-8", "replace"), "long": x.long / 1000, **({"at": x.at / 1000} if kind is Chapter else {"menu": bool(x.flags & 1)})})
    if n > 0: getattr(lib, "libvlc_chapter_descriptions_release" if kind is Chapter else "libvlc_title_descriptions_release")(p, n)
    return o


def inside():
    """What the film is made of: for the page with what VLC calls codec information."""
    o = []; p = C.POINTER(C.POINTER(Track))()
    if not now["m"]: return o
    n = V("media_tracks_get", now["m"], C.byref(p))
    for i in range(n):
        x = p[i].contents; d = {"kind": ["sound", "picture", "words"][x.type] if 0 <= x.type < 3 else "", "codec": (lib.libvlc_media_get_codec_description(x.type, C.c_uint32(x.codec)) or b"").decode("utf-8", "replace"), "lang": (x.lang or b"").decode("utf-8", "replace"), "about": (x.about or b"").decode("utf-8", "replace"), "rate": x.rate}
        if x.type == 0 and x.u.sound: d.update(channels=x.u.sound.contents.channels, hertz=x.u.sound.contents.rate)
        if x.type == 1 and x.u.picture: q = x.u.picture.contents; d.update(w=q.w, h=q.h, frames=round(q.fn / q.fd, 3) if q.fd else 0)
        o.append(d)
    if n: lib.libvlc_media_tracks_release(p, n)
    return o


def about():
    m = now["m"]; g = lambda i: text(V("media_get_meta", m, i)) if m else ""; a = g(15)
    return {"title": g(0), "artist": g(1), "album": g(4), "now": g(12), "art": unquote(urlparse(a).path) if a.startswith("file:") else a if a.startswith("http") else ""}


def media(p):
    if "://" in p: return V("media_new_location", inst, p)
    if not os.path.exists(p): raise Wrong("This file is no longer there")
    return V("media_new_path", inst, p)


def load(path, start=0, more=(), n=0):
    m = media(path)
    if not m: raise Wrong("This cannot be opened")
    old, now["m"] = now["m"], Ptr(m); now.update(path=path, n=n or now["n"] + 1, a=None, b=None, told=None, over=False)
    for o in list(more) + (["start-time=%.2f" % start] if start > 1 else []): V("media_add_option", now["m"], ":" + o)
    V("media_player_set_media", mp, now["m"])
    if old: V("media_release", old)
    if V("media_player_play", mp) != 0: raise Wrong("This cannot be played")
    if now["eq"]: V("media_player_set_equalizer", mp, now["eq"])


def told():
    """What does not change with every moment: tracks, chapters, how large the picture is, what it is called."""
    w, h = C.c_uint(), C.c_uint(); V("video_get_size", mp, 0, C.byref(w), C.byref(h)); t = V("media_player_get_title", mp)
    return {"sounds": names("audio_get_track_description"), "sound": V("audio_get_track", mp), "subs": names("video_get_spu_description"), "sub": V("video_get_spu", mp), "w": w.value, "h": h.value, "titles": parts("media_player_get_full_title_descriptions", Title), "title": t,
            "chapters": parts("media_player_get_full_chapter_descriptions", Chapter, -1), "can": bool(V("media_player_is_seekable", mp)), "film": V("media_player_has_vout", mp) > 0, "about": about()}


def under():
    """The things inside a list (m3u, xspf, a folder, a disc): they take its place."""
    l = V("media_subitems", now["m"]) if now["m"] else None; o = []
    if not l: return o
    l = Ptr(l); V("media_list_lock", l)
    for i in range(min(5000, V("media_list_count", l))):
        m = V("media_list_item_at_index", l, i)
        if m: u = text(V("media_get_mrl", Ptr(m))); o.append({"path": unquote(urlparse(u).path) if u.startswith("file://") else u, "name": text(V("media_get_meta", Ptr(m), 0)), "long": max(0, V("media_get_duration", Ptr(m))) / 1000}); V("media_release", Ptr(m))
    V("media_list_unlock", l); V("media_list_release", l); return o


lib.libvlc_media_get_mrl.restype = P


def watch():
    last = None; slow = 0
    while True:
        time.sleep(0.12); 
        if now["m"] is None: continue
        try:
            s = V("media_player_get_state", mp); t = max(0, V("media_player_get_time", mp)) / 1000; n = now["n"]
            if now["b"] is not None and s == 3 and (t >= now["b"] or t < now["a"] - 1): V("media_player_set_time", mp, L(int(now["a"] * 1000)))
            x = {"on": "at", "n": n, "is": STATE[s] if 0 <= s < 8 else "none", "t": round(t, 2), "of": max(0, V("media_player_get_length", mp)) / 1000}; k = (x["is"], int(t * 2), x["of"], n)
            if k != last: last = k; out(x)
            slow += 1
            if slow % 4 == 0 and s in (3, 4) or s in (3, 4) and now["told"] is None:
                d = told()
                if d != now["told"]: now["told"] = d; out({"on": "made", "n": n, **d})
            if s in (6, 7) and not now["over"]:
                now["over"] = True; u = under(); out({"on": "list", "n": n, "of": now["path"], "is": u} if u else {"on": "over", "n": n, "wrong": s == 7})
        except Exception as e: print("watch", e, file=sys.stderr)


ADJUST = {"contrast": 1, "brightness": 2, "hue": 3, "saturation": 4, "gamma": 5}


class Do:
    def open(m, path, start=0, more=(), n=0): load(path, start, more, n); return now["n"]
    def pause(m, on): V("media_player_set_pause", mp, 1 if on else 0)
    def stop(m): now["over"] = True; V("media_player_stop", mp)
    def seek(m, t): V("media_player_set_time", mp, L(int(max(0, t) * 1000)))
    def frame(m): V("media_player_next_frame", mp)
    def speed(m, x): V("media_player_set_rate", mp, F(max(0.05, min(8, x))))
    def loud(m, x): V("audio_set_volume", mp, int(max(0, min(200, x))))
    def mute(m, on): V("audio_set_mute", mp, 1 if on else 0)
    def sound(m, i): V("audio_set_track", mp, i); now["told"] = None
    def sub(m, i): V("video_set_spu", mp, i); now["told"] = None
    def subfile(m, path):
        if V("media_player_add_slave", mp, 0, "file://" + quote(path), C.c_bool(True)): raise Wrong("These subtitles cannot be read")
    def late(m, sub=None, sound=None):
        if sub is not None: V("video_set_spu_delay", mp, L(int(sub * 1e6)))
        if sound is not None: V("audio_set_delay", mp, L(int(sound * 1e6)))
    def channel(m, i): V("audio_set_channel", mp, i)
    def chapter(m, i): V("media_player_set_chapter", mp, i)
    def title(m, i): V("media_player_set_title", mp, i); now["told"] = None
    def go(m, way): V("media_player_navigate", mp, ["ok", "up", "down", "left", "right", "menu"].index(way))
    def loop(m, a=None, b=None): now["a"], now["b"] = (a, b) if a is not None and b is not None and b > a + 0.2 else (None, None)
    def ratio(m, x): V("video_set_aspect_ratio", mp, x or None)
    def crop(m, x): V("video_set_crop_geometry", mp, x or None)
    def comb(m, x): V("video_set_deinterlace", mp, x or None)
    def look(m, on, **k):
        V("video_set_adjust_int", mp, 0, 1 if on else 0)
        for n, x in k.items(): V("video_set_adjust_float", mp, ADJUST[n], F(x))
    def presets(m):
        o = []; hz = [round(V("audio_equalizer_get_band_frequency", C.c_uint(i))) for i in range(V("audio_equalizer_get_band_count"))]
        for i in range(V("audio_equalizer_get_preset_count")):
            e = Ptr(V("audio_equalizer_new_from_preset", C.c_uint(i))); o.append({"name": V("audio_equalizer_get_preset_name", C.c_uint(i)).decode(), "pre": round(V("audio_equalizer_get_preamp", e), 1), "bands": [round(V("audio_equalizer_get_amp_at_index", e, C.c_uint(b)), 1) for b in range(len(hz))]}); V("audio_equalizer_release", e)
        return {"hz": hz, "is": o}
    def equal(m, on, pre=0, bands=()):
        old = now["eq"]; now["eq"] = None
        if on:
            e = Ptr(V("audio_equalizer_new")); V("audio_equalizer_set_preamp", e, F(pre)); [V("audio_equalizer_set_amp_at_index", e, F(x), C.c_uint(i)) for i, x in enumerate(bands)]; now["eq"] = e
        V("media_player_set_equalizer", mp, now["eq"])
        if old: V("audio_equalizer_release", old)
    def shot(m, path):
        if V("video_take_snapshot", mp, C.c_uint(0), path, C.c_uint(0), C.c_uint(0)): raise Wrong("There is no picture to keep")
        return path
    def inside(m): return {"parts": inside(), "about": about()}
    def discs(m):
        """The drives for discs and what is in them, as far as the system says."""
        o = []
        for d in sorted(x for x in (os.listdir("/sys/block") if os.path.isdir("/sys/block") else []) if x.startswith("sr")):
            r = subprocess.run(["blkid", "-p", "-o", "export", "/dev/" + d], capture_output=True, text=True) if shutil.which("blkid") else None; k = dict(l.split("=", 1) for l in (r.stdout if r else "").split("\n") if "=" in l)
            o.append({"at": "/dev/" + d, "name": k.get("LABEL", "").replace("\\", ""), "kind": k.get("TYPE", "")})
        return o
    def version(m): return V("get_version").decode()


def main():
    do = Do(); threading.Thread(target=watch, daemon=True).start()
    for l in sys.stdin:
        q = {}
        try:
            q = json.loads(l); n = q.pop("id", 0); w = q.pop("do"); r = getattr(do, w)(**q); out({"id": n, "is": r})
        except Wrong as e: out({"id": n, "wrong": str(e)})
        except Exception as e: print(repr(e), file=sys.stderr); out({"id": n, "wrong": "This did not work"})
    V("media_player_stop", mp); os._exit(0)


if __name__ == "__main__": main()
