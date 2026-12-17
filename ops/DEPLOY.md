# Private beta deployment template

Pending operator review. No infrastructure is provisioned by this repository.

1. Use an isolated Linux account named suma. Keep the release in /opt/suma
   read-only to the service, with a Python 3.12 virtual environment at
   /opt/suma/venv. Install backend/requirements.txt. Keep the service separate
   from any existing applications. Check available RAM, disk and port 8710.
2. Provision /var/lib/suma and /var/lib/suma/uploads owned by suma, mode 0700.
   Keep /etc/suma/runtime.env restricted. Use .env.example as the variable
   inventory. Set PRODUCTION=true, DATABASE_URL=sqlite:////var/lib/suma/suma.db,
   UPLOAD_DIR=/var/lib/suma/uploads, verified HTTPS origin, invitations and
   mail delivery. Never put runtime secrets into Git, logs or command history.
   Keep external AI disabled pending provider and privacy approval.
3. Follow RECOVERY.md and backend/migrations/README. Run alembic upgrade head
   and alembic check from backend as suma with the same configuration before
   starting. Never run upgrades automatically on service restart.
4. Review and install suma.service. Check systemd-analyze verify on the host.
   Verify the loopback health endpoint reports ok. Do not expose 8710.
5. Set DNS to the approved host, obtain its TLS certificate, configure renewal,
   replace the sample domain and paths in nginx-suma.conf, and run nginx -t
   before reload. Preserve existing virtual hosts. Verify HTTP redirection,
   HTTPS, cookie flags, external health, service restart and two-user isolation.
6. Configure independent alert delivery for HTTPS health failures, certificate
   expiry, backup failures, missing daily copies, storage and memory pressure,
   service restarts and journal events api_failure, database_unavailable,
   extraction_unavailable, ledger_verification_failed and mail errors. Send
   counts and static event identifiers only. Restrict host logs and proxy
   error logs. Never capture request bodies or headers. Exercise an alert
   and a restore before invitations. Host monitoring is not installed here.
7. For rollback stop writers, preserve data, restore a matching release and
   recovery set using RECOVERY.md. Review account revocations before restart.
