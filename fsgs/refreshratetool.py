import logging
import re
import subprocess

from fsbc.system import windows, macosx

logger = logging.getLogger(__name__)

if windows:
    # noinspection PyUnresolvedReferences
    try:
        import win32api
    except ImportError:
        win32api = None
    # noinspection PyUnresolvedReferences
    try:
        import win32con
    except ImportError:
        win32con = None
elif macosx:
    # noinspection PyUnresolvedReferences
    try:
        import Quartz
    except ImportError:
        Quartz = None


class RefreshRateTool(object):
    def __init__(self, game_platform=None, game_refresh=None):
        self.game_platform = game_platform
        self.game_refresh = game_refresh

    def get_current_mode(self):
        refresh = 0
        width = 640
        height = 480
        bpp = 0
        flags = 0

        if windows:
            if win32api:
                settings = win32api.EnumDisplaySettings(
                    None, win32con.ENUM_CURRENT_SETTINGS
                )
                refresh = float(settings.DisplayFrequency)
                width = int(settings.PelsWidth)
                height = int(settings.PelsHeight)
                bpp = int(settings.BitsPerPel)
                flags = int(settings.DisplayFlags)
        elif macosx:
            if Quartz:
                main_display = Quartz.CGMainDisplayID()
                current_display = Quartz.CGDisplayPrimaryDisplay(main_display)
                current_mode = Quartz.CGDisplayCopyDisplayMode(current_display)
                width = Quartz.CGDisplayModeGetWidth(current_mode)
                height = Quartz.CGDisplayModeGetHeight(current_mode)
                refresh = Quartz.CGDisplayModeGetRefreshRate(current_mode)
                if not refresh:
                    logger.warning(
                        "Returned refresh rate was 0, assuming 60 Hz"
                    )
                    refresh = 60
                flags = 0
                bpp = None
        else:
            return self._get_current_mode_x()

        return {
            "width": width,
            "height": height,
            "refresh": refresh,
            "bpp": bpp,
            "flags": flags,
        }

    def _get_current_mode_x(self, modes=[]):
        modes[:] = []
        mode = {"width": 0, "height": 0, "refresh": 0.0, "bpp": 0, "flags": 0}
        args = ["/usr/bin/env", "xrandr", "-q"]
        p = subprocess.Popen(args, stdout=subprocess.PIPE)
        for line in p.stdout:
            line = line.decode("ISO-8859-1")
            if not line.startswith(" "):
                continue
            line = line.strip()
            line = line.replace("+", "")
            # collapse multiple spaces
            line = re.sub(" +", " ", line).strip()
            parts = line.split(" ")
            resolution = parts[0]
            rates = parts[1:]
            width, height = resolution.split("x")
            width = int(width)
            height = int(height)
            logger.debug("Rates: %s", rates)
            for rate in rates:
                if rate[-1] == "*":
                    refresh = float(rate[:-1])
                    mode["width"] = width
                    mode["height"] = height
                    mode["refresh"] = refresh
                    modes.append(
                        {
                            "width": width,
                            "height": height,
                            "refresh": float(rate[:-1]),
                            "bpp": 0,
                            "flags": 0,
                        }
                    )
                else:
                    modes.append(
                        {
                            "width": width,
                            "height": height,
                            "refresh": float(rate),
                            "bpp": 0,
                            "flags": 0,
                        }
                    )
        return mode

    def screens_xrandr(self):
        try:
            return self._screens_xrandr()
        except Exception:
            logger.exception("Could not read screens from xrandr")
            return {}

    @staticmethod
    def _screens_xrandr():
        screens = {}
        screen = {"modes": []}
        args = ["/usr/bin/env", "xrandr", "-q"]
        p = subprocess.Popen(args, stdout=subprocess.PIPE)
        data = p.stdout.read().decode("ISO-8859-1")
        for line in data.split("\n"):
            last_refresh_rate = 0.0
            if line.startswith(" "):
                line = line.replace("*", " * ")
                line = line.replace("+", " + ")
                line = re.sub(" +", " ", line).strip()
                parts = line.split(" ")
                # May not always have a resolution here, could be
                # a named mode instead
                for part in parts[1:]:
                    if part == "*":
                        screen["refresh_rate"] = last_refresh_rate
                    elif part == "+":
                        pass
                    else:
                        last_refresh_rate = float(part)
                        pass
            else:
                line = re.sub(" +", " ", line).strip()
                parts = line.split(" ")
                for part in parts:
                    if "x" not in part or "+" not in part:
                        continue
                    geom = part.replace("x", " ").replace("+", " ")
                    logger.debug("Geometry: %s", geom)
                    w, h, x, y = geom.split(" ")
                    w = int(w)
                    h = int(h)
                    x = int(x)
                    y = int(y)
                    screen = {
                        "x": x,
                        "y": x,
                        "width": x,
                        "height": x,
                        "modes": [],
                        "refresh_rate": 0.0,
                    }
                    screens[(x, y, w, h)] = screen
        logger.debug("Screens: %s", screens)
        return screens


# noinspection SpellCheckingInspection
XRANDR_TEST_DATA = """\
Screen 0: minimum 8 x 8, current 1920 x 1080, maximum 32767 x 32767
DP1 disconnected (normal left inverted right x axis y axis)
DP2 disconnected (normal left inverted right x axis y axis)
DP3 disconnected (normal left inverted right x axis y axis)
HDMI1 connected primary 1920x1080+0+0 (normal left inverted right x \
axis y axis)\\ 531mm x 298mm
   1920x1080     60.00*+
   Amiga         50.02
   1680x1050     59.88
   1600x900      60.00
   1280x1024     75.02    60.02
   1280x800      59.91
   1152x864      75.00
   1280x720      60.00
   1024x768      75.08    60.00
   832x624       74.55
   800x600       75.00    60.32
   640x480       75.00    60.00
   720x400       70.08
HDMI2 disconnected (normal left inverted right x axis y axis)
HDMI3 disconnected (normal left inverted right x axis y axis)
VGA1 connected (normal left inverted right x axis y axis)
   1680x1050     59.95 +
   AmigaVGA      49.97
   1600x1000     60.01
   1280x1024     75.02
   1440x900      59.89
   1280x960      60.00
   1152x864      75.00
   1152x720      59.97
   1024x768      75.08    60.00
   832x624       74.55
   800x600       75.00    60.32
   640x480       75.00    60.00
   720x400       70.08
VIRTUAL1 disconnected (normal left inverted right x axis y axis)
"""
