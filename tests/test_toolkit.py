#!/usr/bin/env python3

"""
Test suite for My Toolkit.

This test suite can be run:
1. Directly: python3 -m unittest tests/test_toolkit.py
2. Via pytest: pytest tests/
3. Via nix: nix flake check

Tests are organized into categories:
- Configuration tests
- Service tests
- Network tests
- Integration tests
"""

import unittest
from unittest.mock import patch
import tempfile
import shutil
import sys
import os
from pathlib import Path
import subprocess
import json
from argparse import Namespace
from datetime import datetime, timezone, timedelta

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "python_scripts"))

try:
    from toolkit_utils import ProxyConfig, SSLConfig
    TOOLKIT_UTILS_AVAILABLE = True
except ImportError:
    TOOLKIT_UTILS_AVAILABLE = False

try:
    from importlib import import_module
    _hc_mod = import_module("health-check")
    HealthCheck = _hc_mod.HealthCheck
    HEALTHCHECK_AVAILABLE = True
except (ImportError, Exception):
    HEALTHCHECK_AVAILABLE = False


class TestConfiguration(unittest.TestCase):
    """Test configuration and file management"""

    def test_toolkit_utils_available(self):
        """Test that toolkit_utils module is available"""
        self.assertTrue(TOOLKIT_UTILS_AVAILABLE, "toolkit_utils module should be importable")

    def test_proxy_config_initialization(self):
        """Test ProxyConfig can be initialized"""
        if not TOOLKIT_UTILS_AVAILABLE:
            self.skipTest("toolkit_utils not available")

        config = ProxyConfig()
        self.assertIsNotNone(config)
        self.assertIsInstance(config.enabled, bool)

    def test_ssl_config_initialization(self):
        """Test SSLConfig can be initialized"""
        if not TOOLKIT_UTILS_AVAILABLE:
            self.skipTest("toolkit_utils not available")

        config = SSLConfig()
        self.assertIsNotNone(config)
        self.assertIsInstance(config.verify, bool)

    def test_proxy_config_directory(self):
        """Test that config directory can be created"""
        config_dir = Path.home() / ".config" / "my-toolkit-test"
        config_dir.mkdir(parents=True, exist_ok=True)
        self.assertTrue(config_dir.exists())
        self.assertTrue(config_dir.is_dir())

        # Cleanup
        try:
            config_dir.rmdir()
        except OSError:
            pass  # Directory not empty or doesn't exist


class TestProxyConfiguration(unittest.TestCase):
    """Test proxy configuration functionality"""

    def test_proxy_detection_from_env(self):
        """Test proxy detection from environment variables"""
        if not TOOLKIT_UTILS_AVAILABLE:
            self.skipTest("toolkit_utils not available")

        # Save original env
        original_http = os.environ.get('HTTP_PROXY')

        # Set test proxy
        os.environ['HTTP_PROXY'] = 'http://test-proxy:8080'

        try:
            config = ProxyConfig()
            self.assertTrue(config.enabled)
            self.assertEqual(config.url, 'http://test-proxy:8080')
            self.assertIsNotNone(config.proxies)
            self.assertEqual(config.proxies['http'], 'http://test-proxy:8080')
        finally:
            # Restore original env
            if original_http:
                os.environ['HTTP_PROXY'] = original_http
            else:
                os.environ.pop('HTTP_PROXY', None)

    def test_proxy_disabled_by_default(self):
        """Test that proxy is disabled when not configured"""
        if not TOOLKIT_UTILS_AVAILABLE:
            self.skipTest("toolkit_utils not available")

        # Clear env vars
        original_http = os.environ.pop('HTTP_PROXY', None)
        original_https = os.environ.pop('HTTPS_PROXY', None)

        try:
            # Ensure no config file
            config_file = Path.home() / ".config" / "my-toolkit" / "proxy.json"
            has_config = config_file.exists()

            if not has_config:
                config = ProxyConfig()
                # Only check if no config exists
                self.assertFalse(config.enabled, "Proxy should be disabled without configuration")
        finally:
            # Restore env vars
            if original_http:
                os.environ['HTTP_PROXY'] = original_http
            if original_https:
                os.environ['HTTPS_PROXY'] = original_https


class TestScriptAvailability(unittest.TestCase):
    """Test that scripts are available and executable"""

    @classmethod
    def setUpClass(cls):
        """Set up test fixtures"""
        cls.script_dir = Path(__file__).parent.parent / "python_scripts"

    def test_torrent_exists(self):
        """Test torrent.py exists"""
        script = self.script_dir / "torrent.py"
        self.assertTrue(script.exists(), f"Script should exist: {script}")

    def test_proxy_setup_exists(self):
        """Test proxy-setup.py exists"""
        script = self.script_dir / "proxy-setup.py"
        self.assertTrue(script.exists(), f"Script should exist: {script}")

    def test_health_check_exists(self):
        """Test health-check.py exists"""
        script = self.script_dir / "health-check.py"
        self.assertTrue(script.exists(), f"Script should exist: {script}")

    def test_toolkit_utils_exists(self):
        """Test toolkit_utils.py exists"""
        script = self.script_dir / "toolkit_utils.py"
        self.assertTrue(script.exists(), f"Module should exist: {script}")


