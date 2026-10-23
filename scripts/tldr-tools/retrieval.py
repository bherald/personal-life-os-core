#!/usr/bin/env python3
"""Explicit local reference collection and PDF extraction for PLOS."""
import argparse
import hashlib
import math
from contextlib import closing
import json
import http.client
import re
import socket
import stat
from urllib.parse import quote
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time



class LocalHister(http.client.HTTPConnection):
    """Use upstream HTTP API over its native private Unix socket; never TCP."""
    def __init__(self, root):
        super().__init__('localhost', timeout=15)
        self.root = root

    def connect(self):
        path = self.root / 'hister.sock'
        info = path.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('Private Hister socket unavailable')
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(path))


def local_request(root, method, path, data=None):
    credential = root / 'hister-token'
    info = credential.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Private Hister credential unavailable')
    token = credential.read_text().strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
        raise ValueError('Invalid local credential')
    with closing(LocalHister(root)) as connection:
        connection.request(method, path, json.dumps(data) if data is not None else None,
                           {'X-Access-Token': token, 'Origin': 'hister://', 'Content-Type': 'application/json'})
        response = connection.getresponse()
        payload = response.read()
        if not 200 <= response.status < 300:
            raise ValueError('Local Hister request failed: HTTP ' + str(response.status))
        return json.loads(payload)


def sha256_file(path, deadline=None):
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("PDF evidence deadline reached")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("PDF evidence deadline reached")
            digest.update(block)
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("PDF evidence deadline reached")
    return digest.hexdigest()


