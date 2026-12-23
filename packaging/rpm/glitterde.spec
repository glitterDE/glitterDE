# glitterDE RPM (Fedora / RHEL-family / openSUSE-style names).  Build:  packaging/rpm/build.sh
%global debug_package %{nil}
%global _build_id_links none

Name:           glitterde
Version:        %{?pkgversion}%{!?pkgversion:0.16.0}
Release:        1%{?dist}
Summary:        A customisable but pretty desktop environment :3
License:        GPL-3.0-only
URL:            https://glitterde.github.io
Source0:        glitterde-%{version}.tar.gz

BuildRequires:  gcc
BuildRequires:  make
BuildRequires:  pkgconfig(x11)
BuildRequires:  pkgconfig(xcomposite)
BuildRequires:  pkgconfig(xdamage)
BuildRequires:  pkgconfig(xfixes)
BuildRequires:  pkgconfig(xext)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(x11-xcb)
BuildRequires:  pkgconfig(xcb)
BuildRequires:  pkgconfig(xcb-present)
BuildRequires:  autoconf
BuildRequires:  automake
BuildRequires:  libtool
BuildRequires:  intltool
BuildRequires:  gettext
BuildRequires:  pkgconfig(gtk+-3.0)

Requires:       python3 >= 3.9
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       python3-xlib
Requires:       setxkbmap
Requires:       python3-pillow
Requires:       gtk3
Requires:       libwnck3
Requires:       vte291
Requires:       gdk-pixbuf2
Requires:       pango
Requires:       cairo
Requires:       libX11
Requires:       libxcb
Requires:       librsvg2
Requires:       libXcomposite
Requires:       libXdamage
Requires:       libXfixes
Requires:       libXext
Requires:       dbus-daemon
Requires:       xdg-utils
Recommends:     NetworkManager
Recommends:     iw
Recommends:     bluez
Recommends:     wireplumber
Recommends:     brightnessctl
Recommends:     power-profiles-daemon
Recommends:     rsms-inter-fonts
Recommends:     jetbrains-mono-fonts
Recommends:     google-noto-color-emoji-fonts
Recommends:     libnotify
Recommends:     gvfs
Suggests:       polkit-gnome
Suggests:       gammastep

%description
A customisable but pretty desktop environment :3

%prep
%autosetup -n glitterde-%{version}

%build
make %{?_smp_mflags}

%install
make install DESTDIR=%{buildroot} PREFIX=%{_prefix} LIBDIR=%{_prefix}/lib/glitterde

%post
/usr/bin/gtk-update-icon-cache -q -f %{_datadir}/icons/hicolor &>/dev/null || :
/usr/bin/update-desktop-database -q %{_datadir}/applications &>/dev/null || :

%files
%{_prefix}/lib/glitterde
%{_bindir}/glitterde-session
%{_bindir}/glitterde-screenshot
%{_bindir}/glitterde-shell
%{_bindir}/glitterde-welcome
%{_bindir}/glitterde-autostart
%{_bindir}/glitterde-mediakey
%{_bindir}/glitter-wm
%{_bindir}/glitter-comp
%{_bindir}/sparkfiles
%{_bindir}/sparksettings
%{_bindir}/sparkterm
%{_bindir}/sparkcode
%{_bindir}/sparkmonitor
%{_datadir}/applications/glitterde-*.desktop
%{_datadir}/applications/glitterde-mimeapps.list
%{_datadir}/xsessions/glitterde.desktop
%{_datadir}/icons/hicolor/*/apps/glitterde-*
%{_datadir}/icons/glitterde
%{_datadir}/icons/glitterde-glass
%{_datadir}/doc/glitterde

%changelog
* Wed Dec 23 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.16.0-1
- Reorganised Settings sidebar to be clearer
- Added a section in the Sound page that manages microphones
- Keyboard layouts can now be managed in Settings
- Panel flyouts now stay the same distance from the panel all the time
- Fixed desktop widget shadows being left behind when a card changes size
- Support to resize list icons in SparkFiles
- Currently playing length no longer overflows when song is on repeat
- Added indicator to show Wi-Fi generation in panel
- Buttons in panel now have a small gap at the top and bottom
- Added a button to quickly center a window on the screen
- Added ability to change glitterDE's display language
- Main menu now has the same gap on all edges
- Unfunctional GlitterLink widget has been hidden
- Windows now open in their last known position
- Added a "Close Folder" button to SparkCode
- Media control buttons on keyboards now work
- Selected accent colour is now used throughout glitterDE
- Right panel content in Settings is now at a fixed width
- Fix top padding inside all panel flyouts
- Added a toast to show current volume on when controlled by keyboard
- Trying to screenshot on second monitor now captures from the correct display
- Added icon selection for workspace indicators
- Dragging a file onto a folder now moves it
- Stopped panel flyouts from moving down on expansion
- Fixed Wi-Fi flyout not expanding on details selection
- Category list in main menu now has more spacing
* Thu Nov 5 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.15.1-1
- Add SparkMonitor
* Thu Nov 5 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.15.0-1
- Allow dragging several selected files at once in SparkFiles
- Dropping files into the folder they are already in no longer copies them
- AppIndicator / StatusNotifierItem icons are now shown
- Redesigned clock and battery flyouts
- Add charging indicator on the panel's battery icon
- Added option to show seconds on the panel clock
- Rebuilt cards shown on panel icon hover
- Cursor theme/size published to all apps running in glitterDE
- Fix transparency not turning off
- Make transparency more consistent across all flyouts
- Add support for panel and dock right click menus
- Added basic handling for media control keys
- Added "Displays" tab in SparkSettings
- Show VPN connections in separate panel flyout
- Switch to using a traditional menubar in SparkCode
- Show multiple indicators if more than one app window is open
- Enable pinning folders to SparkFiles' sidebar
* Sun Nov 1 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.14.1-1
- Add SparkCode
* Sun Nov 1 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.14.0-1
- Show progress window during file operations
- Redesign Wi-Fi and Bluetooth settings pages
- General bug fixes
* Wed Oct 28 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.13.2-1
- Fix multiple bugs with experience and theming
* Tue Oct 27 2026 rubythecutie <228643222+rubythecutie@users.noreply.github.com> - 0.13.1-1
- Share source publicly for the first time
