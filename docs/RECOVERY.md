# Sprint 14 – Security and recovery

The local SQLite backup tool uses SQLite's online backup API to capture committed data, including WAL transactions. It validates database integrity, foreign keys and presence of the pilot passes table. Backup and restore produce a new file, never overwrite the existing database, and create files with private permissions on POSIX. Run on a trusted host with private source and destination directories on a local filesystem supporting hard links.

```sh
umask 077
mkdir -p private-backups
PYTHONPATH=src python -m cartpulse.recovery backup pilot-data/pilot.sqlite3 private-backups/pilot-001.sqlite3
PYTHONPATH=src python -m cartpulse.recovery restore private-backups/pilot-001.sqlite3 pilot-data/restored.sqlite3 --sha256 EXPECTED_SHA256
```

Record the reported backup SHA-256 separately in a trusted location; substitute that value for EXPECTED_SHA256. Restore only a closed, immutable backup file with no external WAL or journal. Do not copy a running SQLite database directly. Stop the pilot before switching CARTPULSE_DB to the restored file and independently check receipts, transactions and inventory. Keep the original unchanged. Hash checks detect changes against a trusted expected digest; they do not prove authenticity if an attacker controls both file and digest. Backup files may contain commercially sensitive data and must be encrypted/protected by the operator. Catalog files, environment secrets and provider configuration are external to SQLite and require separately protected backups. No automatic backup schedule or remote replication is configured.

The local HTTP dashboard now sets a restrictive same-origin content security policy, frame denial, referrer policy and permissions policy. Inline scripts/styles remain allowed for the existing dashboard, and CDN-based interactive API documentation may be blocked. Compose forwards only explicitly configured operator, store, commercial admin and Stripe test credentials from the environment, without embedding secrets. Keep the loopback binding and use authorized test credentials only.

CI exercises online backup of a WAL database, restored transactions and test receipts, wrong checksums, corrupt input and no-overwrite behavior, plus dashboard headers and existing browser/Android tests. This is not a penetration test or physical retail acceptance. The local pilot is not systemwide tenant-isolated, does not have individual user identity or encrypted remote access, and does not enforce production entitlements across all routes. Real payment, certified fiscal equipment, camera/scale hardware validation, backup retention and operational recovery exercises, dependency/security review and independent production acceptance remain open. No production authorization is implied.
