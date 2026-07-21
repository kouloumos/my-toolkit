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


class TestDomainCache(unittest.TestCase):
    """Test cached-domain merge and post-login refresh"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.env_patcher = patch.dict(os.environ, {"HOME": self.tmpdir})
        self.env_patcher.start()
        self.cache_file = (
            Path(self.tmpdir) / ".config" / "my-toolkit" / "zlibrary_domains.json"
        )

    def tearDown(self):
        self.env_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def write_cache(self, domains, age_seconds=0):
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_file, "w") as f:
            json.dump({"domains": domains, "updated": time.time()}, f)
        if age_seconds:
            mtime = time.time() - age_seconds
            os.utime(self.cache_file, (mtime, mtime))

    def test_no_cache_uses_seed_list(self):
        z = Zlibrary()
        self.assertEqual(z._Zlibrary__candidates, Zlibrary.SEED_DOMAINS)

    def test_cached_domains_extend_seed_list(self):
        # One new domain plus one already in the seed list (must not duplicate)
        self.write_cache(["extra.example", Zlibrary.SEED_DOMAINS[0]])
        z = Zlibrary()
        self.assertEqual(
            z._Zlibrary__candidates, Zlibrary.SEED_DOMAINS + ["extra.example"]
        )

    def test_corrupt_cache_is_ignored(self):
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache_file.write_text("not json{")
        z = Zlibrary()
        self.assertEqual(z._Zlibrary__candidates, Zlibrary.SEED_DOMAINS)

    def test_refresh_writes_cache(self):
        z = Zlibrary()
        api_response = {
            "success": 1,
            "domains": [
                {"domain": "fresh.example", "contentAvailable": True},
                {"domain": "dead.example", "contentAvailable": False},
            ],
        }
        with patch.object(Zlibrary, "getDomains", return_value=api_response):
            z._Zlibrary__refreshDomainCache()
        with open(self.cache_file) as f:
            cached = json.load(f)
        self.assertEqual(cached["domains"], ["fresh.example"])
        self.assertIn("updated", cached)

    def test_refresh_skipped_when_cache_fresh(self):
        self.write_cache(["cached.example"])
        z = Zlibrary()
        with patch.object(Zlibrary, "getDomains") as mock_domains:
            z._Zlibrary__refreshDomainCache()
        mock_domains.assert_not_called()

    def test_refresh_runs_when_cache_stale(self):
        self.write_cache(
            ["cached.example"], age_seconds=Zlibrary.DOMAIN_CACHE_MAX_AGE + 60
        )
        z = Zlibrary()
        api_response = {
            "success": 1,
            "domains": [{"domain": "fresh.example", "contentAvailable": True}],
        }
        with patch.object(Zlibrary, "getDomains", return_value=api_response):
            z._Zlibrary__refreshDomainCache()
        with open(self.cache_file) as f:
            self.assertEqual(json.load(f)["domains"], ["fresh.example"])

    def test_refresh_failure_is_swallowed(self):
        z = Zlibrary()
        with patch.object(
            Zlibrary, "getDomains", side_effect=ZlibraryDomainError("all down")
        ):
            z._Zlibrary__refreshDomainCache()  # must not raise
        self.assertFalse(self.cache_file.exists())

    def test_login_triggers_refresh(self):
        z = Zlibrary()
        login_response = {
            "success": 1,
            "user": {
                "email": "a@b.c",
                "name": "n",
                "kindle_email": "",
                "id": 1,
                "remix_userkey": "key",
            },
        }
        with patch.object(Zlibrary, "_Zlibrary__refreshDomainCache") as mock_refresh:
            z._Zlibrary__setValues(login_response)
        mock_refresh.assert_called_once()

    def test_failed_login_does_not_refresh(self):
        z = Zlibrary()
        with patch.object(Zlibrary, "_Zlibrary__refreshDomainCache") as mock_refresh:
            z._Zlibrary__setValues({"success": 0})
        mock_refresh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
