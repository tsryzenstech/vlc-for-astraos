<img src="app/icon.png" width="96" alt="">

# VLC (for astraOS)

The player of VLC on [astraOS](https://github.com/tnuproject/astraos), in windows drawn by astraOS itself: an app in
Lyra with **Bubble Motion**, over libVLC 3.

> **Not affiliated with VideoLAN.** This is an unofficial app. VideoLAN neither made, approves nor supports it. "VLC",
> "VideoLAN" and the cone are trademarks of VideoLAN; they are used here only to say with what this app plays.

## What it does

- Plays nearly every film and piece of music, from files, folders, playlists, addresses, disc images and disc drives.
- Goes on where a film was stopped, and shows what is new in Videos, Downloads and Music.
- **Subtitles** from the film or from a file, sound tracks, chapters, titles, and both can be moved in time.
- An **equalizer** of ten bands with VLC's presets, brightness, contrast, colours, shape of the picture, deinterlacing.
- Speed from 0.25× to 4×, repeating between two points, one frame on, a picture of the frame (Super+S).
- A queue one can keep as `.m3u8`, a small window, full screen, media keys and the Control Center of astraOS.

## Good to know

- **Discs with a copy protection are not opened**: libdvdcss and libaacs are not in the app.
- Addresses: http(s) with HLS and DASH, rtp and udp, nfs, ftp and sftp, mms and rtmp. No smb and no rtsp.
- Converting, streaming to others, skins, extensions, cameras and playing to a television stay with the VLC by
  VideoLAN.

## On phones

The phone version (`app/phone`, for astraOS Mobile) is the same app with pages laid out for a phone: films with gestures
(sideways through the film, up and down for how loud it is, two touches to jump), on its side and full screen, music with
its queue, streams, equalizer, sound tracks, subtitles, chapters, a timer to fall asleep. There libVLC is VideoLAN's own
library for Android (`org.videolan.android:libvlc-all`, LGPL 2.1 or later) and is part of the player that astraOS puts
apps in (`mobile/android/player/src/vlc` in the repository of astraOS).

Since 1.2: music by artist and by album, lists in the order one likes, how bright a film is with a finger on its left side,
and a lock against fingers while a film plays.

## What it is made with

- **[libVLC](https://www.videolan.org/vlc/libvlc.html)** 3.0.24 with its plugins and libraries, as Debian 13 builds
  them. `engine/fetch.py` fetches exactly the packages named in `engine/debs.txt`; their licences are in the package as
  `bin/LICENCES.txt`, their sources at [sources.debian.org](https://sources.debian.org).
- `engine/window.c`: a small module that gives libVLC 3 a window in the Wayland of astraOS (LGPL 2.1 or later). It is
  compiled with `zig cc`.

## Building

    bash pack.sh OUT.apkg KEY

## Licence

GNU GPL, version 3 or later; libVLC under the GNU LGPL 2.1, some of its plugins under the GNU GPL 2 or later. The icon
belongs to VideoLAN and is not covered by it.
