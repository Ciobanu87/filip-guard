"""Offline dependency bootstrap regression; pinned content validation retained."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import zipfile
from tests.real_wordpress import download

class FixtureDownloadTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        archive=BytesIO()
        with zipfile.ZipFile(archive,'w') as stream:stream.writestr('wordpress/index.php','<?php // fixture')
        self.archive=archive.getvalue();self.cli=b'fixture-phar'
        self.dependencies=(('wordpress.zip',download.DEPENDENCIES[0][1],sha256(self.archive).hexdigest()),
                           ('wp-cli.phar',download.DEPENDENCIES[1][1],sha256(self.cli).hexdigest()))
        self.requests=[]
    def fetch(self,url,*,timeout):
        self.requests.append(url)
        return BytesIO(self.cli if urlsplit(url).path.endswith('.phar') else self.archive)
    def test_fresh_release_redirect_preserves_pinned_path_and_verified_artifacts(self):
        for name in ('one','two'):
            with patch.object(download,'DEPENDENCIES',self.dependencies),patch.object(download,'urlopen',side_effect=self.fetch):
                download.main(self.root/name)
            self.assertEqual((self.root/name/'wp-cli.phar').read_bytes(),self.cli)
            self.assertTrue((self.root/name/'wordpress/index.php').is_file())
        releases=[u for u in self.requests if urlsplit(u).path.endswith('.phar')]
        self.assertEqual(len(releases),2);self.assertNotEqual(releases[0],releases[1])
        for url in releases:
            self.assertEqual(url.split('?')[0],download.DEPENDENCIES[1][1])
        self.assertEqual([u for u in self.requests if 'wordpress.org' in u],[download.DEPENDENCIES[0][1]]*2)
    def test_cache_bypass_does_not_accept_tampered_dependency(self):
        def tampered(url,*,timeout):
            if urlsplit(url).path.endswith('.phar'):return BytesIO(b'tampered')
            return self.fetch(url,timeout=timeout)
        with patch.object(download,'DEPENDENCIES',self.dependencies),patch.object(download,'urlopen',side_effect=tampered):
            with self.assertRaisesRegex(RuntimeError,'checksum mismatch'):download.main(self.root/'rejected')
        self.assertFalse((self.root/'rejected/wp-cli.phar').exists())
        self.assertFalse((self.root/'rejected/wordpress/index.php').exists())
    def test_expired_redirect_error_is_not_retried(self):
        from urllib.error import HTTPError
        def unavailable(url,*,timeout):
            self.requests.append(url)
            if urlsplit(url).path.endswith('.phar'):raise HTTPError(url,618,'jwt:expired',None,None)
            return BytesIO(self.archive)
        with patch.object(download,'DEPENDENCIES',self.dependencies),patch.object(download,'urlopen',side_effect=unavailable):
            with self.assertRaises(HTTPError):download.main(self.root/'expired')
        self.assertEqual(len([u for u in self.requests if urlsplit(u).path.endswith('.phar')]),1)
