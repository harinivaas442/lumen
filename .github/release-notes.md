## Lumen 1.19

This is an experimental community build of Lumen for Windows. The app now has
an original animated status capsule and smoother screen transitions. Face
enrollment includes a live face-tracking frame, a five-pose guide, and an
animated success checkmark. The credential tile is hidden at cold boot because
its face agent only runs after a user has signed in. Use your normal PIN or
password at startup, then use Lumen on a subsequent lock/unlock.

### Included

- English setup and face-enrollment UI with Light, Dark, and Slate themes.
- 75-sample face enrollment, local face matching, and configurable retry options.
- An experimental Windows Credential Provider intended to add a Lumen tile to
  the enrolled account's sign-in options while keeping Windows PIN/password
  methods available.
- Camera backend fallback and early failure on blank/dark webcam frames.
- Live enrollment framing, face-position brackets, and a five-pose progress guide.
- Animated in-app status capsule and smoother page transitions.
- Animated completion checkmark after face enrollment or a successful test.
- A safety pause after two consecutive handled face-scan service errors.
- Camera access troubleshooting in the setup flow and persisted camera choice.

### Important safety notice

The installer is unsigned, and this Credential Provider has not been validated
on a real Windows sign-in screen. It is not recommended for a daily-use PC.
Test only in a disposable Windows virtual machine, retain a working password or
PIN, and do not rely on Lumen as your only sign-in method. The scan-error pause
cannot recover a crash inside Windows LogonUI or the native provider. A regular
webcam can be fooled by photos or video and is not equivalent to Windows Hello's
infrared camera.

Lumen prompts for the Windows account password locally during setup because the
provider submits it after a successful face match. The installer does not
contain a user's password or any other personal credentials. The app uses
Windows DPAPI to protect its local stored credential.
