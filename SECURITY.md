# Security and privacy

Folio is intended for one trusted workspace. Anyone with the shared password can read, upload and delete documents, change evaluation labels and use the configured model account. It does not implement tenant isolation, individual accounts, audit trails or document-level permissions. Keep the development server on loopback. Use the [deployment guide](docs/deployment.md) for a private deployment.

## Data handling

- SQLite contains plain extracted text, filenames and test questions. Chat questions are not saved unless added as test cases. Original uploaded files are not retained after parsing. Use encrypted disks and backups.
- The UI, retrieval and evaluations work locally without third-party scripts. With a configured key and generation selected, the server sends the question and up to three excerpts of at most 4,000 characters each to OpenAI. The request sets `store: false`. Review the provider's applicable retention terms before sending sensitive data.
- Treat documents and generated output as untrusted. The UI renders text without executing document markup. Citation validation checks numeric references against retrieved passages. It cannot establish factual correctness or eliminate prompt injection.
- PDF extraction runs in a separate process with a timeout. Linux also enforces CPU and address-space limits. The process shares the application's filesystem permissions. Use a dedicated isolation boundary and scanning service before accepting files from untrusted users.
- Keep credentials, databases, backups, uploaded files and exported evaluation reports out of Git. Rotate a leaked credential promptly and review access logs.

## Reporting

For a security concern, use GitHub's private vulnerability reporting feature if the repository has it enabled, or contact the maintainer privately. Avoid posting real documents, passwords, API keys or sensitive reproduction details in a public issue.
