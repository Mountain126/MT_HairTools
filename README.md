# MT_HairTools installation

1. Download or unzip the MT_HairTools folder anywhere (Desktop, Downloads, any drive).
   The folder may keep the name GitHub gives it, for example "MT_HairTools-main".

2. Run Maya.

3. Drag file install_MT_HairTools.py from that folder into Maya's viewport.

   The installer will:
   - copy the tool into the scripts folder of the running Maya version
     (for example Documents\maya\2024\scripts\MT_HairTools), wherever Documents is,
     including OneDrive or another drive
   - rename an existing older copy to MT_HairTools_backup_<date_time> instead of deleting it
   - add the MT_HairTools and MT_ReplaceMesh buttons to the current shelf
   - set up the hotkeys (Alt+3 Snap Curve, Alt+4 Snap CV0, Alt+5 Grab, 0 Selection Counter)

4. Done!!! After the install you can delete the downloaded folder.
   If an older copy was replaced, restart Maya to load the new code.

The shelf buttons and hotkeys contain no file paths, they call MT_HairTools/launcher.py,
so the same install works on any machine and any Maya version.