class TestScriptHelp(unittest.TestCase):
    """Test that scripts provide help messages"""

    @classmethod
    def setUpClass(cls):
        """Set up test fixtures"""
        cls.script_dir = Path(__file__).parent.parent / "python_scripts"

    def _test_help(self, script_name):
        """Helper to test script help output"""
        script = self.script_dir / script_name
        if not script.exists():
            self.skipTest(f"Script {script_name} not found")

        try:
            # Try to run with --help
            result = subprocess.run(
                [sys.executable, str(script), "--help"],
                capture_output=True,
                text=True,
                timeout=5
            )
            # Help should exit with 0 and produce output
            self.assertEqual(result.returncode, 0, f"{script_name} --help should exit with 0")
            self.assertGreater(len(result.stdout), 0, f"{script_name} --help should produce output")
            self.assertIn("usage:", result.stdout.lower(), f"{script_name} should show usage")
        except subprocess.TimeoutExpired:
            self.fail(f"{script_name} --help timed out")

    def test_proxy_setup_help(self):
        """Test proxy-setup.py provides help"""
        self._test_help("proxy-setup.py")

    def test_health_check_help(self):
        """Test health-check.py provides help"""
        self._test_help("health-check.py")

    def test_torrent_help(self):
        """Test torrent.py provides help"""
        self._test_help("torrent.py")


class TestDependencies(unittest.TestCase):
    """Test that required dependencies are available"""

    def test_requests_available(self):
        """Test that requests module is available"""
        try:
            import requests
            self.assertTrue(True)
        except ImportError:
            self.fail("requests module should be available")

    def test_json_available(self):
        """Test that json module is available"""
        import json
        self.assertTrue(True)

    def test_pathlib_available(self):
        """Test that pathlib is available"""
        from pathlib import Path
        self.assertTrue(True)


class TestIntegration(unittest.TestCase):
    """Integration tests (may require services to be running)"""

    def test_proxy_config_file_format(self):
        """Test proxy configuration file format if it exists"""
        config_file = Path.home() / ".config" / "my-toolkit" / "proxy.json"

        if not config_file.exists():
            self.skipTest("Proxy configuration file not present")

        try:
            with open(config_file, 'r') as f:
                config = json.load(f)

            # Verify expected keys
            self.assertIsInstance(config, dict)
            if "enabled" in config:
                self.assertIsInstance(config["enabled"], bool)
            if "local_port" in config:
                self.assertIsInstance(config["local_port"], int)
                self.assertGreater(config["local_port"], 0)
                self.assertLess(config["local_port"], 65536)

        except json.JSONDecodeError:
            self.fail("Proxy configuration file should be valid JSON")
        except Exception as e:
            self.fail(f"Error reading proxy configuration: {e}")


