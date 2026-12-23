"""SparkSettings: every control here writes a real setting (settings.toml, GTK settings.ini, Xcursor)."""
import glob
import os
import platform
import shutil
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from .i18n import tr
from . import aboutpage, accent, appkit, config, desktopenv, displays, gfx, iconpicker, netpages, services, settings_model as model, themeeditor, tokens, keyboard
from . import icons as ic
from .widgets import Clamp, Ico, label, search_overlay
from .menus import ChoiceButton

from .scheme import ink
CONTENT_MAX_WIDTH = 720
PINK = (0.97, 0.47, 0.78, 1)
SIDEBAR = [("Personalise", [("Appearance", "palette", ["Theme", "Colours", "Transparency"]),
                            ("Wallpaper", "image", ["Wallpaper"]),
                            ("Fonts & icons", "fonts", ["Fonts", "Icons", "Cursor"])]),
           ("Desktop", [("Desktop", "monitor", ["Desktop icons", "Widgets"]),
                        ("Panel & dock", "panel_left", ["Panel", "Dock"]),
                        ("Launcher", "grid", ["Launcher"]),
                        ("Windows", "windows", ["Windows"]),
                        ("Notifications", "bell", ["Notifications"])]),
           ("Devices", [("Network", "wifi", ["Network"]), ("Bluetooth", "bluetooth", ["Bluetooth"]), ("Sound", "volume", ["Audio"]),
                        ("Keyboard", "keyboard", ["Keyboard"]),
                        ("Display", "laptop", ["Display"]), ("Power", "power", ["Power"]), ("Drives", "drive", ["Drives"])]),
           ("System", [("Language", "fonts", ["Language"]), ("About", "settings_gear_outline", ["About"])])]
TAB_ICONS = {"Theme": "sparkle", "Colours": "palette", "Transparency": "drop", "Desktop icons": "grid", "Widgets": "widgets",
             "Panel": "panel_top", "Dock": "dock", "Fonts": "fonts", "Icons": "image", "Cursor": "cursor"}
ACCENTS = [("Red", "#f4606c"), ("Coral", "#ff7a66"), ("Peach", "#ff9e7a"), ("Orange", "#f5882f"), ("Amber", "#e8a317"), ("Yellow", "#d4b61c"),
           ("Lime", "#8cc63f"), ("Green", "#3fbf6a"), ("Mint", "#4fd1a5"), ("Teal", "#1fb5a8"), ("Cyan", "#22b8d6"), ("Sky", "#6fb4ff"),
           ("Blue", "#4a86f7"), ("Indigo", "#6a6cf0"), ("Lavender", "#9b7df0"), ("Purple", "#a855e8"), ("Magenta", "#d94fd0"), ("Pink", "#f777c8"),
           ("Rose", "#f25c8a"), ("Slate", "#7d8aa8")]


# ------------------------------------------------------------ GTK/X helpers
def gtk_ini_set(key, value):
    d = os.path.join(GLib.get_user_config_dir(), "gtk-3.0")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "settings.ini")
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(f, GLib.KeyFileFlags.NONE)
    except GLib.Error:
        pass
    if isinstance(value, bool):
        kf.set_boolean("Settings", key, value)
    elif isinstance(value, int):
        kf.set_integer("Settings", key, value)
    else:
        kf.set_string("Settings", key, value)
    kf.save_to_file(f)


def icon_dirs():
    return [config.BUNDLED_ICONS, os.path.expanduser("~/.icons"), os.path.expanduser("~/.local/share/icons"), "/usr/share/icons", "/usr/local/share/icons"]


def installed_icon_themes(cursors=False):
    out = {}
    for base in icon_dirs():
        for p in glob.glob(os.path.join(base, "*")):
            n = os.path.basename(p)
            has_cur = os.path.isdir(os.path.join(p, "cursors"))
            if cursors and has_cur:
                out[n] = p
            elif not cursors and os.path.exists(os.path.join(p, "index.theme")) and not has_cur and n not in ("default", "hicolor"):
                out[n] = p
    return sorted(out)


