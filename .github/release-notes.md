## Lumen 1.20 - works at the sign-in screen

**The big fix:** earlier versions relied on a background app that only starts after
you sign in, so the Lumen option never worked at the sign-in screen. Lumen 1.20
makes the sign-in screen start its own face scanner (like WinFace), so it works
**before you sign in**, including after a restart.

### What changed
- New system-level scanner started by the lock screen (`Lumen.exe --scan-once`).
- The Lumen tile is now available at startup as well as on lock/unlock.
- Data moved to a shared protected folder. Existing setups migrate automatically
  the first time you open Lumen once after updating.
- New crash safeguard: after two sign-in screen crashes Lumen switches itself off.
- Removed the background app and the "start with Windows" option.
- Everything from 1.19 (themes, 75-sample enrollment, face guide, success tick).

### Update steps
Install over the old version, then **open Lumen once** (it migrates your data and
enables your account). If you want to be safe, re-scan your face from the Manage page.

### Important safety notice
Still experimental and not yet validated on many PCs. Use a Windows virtual machine
or keep your password/PIN handy. Safe Mode does not load third-party sign-in
modules, so you can uninstall from there if sign-in ever breaks. A regular webcam
can be fooled by photos or video.
