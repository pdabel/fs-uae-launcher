. ./PACKAGE.FS
. fsbuild/system.sh

make

BUILDDIR=fsbuild/_build

# Remove files from Qt that we don't want to bundle (before pyinstaller
# pulls in their dependencies).
python3 fsbuild/fix-qt.py

rm -Rf $BUILDDIR/pyinstaller
# The modern and retro themes load their arrow and check icons from beside
# fsui/qt (Path(__file__).parent / "res"), so bundle them there.
# PyInstaller resolves relative data paths from --specpath, hence $PWD.
THEME_ICONS="$PWD/fsui/qt/res:fsui/qt/res"
if [ "$SYSTEM_OS" = "Windows" ]; then
pyinstaller \
	--specpath pyinstaller \
	--add-data "$THEME_ICONS" \
	--distpath $BUILDDIR/pyinstaller \
	--log-level DEBUG \
	--windowed \
	$PACKAGE_NAME
BINDIR=fsbuild/_build/pyinstaller/$PACKAGE_NAME
elif [ "$SYSTEM_OS" = "macOS" ]; then
pyinstaller \
	--specpath pyinstaller \
	--add-data "$THEME_ICONS" \
	--distpath $BUILDDIR/pyinstaller \
	--log-level DEBUG \
	--windowed \
	--osx-bundle-identifier no.fengestad.fs-uae-launcher \
	$PACKAGE_NAME
BINDIR=fsbuild/_build/pyinstaller/$PACKAGE_NAME.app/Contents/MacOS
else
pyinstaller \
	--specpath pyinstaller \
	--add-data "$THEME_ICONS" \
	--distpath $BUILDDIR/pyinstaller \
	--log-level DEBUG \
	$PACKAGE_NAME
BINDIR=fsbuild/_build/pyinstaller/$PACKAGE_NAME
# Fontconfig in particular can crash the application because it conflicts
# with system font cache or config files. For now, assume these library are
# always present and use the system ones. PyInstaller puts libraries in
# _internal, next to the executable.
for LIB in libfreetype.so.6 libfontconfig.so.1; do
	echo "rm $BINDIR/_internal/$LIB"
	rm -f $BINDIR/_internal/$LIB
done
fi

# These used to break macOS notarization, and the launcher doesn't need them,
# so remove them on all platforms. fix-qt.py has removed them from Qt before pyinstaller ran; this
# catches any that got in anyway. PyInstaller puts PySide6 in _internal on
# Linux, and in Contents/Frameworks and Contents/Resources in a macOS app.
for QTDIR in $BINDIR/_internal/PySide6/Qt \
	$BINDIR/../Frameworks/PySide6/Qt $BINDIR/../Resources/PySide6/Qt; do
	rm -Rf $QTDIR/translations
	rm -Rf $QTDIR/qml
done

# FS-UAE Netplay Server (Go), built into the same directory as the launcher
# executable. In a frozen build fsboot.executable_dir() resolves to exactly
# this directory, so PluginExecutableFinder's side-by-side branch finds the
# binary without a second plugin archive to version and release. bundle.sh
# copies this directory (or, on macOS, the .app containing it) into the
# plugin, so nothing downstream needs to know about it. On macOS,
# fsbuild/sign runs codesign --deep over the bundle, which covers it too.
# See "Locating the binary" in docs/netplay-go-server-design.md.
if ! command -v go > /dev/null 2>&1; then
	echo "ERROR: the Go toolchain is required to build the netplay server" >&2
	echo "       (fsnp-server). Install Go, or see the Distribution note in" >&2
	echo "       docs/netplay-go-server-design.md." >&2
	exit 1
fi
echo "Building fsnp-server using `go version`"
# go build has to run inside the module, so the -o path must be absolute.
# $BINDIR is relative in this script, but do not assume it.
case "$BINDIR" in
	/*) FSNP_SERVER_OUT="$BINDIR/fsnp-server$SYSTEM_EXE" ;;
	*)  FSNP_SERVER_OUT="`pwd`/$BINDIR/fsnp-server$SYSTEM_EXE" ;;
esac
(cd fsnp-server && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" \
	-o "$FSNP_SERVER_OUT" ./cmd/fsnp-server)
echo "Built $FSNP_SERVER_OUT"
