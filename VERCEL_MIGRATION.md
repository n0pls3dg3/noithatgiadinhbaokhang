# Vercel deployment

This branch runs Flask on Vercel with a separate Neon PostgreSQL database and a
public Vercel Blob store for the website's existing product photos and videos.
The VNDATA service, SQL Server database and current domain remain unchanged.

Required private environment variables:

- `DATABASE_URL`: Neon connection string with TLS.
- `BLOB_READ_WRITE_TOKEN`: token for this deployment's Blob store.
- `MEDIA_BASE_URL`: public base URL of the same Blob store.
- `SECRET_KEY`: a new random Flask session key, distinct from production.
- `PREVIEW_MODE=0`: enable notifications and indexing on the primary custom domain.
  Set to `1` only for an isolated test deployment.
- `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `NOTIFICATION_RECEIVER`:
  SMTP settings for chat notifications.
- `MAIL_SMTP_HOST`, `MAIL_SMTP_PORT`, `MAIL_SMTP_USER`, `MAIL_SMTP_PASS`,
  `MAIL_EMAIL_RECEIVER`: SMTP settings for order notifications.

The database must be migrated before deploying. Preserve IDs, relationships,
password hashes, timestamps and sequence values. Never commit database exports,
credentials or backups. Media paths are preserved and resolved against Blob.

The cloud backend translates this application's SQL Server queries to PostgreSQL,
including identity retrieval, pagination and transactional bulk-number allocation.
The original SQL Server connection remains available when `DATABASE_URL` is unset,
but this branch is not intended to replace the VPS installation during testing.

Vercel's request body limit also applies to image uploads. Keep each upload
request below 4 MB while testing. Existing videos are served directly by Blob.
SMTP connections use authenticated TLS and finish before the function returns.
Credentials remain in Vercel Secret environment variables.

The primary custom domain is `https://www.noithatgiadinhbaokhang.com`. Public pages
are indexable with canonical links, `/robots.txt` and a dynamic `/sitemap.xml`.
Preview hosts, admin/account/cart pages and internal search results retain noindex.
Google decides when to crawl and index pages; enabling crawling is not an indexing
or ranking guarantee.

DNS was changed at the owner's request after functional verification. Keep the
VNDATA VPS, service and backups unchanged unless separately requested.
