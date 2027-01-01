# Security

- **SEC1** There is no authentication. Docs, the skill and Compose bind the port to loopback and say to put a proxy with authentication in front.
- **SEC2** The server writes no files, makes no outbound calls and keeps nothing between requests. A change to any of the three is documented in `docs/security.md`.
- **SEC3** Every input is bounded: body size, `MAX_BARS`, label lengths, bar checks, parameter checks.
- **SEC4** A 500 body is the fixed string `indicator computation failed`.
- **SEC5** Request bodies and headers are never logged.
- **SEC6** The runtime image stays distroless and runs as a non-root user.
