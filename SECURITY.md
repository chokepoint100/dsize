# Security policy

dsize can move, rename and delete files, so safety problems matter. Thank you for reporting them.

## Reporting a problem

Please report a security problem privately, not in a public issue:

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability**.
3. Describe what happens, the dsize version (`dsize --version`), your Windows version, and the steps to reproduce it.

You'll get an answer as soon as possible. Once a fix is released, the report can be made public.

## What counts

- A file is moved, changed or deleted without the typed confirmation phrase.
- A scan or report changes anything on disk outside dsize's own data folder.
- `unzip`, `seal`/`unseal` or `lock`/`unlock` writes outside the folder it was given.
- A sealed (`.dee`) file or locked folder can be opened without its passphrase.

## Supported versions

Only the latest release gets fixes.
