# Isolated Vercel test deployment

This branch runs Flask on Vercel with a separate Neon PostgreSQL database and a
public Vercel Blob store for the website's existing product photos and videos.
The VNDATA service, SQL Server database and current domain remain unchanged.

Required private environment variables:

- `DATABASE_URL`: Neon connection string with TLS.
- `BLOB_READ_WRITE_TOKEN`: token for this deployment's Blob store.
- `MEDIA_BASE_URL`: public base URL of the same Blob store.
- `SECRET_KEY`: a new random Flask session key, distinct from production.
- `PREVIEW_MODE=1`: prevent indexing and suppress outbound notification emails.

The database must be migrated before deploying. Preserve IDs, relationships,
password hashes, timestamps and sequence values. Never commit database exports,
credentials or backups. Media paths are preserved and resolved against Blob.

The cloud backend translates this application's SQL Server queries to PostgreSQL,
including identity retrieval, pagination and transactional bulk-number allocation.
The original SQL Server connection remains available when `DATABASE_URL` is unset,
but this branch is not intended to replace the VPS installation during testing.

Vercel's request body limit also applies to image uploads. Keep each upload
request below 4 MB while testing. Existing videos are served directly by Blob.
Email notifications are intentionally disabled until the test site is accepted
and its SMTP configuration is supplied.

Do not change DNS or cancel VNDATA until the independent test site has passed
functional verification and the owner requests a domain cutover.
