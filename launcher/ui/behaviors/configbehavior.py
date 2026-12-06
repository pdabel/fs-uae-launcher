import logging
import weakref
from launcher.launcher_config import LauncherConfig

logger = logging.getLogger(__name__)


class ConfigBehavior:
    def __init__(self, parent, names):
        parent.__config_enable_behavior = self
        self._parent = weakref.ref(parent)
        self._names = set(names)
        LauncherConfig.add_listener(self)
        try:
            parent.destroyed.connect(self.on_parent_destroyed)
        except AttributeError:
            logger.warning(
                f"ConfigBehavior on {type(parent).__name__} without "
                "remove_listener implementation"
            )
        for name in names:
            # Broadcast initial value
            self.on_config(name, LauncherConfig.get(name))

    def on_parent_destroyed(self):
        LauncherConfig.remove_listener(self)

    def on_config(self, key, value):
        if key in self._names:
            widget = self._parent()
            func = getattr(widget, f"on_{key}_config")
            func(value)
