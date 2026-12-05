import logging
import weakref
from launcher.launcher_settings import LauncherSettings

logger = logging.getLogger(__name__)


class SettingsBehavior:
    def __init__(self, parent, names):
        parent.__settings_enable_behavior = self
        self._parent = weakref.ref(parent)
        self._names = set(names)
        LauncherSettings.add_listener(self)
        try:
            parent.destroyed.connect(self.on_parent_destroyed)
        except AttributeError:
            logger.warning(
                f"SettingsBehavior on {type(parent).__name__} without "
                "remove_listener implementation"
            )
        for name in names:
            # Broadcast initial value
            self.on_setting(name, LauncherSettings.get(name))

    def on_parent_destroyed(self):
        LauncherSettings.remove_listener(self)

    def on_setting(self, key, value):
        if key in self._names:
            widget = self._parent()
            try:
                func = getattr(widget, f"on_{key}_setting")
            except AttributeError:
                func = getattr(widget, "on_settings")
                func(key, value)
            else:
                func(value)
