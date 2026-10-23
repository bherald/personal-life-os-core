# External Node MCP entrypoint admission

The content-identity admission path previously accepted a Node interpreter whenever any argument resolved to a readable file. A configuration containing inline code plus a later file could therefore pass the file-entrypoint check. No unauthenticated invocation or production exploitation is claimed.

Node external MCP servers now require their first argument to be the direct readable script, matching the existing npm-lock path. Script arguments after that entrypoint remain unchanged, including flag-like strings. Prefix interpreter flags are not admitted on this path; configure the direct script invocation rather than an inline launcher. Other interpreters and registered server settings are unchanged.

Verification uses synthetic executable/script files and never starts an external MCP process. The previously admitted `node --eval ... existing-file` case fails against the old source and is rejected after the correction. Focused admission, existing exact Passport scope/browser CSRF and registry policy tests pass. Authentication behavior, private LAN access and transport permissions are unchanged.

Deploy with the normal application release, compare the installed service hash and inspect configured Node definitions read-only. Do not invoke tools merely to prove startup. Roll back with a focused source revert; no database migration or credential change is needed.
