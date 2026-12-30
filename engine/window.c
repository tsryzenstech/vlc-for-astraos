/* A window for the pictures of VLC 3 on desktops that speak today's xdg-shell (xdg_wm_base).
 *
 * The window modules that come with VLC 3 know only the older ways of Wayland (wl_shell and the fifth draft of
 * xdg-shell), which hardly any desktop offers any more. VLC draws into this one as into those: over EGL, with the
 * decoding of the graphics card, or into shared memory.
 *
 * Copyright (C) 2026 ryzen's tech!
 * Written along the interface of VLC and its module modules/video_output/wayland/shell_surface.c
 * (C) 2014, 2017 Rémi Denis-Courmont.
 *
 * This program is free software; you can redistribute it and/or modify it under the terms of the GNU Lesser General
 * Public License as published by the Free Software Foundation; either version 2.1 of the License, or (at your option)
 * any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY. */
#define MODULE_STRING "astra_window"
#define __PLUGIN__
#include <errno.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <sys/types.h>
#include <wayland-client.h>
#include <vlc_common.h>
#include <vlc_plugin.h>
#include <vlc_vout_window.h>

/* The part of xdg-shell that a plain window needs, as wayland-scanner would write it (version 1 of the protocol). */
static const struct wl_interface base_i, surf_i, top_i;
static const struct wl_interface *nix[8], *get_surf_t[] = { &surf_i, &wl_surface_interface }, *get_top_t[] = { &top_i };
static const struct wl_message base_r[] = { { "destroy", "", nix }, { "create_positioner", "n", nix }, { "get_xdg_surface", "no", get_surf_t }, { "pong", "u", nix } };
static const struct wl_message base_e[] = { { "ping", "u", nix } };
static const struct wl_message surf_r[] = { { "destroy", "", nix }, { "get_toplevel", "n", get_top_t }, { "get_popup", "n?oo", nix }, { "set_window_geometry", "iiii", nix }, { "ack_configure", "u", nix } };
static const struct wl_message surf_e[] = { { "configure", "u", nix } };
static const struct wl_message top_r[] = { { "destroy", "", nix }, { "set_parent", "?o", nix }, { "set_title", "s", nix }, { "set_app_id", "s", nix } };
static const struct wl_message top_e[] = { { "configure", "iia", nix }, { "close", "", nix } };
static const struct wl_interface base_i = { "xdg_wm_base", 1, 4, base_r, 1, base_e };
static const struct wl_interface surf_i = { "xdg_surface", 1, 5, surf_r, 1, surf_e };
static const struct wl_interface top_i = { "xdg_toplevel", 1, 4, top_r, 2, top_e };
enum { DESTROY = 0, GET_SURF = 2, PONG = 3, GET_TOP = 1, ACK = 4, TITLE = 2, APP_ID = 3 };
struct base_l { void (*ping)(void *, struct wl_proxy *, uint32_t); };
struct surf_l { void (*configure)(void *, struct wl_proxy *, uint32_t); };
struct top_l { void (*configure)(void *, struct wl_proxy *, int32_t, int32_t, struct wl_array *); void (*close)(void *, struct wl_proxy *); };

struct vout_window_sys_t {
    struct wl_registry *reg; struct wl_compositor *comp; struct wl_output *scr; struct wl_proxy *base, *surf, *top;
    int32_t w, h, scale, asked; unsigned said_w, said_h; bool begun, ready; pthread_t thread;
};

/* The size that VLC draws in: the one of the window in the dots of the screen. */
static void tell(vout_window_t *w)
{
    vout_window_sys_t *s = w->sys; unsigned a = s->w * s->scale, b = s->h * s->scale;
    if (!s->ready || (a == s->said_w && b == s->said_h)) return;
    s->said_w = a; s->said_h = b;
    if (s->asked != s->scale) { s->asked = s->scale; wl_surface_set_buffer_scale(w->handle.wl, s->scale); }
    vout_window_ReportSize(w, a, b);
}

