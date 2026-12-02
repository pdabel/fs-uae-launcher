from os import path
import logging
import platform

from fsbc.system import System
import fsboot

logger = logging.getLogger(__name__)

X86_MACHINES = ["x86", "i386", "i486", "i586", "i686"]
X86_64_MACHINES = ["x86_64", "x86-64", "amd64"]
X86_ANY_MACHINES = X86_MACHINES + X86_64_MACHINES
ARM64_MACHINES: list[str] = ["arm64", "aarch64"]

# Mapping between executable name and plugin
known_executables = {
    "dosbox": "DOSBox",
    "dosbox-staging": "DOSBox-Staging",
    "fs-fuse": "FS-Fuse",
    "fs-uae": "FS-UAE",
    "fs-uae-device-helper": "FS-UAE",
    "fsnp-server": "FS-UAE-Netplay-Server",
    "fuse": "Fuse",
    "hatari": "Hatari",
    "mame": "MAME",
    "mednafen": "Mednafen",
    "x64sc": "Vice",
}


class PluginExecutableFinder:
    def find_executable(self, name: str):
        logger.debug("Find executable: %s", name)
        exe_file = find_executable(name)
        if exe_file:
            exe_file = path.normpath(exe_file)
            logger.debug("-> %s", exe_file)
            return exe_file
        logger.debug("-> None")
        return None


def find_executable(name: str):
    if fsboot.development():
        exe_file = find_executable_in_development_project_dir(name)
        if exe_file:
            return exe_file
    exe_file = find_executable_in_plugins_dir(name)
    if exe_file:
        return exe_file
    if System.macos and fsboot.is_frozen():
        exe_file = find_executable_in_side_by_side_app_bundle(name)
        if exe_file:
            return exe_file
    exe_file = find_executable_side_by_side(name)
    if exe_file:
        return exe_file
    exe_file = find_executable_in_side_by_side_plugin(name)
    if exe_file:
        return exe_file
    return None


def find_executable_in_development_project_dir(name: str):
    logger.debug("- Find executable in development project dir")
    plugin_name = known_executables.get(name)
    if plugin_name is None:
        return None
    project_dir_name = plugin_name.lower()
    exe_dir = fsboot.executable_dir()
    if exe_dir.endswith("-private"):
        exe_file = path.join(
            exe_dir,
            "..",
            f"{project_dir_name}-private",
            get_exe_name(name),
        )
        if check_executable(exe_file):
            return exe_file
    exe_file = path.join(exe_dir, "..", project_dir_name, get_exe_name(name))
    if check_executable(exe_file):
        return exe_file
    return None


def find_executable_in_plugins_dir(name: str):
    logger.debug("- Find executable in plugins dir")
    plugin_name = known_executables.get(name)
    if plugin_name is None:
        return None
    base_dir = fsboot.base_dir()
    plugins_dir = path.join(base_dir, "System")
    exe_file = find_executable_in_dir_containing_plugin(
        name, plugins_dir, plugin_name
    )
    if exe_file:
        return exe_file
    logger.debug("  Looking in legacy plugin directories")
    plugins_dir = path.join(base_dir, "Plugins")
    exe_file = find_executable_in_dir_containing_plugin(
        name, plugins_dir, plugin_name
    )
    if exe_file:
        return exe_file
    plugins_dir = path.join(base_dir, "Data", "Plugins")
    exe_file = find_executable_in_dir_containing_plugin(
        name, plugins_dir, plugin_name
    )
    if exe_file:
        return exe_file
    return None


def find_executable_in_side_by_side_app_bundle(name: str):
    logger.debug("- Find executable in side-by-side app bundle")
    plugin_name = known_executables.get(name)
    if plugin_name is None:
        return None
    exe_file = path.join(
        fsboot.app_dir(), f"{plugin_name}.app", "Contents", "MacOS", name
    )
    if check_executable(exe_file):
        return exe_file


def find_executable_in_side_by_side_plugin(name: str):
    logger.debug("- Find executable in side-by-side plugin")
    plugin_name = known_executables.get(name)
    if plugin_name is None:
        return None
    plugin_dir = fsboot.plugin_dir()
    if plugin_dir is None:
        logger.debug("  Not running in a plugin")
        return None
    plugins_dir = path.join(plugin_dir, "..")
    return find_executable_in_dir_containing_plugin(
        name, plugins_dir, plugin_name
    )


def find_executable_in_dir_containing_plugin(
    name: str, plugins_dir: str, plugin_name: str
):
    bin_dir = path.join(plugins_dir, plugin_name, os_name(), arch_name())
    return find_executable_in_dir_or_app(name, bin_dir, plugin_name)


def find_executable_in_dir_or_app(name: str, dir: str, plugin_name: str):
    if System.macos:
        exe_file = path.join(
            dir, f"{plugin_name}.app", "Contents", "MacOS", name
        )
        if check_executable(exe_file):
            return exe_file
    else:
        exe_file = path.join(dir, get_exe_name(name))
        if check_executable(exe_file):
            return exe_file
    return None


def find_executable_side_by_side(name: str):
    """Find executable side by side, for example in /usr/bin or similar."""
    logger.debug("- Find executable side-by-side")
    exe_file = path.join(fsboot.executable_dir(), get_exe_name(name))
    if check_executable(exe_file):
        return exe_file


def get_exe_name(name: str) -> str:
    if System.windows:
        return f"{name}.exe"
    return name


def os_name() -> str:
    if System.windows:
        return "Windows"
    elif System.macos:
        return "macOS"
    elif System.linux:
        return "Linux"
    else:
        return "Other"


def arch_name() -> str:
    if platform.machine().lower() in ARM64_MACHINES:
        return "ARM64"
    if platform.machine().lower() in X86_ANY_MACHINES:
        if platform.architecture()[0] == "64bit":
            return "x86-64"
        else:
            return "x86"
    return "Unknown"


def check_executable(exe_file: str) -> bool:
    if path.isfile(exe_file):
        logger.debug("  Check executable %s: YES", exe_file)
        return True
    else:
        logger.debug("  Check executable %s: NO", exe_file)
        return False
