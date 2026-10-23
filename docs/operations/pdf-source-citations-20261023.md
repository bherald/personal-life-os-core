# PDF page and region citations

Use the existing positioned PDF extractor as supplemental source evidence. It does not approve facts, identify people, write a tree/note/index, or qualify OCR. The original PDF and full native JSON/Markdown/text remain the source material; a citation sidecar does not replace them.

## Use the existing local route

With the already-provisioned optional runtime, select one approved local PDF and a new private output directory:

```bash
plos-pdf /approved/original.pdf --output /private/new-extraction
```

Without the alias, the same deployed adapter is `python3 scripts/tldr-tools/run.py pdf /approved/original.pdf --output /private/new-extraction`. This uses `resources/tldr-tools/runtime.json` and its installed artifact manifest. It never downloads missing tools or enables hybrid/OCR/cloud inference. The PDF dispatcher follows deployed source; Hister retains its existing installed adapter. This is not a stand-alone installer: provision the reviewed runtime/artifact and its notices using the upstream release and its pinned manifest first; no installer is bundled here.

Read the printed receipt, then `citations_file` (normally `.plos/source-citations.json`). The receipt binds the original SHA-256, deployed adapter hash, exact installed extractor SHA-256, raw extraction JSON and every derived output. Require a successful receipt with matching hashes before consuming a sidecar; leftover outputs from a failed operation remain unqualified. Original bytes/stat identity are rechecked before citation publication; recheck the original hash when later consuming evidence. The output is new-only and private. A source named `receipt.pdf` retains its raw `receipt.json`; the adapter receipt then lives under `.plos/receipt.json`.

Each text citation keeps the extracted text unchanged, its UTF-8 hash, JSON pointer, 1-based PDF page and `#page=N` fragment. Only `region_status=positioned` supplies a validated `bbox`. Bounds are PDF points in `[left,bottom,right,top]` order, with bottom-left origin; this is the [pinned upstream output contract](https://raw.githubusercontent.com/opendataloader-project/opendataloader-pdf/v2.5.11/README.md). Existing `pdfinfo` verifies page count/media geometry; raw metadata is retained under `.plos`. Rotated pages, differing crop/media boxes or nonzero origins remain page-only until their coordinate transform is separately qualified. No highlight UI is implied; page fragments depend on the existing viewer.

For an existing reviewed Genea citation, stage the selected entry's page/region in the current `page` field and quote plus original/extraction/text hashes and JSON pointer in its existing text/note field. Carry the same source reference in an approved Joplin source note or existing RAG provenance. Bind it to the already selected original source ID/attachment/viewer, visually verify that page/region against the original, and use the existing tree-scoped dry-run/approval/write route. Do not infer a source/person identity or silently create citations/notes/indexes. No automatic adapter from these artifacts to a mutation is added.

## Holds and fallback

- `positioned`: native text locations have verified page extents. This is not proof that extraction or the underlying statements are factually correct.
- `partial`: preserve all extraction text. Some pages lack native text, some text has no valid page, or regions are page-only. Invalid/missing/nonfinite/reversed/outside-page boxes never become trusted regions; invalid pages never produce a source link.
- `no_native_text`: no native text citations. Image-only scans and blank pages do not become successful OCR; `ocr=not_run_unqualified` is explicit. Retain the original and use only an existing separately approved/qualified OCR route when appropriate.
- Missing optional `pdfinfo` retains page-only evidence. Known source/extraction page-count disagreement, changed source, missing/mismatched extractor, failure or timeout refuses a successful citation receipt. Existing extraction/search/OCR paths remain available under their own gates; no retry loop or model fallback is introduced.

Whole original and native outputs are preserved; no source pages, quotes, header/footer content or prompts are clipped. The existing512MiB Java ceiling and120-second operation budget remain bounded; metadata uses only the remaining budget. These checks do not provide a persistent file descriptor against later source replacement or general decoder isolation.

## Verification and release

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B tests/Runtime/test_pdf_source_citations.py
PLOS_PDF_NATIVE_ROOT=/explicit/installed/retrieval-runtime PYTHONDONTWRITEBYTECODE=1 python3 -B tests/Runtime/test_pdf_source_citations.py
```

The first command runs synthetic unit boundaries and explicitly skips three native cases. The second additionally runs the installed pinned Java extractor on original, redistributable synthetic two-page text, two-column layout and raster-only scan fixtures. It needs no DB/schema, real private document, network, model, OCR or new installation. Native cases verify unchanged source hashes, complete quotes and two distinct layout regions; the raster case is an explicit native-text hold. This does not qualify arbitrary family-history/handwritten/dense-layout documents.

Deploy the two adapter scripts through the application's normal source release.
If an optional runtime is already provisioned, explicitly run the three synthetic
native cases and verify their receipts before relying on positioned citations.
Source tests do not establish a site's runtime acceptance. Rollback restores the
previous adapter scripts; retain original PDFs, native outputs and receipts.
No database migration or model installation is required.

The existing OpenDataLoader2.5.11 artifact is [Apache-2.0](https://raw.githubusercontent.com/opendataloader-project/opendataloader-pdf/v2.5.11/LICENSE). Its installed LICENSE, NOTICE and separately licensed component notices remain untouched; no jar/model/third-party document bytes are added to source or public fixtures. The fixture generator's text/pixels are original synthetic test material.
