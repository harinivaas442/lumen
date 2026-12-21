# Security policy

Lumen is experimental authentication software and is not recommended as a
security boundary. Keep a working Windows password or PIN available. Test
Credential Provider changes only in a disposable Windows virtual machine.

If you find a security issue, do not publish passwords, biometric data, or
exploitation details in a public issue. Use GitHub's private vulnerability
reporting for this repository if it is enabled; otherwise contact the
repository owner privately through GitHub. Include affected versions and
reproduction details that do not expose personal data.

Do not upload Windows passwords, face photos, biometric embeddings, or DPAPI
credential files when reporting problems. Lumen maintainers cannot guarantee a
response time or a fix.

## Known limitations (found in review, being worked on)

- The data folder `%ProgramData%\Lumen` is writable by all local users so setup can run without admin rights. The saved Windows password file itself is locked to SYSTEM, Administrators and its owner, but a hostile local user could try to swap the face gallery. Use Lumen only on PCs where you trust the other Windows accounts. Planned fix: move writes to an elevated step.
- The crash safeguard may count a forced LogonUI exit (for example Fast Startup shutdown) as a crash. If face unlock switches itself off, use "Re-enable" in the Lumen app.
- Photos and videos can fool a normal webcam.
