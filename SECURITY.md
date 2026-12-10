# Security policy

Damready stores names and phone numbers of real people, so we take security reports seriously.

## Supported versions

| Version | Supported |
| --- | --- |
| 1.x | Yes |

## Reporting a vulnerability

Please **do not open a public issue**. Report privately through
[GitHub security advisories](https://github.com/lobojoel2003/Damready/security/advisories/new). Include the
version and build from `/healthz`, steps to reproduce and the impact. You can expect an acknowledgement
within a week. Please give us a reasonable time to release a fix before disclosing.

## Hardening checklist for operators

- Serve over HTTPS and keep `DAMREADY_SSL_REDIRECT=1` and `DAMREADY_SECURE_COOKIES=1`.
- Use a long random `DAMREADY_SECRET_KEY`, never the example value.
- Give people the lowest role they need (viewer, editor, admin).
- Back up the database and the `/data` volume, and keep backups private.
- Keep the image current: watch releases or use Dependabot on your deployment repository.
