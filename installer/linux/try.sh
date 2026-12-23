#!/bin/sh
# Installs the package on a bare system and starts the app there, on a screen that isn't shown.
set -e
if command -v apt-get >/dev/null; then
    apt-get update -q
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends /gestura/dist/*.deb
    # Only now: what the app needs has to come with it. xvfb brings the screen, and Mesa the drawing.
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends xvfb xauth libgl1-mesa-dri
    test -f /usr/share/applications/gestura.desktop
    app=gestura
elif command -v pacman >/dev/null; then  # the archive. A desktop has these; a container doesn't.
    pacman -Syu --noconfirm --needed tar gzip xorg-server-xvfb xorg-xauth mesa libglvnd libxtst libxrandr libxi \
        libxrender wayland fontconfig freetype2 dbus glib2 >/dev/null
    tar -xzf /gestura/dist/*.tar.gz -C /opt
    app=/opt/Gestura/Gestura
else
    dnf install -y -q tar gzip xorg-x11-server-Xvfb xauth mesa-dri-drivers mesa-libEGL mesa-libGL mesa-libgbm \
        mesa-libGLES libXtst libXrandr libXi libXrender libX11-xcb libwayland-cursor libwayland-egl fontconfig freetype \
        dbus-libs glib2
    tar -xzf /gestura/dist/*.tar.gz -C /opt
    app=/opt/Gestura/Gestura
fi
xvfb-run -a -s "-screen 0 1600x900x24" "$app" --self-test /tmp/pictures || true
cat /tmp/pictures/steps.txt /tmp/pictures/result.txt
grep -qx ok /tmp/pictures/result.txt
if command -v dpkg >/dev/null; then
    apt-get remove -y -q gestura
    test ! -e /opt/gestura
fi