class Settings(appkit.GlassWindow):
    def __init__(self, page=None):
        super().__init__("Settings", "sparksettings", "window_light", (920, 670))
        self.pages, self.rows, self._builders = {}, {}, {}
        root = Gtk.Box(spacing=8)
        for m in ("top", "bottom", "start", "end"):
            getattr(root, "set_margin_" + m)(4)
        self.add(root)
        # sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        side.get_style_context().add_class("sidebar"); side.set_size_request(210, -1)
        for m in ("top", "bottom", "start", "end"):
            getattr(side, "set_margin_" + m)(0)
        self.q = Gtk.Entry(); self.q.set_placeholder_text("Search settings...")
        
        self.q.connect("changed", lambda e: self._filter(e.get_text()))
        side.set_margin_top(0)
        self.list = Gtk.ListBox(); self.list.connect("row-selected", self._select)
        sw = Gtk.ScrolledWindow(); sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); sw.add(self.list)
        side.pack_start(search_overlay(self.q, (0.165, 0.176, 0.43, 0.8)), False, False, 0); side.pack_start(sw, True, True, 0)
        root.pack_start(side, False, False, 0)
        self.stack = Gtk.Stack(); self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        # page title and, for pages with several sections, a row of tabs: both stay put while the content scrolls
        self.title = label("", "h1"); self.title.set_halign(Gtk.Align.START)
        self.tabbar = Gtk.Box(spacing=6); self.tabbar.set_halign(Gtk.Align.START)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        head.set_margin_top(16); head.set_margin_start(16); head.set_margin_end(16); head.set_margin_bottom(12)
        head.pack_start(self.title, False, False, 0); head.pack_start(self.tabbar, False, False, 0)
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); wrap.get_style_context().add_class("inner")
        wrap.pack_start(Clamp(head, CONTENT_MAX_WIDTH, center=True), False, False, 0); wrap.pack_start(self.stack, True, True, 0)
        root.pack_start(wrap, True, True, 0)

        self._built, self._all_builders = set(), {}
        builders = {"Theme": self.p_theme, "Colours": self.p_colours, "Fonts": self.p_fonts, "Icons": self.p_icons, "Cursor": self.p_cursor,
                    "Wallpaper": self.p_wall, "Widgets": self.p_widgets, "Dock": self.p_dock, "Launcher": self.p_launcher,
                    "Network": self.p_network, "Bluetooth": self.p_bluetooth, "Audio": self.p_audio, "Display": self.p_display,
                    "Power": self.p_power, "About": self.p_about, "Keyboard": self.p_keyboard}
        self._tabs, self._owner, self._last_tab, self._sections = {}, {}, {}, []
        for section, entries in SIDEBAR:
            header = Gtk.ListBoxRow(); header.set_selectable(False); header.set_activatable(False); header.set_no_show_all(True)
            header.get_style_context().add_class("sideheadrow")
            hl = label(tr(section).upper(), "muted"); hl.get_style_context().add_class("sidehead"); hl.show(); header.add(hl)
            self.list.add(header)
            rows = []
            for title, icn, tabs in entries:
                r = Gtk.ListBoxRow(); r.page = title; r.set_no_show_all(True)    # appkit.run() calls show_all(): rows keep their own visibility
                rb = Gtk.Box(spacing=10); rb.set_margin_start(4)
                rb.pack_start(Ico(icn, 15, ink(), 1.6), False, False, 0); rb.pack_start(label(title), False, False, 0)
                rb.show_all(); r.add(rb); self.list.add(r); self.rows[title] = r; rows.append(r)
                self._tabs[title], self._last_tab[title] = tabs, tabs[0]
                for tab in tabs:                                                   # pages are built lazily on first view
                    self._owner[tab] = title
                    self._builders[tab] = self._all_builders[tab] = builders.get(tab) or (lambda t=tab: self.model_page(t))
            self._sections.append((header, rows))
        self.results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self._wrap_page(self.results), "__results__")
        self.show_all()
        self._refresh_rows()
        tab = page if page in self._owner else self._tabs.get(page, ["Theme"])[0]
        self._last_tab[self._owner[tab]] = tab
        self.list.select_row(self.rows[self._owner[tab]])

    def _wrap_page(self, content):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, "set_margin_" + m)(16 if m != "top" else 4)
        box.pack_start(content, True, True, 0)
        sw = Gtk.ScrolledWindow(); sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); sw.add(Clamp(box, CONTENT_MAX_WIDTH, center=True))
        return sw

    def _show_tab(self, tab):
        title = self._owner[tab]
        self._last_tab[title] = tab
        self.title.set_text(tr(title))
        for ch in self.tabbar.get_children():
            self.tabbar.remove(ch); ch.destroy()
        if len(self._tabs[title]) > 1:
            for t in self._tabs[title]:
                b = Gtk.Button(); b.get_style_context().add_class("choicebtn")
                inside = Gtk.Box(spacing=7)
                inside.pack_start(Ico(TAB_ICONS.get(t, "sparkle"), 14, ink(), 1.7), False, False, 0); inside.pack_start(label(tr(t)), False, False, 0)
                b.add(inside)
                if t == tab:
                    b.get_style_context().add_class("current")
                b.connect("clicked", lambda _b, t=t: self._show_tab(t))
                self.tabbar.pack_start(b, False, False, 0)
        self.tabbar.show_all()
        self.tabbar.set_visible(len(self._tabs[title]) > 1)
        self._ensure(tab)
        self.stack.set_visible_child_name(tab)

    def _select(self, lb, row):
        if row is not None and hasattr(row, "page"):
            self._show_tab(self._last_tab[row.page])

    def _reload(self):
        """settings.toml changed on disk: besides the base-class repaint, bring every visible control in line with it."""
        r = super()._reload()
        # (apps re-exec on a colour-scheme change inside super()._reload(); when we are still here, just sync)
        self._sync_rows()
        return r

    def _sync_rows(self):
        model._cache["mt"] = None                                    # force a re-read: two writes inside one mtime tick must not hide the second
        live = []
        for sid, fn, alive in getattr(self, "_row_sync", []):
            if alive() is None:
                continue
            live.append((sid, fn, alive))
            try:
                fn()
            except Exception:
                pass
        self._row_sync = live

    def on_scheme_change(self):
        import sys
        page = self.stack.get_visible_child_name() or ""
        os.execv(sys.executable, [sys.executable, sys.argv[0]] + ([page] if page else []))

    def _ensure(self, name):
        b = self._builders.pop(name, None)
        if b is not None:
            w = self._wrap_page(b())
            w.show_all()
            self.stack.add_named(w, name)
            self._built.add(name)

    def _refresh_rows(self, text=""):
        """Which sidebar rows show: all of them, or those matching the search; a section heading goes with its rows."""
        t = text.lower().strip()
        for header, rows in self._sections:
            shown = 0
            for r in rows:
                words = tr(" ".join([r.page] + self._tabs[r.page])).lower()
                vis = not t or t in words or any(t in tr(st["title"]).lower() and self._owner.get(st.get("page")) == r.page
                                                 for st in model.visible_settings())
                r.set_visible(vis); shown += vis
            header.set_visible(shown > 0)

    def apply_experimental(self):
        """The About switch changed: show/hide experimental pages and rebuild the pages that list settings (they are built lazily again)."""
        self._refresh_rows(self.q.get_text())
        cur = self.stack.get_visible_child_name()
        for name in list(self._built):
            if name == "About":
                continue
            w = self.stack.get_child_by_name(name)
            if w is not None:
                self.stack.remove(w)
            self._built.discard(name)
            self._builders[name] = self._all_builders[name]
        if cur and cur != "About" and cur in self._builders:
            self._show_tab(cur)

    def _edit_theme(self, theme, new_copy):
        themeeditor.ThemeEditor(self, theme, lambda: self._rebuild_page("Theme"), new_copy)

    @staticmethod
    def _open_dir(path):
        """Show a folder in our own file manager (always present), falling back to whatever the system has registered."""
        if shutil.which("sparkfiles") or os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "sparkfiles")):
            services.fire(["sparkfiles", path])
            return
        from gi.repository import Gio
        try:
            if Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None):
                return
        except GLib.Error:
            pass
        services.fire(["xdg-open", path])

    def _rebuild_page(self, name):
        """Throw a page away and build it again (its content depends on something that just changed)."""
        w = self.stack.get_child_by_name(name)
        if w is not None:
            self.stack.remove(w)
        self._built.discard(name)
        self._builders[name] = self._all_builders[name]
        self._show_tab(name)

    def _filter(self, t):
        t = t.lower().strip()
        self._refresh_rows(t)
        if not t:
            row = self.list.get_selected_row()
            if row is not None and hasattr(row, "page"):
                self._show_tab(self._last_tab[row.page])
            return
        self.title.set_text("Search results"); self.tabbar.hide()
        hits = [st for st in model.visible_settings() if t in tr(st["title"]).lower() or t in tr(st["desc"]).lower()]
        for ch in self.results.get_children():
            self.results.remove(ch)
        if hits:
            card = self.card()
            for st in hits[:14]:
                card.inner.pack_start(self.setting_row(st, show_page=True), False, False, 4)
            self.results.pack_start(card, False, False, 0)
        else:
            self.results.pack_start(self.note("No settings match."), False, False, 0)
        self.results.show_all()
        self.stack.set_visible_child_name("__results__")

    # -------------------------------------------------------------- helpers
    def card(self, title=None):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8); b.get_style_context().add_class("card2")
        for m in ("top", "bottom", "start", "end"):
            getattr(b, "set_margin_" + m)(0)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in ("top", "bottom", "start", "end"):
            getattr(inner, "set_margin_" + m)(12)
        if title:
            inner.pack_start(label(title, "h2"), False, False, 0)
        b.pack_start(inner, False, False, 0)
        b.inner = inner
        return b

    def note(self, text):
        l = label(text, "muted", ellipsize=False)
        l.set_line_wrap(True); l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR); l.set_max_width_chars(58); l.set_xalign(0)
        l.set_margin_top(4)
        return l

    # ---------------------------------------------- model-generated controls
    def setting_row(self, st, show_page=False):
        sid, typ = st["id"], st["type"]
        box = Gtk.Box(spacing=12)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        left.pack_start(label(tr(st["title"] + (("   (" + st["page"] + ")") if show_page else "")), "title"), False, False, 0)
        d = label(tr(st["desc"]), "muted", ellipsize=False); d.set_line_wrap(True); d.set_max_width_chars(46); d.set_xalign(0)
        left.pack_start(d, False, False, 0)
        box.pack_start(left, True, True, 0)
        cur = model.get(sid)
        ctl = Gtk.Box(spacing=6); ctl.set_valign(Gtk.Align.CENTER)
        reset = Gtk.Button(); reset.set_no_show_all(True); reset.add(Ico("arrow_left", 11, ink(), 1.8)); reset.get_child().show(); shown = dict(st["choices"])[st["default"]] if sid == "general.language" else st["default"]
        reset.set_tooltip_text("Reset to default (%s)" % (shown,))
        state = {"t": None, "loading": True}

        def write(v):
            if state["loading"]:
                return
            model.set(sid, v)
            reset.set_visible(v != st["default"])
            if sid == "general.language":
                GLib.idle_add(self.on_scheme_change)

        if typ == "bool":
            w = self.switch(bool(cur), write)
        elif typ in ("int", "float"):
            w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, st["min"], st["max"], st.get("step", 1))
            w.set_digits(0 if typ == "int" else 2); w.set_value(cur); w.set_size_request(170, -1); w.set_value_pos(Gtk.PositionType.RIGHT)

            def ch(sc):
                if state["loading"]:                                  # moved by sync(), not by the user
                    return
                if state["t"]:
                    GLib.source_remove(state["t"])
                v = sc.get_value()
                v = int(round(v)) if typ == "int" else round(v, 2)
                state["t"] = GLib.timeout_add(250, lambda: (write(v), state.update(t=None), False)[2])
            w.connect("value-changed", ch)
        elif typ == "choice":
            w = ChoiceButton(light=True, theme=self.th)
            for val, lab in st["choices"]:
                w.append(val, lab if sid == "general.language" else tr(lab))
            w.set_active_id(str(cur))
            w.connect("changed", lambda c: write(c.get_active_id()))
        elif typ == "font":
            w = Gtk.FontButton(); w.set_font(cur or "Inter 10"); w.connect("font-set", lambda b: write(b.get_font()))
        elif typ == "icon":
            w = Gtk.Button(label="Change icon…"); w.get_style_context().add_class("clear")
            w.connect("clicked", lambda *_: self.list.select_row(self.rows["Launcher"]))
        else:
            w = Gtk.Entry(); w.set_text(str(cur)); w.connect("activate", lambda e: write(e.get_text()))

        def do_reset(*_):
            model.reset(sid)
            state["loading"] = True
            dv = st["default"]
            if typ == "bool": w.set_active(dv)
            elif typ in ("int", "float"): w.set_value(dv)
            elif typ == "choice": w.set_active_id(str(dv))
            elif typ == "font": w.set_font(dv or "Inter 10")
            elif typ == "icon": pass
            state["loading"] = False
            reset.set_visible(False)
            if sid == "general.language":
                GLib.idle_add(self.on_scheme_change)
        reset.connect("clicked", do_reset)

        def sync():
            """The setting changed elsewhere (shell '+' button, WM, another settings window, a hand edit): follow it."""
            if state["t"] or state["loading"]:                        # the user is dragging this very control right now
                return
            nv = model.get(sid)
            state["loading"] = True
            try:
                if typ == "bool" and w.get_active() != bool(nv): w.set_active(bool(nv))
                elif typ in ("int", "float") and abs(w.get_value() - nv) > 1e-9: w.set_value(nv)
                elif typ == "choice" and w.get_active_id() != str(nv): w.set_active_id(str(nv))
            finally:
                state["loading"] = False
            reset.set_visible(nv != st["default"])
        if typ in ("bool", "int", "float", "choice"):
            self._row_sync = [f for f in getattr(self, "_row_sync", []) if f[0] != sid or f[2]() is not None] + [(sid, sync, lambda: box if box.get_parent() else None)]
        ctl.pack_start(reset, False, False, 0); ctl.pack_start(w, False, False, 0)
        box.pack_end(ctl, False, False, 0)
        state["loading"] = False
        box.show_all()
        reset.set_visible(cur != st["default"])
        return box

    def model_page(self, page):
        p = self.page_box(); c = self.card()
        for st in model.visible_settings():
            if st.get("page") == page and st["type"] != "icon":         # the icon has its own picker
                c.inner.pack_start(self.setting_row(st), False, False, 5)
        p.pack_start(c, False, False, 0)
        return p

    def row(self, text, widget):
        r = Gtk.Box(spacing=12); r.pack_start(label(text), True, True, 0); r.pack_end(widget, False, False, 0)
        return r

    def switch(self, state, cb):
        s = Gtk.Switch(); s.set_active(state); s.set_valign(Gtk.Align.CENTER)
        s.connect("notify::active", lambda sw, _p: cb(sw.get_active()))
        return s

    def page_box(self):
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

    # ------------------------------------------------------------- Keyboard
    def p_keyboard(self):
        p = self.page_box()
        mine = self.card(tr("Your layouts")); more = self.card(tr("Add a layout"))
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        mine.inner.pack_start(rows, False, False, 0)
        mine.inner.pack_start(self.note(tr("Switch with Super+Space or from the panel.")), False, False, 0)
        test = Gtk.Entry(); test.set_placeholder_text(tr("Type here to try the current layout"))
        mine.inner.pack_start(test, False, False, 0)
        if not shutil.which("setxkbmap"):
            mine.inner.pack_start(self.note(tr("Install setxkbmap (x11-xkb-utils) to use layouts.")), False, False, 0)
        q = Gtk.Entry(); q.set_placeholder_text(tr("Search languages..."))
        more.inner.pack_start(search_overlay(q, (0.165, 0.176, 0.43, 0.8)), False, False, 0)
        full = self.note(tr("Four layouts is the most that can be active. Remove one to add another."))
        full.set_no_show_all(True); more.inner.pack_start(full, False, False, 0)
        grid = Gtk.FlowBox(); grid.set_selection_mode(Gtk.SelectionMode.NONE); grid.set_homogeneous(True)
        grid.set_min_children_per_line(2); grid.set_max_children_per_line(2)
        grid.set_row_spacing(6); grid.set_column_spacing(6)
        more.inner.pack_start(grid, False, False, 0)
        none = self.note(tr("No matching layouts.")); none.set_no_show_all(True)
        more.inner.pack_start(none, False, False, 0)
        seen = [None]

        def state():
            return (tuple(keyboard.chosen()), keyboard.current())

        def save(have):
            model.set("input.layouts", ",".join(have))
            keyboard.apply(); fill()

        def button(text, cb, tip=None):
            b = Gtk.Button(label=text); b.get_style_context().add_class("choicebtn"); b.set_valign(Gtk.Align.CENTER)
            if tip:
                b.set_tooltip_text(tip)
            b.connect("clicked", lambda *_: GLib.idle_add(lambda: (cb(), False)[1]))
            return b

        def chip(code):
            l = label(keyboard.short(code), "kbcode", 0.5, ellipsize=False); l.set_size_request(40, -1)
            l.set_valign(Gtk.Align.CENTER)
            return l

        def fill_mine(have, cur):
            for ch in rows.get_children():
                ch.destroy()
            if not have:
                rows.pack_start(self.note(tr("Using the system's layout. Add one below to change it.")), False, False, 0)
            for i, code in enumerate(have):
                r = Gtk.Box(spacing=10); r.get_style_context().add_class("kbrow")
                if code == cur:
                    r.get_style_context().add_class("current")
                r.pack_start(chip(code), False, False, 0)
                r.pack_start(label(tr(keyboard.NAMES.get(code, code)), "title"), True, True, 0)
                if code == cur:
                    r.pack_start(label(tr("In use"), "muted"), False, False, 6)
                else:
                    r.pack_start(button(tr("Use"), lambda c=code: (keyboard.select(c), fill())), False, False, 0)
                if i:
                    up = list(have); up[i - 1], up[i] = up[i], up[i - 1]
                    r.pack_start(button("\u2191", lambda h=up: save(h), tr("Move up")), False, False, 0)
                r.pack_start(button(tr("Remove"), lambda c=code: save([x for x in keyboard.chosen() if x != c])), False, False, 0)
                rows.pack_start(r, False, False, 0)
            rows.show_all()

        def fill_more(have):
            for ch in grid.get_children():
                ch.destroy()
            text = q.get_text().strip().lower()
            found = [(c, n) for c, n in keyboard.LAYOUTS if c not in have and (not text or text in tr(n).lower() or text in c)]
            for code, name in found:
                b = Gtk.Button(); b.set_relief(Gtk.ReliefStyle.NONE); b.get_style_context().add_class("kbadd")
                h = Gtk.Box(spacing=10)
                h.pack_start(chip(code), False, False, 0); h.pack_start(label(tr(name)), True, True, 0)
                h.pack_end(label("+", "title"), False, False, 4)
                b.add(h); b.set_sensitive(len(have) < 4)
                b.connect("clicked", lambda _b, c=code: GLib.idle_add(lambda: (save((keyboard.chosen() + [c])[:4]), False)[1]))
                grid.add(b)
            grid.show_all()
            full.set_visible(len(have) >= 4)
            none.set_visible(not found)

        def fill():
            seen[0] = state()
            fill_mine(list(seen[0][0]), seen[0][1])
            fill_more(seen[0][0])

        def follow():
            if p.get_parent() is None:
                return False
            if state() != seen[0]:
                fill()
            return True

        q.connect("changed", lambda *_: fill_more(tuple(keyboard.chosen())))
        p.pack_start(mine, False, False, 0); p.pack_start(more, False, False, 0)
        fill()
        GLib.idle_add(lambda: (GLib.timeout_add(1000, follow), False)[1])
        return p

    # ------------------------------------------------------------- Appearance
    def p_theme(self):
        p = self.page_box()
        sc = self.card(tr("Colour scheme"))
        cur_pref = str(config.load().get("appearance", {}).get("color_scheme", "auto")).lower()
        row = Gtk.Box(spacing=12, homogeneous=True); group = None
        for key, name, sub, base in (("light", "Light", "Bright glass, dark text", (0.91, 0.88, 0.99)),
                                     ("dark", "Dark", "Deep glass, light text", (0.14, 0.12, 0.26)),
                                     ("auto", "Automatic", "Follows the theme", None)):
            b = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
            group = group or b
            b.set_mode(False); b.get_style_context().add_class("tilebtn")
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            prev = Gtk.DrawingArea(); prev.set_size_request(-1, 58)

            def draw(w, cr, base=base):
                a = w.get_allocation(); gfx.rrect(cr, 0, 0, a.width, a.height, 10)
                if base:
                    cr.set_source_rgb(*base); cr.fill_preserve()
                    ink_ = (0.16, 0.17, 0.43) if base[0] > 0.5 else (0.93, 0.92, 0.98)
                    cr.set_source_rgba(*ink_, 0.85); cr.new_path()
                    for i, wd in enumerate((0.5, 0.35)):
                        gfx.rrect(cr, 12, 14 + i * 14, (a.width - 24) * wd, 6, 3); cr.fill()
                else:                                                  # half light / half dark
                    cr.clip_preserve(); cr.set_source_rgb(0.91, 0.88, 0.99); cr.paint()
                    cr.new_path(); cr.rectangle(a.width / 2, 0, a.width / 2, a.height); cr.set_source_rgb(0.14, 0.12, 0.26); cr.fill()
                return False
            prev.connect("draw", draw)
            v.pack_start(prev, False, False, 0)
            v.pack_start(label(name, "title"), False, False, 0); v.pack_start(label(sub, "muted"), False, False, 0)
            b.add(v); b.set_active(key == cur_pref)
            b.connect("toggled", lambda w, k=key: w.get_active() and config.set("appearance", "color_scheme", k))
            row.pack_start(b, True, True, 0)
        sc.inner.pack_start(row, False, False, 4)
        p.pack_start(sc, False, False, 0)
        c = self.card("Installed themes")
        cur = tokens.active().theme_id
        group = None
        for tid, d in tokens.find_themes().items():
            try:
                th = tokens.Theme(d)
            except Exception:
                continue
            b = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
            group = group or b
            b.set_mode(False); b.get_style_context().add_class("tilebtn")
            row = Gtk.Box(spacing=12)
            sw = Gtk.DrawingArea(); sw.set_size_request(74, 30)
            cols = [th.material(m)["tint"] for m in ("panel", "card", "window_glass", "window_light")] + [th.color("accent.primary")[:3]]
            sw.connect("draw", lambda w, cr, cs=cols: ([(cr.set_source_rgb(*col), cr.rectangle(i * 14.5, 3, 14.5, 24), cr.fill()) for i, col in enumerate(cs)], False)[1])
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); v.set_valign(Gtk.Align.CENTER)
            v.pack_start(label(th.meta.get("name", tid), "title"), False, False, 0)
            first = open(os.path.join(d, "palette.toml")).readline().strip("# \n").split(": ", 1)
            v.pack_start(label(first[1] if len(first) > 1 else "v" + str(th.meta.get("version", "")), "muted"), False, False, 0)
            row.pack_start(sw, False, False, 0); row.pack_start(v, True, True, 0)
            b.add(row); b.set_active(tid == cur)
            b.connect("toggled", lambda w, t=tid: w.get_active() and (config.set("appearance", "theme", t)))
            c.inner.pack_start(b, False, False, 2)
        p.pack_start(c, False, False, 0)
        cur_theme = tokens.active()
        ce = self.card("Make it yours")
        row = Gtk.Box(spacing=8)
        for text, cb in ((tr("Customise this theme…"), lambda b: self._edit_theme(cur_theme, False)),
                         ("New theme from this one…", lambda b: self._edit_theme(cur_theme, True)),
                         ("Open themes folder", lambda b: (os.makedirs(themeeditor.USER_DIR, exist_ok=True), self._open_dir(themeeditor.USER_DIR)))):
            bt = Gtk.Button(label=text); bt.get_style_context().add_class("clear"); bt.connect("clicked", cb); row.pack_start(bt, False, False, 0)
        if themeeditor.is_user_theme(cur_theme):
            bt = Gtk.Button(label="Delete this theme"); bt.get_style_context().add_class("clear")
            bt.connect("clicked", lambda b: (themeeditor.delete_user_theme(cur_theme), self._rebuild_page("Theme")))
            row.pack_end(bt, False, False, 0)
        ce.inner.pack_start(row, False, False, 0)
        p.pack_start(ce, False, False, 0)
        return p

    def p_colours(self):
        p = self.page_box(); c = self.card(tr("Accent colour"))
        grid = Gtk.Grid(row_spacing=8, column_spacing=8)
        cur = (config.load().get("accent", {}).get("primary") or "").lower()
        group = None
        for n, (name, hexv) in enumerate([("Default", "")] + ACCENTS):
            b = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
            group = group or b
            b.set_mode(False); b.get_style_context().add_class("tilebtn")
            da = Gtk.DrawingArea(); da.set_size_request(46, 30); da.set_halign(Gtk.Align.CENTER)
            a, z = (hexv, hexv) if hexv else ("#ff8fd2", "#a98bff")
            a, z = (tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)) for h in (a, z))
            da.connect("draw", lambda w, cr, a=a, z=z: (ic.squircle(cr, 8, 0, 30, a + (1,), tuple(v * (.8 if a == z else 1) for v in z) + (1,), 10),
                                                        False)[1])
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); v.pack_start(da, False, False, 0); v.pack_start(label(name, "muted", 0.5), False, False, 0)
            b.add(v); b.set_active(hexv == cur)
            b.connect("toggled", lambda w, h=hexv: w.get_active() and (config.set("accent", "primary", h) if h else config.remove("accent")))
            grid.attach(b, n % 7, n // 7, 1, 1)
        c.inner.pack_start(grid, False, False, 0)
        p.pack_start(c, False, False, 0)
        return p

    def p_cursor(self):
        p = self.page_box(); c = self.card("Cursor theme")
        themes = installed_icon_themes(cursors=True) or ["default"]
        cur = config.cursor_theme() or Gtk.Settings.get_default().get_property("gtk-cursor-theme-name") or themes[0]
        size = int(config.load().get("cursor", {}).get("size", 32))
        fl = Gtk.FlowBox(); fl.set_max_children_per_line(6); fl.set_selection_mode(Gtk.SelectionMode.NONE); fl.set_homogeneous(True)
        group = None
        for t in themes[:18]:
            b = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
            group = group or b
            b.set_mode(False); b.get_style_context().add_class("tilebtn")
            da = Gtk.DrawingArea(); da.set_size_request(54, 40)
            da.connect("draw", self._draw_cursor, t == cur)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); v.pack_start(da, False, False, 0)
            v.pack_start(label(t, "muted", 0.5, width_chars=11), False, False, 0)
            b.add(v); b.set_active(t == cur)
            b.connect("toggled", lambda w, n=t: w.get_active() and self._set_cursor(theme=n))
            fl.add(b)
        c.inner.pack_start(fl, False, False, 0)
        p.pack_start(c, False, False, 0)
        c2 = self.card("Size")
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 16, 64, 8); sc.set_value(size); sc.set_digits(0)
        sc.set_value_pos(Gtk.PositionType.RIGHT); sc.set_hexpand(True)
        sc.connect("value-changed", lambda s: self._set_cursor(size=int(s.get_value())))
        c2.inner.pack_start(sc, False, False, 0)
        p.pack_start(c2, False, False, 0)
        return p

    @staticmethod
    def _draw_cursor(da, cr, sel):
        cx, cy = da.get_allocated_width() / 2, da.get_allocated_height() / 2
        pts = [(0, 0), (0, 14.5), (3.6, 11.2), (6.2, 17), (8.4, 16), (5.8, 10.4), (10.6, 10.4)]
        cr.save(); cr.translate(cx - 6, cy - 10); cr.scale(1.3, 1.3)
        cr.move_to(*pts[0])
        for q in pts[1:]:
            cr.line_to(*q)
        cr.close_path(); cr.set_source_rgba(*(accent.rgb(PINK) if sel else (0.12, 0.12, 0.2, 1))); cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, .9); cr.set_line_width(.9); cr.stroke(); cr.restore()
        return False

    def _set_cursor(self, theme=None, size=None):
        d = config.load().get("cursor", {})
        theme = theme or d.get("theme") or "default"
        size = size or int(d.get("size", 32))
        config.set("cursor", "theme", theme); config.set("cursor", "size", size)
        s = Gtk.Settings.get_default(); s.set_property("gtk-cursor-theme-name", theme); s.set_property("gtk-cursor-theme-size", size)
        import threading
        threading.Thread(target=desktopenv.apply_cursor, args=(theme, size), daemon=True).start()   # files, X resources, gsettings, D-Bus env

    def p_icons(self):
        p = self.page_box(); c = self.card("Icon theme")
        cur = Gtk.Settings.get_default().get_property("gtk-icon-theme-name")
        group = None
        for t in installed_icon_themes()[:14]:
            b = Gtk.RadioButton.new_with_label_from_widget(group, t) if group else Gtk.RadioButton(label=t)
            group = group or b
            b.set_active(t == cur)
            b.connect("toggled", lambda w, n=t: w.get_active() and (gtk_ini_set("gtk-icon-theme-name", n),
                                                                     Gtk.Settings.get_default().set_property("gtk-icon-theme-name", n)))
            c.inner.pack_start(b, False, False, 0)
        p.pack_start(c, False, False, 0)
        return p

    def p_fonts(self):
        p = self.page_box(); c = self.card("GTK applications")
        fb = Gtk.FontButton(); fb.set_font(Gtk.Settings.get_default().get_property("gtk-font-name") or "Inter 10")
        fb.connect("font-set", lambda b: gtk_ini_set("gtk-font-name", b.get_font()))
        c.inner.pack_start(self.row("Default font for other GTK apps", fb), False, False, 2)
        p.pack_start(c, False, False, 0)
        p.pack_start(self.model_page("Fonts"), False, False, 0)
        return p

    def p_anim(self):
        p = self.page_box(); c = self.card()
        on = Gtk.Settings.get_default().get_property("gtk-enable-animations")
        c.inner.pack_start(self.row("Enable animations in apps", self.switch(on, lambda v: gtk_ini_set("gtk-enable-animations", v))), False, False, 0)
        p.pack_start(c, False, False, 0)
        return p

    def p_transp(self):
        p = self.page_box(); c = self.card("Glass effects")
        u = config.load().get("appearance", {})
        c.inner.pack_start(self.row("Transparency (tinted glass surfaces)", self.switch(u.get("transparency", True), lambda v: config.set("appearance", "transparency", v))), False, False, 2)
        c.inner.pack_start(self.row("Blur behind surfaces", self.switch(u.get("blur", True), lambda v: config.set("appearance", "blur", v))), False, False, 2)
        p.pack_start(c, False, False, 0)
        return p

    # ---------------------------------------------------------------- Desktop
    def p_wall(self):
        p = self.page_box(); c = self.card("Wallpaper")
        fl = Gtk.FlowBox(); fl.set_max_children_per_line(3); fl.set_selection_mode(Gtk.SelectionMode.NONE)
        cur = self.th.wallpaper()
        files = sorted(glob.glob(os.path.join(appkit.ROOT, "wallpapers", "*.png")) + glob.glob(os.path.expanduser("~/Pictures/*.png")) +
                       glob.glob(os.path.expanduser("~/Pictures/*.jpg")))[:12]
        group = None
        for f in files:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(f, 168, 112, True)
            except GLib.Error:
                continue
            b = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
            group = group or b
            b.set_mode(False); b.get_style_context().add_class("tilebtn")
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); v.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            v.pack_start(label(os.path.basename(f), "muted", 0.5, width_chars=20), False, False, 0)
            b.add(v); b.set_active(os.path.abspath(f) == os.path.abspath(cur))
            b.connect("toggled", lambda w, fp=f: w.get_active() and config.set("wallpaper", "path", os.path.abspath(fp)))
            fl.add(b)
        c.inner.pack_start(fl, False, False, 0)
        pick = Gtk.Button(label="Choose picture…"); pick.get_style_context().add_class("clear"); pick.connect("clicked", self._pick_wall)
        c.inner.pack_start(pick, False, False, 0)
        p.pack_start(c, False, False, 0)
        p.pack_start(self.model_page("Wallpaper"), False, False, 0)
        return p

    def _pick_wall(self, *_):
        d = Gtk.FileChooserDialog(title="Choose wallpaper", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        appkit.style_stock_dialog(d)
        d.add_button("Cancel", Gtk.ResponseType.CANCEL); d.add_button("Use", Gtk.ResponseType.OK)
        f = Gtk.FileFilter(); f.set_name("Pictures"); f.add_mime_type("image/png"); f.add_mime_type("image/jpeg"); d.add_filter(f)
        if d.run() == Gtk.ResponseType.OK:
            config.set("wallpaper", "path", d.get_filename())
        d.destroy()

    def p_launcher(self):
        p = self.page_box(); c = self.card("Apps menu icon")
        c.inner.pack_start(iconpicker.IconPicker(model.get("launcher.button_icon"), lambda n: model.set("launcher.button_icon", n), self.th),
                           False, False, 0)
        p.pack_start(c, False, False, 0)
        p.pack_start(self.model_page("Launcher"), False, False, 0)
        return p

    def p_dock(self):
        p = self.page_box(); self.dock_card = self.card("Pinned apps"); p.pack_start(self.dock_card, False, False, 0)
        add = Gtk.Button(label="Add app…"); add.get_style_context().add_class("clear"); add.connect("clicked", self._add_fav)
        p.pack_start(add, False, False, 0)
        self._dock_refresh()
        p.pack_start(self.model_page("Dock"), False, False, 0)
        return p

    def _favs(self):
        conf = config.load("panel.toml").get("dock", {}).get("favorites")
        if conf is not None:
            return list(conf)
        return [a.get_id() for a in services.default_favorites(services.all_apps())]

    def _dock_refresh(self):
        for ch in self.dock_card.inner.get_children()[1:]:
            self.dock_card.inner.remove(ch)
        from gi.repository import Gio
        for fid in self._favs():
            app = Gio.DesktopAppInfo.new(fid if fid.endswith(".desktop") else fid + ".desktop")
            r = Gtk.Box(spacing=10)
            if app and app.get_icon():
                im = Gtk.Image.new_from_gicon(app.get_icon(), Gtk.IconSize.LARGE_TOOLBAR); r.pack_start(im, False, False, 0)
            r.pack_start(label(app.get_display_name() if app else fid), True, True, 0)
            rm = Gtk.Button(label="Remove"); rm.connect("clicked", lambda _b, f=fid: self._save_favs([x for x in self._favs() if x != f]))
            r.pack_end(rm, False, False, 0)
            self.dock_card.inner.pack_start(r, False, False, 2)
        self.dock_card.show_all()

    def _save_favs(self, ids):
        config.save({"dock": {"favorites": ids}}, "panel.toml")
        self._dock_refresh()

    def _add_fav(self, *_):
        d = Gtk.AppChooserDialog(transient_for=self, modal=True, content_type="application/octet-stream")
        d.get_widget().set_show_all(True)
        appkit.style_stock_dialog(d)
        if d.run() == Gtk.ResponseType.OK:
            app = d.get_app_info()
            if app and app.get_id() not in self._favs():
                self._save_favs(self._favs() + [app.get_id()])
        d.destroy()

    WIDGETS = [("clock", "Clock"), ("system", "System"), ("network", "Network"), ("bluetooth", "Bluetooth"),
               ("phone", "GlitterLink"), ("media", "Now playing"), ("quick", "Quick actions"), ("notifications", "Notifications")]

    def p_widgets(self):
        p = self.page_box(); c = self.card("Desktop widgets")
        enabled = set((config.load().get("widgets", {}).get("enabled", "") or "").split(","))
        for wid, title in self.WIDGETS:
            if wid == "phone" and not model.experimental_enabled():        # GlitterLink has no daemon yet (roadmap phase 10)
                continue
            def tog(v, w=wid):
                cur = set((config.load().get("widgets", {}).get("enabled", "") or "").split(",")) - {""}
                (cur.add if v else cur.discard)(w)
                config.set("widgets", "enabled", ",".join(sorted(cur)))
            c.inner.pack_start(self.row(title, self.switch(wid in enabled, tog)), False, False, 3)
        p.pack_start(c, False, False, 0)
        rb = Gtk.Button(label="Reset widget positions"); rb.get_style_context().add_class("clear")
        rb.connect("clicked", lambda *_: config.remove("widget_pos"))
        p.pack_start(rb, False, False, 0)
        return p

    # ---------------------------------------------------------------- Devices
    def p_audio(self):
        p = self.page_box()
        au = services.Audio()
        if not au.available:
            c = self.card("Sound")
            c.inner.pack_start(self.note("No audio control found. Install pipewire (wpctl) or pulseaudio-utils (pactl)."), False, False, 0)
            p.pack_start(c, False, False, 0)
            return p
        for kind, title, choose in (("sink", "Output", "Output device"), ("source", "Microphone", "Input device")):
            p.pack_start(self._audio_card(au, kind, title, choose), False, False, 0)
        return p

    def _audio_card(self, au, kind, title, choose):
        c = self.card(title)
        dev = ChoiceButton(light=True, theme=self.th)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1); sc.set_digits(0); sc.set_hexpand(True)
        sc.set_value_pos(Gtk.PositionType.RIGHT)
        mute = Gtk.Switch(); mute.set_valign(Gtk.Align.CENTER)
        st = {"busy": False, "t": None, "rows": None, "poll": None}

        def got(v, muted):
            st["busy"] = True                                   # showing the system's state, not the user changing it
            if v is not None and st["t"] is None:
                sc.set_value(v * 100)
            mute.set_active(muted)
            st["busy"] = False

        def listed(rows):
            st["busy"] = True
            if rows != st["rows"]:
                st["rows"] = rows
                dev.choices, dev.active = [], None
                for key, name, _default in rows:
                    dev.append(key, name)
                default = next((key for key, _n, d in rows if d), None)
                if default is not None:
                    dev.set_active_id(default)
                else:
                    dev.lab.set_text("Choose a device" if rows else "None found")
                for w in (dev, sc, mute):
                    w.set_sensitive(bool(rows))
            st["busy"] = False

        def refresh():
            au.devices(kind, listed)
            au.get(got, kind)
            return True

        def volume_changed(_s):
            if st["busy"]:
                return
            if st["t"]:
                GLib.source_remove(st["t"])
            st["t"] = GLib.timeout_add(120, lambda: (au.set(sc.get_value() / 100.0, kind), st.update(t=None), False)[2])

        def picked(_b):
            if not st["busy"]:
                st["rows"] = None
                au.set_default(dev.get_active_id(), refresh, kind)

        def start(*_):
            if st["poll"] is None:
                refresh(); st["poll"] = GLib.timeout_add_seconds(2, refresh)

        def stop(*_):
            if st["poll"] is not None:
                GLib.source_remove(st["poll"]); st["poll"] = None

        sc.connect("value-changed", volume_changed)
        mute.connect("notify::active", lambda *_: None if st["busy"] else au.set_mute(mute.get_active(), kind))
        dev.connect("changed", picked)
        c.connect("map", start); c.connect("unmap", stop); c.connect("destroy", stop)
        c.inner.pack_start(self.row(choose, dev), False, False, 3)
        vol = Gtk.Box(spacing=12); vol.pack_start(label("Volume"), False, False, 0); vol.pack_start(sc, True, True, 0)
        c.inner.pack_start(vol, False, False, 3)
        c.inner.pack_start(self.row("Mute", mute), False, False, 3)
        return c

    def p_display(self):
        """Resolution, refresh rate, rotation, position, primary display and on/off for every connected screen (xrandr).
        Changes are applied together with Apply; a countdown reverts them unless they are confirmed (a black screen must never stick)."""
        p = self.page_box()
        if not displays.available():
            c = self.card("Displays")
            c.inner.pack_start(self.note("Display settings need xrandr (package x11-xserver-utils, or xorg-xrandr on Arch)."), False, False, 0)
            p.pack_start(c, False, False, 0)
            return p
        st = {"outs": displays.query(), "orig": None, "work": None, "timer": None}
        st["orig"] = displays.layout_of(st["outs"])
        st["work"] = {k: dict(v) for k, v in st["orig"].items()}
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        p.pack_start(holder, False, False, 0)
        bar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        p.pack_start(bar_box, False, False, 0)
        msg = self.note("")
        msg.set_no_show_all(True)
        p.pack_start(msg, False, False, 0)

        def say(text):
            msg.set_text(text or ""); msg.set_visible(bool(text))

        def dirty():
            return st["work"] != st["orig"]

        class Preview(Gtk.DrawingArea):
            def __init__(self):
                super().__init__()
                self.set_size_request(-1, 150)

            def do_draw(self, cr):
                from .scheme import ink as _ink
                lay, outs = st["work"], {o.name: o for o in st["outs"]}
                on = [(n, s_) for n, s_ in lay.items() if s_.get("on")]
                W, H = self.get_allocated_width(), self.get_allocated_height()
                if not on:
                    return False
                rects = []
                for n, s_ in on:
                    w, h = displays._size(outs[n], s_["mode"], s_["rotation"])
                    rects.append((n, s_["x"], s_["y"], w, h))
                minx, miny = min(r[1] for r in rects), min(r[2] for r in rects)
                maxx, maxy = max(r[1] + r[3] for r in rects), max(r[2] + r[4] for r in rects)
                k = min((W - 24) / max(1.0, maxx - minx), (H - 24) / max(1.0, maxy - miny))
                ox, oy = (W - (maxx - minx) * k) / 2, (H - (maxy - miny) * k) / 2
                ink_ = _ink()
                for n, x, y, w, h in rects:
                    rx, ry, rw, rh = ox + (x - minx) * k + 1.5, oy + (y - miny) * k + 1.5, w * k - 3, h * k - 3
                    gfx.rrect(cr, rx, ry, rw, rh, 8)
                    cr.set_source_rgba(0.66, 0.55, 1.0, 0.30 if not lay[n].get("primary") else 0.55); cr.fill_preserve()
                    cr.set_source_rgba(*ink_[:3], 0.55); cr.set_line_width(1.2); cr.stroke()
                    gfx.text(cr, n + ("  ★" if lay[n].get("primary") else ""), rx + rw / 2, ry + rh / 2, 11, ink_, 600, "c")
                return False

        prev = Preview()

        def rebuild():
            for ch in holder.get_children():
                holder.remove(ch); ch.destroy()
            lay, outs = st["work"], st["outs"]
            if not outs:
                c = self.card("Displays")
                c.inner.pack_start(self.note("No connected displays were found."), False, False, 0)
                holder.pack_start(c, False, False, 0); holder.show_all(); return
            pc = self.card("Arrangement")
            pc.inner.pack_start(prev, False, False, 0)
            pc.inner.pack_start(self.note("Pick a position for each screen below. The star marks the main display (panel, dock and new windows go there)."),
                                False, False, 0)
            holder.pack_start(pc, False, False, 0)
            for o in outs:
                s_ = lay[o.name]
                c = self.card("%s%s" % (o.name, ("  ·  " + o.model) if o.model else ""))
                if len(outs) > 1:
                    c.inner.pack_start(self.row("Use this display", self.switch(bool(s_["on"]), lambda v, n=o.name: toggle(n, v))), False, False, 2)
                if s_["on"]:
                    res = ChoiceButton(light=True, theme=self.th)
                    for m in o.modes:
                        res.append(m.key, m.label() + ("  (recommended)" if m.preferred is not None else ""))
                    res.set_active_id(s_["mode"] or "")
                    res.connect("changed", lambda w, n=o.name: set_mode(n, w.get_active_id()))
                    c.inner.pack_start(self.row("Resolution", res), False, False, 2)
                    cm = o.mode(s_["mode"])
                    if cm and len(cm.rates) > 1:
                        rt = ChoiceButton(light=True, theme=self.th)
                        for r in cm.rates:
                            rt.append("%g" % r, "%g Hz" % round(r, 2))
                        rt.set_active_id("%g" % (s_["rate"] or cm.rates[0]))
                        rt.connect("changed", lambda w, n=o.name: set_rate(n, float(w.get_active_id())))
                        c.inner.pack_start(self.row("Refresh rate", rt), False, False, 2)
                    rot = ChoiceButton(light=True, theme=self.th)
                    for k_, lab in displays.ROTATIONS:
                        rot.append(k_, lab)
                    rot.set_active_id(s_["rotation"])
                    rot.connect("changed", lambda w, n=o.name: set_rot(n, w.get_active_id()))
                    c.inner.pack_start(self.row("Orientation", rot), False, False, 2)
                    others = [x for x in outs if x.name != o.name and lay[x.name]["on"]]
                    if others:
                        pos = ChoiceButton(light=True, theme=self.th)
                        for x in others:
                            for k_, lab in displays.POSITIONS:
                                pos.append("%s|%s" % (k_, x.name), "%s %s" % (lab, x.name))
                        pos.append("keep", "Keep current position")
                        pos.set_active_id("keep")
                        pos.connect("changed", lambda w, n=o.name: set_pos(n, w.get_active_id()))
                        c.inner.pack_start(self.row("Position", pos), False, False, 2)
                    if len(outs) > 1:
                        mb = Gtk.Button(label="Main display" if s_.get("primary") else "Make main display")
                        mb.get_style_context().add_class("clear"); mb.set_sensitive(not s_.get("primary"))
                        mb.connect("clicked", lambda *_, n=o.name: make_primary(n))
                        c.inner.pack_start(self.row("Main display", mb), False, False, 2)
                holder.pack_start(c, False, False, 0)
            holder.show_all()
            refresh_bar()

        def toggle(n, v):
            if not v and sum(1 for s_ in st["work"].values() if s_["on"]) <= 1:
                say("At least one display must stay on."); GLib.idle_add(rebuild); return
            o = next(x for x in st["outs"] if x.name == n)
            s_ = st["work"][n]
            s_["on"] = bool(v)
            if v and not s_["mode"]:
                m, r = o.preferred()
                s_["mode"], s_["rate"] = (m.key, r) if m else (None, None)
            if not v and s_.get("primary"):
                displays.set_primary(st["work"], next(k for k, x in st["work"].items() if x["on"]))
            if v:                                                   # a screen that was off goes to the right of the others
                right = max((st["work"][k]["x"] + displays._size(next(x for x in st["outs"] if x.name == k), st["work"][k]["mode"], st["work"][k]["rotation"])[0]
                             for k in st["work"] if k != n and st["work"][k]["on"]), default=0)
                s_["x"], s_["y"] = right, 0
            GLib.idle_add(rebuild)

        def set_mode(n, key):
            o = next(x for x in st["outs"] if x.name == n)
            m = o.mode(key)
            if m is None or st["work"][n]["mode"] == key:
                return
            st["work"][n]["mode"] = key
            st["work"][n]["rate"] = m.rates[0]
            reflow(n)

        def set_rate(n, r):
            st["work"][n]["rate"] = r
            refresh_bar()

        def set_rot(n, rot):
            if st["work"][n]["rotation"] != rot:
                st["work"][n]["rotation"] = rot
                reflow(n)

        def reflow(n):
            """A size change moves the neighbours: keep each screen's side, re-pack so nothing overlaps and nothing leaves a gap."""
            lay, outs = st["work"], {o.name: o for o in st["outs"]}
            order = sorted([k for k, s_ in lay.items() if s_["on"]], key=lambda k: (lay[k]["x"], lay[k]["y"]))
            x = 0
            for k in order:
                w, h = displays._size(outs[k], lay[k]["mode"], lay[k]["rotation"])
                lay[k]["x"] = x
                x += w
            for k in order:
                lay[k]["y"] = 0
            GLib.idle_add(rebuild)

        def set_pos(n, val):
            if val == "keep":
                return
            rel, other = val.split("|", 1)
            displays.place(st["work"], st["outs"], n, rel, other)
            GLib.idle_add(rebuild)

        def make_primary(n):
            displays.set_primary(st["work"], n)
            GLib.idle_add(rebuild)

        # ---- Apply / Reset, with a revert countdown
        btn_row = Gtk.Box(spacing=8)
        apply_b = Gtk.Button(label="Apply"); apply_b.get_style_context().add_class("pill"); apply_b.get_style_context().add_class("active")
        reset_b = Gtk.Button(label="Reset"); reset_b.get_style_context().add_class("pill")
        btn_row.pack_end(apply_b, False, False, 0); btn_row.pack_end(reset_b, False, False, 0)
        bar_box.pack_start(btn_row, False, False, 0)
        confirm = Gtk.Box(spacing=10); confirm.set_no_show_all(True)
        c_lab = label("", "title", ellipsize=False)
        keep_b = Gtk.Button(label="Keep changes"); keep_b.get_style_context().add_class("pill"); keep_b.get_style_context().add_class("active")
        undo_b = Gtk.Button(label="Revert"); undo_b.get_style_context().add_class("pill")
        confirm.pack_start(c_lab, True, True, 0); confirm.pack_end(keep_b, False, False, 0); confirm.pack_end(undo_b, False, False, 0)
        bar_box.pack_start(confirm, False, False, 0)

        def refresh_bar():
            counting = st["timer"] is not None
            btn_row.set_visible(not counting)
            apply_b.set_sensitive(dirty()); reset_b.set_sensitive(dirty())
            confirm.set_visible(counting)

        def stop_timer():
            if st["timer"] is not None:
                GLib.source_remove(st["timer"]); st["timer"] = None

        def revert(*_):
            stop_timer()
            ok, m = displays.apply_layout(st["orig"])
            st["work"] = {k: dict(v) for k, v in st["orig"].items()}
            say("" if ok else "Could not restore the previous layout: " + m)
            rebuild()

        def keep(*_):
            stop_timer()
            st["outs"] = displays.query()
            st["orig"] = displays.layout_of(st["outs"])
            st["work"] = {k: dict(v) for k, v in st["orig"].items()}
            displays.save(st["orig"])
            say("Display settings saved. They are restored every time you log in.")
            rebuild()

        def apply_(*_):
            say("")
            ok, m = displays.apply_layout(st["work"])
            if not ok:
                say("Could not apply: " + (m or "xrandr failed") + ". Nothing was saved.")
                revert(); return
            left = {"n": 15}
            c_lab.set_text("Keep these display settings?  Reverting in 15 s")

            def tick():
                left["n"] -= 1
                if left["n"] <= 0:
                    st["timer"] = None
                    revert(); return False
                c_lab.set_text("Keep these display settings?  Reverting in %d s" % left["n"])
                return True
            st["timer"] = GLib.timeout_add_seconds(1, tick)
            refresh_bar()

        apply_b.connect("clicked", apply_); reset_b.connect("clicked", lambda *_: (st.update(work={k: dict(v) for k, v in st["orig"].items()}), rebuild()))
        keep_b.connect("clicked", keep); undo_b.connect("clicked", revert)
        p.connect("destroy", lambda *_: stop_timer())

        # ---- the rest of what "display options" means day to day
        c2 = self.card(tr("Colour and comfort"))
        tool = "gammastep" if services.have("gammastep") else ("redshift" if services.have("redshift") else None)
        if tool:
            row = Gtk.Box(spacing=8)
            for lab, temp in (("Warm (3500 K)", 3500), ("Warmer (2700 K)", 2700)):
                b = Gtk.Button(label=lab); b.get_style_context().add_class("clear")
                b.connect("clicked", lambda _b, t=temp: services.fire([tool, "-O", str(t)])); row.pack_start(b, False, False, 0)
            off = Gtk.Button(label="Night light off"); off.get_style_context().add_class("clear")
            off.connect("clicked", lambda *_: services.fire([tool, "-x"])); row.pack_start(off, False, False, 0)
            c2.inner.pack_start(label("Night light", "h2"), False, False, 2); c2.inner.pack_start(row, False, False, 0)
        else:
            c2.inner.pack_start(self.note("Night light needs gammastep or redshift."), False, False, 0)
        bl = services.Backlight()
        if bl.available:
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 1); sc.set_value((bl.get() or 0.5) * 100); sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.connect("value-changed", lambda w: bl.set(w.get_value() / 100.0))
            c2.inner.pack_start(label("Screen brightness", "h2"), False, False, 4); c2.inner.pack_start(sc, False, False, 0)
        p.pack_start(c2, False, False, 0)
        rebuild()
        return p

    # ---------------------------------------------- network / bluetooth / power
    def p_network(self):
        return netpages.NetworkPage(self)

    def p_bluetooth(self):
        return netpages.BluetoothPage(self)

    def p_power(self):
        p = self.page_box(); c = self.card("Power")
        b = services.battery_info()
        c.inner.pack_start(self.row("Battery", label(("%d%% - %s" % (b["percent"], services.battery_text(b))) if b else "No battery", "muted")), False, False, 2)
        if services.have("powerprofilesctl"):
            row = Gtk.Box(spacing=8, homogeneous=True)
            for prof, lab in (("power-saver", "Power saver"), ("balanced", "Balanced"), ("performance", "Performance")):
                bt = Gtk.Button(label=lab); bt.get_style_context().add_class("clear")
                bt.connect("clicked", lambda _b, p_=prof: services.fire(["powerprofilesctl", "set", p_])); row.pack_start(bt, True, True, 0)
            c.inner.pack_start(label("Power profile", "h2"), False, False, 4); c.inner.pack_start(row, False, False, 0)
        else:
            c.inner.pack_start(self.note("Power profiles are not available."), False, False, 4)
        bl = services.Backlight()
        if bl.available:
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 1); sc.set_value((bl.get() or 0.5) * 100); sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.connect("value-changed", lambda w: bl.set(w.get_value() / 100.0))
            c.inner.pack_start(label("Screen brightness", "h2"), False, False, 4); c.inner.pack_start(sc, False, False, 0)
        p.pack_start(c, False, False, 0)
        return p

    # ----------------------------------------------------------------- System
    def p_about(self):
        return aboutpage.build(self)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    appkit.run(Settings(argv[0] if argv else None))
