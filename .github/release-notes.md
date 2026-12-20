## Lumen 1.21 — interface polish and safer emergency pause

Lumen is an experimental community-built Windows face-unlock project for
Windows 10/11 x64 using an ordinary RGB webcam.

### Included in this build
- An experimental native Windows Credential Provider intended to add a Lumen
  tile alongside the built-in Windows PIN and password methods.
- A scanner launched by the sign-in tile itself, so face scanning does not
  depend on the signed-in desktop app running.
- On-device YuNet face detection and SFace face embeddings using OpenCV models.
- Guided enrollment for 75 samples across several head positions.
- Light, Dark, and Slate themes; circular progress and a green success check;
  macOS-style traffic-light window controls.
- Home, Test, Security & privacy, Settings, and Diagnostics views.
- Emergency pause: **Ctrl + Shift + Win + F** creates a pause marker, aborts an
  active camera scan, and is checked again immediately before credentials are
  serialized. Re-enable in Lumen using the Windows account password.
- Installer and source ZIP attached to this GitHub Release.

### Not included yet
- No TPM-sealed password vault. Credentials use machine-scope Windows DPAPI;
  SYSTEM and local administrators are trusted.
- No WinFace-equivalent texture classifier, 3D parallax, randomized challenge,
  or robust anti-spoofing pipeline. RGB webcam matching can be fooled by photos
  or replayed video.
- No silent auto-updater. The app opens the GitHub Releases page so users can
  review and manually install updates; automatic replacement of an unsigned
  sign-in provider is not enabled.
- No intruder-photo capture. This avoids collecting additional biometric images
  before secure storage and retention controls have been reviewed.

### Critical safety notice
This is an experimental Credential Provider, not a replacement for Windows
Hello. A successful CI build proves tests, native compilation, and packaging
completed; it does not prove that LogonUI behaves correctly on every Windows
build or VM. Test only in a disposable VM snapshot first. Keep a working Windows
PIN/password and a recovery path. Do not install on a daily-use PC until sign-in
behavior has been verified. The installer is unsigned.
