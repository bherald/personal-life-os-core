"""Synthetic-only citation boundaries; optional native cases use installed artifacts."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = Path(os.environ.get('PLOS_PDF_ADAPTER', ROOT / 'scripts/tldr-tools/retrieval.py'))
spec = importlib.util.spec_from_file_location('pdf_retrieval', ADAPTER)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
spec = importlib.util.spec_from_file_location('pdf_cases', ROOT / 'tests/Fixtures/pdf_source_cases.py')
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)


def document():
    return {'number of pages': 1, 'kids': [{'content': 'Exact\noriginal \u00e9 text',
            'page number': 1, 'bounding box': [48, 680, 210, 720]}]}


def metadata(pages=1, rotation=0, crop='0 0 612 792'):
    return ('Pages: ' + str(pages) + '\n' + ''.join(
        f'Page {p} rot: {rotation}\nPage {p} MediaBox: 0 0 612 792\nPage {p} CropBox: {crop}\n'
        for p in range(1, pages + 1))).encode()


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        fixtures.make(self.root)
        self.source = self.root / 'ordinary.pdf'

    def tearDown(self):
        self.temporary.cleanup()

    def bundle(self, doc=None, geometry=None):
        return adapter.pdf_citations(doc or document(), self.source, 'a' * 64, 'b' * 64,
                                     {1: [0, 0, 612, 792]} if geometry is None else geometry,
                                     'page_geometry_unavailable')

    def test_exact_text_hash_pointer_page_and_coordinate_contract(self):
        doc = document()
        before = copy.deepcopy(doc)
        item = self.bundle(doc)['citations'][0]
        self.assertEqual('Exact\noriginal \u00e9 text', item['text'])
        self.assertEqual(hashlib.sha256(item['text'].encode()).hexdigest(), item['text_sha256'])
        self.assertEqual('/kids/0', item['json_pointer'])
        self.assertEqual('#page=1', item['source_fragment'])
        self.assertEqual([48, 680, 210, 720], item['bbox'])
        self.assertEqual(before, doc)

    def test_invalid_boxes_never_become_positioned(self):
        for box in [[1, 2, 1, 3], [4, 2, 1, 3], [1, 2, 3], [True, 2, 3, 4],
                    [float('nan'), 2, 3, 4], [1, 2, float('inf'), 4], [-1, 2, 3, 4],
                    [1, 2, 613, 4], [1, 2, 3, 793], '1,2,3,4']:
            with self.subTest(box=box):
                doc = document(); doc['kids'][0]['bounding box'] = box
                citation = self.bundle(doc)['citations'][0]
                self.assertEqual('page_only', citation['region_status'])
                self.assertNotIn('bbox', citation)
                self.assertEqual('partial', self.bundle(doc)['status'])

    def test_invalid_page_never_generates_a_false_source_link(self):
        for page in [0, -1, 2, True, 1.0, '1', None]:
            with self.subTest(page=page):
                doc = document(); doc['kids'][0]['page number'] = page
                result = self.bundle(doc)
                self.assertEqual([], result['citations'])
                self.assertEqual('invalid_page', result['refused_text_locations'][0]['reason'])

    def test_invalid_page_count_refuses(self):
        for count in [0, -1, True, 1.0, '1', None]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                adapter.pdf_citations({'number of pages': count}, self.source, 'a', 'b', {}, 'unavailable')

    def test_unknown_geometry_stays_page_only_and_preserves_quote(self):
        result = self.bundle(geometry={})
        self.assertEqual('page_only', result['citations'][0]['region_status'])
        self.assertEqual('page_geometry_unavailable', result['citations'][0]['region_reason'])
        self.assertEqual(document()['kids'][0]['content'], result['citations'][0]['text'])

    def test_nested_element_pointer_escapes_without_inheriting_false_pages(self):
        doc = {'number of pages': 1, 'a/b~': [document()['kids'][0]], 'kids': [{'content': 'unpositioned'}]}
        result = self.bundle(doc)
        self.assertEqual('/a~1b~0/0', result['citations'][0]['json_pointer'])
        self.assertEqual('/kids/0', result['refused_text_locations'][0]['json_pointer'])

    def test_missing_text_is_not_ocr_success_or_complete_document_evidence(self):
        result = self.bundle({'number of pages': 2, 'kids': []})
        self.assertEqual('no_native_text', result['status'])
        self.assertEqual([1, 2], result['pages_without_native_text'])
        self.assertEqual('not_run_unqualified', result['ocr'])

    def test_native_text_on_one_page_does_not_hide_a_missing_second_page(self):
        doc = document(); doc['number of pages'] = 2
        self.assertEqual('partial', self.bundle(doc)['status'])
        self.assertEqual([2], self.bundle(doc)['pages_without_native_text'])

    def test_metadata_source_count_mismatch_refuses(self):
        with patch.object(adapter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, metadata(2), b'')):
            with self.assertRaisesRegex(ValueError, 'page counts differ'):
                adapter.pdf_geometry(self.source, 1, 5)

    def test_rotated_cropped_nonzero_origin_and_missing_metadata_never_claim_geometry(self):
        samples = [metadata(rotation=90), metadata(crop='10 0 612 792'),
                   metadata().replace(b'MediaBox: 0 0', b'MediaBox: -10 0'), b'Pages: 1\n']
        for raw in samples:
            with self.subTest(raw=raw), patch.object(adapter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, raw, b'')):
                self.assertEqual({}, adapter.pdf_geometry(self.source, 1, 5)[0])
        with patch.object(adapter.subprocess, 'run', side_effect=FileNotFoundError()):
            self.assertEqual(({}, 'page_geometry_unavailable'), adapter.pdf_geometry(self.source, 1, 5))

    def test_real_metadata_shape_is_qualified(self):
        with patch.object(adapter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, metadata(), b'')):
            self.assertEqual({1: [0, 0, 612, 792]}, adapter.pdf_geometry(self.source, 1, 5)[0])

    def prepare_run(self, name='ordinary'):
        runtime = self.root / 'runtime'; runtime.mkdir()
        (runtime / 'engine.jar').write_bytes(b'synthetic fake engine')
        manifest = {'hister': {'binary': 'unused'}, 'opendataloader': {'jar': 'engine.jar', 'version': 'synthetic',
                    'sha256': hashlib.sha256((runtime / 'engine.jar').read_bytes()).hexdigest()}}
        (runtime / 'retrieval-manifest.json').write_text(json.dumps(manifest))
        if name != 'ordinary':
            (self.root / (name + '.pdf')).write_bytes(self.source.read_bytes())
        return argparse.Namespace(root=str(runtime), action='pdf', file=str(self.root / (name + '.pdf')),
                                  output=str(self.root / 'output'))

    def fake_engine(self, args, **kwargs):
        if args[0] == 'java':
            output = Path(args[args.index('--output-dir') + 1]); source = Path(args[-1])
            (output / (source.stem + '.json')).write_text(json.dumps(document()))
            (output / (source.stem + '.txt')).write_text('whole synthetic extraction')
            self.assertEqual('off', args[args.index('--hybrid') + 1])
            self.assertIn('--content-safety-off', args)
            return subprocess.CompletedProcess(args, 0, b'', b'')
        self.assertEqual('pdfinfo', args[0])
        return subprocess.CompletedProcess(args, 0, metadata(), b'')

    def test_runtime_receipt_binds_original_raw_json_and_all_derived_files(self):
        args = self.prepare_run()
        original = self.source.read_bytes()
        with patch.object(adapter.subprocess, 'run', side_effect=self.fake_engine):
            self.assertEqual(0, adapter.run(args))
        output = Path(args.output)
        receipt = json.loads((output / 'receipt.json').read_text())
        bundle = json.loads((output / receipt['citations_file']).read_text())
        self.assertEqual(hashlib.sha256(original).hexdigest(), receipt['source_sha256'])
        self.assertEqual(receipt['source_sha256'], bundle['source']['sha256'])
        self.assertEqual(hashlib.sha256(ADAPTER.read_bytes()).hexdigest(), receipt['adapter_sha256'])
        self.assertEqual(receipt['output_sha256']['ordinary.json'], bundle['extraction_sha256'])
        for name, digest in receipt['output_sha256'].items():
            self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(original, self.source.read_bytes())
        self.assertEqual(0o700, output.stat().st_mode & 0o777)

    def test_source_changes_during_extraction_or_metadata_refuse_citation_publication(self):
        for stage in ['java', 'pdfinfo']:
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as _:
                if (self.root / 'runtime').exists():
                    import shutil
                    shutil.rmtree(self.root / 'runtime'); shutil.rmtree(self.root / 'output')
                args = self.prepare_run()
                def changed(command, **kwargs):
                    result = self.fake_engine(command, **kwargs)
                    if command[0] == stage:
                        self.source.write_bytes(self.source.read_bytes() + b' changed')
                    return result
                with patch.object(adapter.subprocess, 'run', side_effect=changed):
                    with self.assertRaisesRegex(ValueError, 'source changed'):
                        adapter.run(args)
                self.assertFalse((Path(args.output) / '.plos/source-citations.json').exists())

    def test_missing_and_changed_installed_artifact_refuse_before_output_or_process(self):
        args = self.prepare_run(); jar = Path(args.root) / 'engine.jar'
        for remove in [False, True]:
            if remove: jar.unlink()
            else: jar.write_bytes(b'changed')
            with self.subTest(remove=remove), patch.object(adapter.subprocess, 'run') as process:
                with self.assertRaises(ValueError): adapter.run(args)
                process.assert_not_called()
                self.assertFalse(Path(args.output).exists())

    def test_source_names_cannot_overwrite_raw_extraction_with_adapter_receipts(self):
        for name in ['receipt', 'source-citations']:
            with self.subTest(name=name):
                if (self.root / 'runtime').exists():
                    import shutil
                    shutil.rmtree(self.root / 'runtime'); shutil.rmtree(self.root / 'output')
                args = self.prepare_run(name)
                with patch.object(adapter.subprocess, 'run', side_effect=self.fake_engine): adapter.run(args)
                self.assertEqual(document(), json.loads((Path(args.output) / (name + '.json')).read_text()))
                self.assertTrue((Path(args.output) / '.plos/source-citations.json').is_file())

    def test_failed_engine_keeps_existing_fallback_and_no_citation_success(self):
        args = self.prepare_run()
        with patch.object(adapter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 3, b'', b'failed')):
            self.assertEqual(3, adapter.run(args))
        receipt = json.loads((Path(args.output) / 'receipt.json').read_text())
        self.assertEqual('failed', receipt['status'])
        self.assertNotIn('citations_status', receipt)
        self.assertFalse((Path(args.output) / '.plos/source-citations.json').exists())

    def test_pdf_dispatch_uses_deployed_source_with_existing_runtime_artifacts(self):
        config = json.loads((ROOT / 'resources/tldr-tools/runtime.json').read_text())
        artifact = self.root / config['runtime_root'] / config['retrieval']
        artifact.mkdir(parents=True)
        (artifact / 'retrieval.py').write_text('old installed adapter')
        with patch.object(Path, 'home', return_value=self.root), patch.object(sys, 'argv', ['plos-pdf', 'input.pdf', '--output', 'new']), patch.object(os, 'execvp') as execute:
            exec(compile((ROOT / 'scripts/tldr-tools/run.py').read_text(), str(ROOT / 'scripts/tldr-tools/run.py'), 'exec'), {'__file__': str(ROOT / 'scripts/tldr-tools/run.py'), '__name__': '__main__'})
            command = execute.call_args.args[1]
        self.assertEqual(str(ROOT / 'scripts/tldr-tools/retrieval.py'), command[1])
        self.assertEqual(str(artifact), command[3])
        self.assertEqual(['pdf', 'input.pdf', '--output', 'new'], command[4:])

    def test_hister_dispatch_is_unchanged(self):
        config = json.loads((ROOT / 'resources/tldr-tools/runtime.json').read_text())
        artifact = self.root / config['runtime_root'] / config['retrieval']
        artifact.mkdir(parents=True)
        (artifact / 'retrieval.py').write_text('old installed adapter')
        with patch.object(Path, 'home', return_value=self.root), patch.object(sys, 'argv', ['plos-hister', 'search', 'query']), patch.object(os, 'execvp') as execute:
            exec(compile((ROOT / 'scripts/tldr-tools/run.py').read_text(), str(ROOT / 'scripts/tldr-tools/run.py'), 'exec'), {'__file__': str(ROOT / 'scripts/tldr-tools/run.py'), '__name__': '__main__'})
            command = execute.call_args.args[1]
        self.assertEqual(str(artifact / 'retrieval.py'), command[1])
        self.assertEqual(['hister-search', 'query'], command[4:])

    def test_expired_hash_budget_does_not_continue_or_reset_clock(self):
        with patch.object(adapter.time, 'monotonic', return_value=10):
            with self.assertRaises(TimeoutError): adapter.sha256_file(self.source, 9)


@unittest.skipUnless(os.environ.get('PLOS_PDF_NATIVE_ROOT'), 'Explicit installed native runtime required; no download')
class NativeCases(unittest.TestCase):
    def extract(self, name):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        root = Path(temporary.name); fixtures.make(root); source = root / (name + '.pdf')
        original = source.read_bytes(); output = root / 'output'
        command = ['python3', str(ADAPTER), '--root', os.environ['PLOS_PDF_NATIVE_ROOT'], 'pdf', str(source), '--output', str(output)]
        result = subprocess.run(command, capture_output=True, timeout=125)
        self.assertEqual(0, result.returncode, result.stderr.decode())
        receipt = json.loads(result.stdout)
        self.assertIn('citations_file', receipt, 'Existing extraction lacks source citation binding')
        bundle = json.loads((output / receipt['citations_file']).read_text())
        raw = json.loads((output / (name + '.json')).read_text())
        self.assertEqual(original, source.read_bytes())
        self.assertEqual(hashlib.sha256(original).hexdigest(), bundle['source']['sha256'])
        return bundle, raw

    def test_ordinary_text_two_pages(self):
        bundle, raw = self.extract('ordinary')
        self.assertEqual('positioned', bundle['status'])
        self.assertEqual([1, 2], [x['page'] for x in bundle['citations']])
        self.assertEqual([x['content'] for x in raw['kids']], [x['text'] for x in bundle['citations']])
        self.assertIn('Independent evidence on page two.', bundle['citations'][1]['text'])

    def test_layout_keeps_two_distinct_regions_and_full_quotes(self):
        bundle, raw = self.extract('layout')
        self.assertEqual('positioned', bundle['status'])
        self.assertEqual(2, len(bundle['citations']))
        self.assertEqual([x['content'] for x in raw['kids']], [x['text'] for x in bundle['citations']])
        self.assertLess(bundle['citations'][0]['bbox'][2], 300)
        self.assertGreaterEqual(bundle['citations'][1]['bbox'][0], 330)

    def test_scanned_native_only_is_an_explicit_ocr_hold(self):
        bundle, raw = self.extract('scanned')
        self.assertEqual('no_native_text', bundle['status'])
        self.assertEqual('not_run_unqualified', bundle['ocr'])
        self.assertEqual([], bundle['citations'])
        self.assertEqual([1], bundle['pages_without_native_text'])
        self.assertEqual('image', raw['kids'][0]['type'])


if __name__ == '__main__':
    unittest.main()
