#!/usr/bin/env python3

"""
Tests for Z-Library domain failover.

Run: python3 -m unittest tests.test_zlibrary_domains -v
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "python_scripts"))

import requests
from Zlibrary import Zlibrary, ZlibraryDomainError


def ok_response(payload):
    """A mocked requests.Response whose .json() returns payload"""
    resp = MagicMock()
    resp.json.return_value = payload
    return resp


def html_response():
    """A mocked requests.Response with a non-JSON body (anti-bot challenge page)"""
    resp = MagicMock()
    resp.json.side_effect = ValueError("Expecting value: line 1 column 1 (char 0)")
    return resp


class TestDomainFailover(unittest.TestCase):
    """Test the request-layer domain rotation"""

    def setUp(self):
        # Isolate HOME so a real domain cache file can't add candidates
        self.tmpdir = tempfile.mkdtemp()
        self.env_patcher = patch.dict(os.environ, {"HOME": self.tmpdir})
        self.env_patcher.start()
        self.z = Zlibrary()
        self.payload = {"success": 1}

    def tearDown(self):
        self.env_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def request_with_failover(self, method="get", path="/eapi/info"):
        return self.z._Zlibrary__requestWithFailover(method, path)

    @patch("Zlibrary.requests.request")
    def test_success_on_first_domain(self, mock_request):
        mock_request.return_value = ok_response(self.payload)
        result = self.request_with_failover()
        self.assertEqual(result, self.payload)
        self.assertEqual(mock_request.call_count, 1)
        url = mock_request.call_args[0][1]
        self.assertEqual(url, f"https://{Zlibrary.SEED_DOMAINS[0]}/eapi/info")

    @patch("Zlibrary.requests.request")
    def test_rotates_on_connection_error(self, mock_request):
        mock_request.side_effect = [
            requests.exceptions.ConnectionError("boom"),
            ok_response(self.payload),
        ]
        result = self.request_with_failover()
        self.assertEqual(result, self.payload)
        url = mock_request.call_args[0][1]
        self.assertEqual(url, f"https://{Zlibrary.SEED_DOMAINS[1]}/eapi/info")

    @patch("Zlibrary.requests.request")
    def test_rotates_on_non_json_response(self, mock_request):
        mock_request.side_effect = [html_response(), ok_response(self.payload)]
        result = self.request_with_failover()
        self.assertEqual(result, self.payload)
        self.assertEqual(mock_request.call_count, 2)

    @patch("Zlibrary.requests.request")
    def test_working_domain_is_sticky(self, mock_request):
        mock_request.side_effect = [
            requests.exceptions.ConnectionError("boom"),
            ok_response(self.payload),
            ok_response(self.payload),
        ]
        self.request_with_failover()
        self.request_with_failover()
        # Third call went straight to the second domain, no re-probe of the first
        self.assertEqual(mock_request.call_count, 3)
        url = mock_request.call_args[0][1]
        self.assertEqual(url, f"https://{Zlibrary.SEED_DOMAINS[1]}/eapi/info")

    @patch("Zlibrary.requests.request")
    def test_all_domains_fail_raises(self, mock_request):
        mock_request.side_effect = requests.exceptions.ConnectionError("boom")
        with self.assertRaises(ZlibraryDomainError) as ctx:
            self.request_with_failover()
        for domain in Zlibrary.SEED_DOMAINS:
            self.assertIn(domain, str(ctx.exception))
        self.assertEqual(mock_request.call_count, len(Zlibrary.SEED_DOMAINS))

    @patch("Zlibrary.requests.request")
    def test_requests_use_timeout(self, mock_request):
        mock_request.return_value = ok_response(self.payload)
        self.request_with_failover()
        self.assertEqual(
            mock_request.call_args[1]["timeout"], Zlibrary.REQUEST_TIMEOUT
        )

    @patch("Zlibrary.requests.request")
    def test_pinned_domain_disables_failover(self, mock_request):
        mock_request.side_effect = requests.exceptions.ConnectionError("boom")
        z = Zlibrary(domain="pinned.example")
        with self.assertRaises(ZlibraryDomainError):
            z._Zlibrary__requestWithFailover("get", "/eapi/info")
        self.assertEqual(mock_request.call_count, 1)
        url = mock_request.call_args[0][1]
        self.assertEqual(url, "https://pinned.example/eapi/info")


if __name__ == "__main__":
    unittest.main()