static void ping(void *d, struct wl_proxy *p, uint32_t n) { VLC_UNUSED(d); wl_proxy_marshal(p, PONG, n); }
static const struct base_l base_listener = { ping };
static void surf_configure(void *d, struct wl_proxy *p, uint32_t n)
{
    vout_window_t *w = d; wl_proxy_marshal(p, ACK, n); w->sys->begun = true; tell(w);
}
static const struct surf_l surf_listener = { surf_configure };
static void top_configure(void *d, struct wl_proxy *p, int32_t a, int32_t b, struct wl_array *l)
{
    vout_window_t *w = d; VLC_UNUSED(p); VLC_UNUSED(l);
    if (a > 0 && b > 0) { w->sys->w = a; w->sys->h = b; }
}
static void top_close(void *d, struct wl_proxy *p) { VLC_UNUSED(p); vout_window_ReportClose((vout_window_t *)d); }
static const struct top_l top_listener = { top_configure, top_close };

static void geometry(void *d, struct wl_output *o, int32_t x, int32_t y, int32_t a, int32_t b, int32_t s, const char *m, const char *n, int32_t t)
{ VLC_UNUSED(d); VLC_UNUSED(o); VLC_UNUSED(x); VLC_UNUSED(y); VLC_UNUSED(a); VLC_UNUSED(b); VLC_UNUSED(s); VLC_UNUSED(m); VLC_UNUSED(n); VLC_UNUSED(t); }
static void mode(void *d, struct wl_output *o, uint32_t f, int32_t a, int32_t b, int32_t r)
{ VLC_UNUSED(d); VLC_UNUSED(o); VLC_UNUSED(f); VLC_UNUSED(a); VLC_UNUSED(b); VLC_UNUSED(r); }
static void done(void *d, struct wl_output *o) { VLC_UNUSED(o); tell(d); }
static void scale(void *d, struct wl_output *o, int32_t n) { VLC_UNUSED(o); if (n > 0 && n < 9) ((vout_window_t *)d)->sys->scale = n; }
static const struct wl_output_listener output_listener = { .geometry = geometry, .mode = mode, .done = done, .scale = scale };

static void there(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v)
{
    vout_window_t *w = d; vout_window_sys_t *s = w->sys;
    if (!strcmp(i, "xdg_wm_base") && !s->base) s->base = wl_registry_bind(r, n, &base_i, 1);
    else if (!strcmp(i, "wl_compositor") && !s->comp) s->comp = wl_registry_bind(r, n, &wl_compositor_interface, v < 4 ? v : 4);
    else if (!strcmp(i, "wl_output") && v >= 2 && !s->scr) { s->scr = wl_registry_bind(r, n, &wl_output_interface, 2); wl_output_add_listener(s->scr, &output_listener, w); }
}
static void away(void *d, struct wl_registry *r, uint32_t n) { VLC_UNUSED(d); VLC_UNUSED(r); VLC_UNUSED(n); }
static const struct wl_registry_listener reg_listener = { there, away };

static void rest(void *d) { wl_display_cancel_read(d); }
static void *listen_(void *d)
{
    vout_window_t *w = d; struct wl_display *di = w->display.wl; struct pollfd p = { wl_display_get_fd(di), POLLIN, 0 };
    for (;;) {
        while (wl_display_prepare_read(di)) if (wl_display_dispatch_pending(di) < 0) return NULL;
        wl_display_flush(di);
        pthread_cleanup_push(rest, di);
        while (poll(&p, 1, -1) < 0 && errno == EINTR) {}
        pthread_cleanup_pop(0);
        int c; pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, &c);
        int r = wl_display_read_events(di); if (r >= 0) r = wl_display_dispatch_pending(di);
        pthread_setcancelstate(c, NULL); if (r < 0) return NULL;
    }
}

