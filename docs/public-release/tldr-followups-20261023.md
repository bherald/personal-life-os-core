# Storage health, PDF citations and execution-boundary checks

This candidate contains four bounded changes:

- **Storage inode pressure:** disk health now reports inode availability for the
  existing application storage filesystem. Configurable thresholds warn at 10%
  available and become critical at 5%; the probe has a two-second timeout.
  Unknown and unsupported results are explicit. No cleanup is performed.
- **PDF page and region citations:** the optional local PDF adapter retains full
  extraction output and emits source-hash-bound page/region references. Region
  geometry must validate; rotated/cropped/unsupported geometry remains page-only.
  Scans with no native text remain a hold, not an OCR success. No Genea, note,
  index or identity write is automatic.
- **Interrupted publication regression:** a disposable SQLite/fake-WebDAV test
  kills its own child after verified output but before terminal receipt commit.
  The existing custody implementation retains UNKNOWN, prevents duplicate PUT,
  and requires exact explicit reconciliation. No production behavior changed.
- **Node MCP admission:** a Node server's first argument must resolve to its
  direct script. Inline launchers and a later decoy file cannot satisfy admission.
  Arguments after the script are preserved; prefix Node flags are not supported
  on this admission path. Existing authentication, CSRF and scope guards remain.

## Verification and compatibility

Focused PHP tests use an isolated SQLite database and synthetic inputs. The
interruption case requires pcntl and posix and skips explicitly if unavailable.
The always-run PDF checks use Python's standard library and generated documents.
The three optional native PDF cases require an explicitly configured
`PLOS_PDF_NATIVE_ROOT` containing the pinned OpenDataLoader 2.5.11 artifact; absent
runtime means skipped native cases, not successful native qualification. No
runtime binaries or real documents are included.

The corresponding private application deployment passed its release checks and
22 smoke checks. Deployed-source readback confirmed healthy inode reporting and
valid configured Node admission shapes without dispatching tools. Three synthetic
PDF cases passed through the deployed dispatcher: ordinary text and layout
produced positioned citations; the scan correctly remained an OCR hold. Source
documents were unchanged. These checks do not qualify arbitrary PDFs or OCR.

The public candidate passed 123 focused PHP tests and 22 PDF tests, including
three optional native cases. Public publication and hosted CI remain pending.
There are no database migrations or new Composer or npm dependencies in this
change. Operators using Node options before the
script must adapt their configuration to the documented direct-entrypoint shape.
Rollback restores the changed health/MCP/adapter source and configuration; keep
existing publication custody and extraction evidence unchanged.

See the [inode runbook](../operations/inode-health-20261023.md),
[PDF citation runbook](../operations/pdf-source-citations-20261023.md) and
[Node admission runbook](../operations/mcp-node-entrypoint-admission-20261023.md).
