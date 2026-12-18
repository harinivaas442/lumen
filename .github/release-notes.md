## Lumen 1.16

This is an experimental community build of Lumen for Windows. The credential
tile is now hidden during cold-boot sign-in because its face agent only runs
after a user has signed in. Use the normal Windows PIN/password at startup,
then use Lumen on a subsequent lock/unlock. The release also tries a second
Windows camera backend when the first returns blank frames, stops repeated
scans when the webcam stays dark, and gives a clearer password fallback.

### Included

- English setup and face-enrollment UI with Light, Dark, and Slate themes.
- 75-sample face enrollment, local face matching, and configurable retry options.
- An experimental Windows Credential Provider intended to add a Lumen tile to
  the enrolled account's sign-in options while keeping Windows PIN/password
  methods available.
- Camera backend fallback and early failure on blank/dark webcam frames.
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
