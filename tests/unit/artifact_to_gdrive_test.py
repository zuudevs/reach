#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPOSITORY_ROOT / "scripts" / "artifact-to-gdrive.py"

sys.dont_write_bytecode = True


def load_uploader_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "artifact_to_gdrive",
        SCRIPT_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load Google Drive uploader: {SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


uploader = load_uploader_module()


class FakeRequest:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result

    def execute(self) -> dict[str, Any]:
        return self.result


class FakeApiError(Exception):
    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


class FakeFiles:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.created: list[dict[str, Any]] = []
        self.updated: list[str] = []
        self.next_id = 1
        self.list_error: Exception | None = None
        self.create_error: Exception | None = None

    def list(self, **kwargs: Any) -> FakeRequest:
        if self.list_error is not None:
            raise self.list_error
        query = str(kwargs.get("q", ""))
        name_match = re.search(r"name = '([^']*)'", query)
        parent_match = re.search(r"'([^']+)' in parents", query)
        mime_match = re.search(r"mimeType = '([^']*)'", query)
        excluded_folder_match = re.search(r"mimeType != '([^']*)'", query)

        name = name_match.group(1) if name_match else ""
        parent_id = parent_match.group(1) if parent_match else ""
        matches = []
        for item in self.items:
            if item["name"] != name:
                continue
            if parent_id not in item["parents"]:
                continue
            if mime_match and item["mimeType"] != mime_match.group(1):
                continue
            if excluded_folder_match and item["mimeType"] == excluded_folder_match.group(1):
                continue
            matches.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "mimeType": item["mimeType"],
                }
            )
        return FakeRequest({"files": matches})

    def create(self, **kwargs: Any) -> FakeRequest:
        if self.create_error is not None:
            raise self.create_error
        body = dict(kwargs.get("body", {}))
        item = {
            "id": f"drive-id-{self.next_id}",
            "name": str(body.get("name", "unnamed")),
            "mimeType": str(
                body.get("mimeType", "application/octet-stream")
            ),
            "parents": list(body.get("parents", [])),
        }
        self.next_id += 1
        self.items.append(item)
        self.created.append(item)
        return FakeRequest(
            {"id": item["id"], "name": item["name"], "mimeType": item["mimeType"]}
        )

    def update(self, **kwargs: Any) -> FakeRequest:
        file_id = str(kwargs.get("fileId", ""))
        self.updated.append(file_id)
        for item in self.items:
            if item["id"] == file_id:
                return FakeRequest(
                    {
                        "id": item["id"],
                        "name": item["name"],
                        "mimeType": item["mimeType"],
                    }
                )
        return FakeRequest({"id": file_id, "name": "unknown"})


class FakeDrive:
    def __init__(self) -> None:
        self.files_api = FakeFiles()

    def files(self) -> FakeFiles:
        return self.files_api


