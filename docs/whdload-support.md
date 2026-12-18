# WHDLoad support

[WHDLoad](https://whdload.de/) installs Amiga games to a hard drive and
uses game-specific loaders called slaves. FS-UAE Launcher can prepare a
temporary bootable drive for a WHDLoad game and start its slave.

## WHDLoad game archives

A WHDLoad game archive is an archive (`.zip` or `.lha`) containing a single
WHDLoad-installed game.

Please note that the archives available from [whdload.de](https://whdload.de/)
are _installers_, not game archives. In order to create a game archive you
run the WHDLoad installer for a game, and then create a `.zip` or
`.lha` archive containing the destination directory where you installed the
game.

## Loading a WHDLoad game archive

In FS-UAE Launcher, if you insert a `.zip` or `.lha` file into the primary
hard drive slot, the Launcher will check if the archive is a WHDLoad game
archive. If it is, it will try to extract WHDLoad arguments from the archive
and automatically set some options suitable for running the game (A1200
model, 8 MB fast RAM).

## WHDLoad variants in the game database

The online game database contains information about (most) available
WHDLoad games. In order for these to appear in FS-UAE Launcher, you need
to have the game files on your computer, and indexed by the file scanner
in the Launcher.

**Note:** The individual game files needed for a particular WHDLoad game
install can be stored in separate archives. Also, the name
of the archive(s) containing the files do not matter. The Launcher will find
each individual required file based on checksums, and create a temporary
HD suitable for running the game. Any custom configuration needed for the
game will be retrieved from the game database.

## Running a WHDLoad game archive directly

You can run fs-uae-launcher with the path to a WHDLoad game archive.
The Launcher will then try to automatically create a config suited to run
the game, and start it.

If you are using the online game database, FS-UAE Launcher will
try to match the archive with a variant from the game database, and use the
configuration from the database. If you want to prevent this, you can add the
`--no-auto-detect-game` parameter.

You can disable the progress dialog opened by FS-UAE Launcher by including
the `--no-gui` parameter.

## Automatic hard drive creation

At launch, the launcher assembles a bootable drive with WHDLoad, the game,
support files and a Startup-Sequence. It searches the file index for the
Workbench disk and Kickstart ROMs described below.

## SetPatch

The launcher looks for an indexed Workbench ADF and extracts SetPatch
39.6 (`4d4aae988310b07726329e436b2250c0f769ddff`) from it. For example,
the recognized Workbench 3.0 ADF with SHA-1
`08c4afde7a67e6aaee1f07af96e95e9bed897947` is one of the entries in
[`workbench_disks_with_setpatch_39_6`](../fsgs/amiga/launchhandler.py#L1278).
Index the Workbench disks in **Update File Database** so the launcher can
find them.

## Kickstarts

Some WHDLoad games need Kickstart ROM images on the emulated hard drive.
The launcher looks for each of the following images by checksum and copies
the ones it finds:

SHA-1: `11f9e62cf299f72184835b7b2a70a16333fc0d88`, known as:
- `Kickstart v1.2 r33.180 (1986-10)(Commodore)(A500-A1000-A2000)[!].rom`
- `kick33180.A500`
- `amiga-os-120.rom` (Amiga Forever)

SHA-1: `891e9a547772fe0c6c19b610baf8bc4ea7fcb785`, known as:
- `Kickstart v1.3 r34.005 (1987-12)(Commodore)(A500-A1000-A2000-CDTV)[!].rom`
- `kick34005.A500`
- `amiga-os-130.rom` (Amiga Forever)

SHA-1: `e21545723fe8374e91342617604f1b3d703094f1`, known as:
- `Kickstart v3.1 r40.068 (1993-12)(Commodore)(A1200)[!].rom`
- `kick40068.A1200`
- `amiga-os-310-a1200.rom` (Amiga Forever)

SHA-1: `5fe04842d04a489720f0f4bb0e46948199406f49`, known as:
- `Kickstart v3.1 r40.068 (1993-12)(Commodore)(A4000)[!].rom`
- `kick40068.A4000`
- `amiga-os-310-a4000.rom` (Amiga Forever)

See [Amiga Forever's ROM reference](https://www.amigaforever.com/kb/15-120)
for the ROMs available in that package.

## Saving games

Use the game's own save feature and exit cleanly so modified files can be
saved in the game's state directory. Emulator save states are disabled by
default for temporary hard drives because their paths are embedded in the
save state. See the
[FS-UAE WHDLoad guide](https://fs-uae.net/whdload-support) for details.

## Related options

See the [FS-UAE option index](https://fs-uae.net/docs/options/) and this
launcher's [option definitions](../launcher/option.py) for
`whdload_quit_key`, `whdload_preload`, `whdload_splash_delay`,
`x_whdload_args` and `x_whdload_version`.
