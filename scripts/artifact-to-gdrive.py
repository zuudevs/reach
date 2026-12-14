#!/usr/bin/env python3

"""Upload a CI artifact or artifact tree to Google Drive."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from google.oauth2 import credentials as oauth2_credentials
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
GDRIVE_SERVICE_CREDENTIALS_ENV = "GDRIVE_SERVICE_CREDENTIALS"
GDRIVE_FOLDER_ID_ENV = "GDRIVE_FOLDER_ID"


class ArtifactUploadError(RuntimeError):
    """Raised when an artifact cannot be uploaded to Google Drive."""


class ConfigurationError(ArtifactUploadError):
    """Raised when the Google Drive configuration is incomplete or invalid."""


@dataclass(frozen=True)
class ArtifactGroup:
    """A named group of files below an artifact source directory."""

    name: str
    root: Path
    files: tuple[Path, ...]


def credentials_from_info(credential_info: dict[str, Any]):
    """Create Google credentials from a supported credential document."""

    credential_type = credential_info.get("type")
    try:
        if credential_type == "authorized_user":
            return oauth2_credentials.Credentials.from_authorized_user_info(
                credential_info,
                scopes=SCOPES,
            )
        if credential_type == "service_account":
            return service_account.Credentials.from_service_account_info(
                credential_info,
                scopes=SCOPES,
            )
    except (TypeError, ValueError) as error:
        raise ConfigurationError(
            f"{GDRIVE_SERVICE_CREDENTIALS_ENV} is not valid "
            f"{credential_type or 'Google'} credentials"
        ) from error

    raise ConfigurationError(
        f"{GDRIVE_SERVICE_CREDENTIALS_ENV} must contain authorized-user or "
        "service-account credentials"
    )


def load_credentials(raw_credentials: str):
    """Load Google credentials from JSON or a JSON file path."""

    text = raw_credentials.strip()
    if not text:
        raise ConfigurationError(
            f"{GDRIVE_SERVICE_CREDENTIALS_ENV} is not set"
        )

    credential_info: Any
    if text.startswith("{"):
        try:
            credential_info = json.loads(text)
        except json.JSONDecodeError as error:
            raise ConfigurationError(
                f"{GDRIVE_SERVICE_CREDENTIALS_ENV} contains invalid JSON: {error}"
            ) from error
    else:
        credential_path = Path(text).expanduser()
        if not credential_path.is_file():
            raise ConfigurationError(
                f"{GDRIVE_SERVICE_CREDENTIALS_ENV} must be Google credentials "
                "JSON or a path to a JSON file"
            )
        try:
            credential_info = json.loads(credential_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ConfigurationError(
                f"Unable to load Google credentials from '{credential_path}'"
            ) from error

    if not isinstance(credential_info, dict):
        raise ConfigurationError(
            f"{GDRIVE_SERVICE_CREDENTIALS_ENV} must contain a JSON object"
        )
    return credentials_from_info(credential_info)


def load_environment_configuration() -> tuple[Any, str]:
    """Load the Drive service and root folder from environment variables."""

    raw_credentials = os.getenv(GDRIVE_SERVICE_CREDENTIALS_ENV, "").strip()
    folder_id = os.getenv(GDRIVE_FOLDER_ID_ENV, "").strip()
    if not folder_id:
        raise ConfigurationError(f"{GDRIVE_FOLDER_ID_ENV} is not set")

    credentials = load_credentials(raw_credentials)
    try:
        drive = build("drive", "v3", credentials=credentials)
    except Exception as error:
        raise ArtifactUploadError(
            "Unable to initialize the Google Drive client"
        ) from error
    return drive, folder_id


def escape_query_value(value: str) -> str:
    """Escape a value used in a Google Drive API query string."""

    return value.replace("\\", "\\\\").replace("'", "\\'")


def describe_api_error(error: Exception) -> str:
    """Return a concise, credential-safe description of a Drive API error."""

    status = getattr(error, "status_code", None)
    reason = getattr(error, "reason", None)
    if isinstance(status, int) and isinstance(reason, str) and reason:
        return f"HTTP {status}: {reason.strip()}"
    return type(error).__name__


def list_named_children(
    drive: Any,
    parent_id: str,
    name: str,
    mime_type: str | None = None,
    exclude_folders: bool = False,
) -> list[dict[str, Any]]:
    """List files or folders with a specific name below a parent."""

    query = (
        f"name = '{escape_query_value(name)}' and "
        f"'{escape_query_value(parent_id)}' in parents and trashed = false"
    )
    if mime_type is not None:
        query += f" and mimeType = '{escape_query_value(mime_type)}'"
    elif exclude_folders:
        query += f" and mimeType != '{FOLDER_MIME_TYPE}'"

    try:
        response = (
            drive.files()
            .list(
                q=query,
                spaces="drive",
                fields="files(id,name,mimeType)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
    except Exception as error:
        raise ArtifactUploadError(
            f"Unable to list Google Drive children of '{parent_id}': "
            f"{describe_api_error(error)}"
        ) from error

    if not isinstance(response, dict):
        raise ArtifactUploadError(
            "Google Drive returned an invalid child collection"
        )
    files = response.get("files", [])
    if not isinstance(files, list):
        raise ArtifactUploadError(
            "Google Drive returned an invalid child collection"
        )
    return [entry for entry in files if isinstance(entry, dict)]


def ensure_folder(drive: Any, parent_id: str, name: str) -> str:
    """Return a folder ID, creating the folder when it does not exist."""

    folder_name = name.strip()
    if not folder_name:
        raise ArtifactUploadError("Google Drive folder names cannot be empty")

    lookup_error: ArtifactUploadError | None = None
    try:
        matches = list_named_children(
            drive,
            parent_id,
            folder_name,
            mime_type=FOLDER_MIME_TYPE,
        )
    except ArtifactUploadError as error:
        lookup_error = error
        matches = []
    if matches:
        folder_id = matches[0].get("id")
        if isinstance(folder_id, str) and folder_id:
            return folder_id

    metadata = {
        "name": folder_name,
        "mimeType": FOLDER_MIME_TYPE,
        "parents": [parent_id],
    }
    try:
        folder = (
            drive.files()
            .create(
                body=metadata,
                fields="id,name",
                supportsAllDrives=True,
            )
            .execute()
        )
    except Exception as error:
        details = describe_api_error(error)
        if lookup_error is not None:
            details += f"; folder lookup also failed: {lookup_error}"
        raise ArtifactUploadError(
            f"Unable to create Google Drive folder '{folder_name}': {details}"
        ) from error

    if not isinstance(folder, dict):
        raise ArtifactUploadError(
            f"Google Drive returned an invalid result for folder '{folder_name}'"
        )
    folder_id = folder.get("id")
    if not isinstance(folder_id, str) or not folder_id:
        raise ArtifactUploadError(
            f"Google Drive did not return an ID for folder '{folder_name}'"
        )
    return folder_id


def upload_or_update_file(
    drive: Any,
    local_path: str | Path,
    parent_id: str,
    drive_name: str | None = None,
) -> dict[str, Any]:
    """Upload a file, updating an existing file with the same name."""

    source_path = Path(local_path)
    if not source_path.is_file():
        raise ArtifactUploadError(f"Artifact not found: {source_path}")

    file_name = drive_name or source_path.name
    existing_files = list_named_children(
        drive,
        parent_id,
        file_name,
        exclude_folders=True,
    )
    media = MediaFileUpload(str(source_path), resumable=True)
    try:
        if existing_files:
            file_id = existing_files[0].get("id")
            if not isinstance(file_id, str) or not file_id:
                raise ArtifactUploadError(
                    f"Google Drive did not return an ID for file '{file_name}'"
                )
            uploaded = (
                drive.files()
                .update(
                    fileId=file_id,
                    media_body=media,
                    fields="id,name",
                    supportsAllDrives=True,
                )
                .execute()
            )
        else:
            metadata = {
                "name": file_name,
                "parents": [parent_id],
            }
            uploaded = (
                drive.files()
                .create(
                    body=metadata,
                    media_body=media,
                    fields="id,name",
                    supportsAllDrives=True,
                )
                .execute()
            )
    except ArtifactUploadError:
        raise
    except Exception as error:
        raise ArtifactUploadError(
            f"Unable to upload artifact '{source_path.name}' to Google Drive: "
            f"{describe_api_error(error)}"
        ) from error
    finally:
        stream = media.stream()
        if stream is not None:
            stream.close()

    if not isinstance(uploaded, dict):
        raise ArtifactUploadError(
            f"Google Drive returned an invalid result for '{file_name}'"
        )
    return uploaded


def discover_artifact_groups(source_dir: Path) -> tuple[ArtifactGroup, ...]:
    """Discover named artifact groups and their files below a directory."""

    if not source_dir.is_dir():
        raise ArtifactUploadError(f"Artifact directory not found: {source_dir}")

    groups: list[ArtifactGroup] = []
    root_files: list[Path] = []
    for child in sorted(source_dir.iterdir(), key=lambda path: path.name.lower()):
        if child.is_dir():
            files = tuple(
                sorted(
                    (
                        path
                        for path in child.rglob("*")
                        if path.is_file()
                    ),
                    key=lambda path: path.as_posix().lower(),
                )
            )
            if files:
                groups.append(
                    ArtifactGroup(name=child.name, root=child, files=files)
                )
        elif child.is_file():
            root_files.append(child)

    if root_files:
        groups.append(
            ArtifactGroup(
                name=source_dir.name or "artifact",
                root=source_dir,
                files=tuple(root_files),
            )
        )

    if not groups:
        raise ArtifactUploadError(
            f"Artifact directory contains no files: {source_dir}"
        )
    return tuple(groups)


def upload_artifact_tree(
    drive: Any,
    source_dir: str | Path,
    root_folder_id: str,
    run_folder_name: str,
) -> list[dict[str, Any]]:
    """Upload an artifact tree below a per-run Google Drive folder."""

    source_path = Path(source_dir)
    groups = discover_artifact_groups(source_path)
    run_folder_id = ensure_folder(drive, root_folder_id, run_folder_name)

    uploaded_files: list[dict[str, Any]] = []
    for group in groups:
        artifact_folder_id = ensure_folder(drive, run_folder_id, group.name)
        for file_path in group.files:
            relative_path = file_path.relative_to(group.root)
            parent_id = artifact_folder_id
            for directory_name in relative_path.parent.parts:
                parent_id = ensure_folder(drive, parent_id, directory_name)
            uploaded_files.append(
                upload_or_update_file(
                    drive,
                    file_path,
                    parent_id,
                    file_path.name,
                )
            )
    return uploaded_files


def build_argument_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(
        description="Upload a file or artifact tree to Google Drive."
    )
    parser.add_argument(
        "artifact_path",
        nargs="?",
        type=Path,
        help="single artifact file to upload",
    )
    parser.add_argument(
        "drive_name",
        nargs="?",
        help="optional Google Drive name for a single artifact",
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="directory containing named artifact subdirectories",
    )
    parser.add_argument(
        "--run-folder",
        help="Google Drive subfolder name for the workflow run",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Google Drive artifact uploader."""

    parser = build_argument_parser()
    args = parser.parse_args(argv)
    if args.source is not None and args.artifact_path is not None:
        parser.error("use either artifact_path or --source, not both")
    if args.source is None and args.artifact_path is None:
        parser.error("an artifact_path or --source directory is required")
    if args.source is not None and not args.run_folder:
        parser.error("--run-folder is required with --source")

    try:
        drive, root_folder_id = load_environment_configuration()
        if args.source is not None:
            uploaded_files = upload_artifact_tree(
                drive,
                args.source,
                root_folder_id,
                args.run_folder or "",
            )
        else:
            uploaded_files = [
                upload_or_update_file(
                    drive,
                    args.artifact_path or "",
                    root_folder_id,
                    args.drive_name,
                )
            ]
    except ArtifactUploadError as error:
        print(f"Google Drive upload failed: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Google Drive upload failed: {error}", file=sys.stderr)
        return 1

    for uploaded in uploaded_files:
        print(f"Uploaded: {uploaded['name']} (id={uploaded['id']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
