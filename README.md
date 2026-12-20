# Lumen

An English-language, community-built Windows face-unlock experiment with an
original, Apple-inspired setup and enrollment UI. Project owner: **Harinivaas**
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
- A management UI with **Home**, **Test**, **Security & privacy**, **Settings**,
  and **Diagnostics** views; Light, Dark, and Slate themes; camera preview,
  retry settings, and recent scan logs.
- A Glance-inspired circular enrollment ring, original green success animation,
  and macOS-style traffic-light controls in the app window.
- A link to the latest GitHub release. Updates are installed manually; silent
  self-updating is disabled for unsigned builds.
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
  The current engine uses YuNet face detection and SFace embeddings across
  multiple frames. It does **not** yet implement WinFace's texture classifier,
  3D parallax, or challenge-response anti-spoofing pipeline. Photos or replayed
  video may fool face matching. Do not use this as a security boundary on a
  shared or high-risk device.
- The app asks for the Windows account password so the provider can submit it
  after a match. It encrypts the saved value with Windows machine-scope DPAPI so
  the sign-in scanner can read it before anyone has signed in. This is not a
  TPM-sealed vault; SYSTEM and local administrators remain trusted. File ACL
  hardening is best-effort in this build. Never share your password, face
  samples, or credential files.
- Windows only permits a Credential Provider to show a limited sign-in tile;
  Lumen cannot replace the lock screen with a custom full-screen design.
- Lumen uses its own credential tile associated with the enrolled Windows
  account, similar to Windows Hello's separate sign-in method. It cannot be
  embedded into Microsoft's built-in PIN/password fields or turned into a
  Dynamic Island on the sign-in screen.
- **Works before you sign in (since 1.20).** The Windows sign-in screen starts
  dedicated console helper (`scanner\\LumenScanner.exe`), the same way WinFace-style
  tools work, so no background app is needed and it also works after a restart.
  If your webcam isn't ready yet at startup, wait a few seconds and tap
  **Try again**.
- Provider launch and scan diagnostics are written to
  `%ProgramData%\\Lumen\\provider.log`; scanner-side details are in
  `%ProgramData%\\Lumen\\data\\agent.log`. If the provider tile is missing,
  check the provider log for `no enabled user tile found` and confirm Lumen is
  enabled for that Windows account.
- If the lock-screen scan reports a dark/blank webcam, test the camera in
  Lumen's setup, try another camera entry, check its physical shutter, and enable
  **Settings > Privacy & security > Camera > Let desktop apps access your camera**
  in Windows.
- **Crash safeguard:** if the Windows sign-in screen crashes twice while Lumen is
  loaded, Lumen switches itself off (re-enable it from the Lumen app). A separate
  pause also applies to repeated handled scan errors. Keep PIN/password available.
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

The project is maintained by **Harinivaas**. Development has used AI
coding assistance from **Claude**, **GitHub Copilot**, and **ChatGPT**; the
repository owner is responsible for reviewing and publishing changes.

Lumen's Windows sign-in integration is independently implemented using
Microsoft's public Credential Provider interfaces. Its Windows sign-in
architecture is informed by [WinFace](https://github.com/nyxri0f8/winface)
by **nyxri0f8** (Apache License 2.0). Lumen's onboarding and enrollment visual
direction is inspired by [Glance](https://github.com/jonnyoo/glance) by
**Jonathan Zhou** (MIT License). Lumen does not include their source code,
artwork, product names, or logos and is not affiliated with WinFace, Glance,
Apple, or Microsoft.

The included project code is licensed under the free, permissive **MIT
License**; see [LICENSE](LICENSE). That license does not grant rights to Apple,
Glance, Microsoft, or third-party dependency/model material. OpenCV Zoo model
licenses and software dependency licenses remain their respective owners'
terms.

> Build something thoughtful, credit the people who inspired you, and share
> what you learn. The best community projects leave the next person with
> something safer, kinder, and better than they found.

## Quick pause shortcut

Press **Ctrl + Shift + Win + F** (while signed in) to switch face unlock off straight away. It stays off, even after a restart, until you open Lumen and type your Windows password to turn it back on. Your normal password and PIN are never affected.