class TestTorrentCache(unittest.TestCase):
    """Test torrent cache metadata logic"""

    def setUp(self):
        """Create a temporary directory for each test"""
        self.tmpdir = tempfile.mkdtemp()
        self.metadata_dir = Path(self.tmpdir) / "torrents"

        # Ensure 'requests' is available as a mock so torrent-search.py can import
        if 'requests' not in sys.modules:
            from unittest.mock import MagicMock
            sys.modules['requests'] = MagicMock()

        from importlib import import_module
        mod = import_module("torrent")
        self.TorrentCache = mod.TorrentCache
        self.Config = mod.Config

        # Patch Config to use temp directory
        self.config = self.Config()
        self.config.METADATA_DIR = self.metadata_dir
        self.config.METADATA_FILE = self.metadata_dir / "metadata.json"

        self.cache = self.TorrentCache(self.config)

    def tearDown(self):
        """Clean up temporary directory"""
        import shutil
        shutil.rmtree(self.tmpdir)

    def _write_metadata(self, data):
        """Helper to write raw metadata JSON"""
        with open(self.config.METADATA_FILE, 'w') as f:
            json.dump(data, f)

    def _read_metadata(self):
        """Helper to read raw metadata JSON from disk"""
        with open(self.config.METADATA_FILE, 'r') as f:
            return json.load(f)

    # --- get_next_id ---

    def test_get_next_id_empty(self):
        """First ID should be 1 when cache is empty"""
        self.assertEqual(self.cache.get_next_id(), 1)

    def test_get_next_id_increments(self):
        """Next ID should be max(existing) + 1"""
        self._write_metadata({"movies": [
            {"cache_id": 1, "id": 100, "title": "A"},
            {"cache_id": 3, "id": 200, "title": "B"},
        ]})
        self.assertEqual(self.cache.get_next_id(), 4)

    # --- add_movie ---

    def test_add_movie(self):
        """Adding a movie should persist to metadata file"""
        self.cache.add_movie({
            "cache_id": 1, "id": 42, "title": "Test Movie",
            "path": "/tmp/test", "status": "downloading",
        })
        data = self._read_metadata()
        self.assertEqual(len(data["movies"]), 1)
        self.assertEqual(data["movies"][0]["title"], "Test Movie")
        self.assertIn("downloaded_at", data["movies"][0])

    def test_add_movie_duplicate_skipped(self):
        """Adding a movie with the same YTS id should be a no-op"""
        self.cache.add_movie({"cache_id": 1, "id": 42, "title": "First"})
        self.cache.add_movie({"cache_id": 2, "id": 42, "title": "Duplicate"})
        data = self._read_metadata()
        self.assertEqual(len(data["movies"]), 1)
        self.assertEqual(data["movies"][0]["title"], "First")

    # --- update_movie_path ---

    def test_update_movie_path(self):
        """update_movie_path should set path and status to downloaded"""
        self.cache.add_movie({
            "cache_id": 1, "id": 42, "title": "Test",
            "path": "", "status": "downloading",
        })
        self.cache.update_movie_path(1, "/downloads/Movie.2022")
        data = self._read_metadata()
        movie = data["movies"][0]
        self.assertEqual(movie["path"], "/downloads/Movie.2022")
        self.assertEqual(movie["status"], "downloaded")

    def test_update_movie_path_nonexistent(self):
        """update_movie_path with wrong cache_id should not crash"""
        self.cache.add_movie({
            "cache_id": 1, "id": 42, "title": "Test",
            "path": "", "status": "downloading",
        })
        # Should print warning but not raise
        self.cache.update_movie_path(999, "/some/path")
        data = self._read_metadata()
        # Original movie unchanged
        self.assertEqual(data["movies"][0]["path"], "")
        self.assertEqual(data["movies"][0]["status"], "downloading")

    # --- Migration: old "directory" field ---

    def test_migrate_directory_to_path_missing_dir(self):
        """Old 'directory' field should migrate to empty path when dir doesn't exist"""
        self._write_metadata({"movies": [{
            "cache_id": 1, "id": 42, "title": "Old Movie",
            "directory": "1-Old-Movie-2020",
        }]})
        metadata = self.cache.load_metadata()
        movie = metadata["movies"][0]
        self.assertNotIn("directory", movie)
        self.assertEqual(movie["path"], "")
        self.assertEqual(movie["status"], "downloading")

    def test_migrate_directory_to_path_existing_dir(self):
        """Old 'directory' field should migrate to abs path when dir exists"""
        # Create the old-style directory
        old_dir = self.metadata_dir / "1-Old-Movie-2020"
        old_dir.mkdir(parents=True)

        self._write_metadata({"movies": [{
            "cache_id": 1, "id": 42, "title": "Old Movie",
            "directory": "1-Old-Movie-2020",
        }]})
        metadata = self.cache.load_metadata()
        movie = metadata["movies"][0]
        self.assertNotIn("directory", movie)
        self.assertEqual(movie["path"], str(old_dir))
        self.assertEqual(movie["status"], "downloaded")

    def test_migrate_adds_status_to_existing_path_entries(self):
        """Entries with 'path' but no 'status' should get status='downloaded'"""
        self._write_metadata({"movies": [{
            "cache_id": 1, "id": 42, "title": "Movie",
            "path": "/some/path",
        }]})
        metadata = self.cache.load_metadata()
        self.assertEqual(metadata["movies"][0]["status"], "downloaded")

    def test_migrate_drops_directory_when_both_exist(self):
        """If both 'directory' and 'path' exist, drop 'directory'"""
        self._write_metadata({"movies": [{
            "cache_id": 1, "id": 42, "title": "Movie",
            "directory": "old-dir",
            "path": "/new/path",
            "status": "downloaded",
        }]})
        metadata = self.cache.load_metadata()
        movie = metadata["movies"][0]
        self.assertNotIn("directory", movie)
        self.assertEqual(movie["path"], "/new/path")

    def test_migration_persists_to_disk(self):
        """Migration should save the updated metadata back to disk"""
        self._write_metadata({"movies": [{
            "cache_id": 1, "id": 42, "title": "Movie",
            "directory": "1-Movie-2020",
        }]})
        self.cache.load_metadata()
        # Read raw file - should have been rewritten
        raw = self._read_metadata()
        self.assertNotIn("directory", raw["movies"][0])
        self.assertIn("path", raw["movies"][0])
        self.assertIn("status", raw["movies"][0])

    def test_no_migration_no_rewrite(self):
        """If nothing needs migration, metadata file should not be rewritten"""
        data = {"movies": [{
            "cache_id": 1, "id": 42, "title": "Movie",
            "path": "/some/path", "status": "downloaded",
        }]}
        self._write_metadata(data)
        mtime_before = self.config.METADATA_FILE.stat().st_mtime_ns
        self.cache.load_metadata()
        mtime_after = self.config.METADATA_FILE.stat().st_mtime_ns
        self.assertEqual(mtime_before, mtime_after)

    # --- load_metadata edge cases ---

    def test_load_empty_cache(self):
        """Loading with no metadata file should return empty structure"""
        # Remove the file if setUp created it
        if self.config.METADATA_FILE.exists():
            self.config.METADATA_FILE.unlink()
        metadata = self.cache.load_metadata()
        self.assertEqual(metadata, {"movies": []})

    def test_load_corrupted_metadata(self):
        """Corrupted metadata file should return empty structure"""
        with open(self.config.METADATA_FILE, 'w') as f:
            f.write("not valid json{{{")
        metadata = self.cache.load_metadata()
        self.assertEqual(metadata, {"movies": []})


try:
    from worktree import (
        WorktreeConfig,
        get_worktrees_dir,
        resolve_remote,
        get_git_root,
        parse_worktree_list,
        get_managed_worktrees,
        get_branch_context,
        cmd_create,
        cmd_teardown,
        _is_local_ref,
    )
    WORKTREE_AVAILABLE = True
except ImportError:
    WORKTREE_AVAILABLE = False


