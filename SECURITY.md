# Security

Do not include account passwords, device keys, P2P passwords, user IDs, account
cookies, session IDs, private captures, HA backups or token-bearing stream URLs in
issues or logs. Share only the integration's downloaded diagnostics when possible.
Diagnostics use a metadata allowlist; they do not serialize the configuration entry.

If credentials were exposed, remove them from the report and rotate or re-pair the
affected device as appropriate. Its keys can change after re-pairing. Protect HA
storage and backups, which contain the credentials needed for local operation.

Report a vulnerability privately through GitHub's security reporting feature if
enabled by the repository owner. Do not publish a working credential or exploit
against somebody else's installation in a public issue.
