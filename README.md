# Lumen

An English-language, community-built Windows face-unlock experiment with an
original, Apple-inspired setup and enrollment UI. Project owner: **Harinivas**
([@harinivaas442](https://github.com/harinivaas442)).

> **Experimental security software — use a Windows virtual machine first.**
> Lumen includes a native Windows Credential Provider, but this project has not
> been validated on a real Windows sign-in screen. A faulty provider can disrupt
> sign-in. Keep your normal password/PIN available and do not rely on Lumen as
> your only way to access the PC.

## What is included

- An experimental per-account Credential Provider intended to add Lumen as a
  sign-in option for the enrolled Windows account. The standard PIN/password
  options remain available. It is not a second lock screen.
- Guided face enrollment that collects 75 samples across several head positions,
  with live face framing, a five-pose progress guide, and an animated success
  checkmark. The app stores face embeddings rather than source photos; embeddings
  are still sensitive biometric data.
- An original animated status capsule in the app window. It does not overlay or
  modify the Windows lock screen.
- Local face detection and matching using OpenCV Zoo YuNet and SFace models.
- A setup and management UI with **Light**, **Dark**, and **Slate** themes,
  camera preview, retry settings, and recognition preferences.
- A safety pause after two consecutive handled scan errors. This catches errors
  inside the face-scan service; it cannot detect or disable a crash in Windows'
  LogonUI process or in the native Credential Provider itself.
- A Windows installer build workflow. It does not mean the resulting installer
  has been tested on a real sign-in screen.

The interface uses original Lumen artwork and code. It takes broad visual
inspiration from Apple's restrained design language and the face-unlock concept
of Glance for macOS; it does **not** include Glance source code, artwork, logos,
or Apple branding. Lumen is independent and is not affiliated with or endorsed
by Apple, Microsoft, or the Glance project.

## Downloading a build

For the latest published Windows build:

1. Open the [Lumen Releases page](https://github.com/harinivaas442/lumen/releases).
2. Open the latest release and download its `Lumen-Setup-<version>.exe` asset.
3. Run the installer.

The installer is unsigned, so Windows may show a publisher warning. Only install
a build you have reviewed and tested in a Windows VM. A release is not available
until a maintainer has deliberately published one.

## Important safety and privacy notes

- A regular RGB webcam is not equivalent to Windows Hello's infrared camera.
  Printed photos or video replays may fool face matching. Do not use this as a
  security boundary on a shared or high-risk device.
- The app asks for the Windows account password so the provider can submit it
  after a match. It encrypts the saved value with Windows DPAPI for the current
  account, but software running as that account can use the same protection
  context. Never share your password, face samples, or credential files.
- Windows only permits a Credential Provider to show a limited sign-in tile;
  Lumen cannot replace the lock screen with a custom full-screen design.
- Lumen uses its own credential tile associated with the enrolled Windows
  account, similar to Windows Hello's separate sign-in method. It cannot be
  embedded into Microsoft's built-in PIN/password fields or turned into a
  Dynamic Island on the sign-in screen.
- **Not available at cold boot.** The face agent runs in your signed-in desktop
  session, so Lumen is only available after you have signed in once and then
  lock or wake the PC. At startup, use your normal PIN/password; Lumen's tile is
  intentionally hidden rather than shown in a state that cannot work.
- If the lock-screen scan reports a dark/blank webcam, test the camera in
  Lumen's setup, try another camera entry, check its physical shutter, and enable
  **Settings > Privacy & security > Camera > Let desktop apps access your camera**
  in Windows.
- Automatic disablement applies to repeated handled scan exceptions only. Keep
  the standard Windows sign-in methods available as a fallback.
- Face embeddings are biometric data even though the original camera frames are
  not saved by the enrollment flow.

## For contributors

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, testing, and pull request
guidance. The project is intended to welcome community contributions, especially
Windows testing, accessibility improvements, translations, and UI themes.

### Local checks

```text
cd app
python -m pytest tests -q
```

The logic tests use a fake camera and fake embeddings. Passing them does not
validate camera accuracy, liveness detection, the Windows Credential Provider,
or sign-in behavior. A Windows VM test is required before trying any build on a
personal PC.

The GitHub Actions workflow builds the C++ provider and installer on a Windows
runner. It downloads the OpenCV Zoo model files during the build. Do not treat
an artifact as safe merely because CI built it; review the source and verify the
installer before use.

## Credits and license

The project is maintained by **Harinivas**. The initial source and continued
implementation were created with AI coding assistance from **Claude** and
**GitHub Copilot**; the repository owner is responsible for reviewing and
publishing changes. Lumen is also conceptually inspired by the
[WinFace](https://github.com/nyxri0f8/winface) community project and uses
Windows' public Credential Provider interfaces independently; Lumen does not
include WinFace code or assets and is not affiliated with it.

The included project code is licensed under the free, permissive **MIT
License**; see [LICENSE](LICENSE). That license does not grant rights to Apple,
Glance, Microsoft, or third-party dependency/model material. OpenCV Zoo model
licenses and software dependency licenses remain their respective owners'
terms.

> Build something thoughtful, share what you learn, and help make the next
> person's experience safer and more welcoming.
