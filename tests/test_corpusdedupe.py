import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import corpusdedupe


class ShingleTests(unittest.TestCase):
    def test_short_paragraph_has_one_shingle(self):
        hashes = corpusdedupe.shingle_hashes(['alpha', 'beta'], 5)
        self.assertEqual(len(hashes), 1)

    def test_jaccard_identical_sets(self):
        left = corpusdedupe.shingle_hashes(['a', 'b', 'c'], 2)
        right = corpusdedupe.shingle_hashes(['a', 'b', 'c'], 2)
        self.assertEqual(corpusdedupe.jaccard(left, right), 1.0)

    def test_split_paragraphs_ignores_blank_blocks(self):
        text = 'one\n\n  \n\ntwo\n'
        self.assertEqual(corpusdedupe.split_paragraphs(text), ['one', 'two'])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.corpus = self.root / 'corpus'
        self.corpus.mkdir()

    def tearDown(self):
        self.tempdir.cleanup()

    def run_cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = corpusdedupe.main(
                [str(self.corpus), '--db', str(self.root / 'index.sqlite'), *args]
            )
        return code, output.getvalue()

    def test_reports_duplicate_paragraphs(self):
        (self.corpus / 'webhooks.txt').write_text(
            'Webhook payloads include an event id and a delivery timestamp.\n\n'
            'Webhook payloads include an event id and a delivery timestamp.\n',
            encoding='utf-8',
        )
        code, output = self.run_cli('--json', '--shingle', '3')
        self.assertEqual(code, 0)
        report = json.loads(output)
        self.assertEqual(report['scanned'], 2)
        self.assertEqual(report['kept'], 1)
        self.assertEqual(report['duplicates'][0]['similarity'], 1.0)

    def test_threshold_keeps_distinct_paragraphs(self):
        (self.corpus / 'payloads.txt').write_text(
            'The webhook payload contains an event id and a timestamp.\n\n'
            'Retries reuse the event id so consumers can discard duplicates.\n',
            encoding='utf-8',
        )
        code, output = self.run_cli('--json', '--threshold', '0.95')
        self.assertEqual(code, 0)
        report = json.loads(output)
        self.assertEqual(report['kept'], 2)
        self.assertEqual(report['duplicates'], [])

    def test_rejects_zero_shingle_size(self):
        with self.assertRaises(SystemExit) as caught:
            corpusdedupe.main([str(self.corpus), '--shingle', '0'])
        self.assertEqual(caught.exception.code, 2)