def _git(*args, cwd):
    """Helper to run git commands in tests."""
    result = subprocess.run(
        ["git"] + list(args),
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def _init_repo(path: Path):
    """Initialize a git repo with an initial commit on 'main' branch."""
    path.mkdir(parents=True, exist_ok=True)
    _git("init", "-b", "main", cwd=path)
    _git("config", "user.email", "test@test.com", cwd=path)
    _git("config", "user.name", "Test", cwd=path)
    (path / "README.md").write_text("initial")
    _git("add", "README.md", cwd=path)
    _git("commit", "-m", "initial commit", cwd=path)


class TestWorktreeConfig(unittest.TestCase):
    """Test WorktreeConfig loading from .worktree.json"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo_path = Path(self.tmpdir) / "repo"
        self.repo_path.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_defaults_when_no_file(self):
        """Config should use defaults when no .worktree.json exists"""
        config = WorktreeConfig(self.repo_path)
        self.assertFalse(config.has_config_file)
        self.assertEqual(config.default_base, "main")
        self.assertEqual(config.default_remote, "auto")
        self.assertEqual(config.copy_files, [".env"])
        self.assertIsNone(config.setup_command)
        self.assertIsNone(config.cleanup_command)

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_loads_from_file(self):
        """Config should load values from .worktree.json"""
        config_data = {
            "copy_files": [".env", "CLAUDE.md"],
            "default_base": "develop",
            "default_remote": "upstream",
            "setup_command": "npm install",
            "cleanup_command": "rm -rf node_modules",
        }
        (self.repo_path / ".worktree.json").write_text(json.dumps(config_data))

        config = WorktreeConfig(self.repo_path)
        self.assertTrue(config.has_config_file)
        self.assertEqual(config.default_base, "develop")
        self.assertEqual(config.default_remote, "upstream")
        self.assertEqual(config.copy_files, [".env", "CLAUDE.md"])
        self.assertEqual(config.setup_command, "npm install")
        self.assertEqual(config.cleanup_command, "rm -rf node_modules")

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_invalid_json_falls_back_to_defaults(self):
        """Invalid JSON should fall back to defaults"""
        (self.repo_path / ".worktree.json").write_text("{not valid json")

        config = WorktreeConfig(self.repo_path)
        self.assertTrue(config.has_config_file)
        self.assertEqual(config.default_base, "main")
        self.assertEqual(config.copy_files, [".env"])

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_partial_config_uses_defaults_for_missing(self):
        """Partial config should use defaults for missing keys"""
        (self.repo_path / ".worktree.json").write_text('{"default_base": "develop"}')

        config = WorktreeConfig(self.repo_path)
        self.assertEqual(config.default_base, "develop")
        self.assertEqual(config.default_remote, "auto")
        self.assertEqual(config.copy_files, [".env"])


class TestWorktreeGitOperations(unittest.TestCase):
    """Tests for git-level worktree operations using real temp repos."""

    def setUp(self):
        if not WORKTREE_AVAILABLE:
            self.skipTest("worktree module not available")
        self.tmpdir = tempfile.mkdtemp()
        self.repo_path = Path(self.tmpdir) / "test-repo"
        _init_repo(self.repo_path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def test_get_git_root(self):
        """get_git_root should return the repo root"""
        root = get_git_root(self.repo_path)
        self.assertEqual(root, self.repo_path)

    def test_get_git_root_from_subdir(self):
        """get_git_root should resolve from a subdirectory"""
        subdir = self.repo_path / "src" / "lib"
        subdir.mkdir(parents=True)
        root = get_git_root(subdir)
        self.assertEqual(root, self.repo_path)

    def test_resolve_remote_auto_prefers_upstream(self):
        """Auto mode should prefer 'upstream' when it exists"""
        _git("remote", "add", "origin", "https://example.com/origin.git", cwd=self.repo_path)
        _git("remote", "add", "upstream", "https://example.com/upstream.git", cwd=self.repo_path)
        self.assertEqual(resolve_remote(self.repo_path, "auto"), "upstream")

    def test_resolve_remote_auto_falls_back_to_origin(self):
        """Auto mode should fall back to 'origin' when no upstream"""
        _git("remote", "add", "origin", "https://example.com/origin.git", cwd=self.repo_path)
        self.assertEqual(resolve_remote(self.repo_path, "auto"), "origin")

    def test_resolve_remote_explicit(self):
        """Explicit remote name should be returned as-is"""
        self.assertEqual(resolve_remote(self.repo_path, "myremote"), "myremote")

    def test_parse_worktree_list(self):
        """Should parse the main worktree from porcelain output"""
        worktrees = parse_worktree_list(self.repo_path)
        self.assertGreaterEqual(len(worktrees), 1)
        main_wt = worktrees[0]
        self.assertEqual(main_wt["path"], str(self.repo_path))
        self.assertIn("head", main_wt)
        self.assertIn("branch", main_wt)

    def test_create_and_list_worktree(self):
        """Creating a worktree should make it appear in the managed list"""
        worktrees_dir = get_worktrees_dir(self.repo_path)
        wt_path = worktrees_dir / "test-branch"
        worktrees_dir.mkdir(parents=True)

        _git("worktree", "add", "-b", "test-branch", str(wt_path), "HEAD", cwd=self.repo_path)

        managed = get_managed_worktrees(self.repo_path)
        self.assertEqual(len(managed), 1)
        self.assertEqual(managed[0]["branch"], "test-branch")
        self.assertEqual(managed[0]["path"], str(wt_path))

        # Cleanup
        _git("worktree", "remove", str(wt_path), cwd=self.repo_path)

    def test_get_branch_context_commits_ahead(self):
        """Should report commits ahead of base"""
        _git("checkout", "-b", "feature", cwd=self.repo_path)
        (self.repo_path / "feature.txt").write_text("feature")
        _git("add", "feature.txt", cwd=self.repo_path)
        _git("commit", "-m", "feature commit", cwd=self.repo_path)

        config = WorktreeConfig(self.repo_path)
        info = get_branch_context(self.repo_path, "feature", config)

        self.assertEqual(info["commits_ahead"], 1)

    def test_get_branch_context_zero_ahead_when_merged(self):
        """Branch merged into base should show 0 commits ahead"""
        _git("checkout", "-b", "merged-branch", cwd=self.repo_path)
        (self.repo_path / "merged.txt").write_text("merged")
        _git("add", "merged.txt", cwd=self.repo_path)
        _git("commit", "-m", "merged commit", cwd=self.repo_path)

        _git("checkout", "main", cwd=self.repo_path)
        _git("merge", "merged-branch", cwd=self.repo_path)

        config = WorktreeConfig(self.repo_path)
        info = get_branch_context(self.repo_path, "merged-branch", config)

        self.assertEqual(info["commits_ahead"], 0)

    def test_get_branch_context_local_only(self):
        """Branch not on remote should report on_remote=False"""
        _git("checkout", "-b", "local-only", cwd=self.repo_path)

        config = WorktreeConfig(self.repo_path)
        info = get_branch_context(self.repo_path, "local-only", config)

        self.assertFalse(info["on_remote"])


class TestIsLocalRef(unittest.TestCase):
    """Test _is_local_ref detection of local-only references."""

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_fetch_head(self):
        self.assertTrue(_is_local_ref("FETCH_HEAD"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_head(self):
        self.assertTrue(_is_local_ref("HEAD"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_orig_head(self):
        self.assertTrue(_is_local_ref("ORIG_HEAD"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_merge_head(self):
        self.assertTrue(_is_local_ref("MERGE_HEAD"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_short_sha(self):
        self.assertTrue(_is_local_ref("2cc9f8b"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_full_sha(self):
        self.assertTrue(_is_local_ref("a" * 40))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_branch_name_not_local(self):
        self.assertFalse(_is_local_ref("main"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_feature_branch_not_local(self):
        self.assertFalse(_is_local_ref("fix/some-feature"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_hex_too_short(self):
        """6-char hex should not match (minimum is 7)"""
        self.assertFalse(_is_local_ref("abcdef"))

    @unittest.skipUnless(WORKTREE_AVAILABLE, "worktree module not available")
    def test_hex_with_uppercase_not_local(self):
        """Uppercase hex chars are not valid git SHAs"""
        self.assertFalse(_is_local_ref("ABCDEF1"))


class TestWorktreeCreateLocalRef(unittest.TestCase):
    """Test creating worktrees from local refs (FETCH_HEAD, SHA)."""

    def setUp(self):
        if not WORKTREE_AVAILABLE:
            self.skipTest("worktree module not available")
        self.tmpdir = tempfile.mkdtemp()
        self.repo_path = Path(self.tmpdir) / "test-repo"
        _init_repo(self.repo_path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def test_create_from_head(self):
        """create --base HEAD should work without fetching a remote"""
        args = Namespace(
            branch="from-head", base="HEAD", repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "from-head"
        self.assertTrue(wt_path.exists())
        result = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=wt_path)
        self.assertEqual(result.stdout.strip(), "from-head")

    def test_create_from_sha(self):
        """create --base <sha> should work without fetching a remote"""
        # Get the current HEAD sha
        sha_result = _git("rev-parse", "HEAD", cwd=self.repo_path)
        sha = sha_result.stdout.strip()

        args = Namespace(
            branch="from-sha", base=sha, repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "from-sha"
        self.assertTrue(wt_path.exists())

        # Verify it points to the same commit
        wt_sha = _git("rev-parse", "HEAD", cwd=wt_path).stdout.strip()
        self.assertEqual(wt_sha, sha)

    def test_create_from_short_sha(self):
        """create --base <short-sha> should work without fetching a remote"""
        sha_result = _git("rev-parse", "--short", "HEAD", cwd=self.repo_path)
        short_sha = sha_result.stdout.strip()

        args = Namespace(
            branch="from-short-sha", base=short_sha, repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "from-short-sha"
        self.assertTrue(wt_path.exists())

    def test_create_from_fetch_head(self):
        """create --base FETCH_HEAD should work when FETCH_HEAD exists"""
        # Set up a "remote" repo to fetch from so FETCH_HEAD exists
        remote_path = Path(self.tmpdir) / "remote-repo"
        _init_repo(remote_path)
        (remote_path / "remote-file.txt").write_text("remote content")
        _git("add", "remote-file.txt", cwd=remote_path)
        _git("commit", "-m", "remote commit", cwd=remote_path)

        # Fetch from the remote into our repo
        _git("fetch", str(remote_path), "main", cwd=self.repo_path)

        args = Namespace(
            branch="from-fetch-head", base="FETCH_HEAD", repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "from-fetch-head"
        self.assertTrue(wt_path.exists())
        # The worktree should have the remote's file
        self.assertTrue((wt_path / "remote-file.txt").exists())


class TestWorktreeCreate(unittest.TestCase):
    """Test the create command with real git repos."""

    def setUp(self):
        if not WORKTREE_AVAILABLE:
            self.skipTest("worktree module not available")
        self.tmpdir = tempfile.mkdtemp()
        self.repo_path = Path(self.tmpdir) / "test-repo"
        _init_repo(self.repo_path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def test_create_worktree(self):
        """create should produce a working worktree directory with the right branch"""
        args = Namespace(
            branch="feature-x", base=None, repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "feature-x"
        self.assertTrue(wt_path.exists())
        self.assertTrue((wt_path / "README.md").exists())

        # Verify the branch was created and is checked out in the worktree
        result = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=wt_path)
        self.assertEqual(result.stdout.strip(), "feature-x")

    def test_create_copies_configured_files(self):
        """create should copy files listed in .worktree.json"""
        # Create a config and a file to copy
        (self.repo_path / ".worktree.json").write_text(
            json.dumps({"copy_files": [".env"]})
        )
        (self.repo_path / ".env").write_text("SECRET=123")

        args = Namespace(
            branch="with-env", base=None, repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        wt_path = get_worktrees_dir(self.repo_path) / "with-env"
        copied = wt_path / ".env"
        self.assertTrue(copied.exists())
        self.assertEqual(copied.read_text(), "SECRET=123")

    def test_create_fails_if_branch_exists(self):
        """create should fail if the worktree path already exists"""
        args = Namespace(
            branch="dupe", base=None, repo=str(self.repo_path),
            setup=False, json=True,
        )
        cmd_create(args)

        with self.assertRaises(SystemExit):
            cmd_create(args)


class TestWorktreeTeardown(unittest.TestCase):
    """Test teardown command behavior with real git repos.

    These tests mock builtins.input (the real user interaction boundary)
    rather than internal functions, so they survive refactors of the
    prompting mechanism. Multi-prompt flows use side_effect=[...] to
    control each prompt independently.
    """

    def setUp(self):
        if not WORKTREE_AVAILABLE:
            self.skipTest("worktree module not available")
        self.tmpdir = tempfile.mkdtemp()
        self.repo_path = Path(self.tmpdir) / "test-repo"
        _init_repo(self.repo_path)
        self.worktrees_dir = get_worktrees_dir(self.repo_path)
        self.worktrees_dir.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def _create_worktree(self, branch):
        """Helper to create a worktree for testing."""
        wt_path = self.worktrees_dir / branch
        _git("worktree", "add", "-b", branch, str(wt_path), "HEAD", cwd=self.repo_path)
        return wt_path

    def _teardown_args(self, branch=None, path=None, delete_branch=False, force=False, json_output=False):
        """Build args Namespace matching the teardown argparser.

        NOTE: If you add a flag to the teardown subparser, add it here too —
        otherwise tests will fail with AttributeError, signalling the mismatch.
        """
        return Namespace(
            branch=branch,
            path=path,
            repo=str(self.repo_path),
            delete_branch=delete_branch,
            force=force,
            json=json_output,
        )

    def _branch_exists(self, branch):
        """Check if a git branch exists in the repo."""
        result = subprocess.run(
            ["git", "branch", "--list", branch],
            cwd=self.repo_path, capture_output=True, text=True,
        )
        return branch in result.stdout

    # --- Clean worktree removal ---

    def test_clean_worktree_removed(self):
        """Clean worktree should be removed without any user input"""
        wt_path = self._create_worktree("clean-branch")

        args = self._teardown_args(branch="clean-branch", json_output=True)
        cmd_teardown(args)

        self.assertFalse(wt_path.exists())

    # --- Dirty worktree confirmation ---

    def test_dirty_worktree_removed_when_confirmed(self):
        """Dirty worktree should be removed when user confirms, branch kept when declined"""
        wt_path = self._create_worktree("dirty-branch")
        (wt_path / "untracked.txt").write_text("dirty")

        # Prompt 1: "Force remove anyway?" → y
        # Prompt 2: "Delete branch?" → n  (we want to test removal, not branch deletion)
        args = self._teardown_args(branch="dirty-branch")
        with patch("builtins.input", side_effect=["y", "n"]):
            cmd_teardown(args)

        self.assertFalse(wt_path.exists())
        self.assertTrue(self._branch_exists("dirty-branch"))

    def test_dirty_worktree_preserved_when_denied(self):
        """Dirty worktree should be preserved when user declines"""
        wt_path = self._create_worktree("dirty-branch")
        (wt_path / "untracked.txt").write_text("dirty")

        # Prompt 1: "Force remove anyway?" → n  (aborts before branch prompt)
        args = self._teardown_args(branch="dirty-branch")
        with patch("builtins.input", return_value="n"):
            with self.assertRaises(SystemExit) as ctx:
                cmd_teardown(args)
            self.assertEqual(ctx.exception.code, 1)

        self.assertTrue(wt_path.exists())

    def test_dirty_worktree_lists_problematic_files(self):
        """Should show the actual modified/untracked file names"""
        wt_path = self._create_worktree("dirty-show")
        (wt_path / "new-file.txt").write_text("untracked")
        (wt_path / "README.md").write_text("modified")

        args = self._teardown_args(branch="dirty-show")
        import io
        captured = io.StringIO()
        with patch("builtins.input", side_effect=["y", "n"]), \
             patch("sys.stderr", captured):
            cmd_teardown(args)

        output = captured.getvalue()
        self.assertIn("new-file.txt", output)
        self.assertIn("README.md", output)

    # --- Non-interactive modes (--force, --json) ---

    def test_force_removes_dirty_worktree_without_prompting(self):
        """--force should remove dirty worktree without any user input"""
        wt_path = self._create_worktree("dirty-branch")
        (wt_path / "untracked.txt").write_text("dirty")

        args = self._teardown_args(branch="dirty-branch", force=True, json_output=True)
        with patch("builtins.input", side_effect=AssertionError("should not prompt")):
            cmd_teardown(args)

        self.assertFalse(wt_path.exists())

    def test_json_removes_dirty_worktree_without_prompting(self):
        """--json should remove dirty worktree and skip all prompts"""
        wt_path = self._create_worktree("dirty-branch")
        (wt_path / "untracked.txt").write_text("dirty")

        args = self._teardown_args(branch="dirty-branch", json_output=True)
        with patch("builtins.input", side_effect=AssertionError("should not prompt")):
            cmd_teardown(args)

        self.assertFalse(wt_path.exists())

    # --- Branch deletion ---

    def test_delete_branch_flag_deletes_branch(self):
        """--delete-branch should remove worktree and delete the branch"""
        self._create_worktree("to-delete")
        _git("merge", "to-delete", cwd=self.repo_path)

        args = self._teardown_args(branch="to-delete", delete_branch=True, json_output=True)
        cmd_teardown(args)

        self.assertFalse(self._branch_exists("to-delete"))

    def test_interactive_branch_deletion_accepted(self):
        """User confirming branch deletion should delete the branch"""
        self._create_worktree("offer-delete")
        _git("merge", "offer-delete", cwd=self.repo_path)

        # Clean worktree → only prompt is branch deletion → y
        args = self._teardown_args(branch="offer-delete")
        with patch("builtins.input", return_value="y"):
            cmd_teardown(args)

        self.assertFalse(self._branch_exists("offer-delete"))

    def test_interactive_branch_deletion_declined(self):
        """User declining branch deletion should keep the branch"""
        self._create_worktree("keep-branch")

        # Clean worktree → only prompt is branch deletion → n
        args = self._teardown_args(branch="keep-branch")
        with patch("builtins.input", return_value="n"):
            cmd_teardown(args)

        self.assertTrue(self._branch_exists("keep-branch"))

    def test_unmerged_branch_force_delete_accepted(self):
        """Unmerged branch: user says yes to delete, yes to force-delete"""
        wt_path = self._create_worktree("unmerged")
        (wt_path / "feature.txt").write_text("work")
        _git("add", "feature.txt", cwd=wt_path)
        _git("commit", "-m", "unmerged work", cwd=wt_path)

        # Clean worktree removal, then:
        # Prompt 1: "Delete branch 'unmerged'?" → y
        # git branch -d fails (not merged), then:
        # Prompt 2: "Branch not fully merged. Force delete 'unmerged'?" → y
        args = self._teardown_args(branch="unmerged")
        with patch("builtins.input", side_effect=["y", "y"]):
            cmd_teardown(args)

        self.assertFalse(self._branch_exists("unmerged"))

    def test_unmerged_branch_force_delete_declined(self):
        """Unmerged branch: user says yes to delete but no to force-delete"""
        wt_path = self._create_worktree("unmerged")
        (wt_path / "feature.txt").write_text("work")
        _git("add", "feature.txt", cwd=wt_path)
        _git("commit", "-m", "unmerged work", cwd=wt_path)

        # Prompt 1: "Delete branch 'unmerged'?" → y
        # Prompt 2: "Branch not fully merged. Force delete?" → n
        args = self._teardown_args(branch="unmerged")
        with patch("builtins.input", side_effect=["y", "n"]):
            cmd_teardown(args)

        self.assertTrue(self._branch_exists("unmerged"))

    # --- Branch context output ---

    def test_branch_context_shown_before_delete_prompt(self):
        """Should show commits ahead/behind before asking to delete"""
        wt_path = self._create_worktree("ctx-branch")
        (wt_path / "feature.txt").write_text("feature work")
        _git("add", "feature.txt", cwd=wt_path)
        _git("commit", "-m", "feature commit", cwd=wt_path)

        args = self._teardown_args(branch="ctx-branch")
        import io
        captured = io.StringIO()
        with patch("builtins.input", return_value="n"), \
             patch("sys.stdout", captured):
            cmd_teardown(args)

        output = captured.getvalue()
        self.assertIn("ctx-branch", output)
        self.assertIn("1 commit ahead", output)
        self.assertIn("local only", output)

    # --- Teardown by path ---

    def test_teardown_by_path(self):
        """--path should work as alternative to branch name"""
        wt_path = self._create_worktree("path-test")

        args = self._teardown_args(path=str(wt_path), json_output=True)
        cmd_teardown(args)

        self.assertFalse(wt_path.exists())


class TestClaudeSessionExpiry(unittest.TestCase):
    """Test Claude Code session expiry detection"""

    def setUp(self):
        if not HEALTHCHECK_AVAILABLE:
            self.skipTest("health-check module not available")

    def _create_session_file(self, tmpdir, project_name, session_id, days_ago, summary=None):
        """Helper: create a .jsonl session file with mtime set to `days_ago` days ago.
        Optionally creates a sessions-index.json with the summary."""
        import os
        project_dir = Path(tmpdir) / project_name
        project_dir.mkdir(parents=True, exist_ok=True)
        session_file = project_dir / f"{session_id}.jsonl"
        session_file.write_text("{}\n")
        # Set mtime to days_ago
        mtime = (datetime.now(timezone.utc) - timedelta(days=days_ago)).timestamp()
        os.utime(session_file, (mtime, mtime))
        # Write index entry for summary lookup
        if summary:
            index_file = project_dir / "sessions-index.json"
            entries = []
            if index_file.exists():
                entries = json.loads(index_file.read_text()).get("entries", [])
            entries.append({"sessionId": session_id, "summary": summary})
            index_file.write_text(json.dumps({"version": 1, "entries": entries}))
        return project_dir

    def test_no_sessions_returns_healthy(self):
        """No session files should return healthy message"""
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "project-a"
            project_dir.mkdir()
            hc = HealthCheck(verbose=False)
            result = hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("healthy", result.lower())

    def test_fresh_sessions_returns_healthy(self):
        """Sessions well within the cleanup period should be healthy"""
        with tempfile.TemporaryDirectory() as tmpdir:
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=5, summary="Recent work")
            hc = HealthCheck(verbose=False)
            result = hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("healthy", result.lower())

    def test_warning_at_7_days(self):
        """Sessions within 7 days of expiry should trigger warning"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 25 days old = 5 days remaining (within 7-day warning)
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=25, summary="Old session")
            hc = HealthCheck(verbose=False)
            with self.assertRaises(Exception) as ctx:
                hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("expiring soon", str(ctx.exception).lower())

    def test_critical_at_3_days(self):
        """Sessions within 3 days of expiry should show critical marker"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 28 days old = 2 days remaining (within 3-day critical)
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=28, summary="Very old session")
            hc = HealthCheck(verbose=False)
            with self.assertRaises(Exception) as ctx:
                hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("!", str(ctx.exception))

    def test_mixed_sessions_across_projects(self):
        """Should scan multiple project directories"""
        with tempfile.TemporaryDirectory() as tmpdir:
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=2, summary="Fresh")
            self._create_session_file(tmpdir, "project-b", "id-2", days_ago=27, summary="Expiring")
            hc = HealthCheck(verbose=False)
            with self.assertRaises(Exception):
                hc.check_claude_sessions(claude_dir=tmpdir)

    def test_respects_custom_cleanup_period(self):
        """Should read cleanupPeriodDays from settings if available"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 50 days old, but cleanup period is 90 days = 40 days remaining (healthy)
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=50, summary="Old but safe")
            settings_file = Path(tmpdir) / "settings.json"
            settings_file.write_text(json.dumps({"cleanupPeriodDays": 90}))
            hc = HealthCheck(verbose=False)
            result = hc.check_claude_sessions(claude_dir=tmpdir, settings_file=settings_file)
            self.assertIn("healthy", result.lower())

    def test_already_expired_sessions_are_skipped(self):
        """Sessions past the cleanup period should not trigger warnings"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 45 days old = -15 days remaining (already expired)
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=45, summary="Long gone")
            hc = HealthCheck(verbose=False)
            result = hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("healthy", result.lower())

    def test_no_claude_dir_returns_not_configured(self):
        """If ~/.claude/projects doesn't exist, return False (not configured)"""
        hc = HealthCheck(verbose=False)
        result = hc.check_claude_sessions(claude_dir="/nonexistent/path")
        self.assertFalse(result)

    def test_summary_from_index(self):
        """Should use summary from sessions-index.json when available"""
        with tempfile.TemporaryDirectory() as tmpdir:
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=27, summary="My important session")
            hc = HealthCheck(verbose=False)
            with self.assertRaises(Exception) as ctx:
                hc.check_claude_sessions(claude_dir=tmpdir)
            self.assertIn("My important session", str(ctx.exception))

    def test_sessions_without_index(self):
        """Should detect sessions even without a sessions-index.json"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create .jsonl file without an index
            self._create_session_file(tmpdir, "project-a", "id-1", days_ago=27)
            hc = HealthCheck(verbose=False)
            with self.assertRaises(Exception):
                hc.check_claude_sessions(claude_dir=tmpdir)


def run_tests(verbosity=2):
    """
    Run all tests

    Args:
        verbosity: Test output verbosity (0, 1, or 2)

    Returns:
        True if all tests passed, False otherwise
    """
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestConfiguration))
    suite.addTests(loader.loadTestsFromTestCase(TestProxyConfiguration))
    suite.addTests(loader.loadTestsFromTestCase(TestScriptAvailability))
    suite.addTests(loader.loadTestsFromTestCase(TestScriptHelp))
    suite.addTests(loader.loadTestsFromTestCase(TestDependencies))
    suite.addTests(loader.loadTestsFromTestCase(TestIntegration))
    suite.addTests(loader.loadTestsFromTestCase(TestTorrentCache))
    suite.addTests(loader.loadTestsFromTestCase(TestWorktreeConfig))
    suite.addTests(loader.loadTestsFromTestCase(TestWorktreeGitOperations))
    suite.addTests(loader.loadTestsFromTestCase(TestIsLocalRef))
    suite.addTests(loader.loadTestsFromTestCase(TestWorktreeCreateLocalRef))
    suite.addTests(loader.loadTestsFromTestCase(TestWorktreeCreate))
    suite.addTests(loader.loadTestsFromTestCase(TestWorktreeTeardown))
    suite.addTests(loader.loadTestsFromTestCase(TestClaudeSessionExpiry))

    # Run tests
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)

    return result.wasSuccessful()


if __name__ == "__main__":
    # Support both unittest and direct execution
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        # Direct execution: python3 test_toolkit.py run
        success = run_tests(verbosity=2)
        sys.exit(0 if success else 1)
    else:
        # Standard unittest execution
        unittest.main()