static int control(vout_window_t *w, int q, va_list a)
{
    VLC_UNUSED(w); VLC_UNUSED(a);           /* how large it is and whether it fills the screen is decided by the app */
    return q == VOUT_WINDOW_SET_STATE || q == VOUT_WINDOW_SET_FULLSCREEN || q == VOUT_WINDOW_HIDE_MOUSE ? VLC_SUCCESS : VLC_EGENERIC;
}

static void clean(vout_window_t *w)
{
    vout_window_sys_t *s = w->sys;
    if (s->top) { wl_proxy_marshal(s->top, DESTROY); wl_proxy_destroy(s->top); }
    if (s->surf) { wl_proxy_marshal(s->surf, DESTROY); wl_proxy_destroy(s->surf); }
    if (w->handle.wl) wl_surface_destroy(w->handle.wl);
    if (s->base) { wl_proxy_marshal(s->base, DESTROY); wl_proxy_destroy(s->base); }
    if (s->scr) wl_output_destroy(s->scr);
    if (s->comp) wl_compositor_destroy(s->comp);
    if (s->reg) wl_registry_destroy(s->reg);
    wl_display_disconnect(w->display.wl); free(s);
}

static int open_(vout_window_t *w, const vout_window_cfg_t *c)
{
    if (c->type != VOUT_WINDOW_TYPE_INVALID && c->type != VOUT_WINDOW_TYPE_WAYLAND) return VLC_EGENERIC;
    vout_window_sys_t *s = calloc(1, sizeof *s); if (!s) return VLC_ENOMEM;
    w->sys = s; s->scale = s->asked = 1; s->w = c->width ? c->width : 1280; s->h = c->height ? c->height : 720; w->handle.wl = NULL;
    w->display.wl = wl_display_connect(NULL); if (!w->display.wl) { free(s); return VLC_EGENERIC; }
    s->reg = wl_display_get_registry(w->display.wl); wl_registry_add_listener(s->reg, &reg_listener, w);
    if (wl_display_roundtrip(w->display.wl) < 0 || !s->base || !s->comp || wl_display_roundtrip(w->display.wl) < 0) { clean(w); return VLC_EGENERIC; }
    wl_proxy_add_listener(s->base, (void (**)(void))&base_listener, w);
    w->handle.wl = wl_compositor_create_surface(s->comp);
    s->surf = wl_proxy_marshal_constructor(s->base, GET_SURF, &surf_i, NULL, w->handle.wl); wl_proxy_add_listener(s->surf, (void (**)(void))&surf_listener, w);
    s->top = wl_proxy_marshal_constructor(s->surf, GET_TOP, &top_i, NULL); wl_proxy_add_listener(s->top, (void (**)(void))&top_listener, w);
    char *id = var_InheritString(w, "app-id"); wl_proxy_marshal(s->top, TITLE, "VLC"); wl_proxy_marshal(s->top, APP_ID, id ? id : "vlc"); free(id);
    if (wl_compositor_get_version(s->comp) >= 3 && s->scale > 1) { wl_surface_set_buffer_scale(w->handle.wl, s->scale); s->asked = s->scale; }
    wl_surface_commit(w->handle.wl);
    while (!s->begun) if (wl_display_dispatch(w->display.wl) < 0) { clean(w); return VLC_EGENERIC; }
    w->type = VOUT_WINDOW_TYPE_WAYLAND; w->control = control; w->info.has_double_click = false; s->ready = true; tell(w);
    if (pthread_create(&s->thread, NULL, listen_, w)) { clean(w); return VLC_EGENERIC; }
    return VLC_SUCCESS;
}

static void close_(vout_window_t *w) { pthread_cancel(w->sys->thread); pthread_join(w->sys->thread, NULL); clean(w); }

vlc_module_begin()
    set_shortname("xdg_wm_base")
    set_description("Window of today's xdg-shell")
    set_category(CAT_VIDEO)
    set_subcategory(SUBCAT_VIDEO_VOUT)
    set_capability("vout window", 60)
    set_callbacks(open_, close_)
vlc_module_end()
