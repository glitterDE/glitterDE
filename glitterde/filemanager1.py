"""org.freedesktop.FileManager1 handler"""
import os
import subprocess
import sys

from gi.repository import Gio, GLib

NAME = "org.freedesktop.FileManager1"
PATH = "/org/freedesktop/FileManager1"
SPARKFILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "sparkfiles")
XML = """<node><interface name="org.freedesktop.FileManager1">
  <method name="ShowFolders"><arg type="as" direction="in"/><arg type="s" direction="in"/></method>
  <method name="ShowItems"><arg type="as" direction="in"/><arg type="s" direction="in"/></method>
  <method name="ShowItemProperties"><arg type="as" direction="in"/><arg type="s" direction="in"/></method>
</interface></node>"""


def commands(method, uris):
    if method == "ShowFolders":
        return [[SPARKFILES, u] for u in uris]
    groups = {}
    for u in uris:
        parent = Gio.File.new_for_uri(u).get_parent()
        groups.setdefault(parent.get_uri() if parent else u, []).append(u)
    flag = "--properties" if method == "ShowItemProperties" else "--select"
    return [[SPARKFILES, flag] + g for g in groups.values()]


def _call(conn, sender, path, iface, method, params, invocation):
    try:
        for cmd in commands(method, params.unpack()[0]):
            subprocess.Popen(cmd, start_new_session=True)
    except OSError as e:
        invocation.return_dbus_error(NAME + ".Error", str(e))
        return
    invocation.return_value(None)


def main():
    loop = GLib.MainLoop()
    info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]

    def lost(conn, name):
        if conn is None or conn.is_closed():
            loop.quit()

    Gio.bus_own_name(Gio.BusType.SESSION, NAME,
                     Gio.BusNameOwnerFlags.REPLACE | Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT,
                     lambda conn, name: conn.register_object(PATH, info, _call, None, None), None, lost)
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
