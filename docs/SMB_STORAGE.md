# SMB data storage (per customer, encrypted)

* One file per customer: `<BIAP_GLOBAL_DATA_DIR>/smb/<hmac-of-user-id>.enc`, directory mode 700, files mode 600, atomic writes, one `.bak` of the previous version.
* Each customer has an own key derived (HKDF-SHA256) from a master key kept in a file outside the repository: `BIAP_SMB_MASTER_KEY_FILE`
  (create with `python scripts/smb_generate_key.py <path>`; the file must be mode 600). The application never generates or stores a key itself; without it the routes answer 503.
* Content is authenticated: a tampered file, a file moved to another customer, or a wrong/rotated master key fails closed (`.keycheck` marker). **Losing the master key means losing the data: back it up separately from the data.**
* The old shared file (`/var/lib/biap/business_datasets.json`, used by the Iranian server) is not changed. `python scripts/smb_migrate_datasets.py <file> [--apply]`
  copies each customer's dataset into their own encrypted file under `legacy_business_dataset` (dry run by default, idempotent, prints counts only, never deletes).
* Routes: `/global/smb/*`, flag `SMB_MODULES_ENABLED` (default off).
