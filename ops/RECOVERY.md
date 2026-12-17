# SQLite backup and recovery

Requires Python 3.11+, SQLite 3.35+, rclone with listremotes --long, and a
dedicated off-host object store. Configure a crypt remote named suma-backup
over the off-host destination. Use an independent operator account for
retention, object versioning and recovery. Keep decryption material separate
from the droplet. Confirm lifecycle retention, deletion obligations, storage
region and recovery targets with Louis before enabling the timer. This job
does not expire any remote objects. Alert on a failed service or a missing
daily snapshot. Test remote access and recovery before onboarding.

Install the service and timer on the application host after review. Supply
DATABASE_URL, UPLOAD_DIR and RCLONE_CONFIG through /etc/suma/backup.env.
Restrict access to the service account and root. Use the same paths as the
app. Configure rclone without a writable home or interactive prompts.
Snapshots use SQLite online backup and immutable image files referenced in
that snapshot, including rejected captures. They exclude active sessions and
access links. A remote copy is successful only after a full download check.
Interrupted uploads may leave incomplete prefixes. Check available disk,
watch for interrupted staging directories and protect the staging volume.

## Rehearsal and incident recovery

1. On an isolated machine with matching application revision, select a
   completed snapshot. Record its timestamp and revision. With restrictive
   permissions, download into a fresh empty directory via
   `rclone copy suma-backup:books/SET_ID /protected/recovery`.
2. From backend run `python -m app.recovery verify /protected/recovery`.
   This verifies hashes, SQLite integrity, references, account journals and
   receipt coverage. Compare counts against the expected books. A missing
   image, mismatch or incomplete set is a stop condition. Try an earlier set.
3. Test sign-in and receipt retrieval offline with authorized test accounts.
   Restore the same absolute upload path or the same relative path from
   backend. Create the upload directory if empty. The manifest does not
   change stored paths. Verify new migrations on a separate copy.
4. For approved cutover, stop writers, preserve the failed database with
   WAL and SHM files, and use a fresh data directory. Never overlay a live
   database. Restore the verified database and uploads together. Set owner
   and restrictive permissions. Review password changes and closed accounts
   since the backup. Invalidate superseded access before resuming service.
5. Check health, /api/ledger/verify, receipt reads and report totals. Record
   the outcome, recovery time, data gap and any follow-up. Obtain approval
   before reconnecting external delivery or real users.

The local test in tests/test_recovery.py verifies a synthetic recovery set,
intact source sessions and rejection of damaged or missing images. It does
not establish off-site durability or a production recovery time.