class ArtifactToGoogleDriveTest(unittest.TestCase):
    def test_import_does_not_require_credentials(self) -> None:
        self.assertTrue(hasattr(uploader, "upload_artifact_tree"))
        self.assertTrue(hasattr(uploader, "load_environment_configuration"))

    def test_load_credentials_rejects_missing_value(self) -> None:
        with self.assertRaises(uploader.ConfigurationError):
            uploader.load_credentials("")

    def test_load_credentials_accepts_authorized_user(self) -> None:
        credential_info = {
            "type": "authorized_user",
            "client_id": "test-client-id",
            "client_secret": "test-client-secret",
            "refresh_token": "test-refresh-token",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        expected_credentials = object()

        with mock.patch.object(
            uploader.oauth2_credentials.Credentials,
            "from_authorized_user_info",
            return_value=expected_credentials,
        ) as from_authorized_user_info:
            credentials = uploader.load_credentials(json.dumps(credential_info))

        self.assertIs(credentials, expected_credentials)
        from_authorized_user_info.assert_called_once_with(
            credential_info,
            scopes=uploader.SCOPES,
        )

    def test_load_credentials_accepts_service_account(self) -> None:
        credential_info = {
            "type": "service_account",
            "client_email": "test@example.invalid",
            "private_key": "test-private-key",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        expected_credentials = object()

        with mock.patch.object(
            uploader.service_account.Credentials,
            "from_service_account_info",
            return_value=expected_credentials,
        ) as from_service_account_info:
            credentials = uploader.load_credentials(json.dumps(credential_info))

        self.assertIs(credentials, expected_credentials)
        from_service_account_info.assert_called_once_with(
            credential_info,
            scopes=uploader.SCOPES,
        )

    def test_load_credentials_rejects_unknown_credential_type(self) -> None:
        with self.assertRaisesRegex(
            uploader.ConfigurationError,
            "authorized-user or service-account",
        ):
            uploader.load_credentials(json.dumps({"type": "unsupported"}))

    def test_ensure_folder_reuses_existing_folder(self) -> None:
        drive = FakeDrive()

        first_id = uploader.ensure_folder(drive, "root", "run-1")
        second_id = uploader.ensure_folder(drive, "root", "run-1")

        self.assertEqual(first_id, second_id)
        folders = [
            item
            for item in drive.files_api.created
            if item["mimeType"] == uploader.FOLDER_MIME_TYPE
        ]
        self.assertEqual(len(folders), 1)

    def test_ensure_folder_can_create_when_lookup_is_not_permitted(self) -> None:
        drive = FakeDrive()
        drive.files_api.list_error = RuntimeError("lookup denied")

        folder_id = uploader.ensure_folder(drive, "shared-root", "run-1")

        self.assertTrue(folder_id)
        self.assertEqual(len(drive.files_api.created), 1)

    def test_upload_artifact_tree_preserves_artifact_groups(self) -> None:
        drive = FakeDrive()
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory)
            artifact_one = source / "test-report-release-x64"
            nested_logs = artifact_one / "logs"
            nested_logs.mkdir(parents=True)
            (artifact_one / "test-report.json").write_text(
                '{"status":"passed"}\n',
                encoding="utf-8",
            )
            (nested_logs / "ctest.log").write_text("passed\n", encoding="utf-8")

            artifact_two = source / "integration-test-report-release-x64"
            artifact_two.mkdir()
            (artifact_two / "ctest-junit.xml").write_text(
                "<testsuites/>\n",
                encoding="utf-8",
            )

            uploaded = uploader.upload_artifact_tree(
                drive,
                source,
                "root",
                "run-42",
            )

        self.assertEqual(len(uploaded), 3)
        folder_names = {
            item["name"]
            for item in drive.files_api.created
            if item["mimeType"] == uploader.FOLDER_MIME_TYPE
        }
        self.assertEqual(
            folder_names,
            {
                "run-42",
                "test-report-release-x64",
                "integration-test-report-release-x64",
                "logs",
            },
        )
        uploaded_names = {
            item["name"]
            for item in drive.files_api.created
            if item["mimeType"] != uploader.FOLDER_MIME_TYPE
        }
        self.assertEqual(
            uploaded_names,
            {"test-report.json", "ctest.log", "ctest-junit.xml"},
        )

        folders_by_name = {
            item["name"]: item
            for item in drive.files_api.created
            if item["mimeType"] == uploader.FOLDER_MIME_TYPE
        }
        files_by_name = {
            item["name"]: item
            for item in drive.files_api.created
            if item["mimeType"] != uploader.FOLDER_MIME_TYPE
        }
        self.assertEqual(
            files_by_name["test-report.json"]["parents"],
            [folders_by_name["test-report-release-x64"]["id"]],
        )
        self.assertEqual(
            files_by_name["ctest.log"]["parents"],
            [folders_by_name["logs"]["id"]],
        )
        self.assertEqual(
            files_by_name["ctest-junit.xml"]["parents"],
            [folders_by_name["integration-test-report-release-x64"]["id"]],
        )

    def test_upload_or_update_file_updates_existing_file(self) -> None:
        drive = FakeDrive()
        with tempfile.TemporaryDirectory() as temporary_directory:
            artifact = Path(temporary_directory) / "test-report.json"
            artifact.write_text('{"status":"passed"}\n', encoding="utf-8")

            first = uploader.upload_or_update_file(drive, artifact, "artifact")
            second = uploader.upload_or_update_file(drive, artifact, "artifact")

        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(drive.files_api.updated), 1)
        files = [
            item
            for item in drive.files_api.items
            if item["mimeType"] != uploader.FOLDER_MIME_TYPE
        ]
        self.assertEqual(len(files), 1)

    def test_upload_failure_reports_safe_api_diagnostics(self) -> None:
        drive = FakeDrive()
        drive.files_api.create_error = FakeApiError(
            403,
            "Insufficient permission",
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            artifact = Path(temporary_directory) / "test-report.json"
            artifact.write_text('{"status":"passed"}\n', encoding="utf-8")

            with self.assertRaisesRegex(
                uploader.ArtifactUploadError,
                "HTTP 403: Insufficient permission",
            ):
                uploader.upload_or_update_file(drive, artifact, "artifact")

    def test_discover_artifact_groups_rejects_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaises(uploader.ArtifactUploadError):
                uploader.discover_artifact_groups(Path(temporary_directory))


if __name__ == "__main__":
    unittest.main()