def source_identity(path):
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def pdf_geometry(source, pages, timeout, log_path=None):
    """Use existing Poppler metadata only; unfamiliar geometry stays page-only."""
    command = ["pdfinfo", "-f", "1", "-l", str(pages), "-box", str(source)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout,
                                env={"PATH": os.environ.get("PATH", ""), "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as error:
        if log_path is not None:
            log_path.write_text(json.dumps({"command": command, "status": "unavailable",
                                            "reason": type(error).__name__}))
        return {}, "page_geometry_unavailable"
    if log_path is not None:
        log_path.write_text(json.dumps({"command": command, "exit_code": result.returncode,
                                       "stdout": result.stdout.decode("utf-8", errors="replace"),
                                       "stderr": result.stderr.decode("utf-8", errors="replace")}))
    raw = result.stdout.decode("utf-8", errors="replace")
    count = re.search(r"^Pages:\s+(\d+)\s*$", raw, re.MULTILINE)
    if result.returncode != 0 or count is None:
        return {}, "page_geometry_unavailable"
    if int(count[1]) != pages:
        raise ValueError("Source/extraction PDF page counts differ")
    geometry = {}
    for page in range(1, pages + 1):
        fields = {}
        for kind in ("MediaBox", "CropBox"):
            match = re.search(r"^Page\s+" + str(page) + r"\s+" + kind + r":\s+([^\n]+)$", raw, re.MULTILINE)
            try:
                fields[kind] = [float(x) for x in match[1].split()] if match else []
            except ValueError:
                fields[kind] = []
        rotation = re.search(r"^Page\s+" + str(page) + r"\s+rot:\s+(-?\d+)\s*$", raw, re.MULTILINE)
        box = fields["MediaBox"]
        if (rotation and rotation[1] == "0" and len(box) == 4
                and all(math.isfinite(x) for x in box) and box[:2] == [0, 0]
                and box[2] > 0 and box[3] > 0 and box == fields["CropBox"]):
            geometry[page] = box
    return geometry, "page_geometry_unqualified"


def pdf_citations(document, source, source_hash, extraction_hash, geometry, geometry_reason):
    """Bind extracted text regions, without normalizing text or inventing OCR."""
    pages = document.get("number of pages")
    if type(pages) is not int or pages < 1:
        raise ValueError("Invalid extracted PDF page count")
    citations, refused, text_pages = [], [], set()

    def walk(value, pointer):
        if isinstance(value, dict):
            text = value.get("content")
            if isinstance(text, str) and text.strip():
                page, box = value.get("page number"), value.get("bounding box")
                if type(page) is not int or not 1 <= page <= pages:
                    refused.append({"json_pointer": pointer, "reason": "invalid_page"})
                else:
                    text_pages.add(page)
                    citation = {"json_pointer": pointer, "page": page, "text": text,
                                "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                                "source_fragment": "#page=" + str(page), "region_status": "page_only"}
                    valid = (isinstance(box, list) and len(box) == 4
                             and all(type(x) in (int, float) and math.isfinite(x) for x in box)
                             and box[0] < box[2] and box[1] < box[3])
                    if not valid:
                        citation["region_reason"] = "invalid_bbox"
                    elif page not in geometry:
                        citation["region_reason"] = geometry_reason
                    elif not (geometry[page][0] <= box[0] < box[2] <= geometry[page][2]
                              and geometry[page][1] <= box[1] < box[3] <= geometry[page][3]):
                        citation["region_reason"] = "bbox_outside_page"
                    else:
                        citation.update(region_status="positioned", bbox=box)
                    citations.append(citation)
            for key, child in value.items():
                escaped = key.replace("~", "~0").replace("/", "~1")
                walk(child, pointer + "/" + escaped)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, pointer + "/" + str(index))

    walk(document, "")
    missing = sorted(set(range(1, pages + 1)) - text_pages)
    return {"schema": "plos.pdf_source_citations.v1", "source": {"name": source.name,
            "sha256": source_hash, "bytes": source.stat().st_size}, "extraction_sha256": extraction_hash,
            "page_count": pages, "verified_page_boxes": geometry, "coordinate_system": {"units": "PDF_points", "origin": "bottom_left",
            "order": ["left", "bottom", "right", "top"]}, "citations": citations,
            "refused_text_locations": refused, "pages_without_native_text": missing,
            "ocr": "not_run_unqualified", "status": "no_native_text" if not citations else
            ("partial" if missing or refused or any(c["region_status"] != "positioned" for c in citations)
             else "positioned"), "source_role": "supplemental_evidence_not_fact_approval"}


def run(args):
    root = Path(args.root).resolve()
    manifest = json.loads((root / "retrieval-manifest.json").read_text())
    hister = root / manifest["hister"]["binary"]
    jar = root / manifest["opendataloader"]["jar"]
    config = root / "hister-config.yml"
    if args.action == "init":
        if config.exists() or (root / "hister-token").exists():
            raise ValueError("Configuration already exists; preserve existing state")
        if not 1024 <= args.port <= 65535:
            raise ValueError("Use an unprivileged local port")
        root.mkdir(parents=True, exist_ok=True)
        token = secrets.token_urlsafe(32)
        values = {
            "app": {"directory": str(root / "hister-data"), "title": "PLOS reference recall",
                    "redirect_on_no_results": False, "search_url": "", "public": False,
                    "access_token": token, "log_level": "warning"},
            "server": {"address": "unix:" + str(root / "hister.sock"), "base_url": f"http://127.0.0.1:{args.port}",
                       "database": "db.sqlite3"},
            "indexer": {"directories": []}, "semantic_search": {"enable": False}}
        # JSON is also valid YAML; avoid another parser dependency.
        with config.open("x") as stream:
            os.chmod(config, 0o600)
            json.dump(values, stream, indent=2)
        token_file = root / "hister-token"
        with token_file.open("x") as stream:
            os.chmod(token_file, 0o600)
            stream.write(token + "\n")
        print(json.dumps({"status": "configured", "mcp_url": values["server"]["base_url"] + "/mcp"}))
        return 0
    if args.action.startswith("hister-"):
        if not hister.is_file() or not config.is_file():
            raise ValueError("Hister unavailable; use existing PLOS search or rg, without retry loops")
        command = [str(hister), "--config", str(config)]
        if args.action == "hister-start":
            os.execv(str(hister), command + ["listen"])
        elif args.action == "hister-import":
            if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*', args.source):
                raise ValueError('Use a simple local collection source name')
            paths = [Path(x) for x in args.files]
            if any(not x.is_file() or x.is_symlink() or x.suffix.lower() not in ('.md', '.txt', '.json') for x in paths):
                raise ValueError('Select regular UTF-8 Markdown, text or JSON reference files')
            imported = []
            for path in paths:
                path = path.resolve(strict=True)
                text = path.read_bytes().decode('utf-8')
                result = local_request(root, 'POST', '/api/batch', {'ops': [{
                    'op': 'add', 'url': 'remote-file://' + args.source + quote(str(path)),
                    'title': path.name, 'text': text, 'type': 2, 'processed': True,
                    'label': 'plos-reference', 'updated': int(path.stat().st_mtime)}]})
                statuses = result.get('results', [])
                if len(statuses) != 1 or not 200 <= statuses[0].get('status', 0) < 300:
                    raise ValueError('Reference import was not accepted')
                imported.append(str(path))
            print(json.dumps({'status': 'imported', 'files': imported, 'transport': 'unix'}))
        else:
            query = {'text': args.query, 'limit': 10, 'include_text': True, 'semantic_enabled': False}
            print(json.dumps(local_request(root, 'GET', '/search?query=' + quote(json.dumps(query)))))
        return 0
    if not jar.is_file():
        raise ValueError("OpenDataLoader unavailable; retain existing PLOS PDF/OCR extraction")
    source = Path(args.file).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise ValueError("Select one existing PDF file")
    started = time.monotonic()
    deadline = started + 120
    source_before = source_identity(source)
    source_hash = sha256_file(source, deadline)
    jar_hash = sha256_file(jar, deadline)
    if jar_hash != manifest["opendataloader"]["sha256"]:
        raise ValueError("Pinned OpenDataLoader artifact changed; retain existing PDF/OCR extraction")
    output = Path(args.output).resolve()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    evidence = output / ".plos"
    evidence.mkdir(mode=0o700)
    command = ["java", "-Xmx512m", "-jar", str(jar), "--hybrid", "off", "--format",
               "json,markdown,text", "--content-safety-off", "all", "--include-header-footer",
               "--keep-line-breaks", "--image-output", "off", "--output-dir", str(output), str(source)]
    result = subprocess.run(command, capture_output=True, timeout=max(0.001, deadline - time.monotonic()))
    (output / "extractor.log").write_bytes(result.stderr + result.stdout)
    if source_identity(source) != source_before or sha256_file(source, deadline) != source_hash:
        raise ValueError("PDF source changed during extraction; retain outputs as unqualified evidence")
    receipt = {"tool": "opendataloader-pdf", "version": manifest["opendataloader"]["version"],
               "status": "extracted" if result.returncode == 0 else "failed",
               "exit_code": result.returncode, "seconds": round(time.monotonic() - started, 3),
               "hybrid": False, "source_modified": False, "content_filters": "off",
               "source_sha256": source_hash, "extractor_sha256": jar_hash,
               "adapter_sha256": sha256_file(Path(__file__), deadline),
               "outputs": sorted(x.name for x in output.iterdir())}
    expected = output / (source.stem + ".json")
    if result.returncode == 0:
        document = json.loads(expected.read_text())
        pages = document.get("number of pages")
        if type(pages) is not int or pages < 1:
            raise ValueError("Invalid extracted PDF page count")
        geometry, reason = pdf_geometry(source, pages, max(0.001, min(10, deadline - time.monotonic())),
                                        evidence / "page-geometry.json")
        bundle = pdf_citations(document, source, source_hash, sha256_file(expected, deadline), geometry, reason)
        encoded = json.dumps(bundle, ensure_ascii=False, indent=2)
        if source_identity(source) != source_before or sha256_file(source, deadline) != source_hash:
            raise ValueError("PDF source changed before citation publication")
        (evidence / "source-citations.json").write_text(encoded)
        receipt.update(pages=pages, citations_status=bundle["status"], source_verified_unchanged=True,
                       citations_file=".plos/source-citations.json",
                       fallback="Keep original PDF and existing qualified extraction/OCR; do not infer missing text")
    receipt["output_sha256"] = {str(x.relative_to(output)): sha256_file(x, deadline)
                                for x in output.rglob("*") if x.is_file()}
    receipt["outputs"] = sorted(receipt["output_sha256"])
    # Do not overwrite the extractor's raw JSON for an input called receipt.pdf.
    receipt_path = output / (".plos/receipt.json" if expected.name == "receipt.json" else "receipt.json")
    receipt_path.parent.mkdir(mode=0o700, exist_ok=True)
    receipt["receipt_file"] = str(receipt_path.relative_to(output))
    receipt["seconds"] = round(time.monotonic() - started, 3)
    receipt_path.write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Installed runtime directory")
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init")
    init.add_argument("--port", type=int, default=14433)
    commands.add_parser("hister-start")
    add = commands.add_parser("hister-import")
    add.add_argument("--source", default="plos-approved-reference")
    add.add_argument("files", nargs="+")
    search = commands.add_parser("hister-search")
    search.add_argument("query")
    pdf = commands.add_parser("pdf")
    pdf.add_argument("file")
    pdf.add_argument("--output", required=True)
    try:
        return run(parser.parse_args())
    except (OSError, ValueError, http.client.HTTPException, subprocess.TimeoutExpired) as error:
        print(json.dumps({"status": "unavailable_or_failed", "reason": type(error).__name__,
                          "detail": str(error), "fallback": "Use the existing PLOS search or PDF extraction path"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
