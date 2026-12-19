from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile

from packages import inspect_vfdn, pack, load_pack
from vned import Runtime, Error

ROOT = Path(__file__).resolve().parents[1]


class LanguageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def output(self, code):
        result = StringIO()
        with redirect_stdout(result):
            Runtime(self.root).run(code, 'sample.vn')
        return result.getvalue().strip()

    def test_legacy_and_quoted_text(self):
        self.assertEqual(self.output('''
SET n 0
WHILE n < 3 DO ADD n 1
DEF greet PRINT "hello  n"
IF n == 3 THEN greet
IF "x THEN y" == "x THEN y" THEN PRINT n
'''), 'hello  n\n3')

    def test_recursion_and_scope(self):
        self.assertEqual(self.output('''
SET n 90
DEF factorial(n)
  IF n <= 1
    RETURN 1
  ELSE
    RETURN n * factorial(n - 1)
  END
END
PRINT factorial(6)
PRINT n
'''), '720\n90')

    def test_loops_collections_and_io(self):
        self.assertEqual(self.output('''
SET record {"values":[]}
SET odds []
FOR x IN range(10)
  IF x % 2 == 0 THEN CONTINUE
  IF x > 5 THEN BREAK
  APPEND odds x
END
PUT record, "values", odds
WRITE "data.json", json(record)
READ data "data.json"
PRINT parse(data)["values"][1:]
'''), '[3, 5]')

    def test_recovery(self):
        self.assertEqual(self.output('TRY\nPRINT 1/0\nCATCH problem\nPRINT problem\nEND'),
                         'sample.vn:2: division by zero')
        for code in ('PRINT unknown', 'IF true', 'SET x 1+', 'PRINT __import__("os")',
                     'PRINT (1).__class__', 'WRITE "../bad.txt", "x"'):
            with self.assertRaisesRegex(Error, 'sample.vn:1'):
                self.output(code)

    def test_source_and_bundle(self):
        path = self.root / 'demo.vnedpack'
        pack(ROOT/'examples', path)
        self.assertEqual(len(load_pack(path)), 2)
        for source in [ROOT/'examples/main.vned',path]:
            output = subprocess.check_output([sys.executable, ROOT/'vned.py',source], text=True)
            self.assertIn('Total: 55', output)
        script = self.root/'some file.vn'
        script.write_text('PRINT args[0]')
        result = subprocess.check_output([sys.executable, ROOT/'vned.py','--',script,'ok'],text=True)
        self.assertEqual(result.strip(), 'ok')

    def test_bundle_rejects_paths(self):
        path = self.root/'bad.vnedpack'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('main.vned','EXIT')
            archive.writestr('../extra.vned','EXIT')
        with self.assertRaises(ValueError):
            load_pack(path)

    def test_data_only_vfdn(self):
        path = self.root/'package.vfdn'
        data = b'WRITE "bad.txt", "never"'
        header = json.dumps(dict(format='vfdn',version=1,directories=[],files=[
            dict(path='main.vned',size=len(data),sha256=hashlib.sha256(data).hexdigest())
        ])).encode()
        prefix = b'VFDNPK1\n'+len(header).to_bytes(4,'little')+header
        path.write_bytes(prefix+data)
        self.assertEqual(inspect_vfdn(path)['files'][0]['size'], len(data))
        self.assertFalse((self.root/'bad.txt').exists())
        for corrupt in (data[:-1],data+b'x',b'x'+data[1:]):
            path.write_bytes(prefix+corrupt)
            with self.assertRaises(ValueError):
                inspect_vfdn(path)
