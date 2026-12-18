# Contributing to Lumen

Thanks for helping make Lumen safer, clearer, and more welcoming. Community
contributions are encouraged, including themes, translations, accessibility
improvements, documentation, and Windows testing.

## Before opening a change

- Read the security and privacy cautions in [README.md](README.md).
- Open an issue first for large changes, new authentication behavior, or changes
  to the Credential Provider.
- Use original artwork and UI code. Do not copy Glance or Apple assets, logos,
  product names, or source code.
- Never include a real password, face image, face embedding, credential file,
  private key, or personal Windows log in an issue or pull request.

## Development checks

The Python logic tests run with a fake camera:

```text
cd app
python -m pytest tests -q
```

For changes to the setup UI, also run the app on Windows and check Light, Dark,
and Slate modes. For Credential Provider, installer, or sign-in changes, test
in a disposable Windows virtual machine and document the Windows version and
test steps. A passing fake-camera test is not evidence that Windows sign-in is
safe or functional.

## Pull requests

Keep changes focused, explain user-visible behavior, and include relevant test
results. Do not claim that a build supports secure authentication, liveness
detection, or production use unless that behavior has been independently
validated.
