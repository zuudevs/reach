import json
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib3 import PoolManager

ASSETS_DIR = Path(__file__).parents[1] / "assets"
REQUIREMENTS_JSON = ASSETS_DIR / "data" / "requirements.json"
DEFAULT_BASE_URL = {
	"font": "https://fonts.google.com/download/list?family="
}
OUTPUT_DIR = {
	"font": ASSETS_DIR / "fonts"
}

HTTP = PoolManager()


def fetch_url_bytes(url: str) -> tuple[int, bytes | None]:
	res = HTTP.request("GET", url)
	status = res.status

	if status == 200 and isinstance(res.data, (bytes, bytearray)) and len(res.data) > 0:
		return status, bytes(res.data)

	return status, None


def read_requirements_json() -> list[Any] | None:
	if not REQUIREMENTS_JSON.exists():
		return None

	requirements = json.loads(REQUIREMENTS_JSON.read_text(encoding="utf-8"))
	return requirements if isinstance(requirements, list) and len(requirements) > 0 else None


def parse_font_url(name: str) -> str:
	query = quote(name.strip())
	return DEFAULT_BASE_URL["font"] + query


def parse_font_response(data: bytes) -> dict[str, str] | None:
	response = data.decode("utf-8").strip()
	response = response.removeprefix(")]}'")
	response = response.strip()
	obj = json.loads(response)

	if not isinstance(obj, dict):
		return None

	manifest = obj.get("manifest")
	if not isinstance(manifest, dict):
		return None

	file_refs = manifest.get("fileRefs")
	if not isinstance(file_refs, list):
		return None

	font_urls: dict[str, str] = {}
	for entry in file_refs:
		if not isinstance(entry, dict):
			continue

		filename = entry.get("filename")
		url = entry.get("url")

		if isinstance(filename, str) and filename.startswith("static/") and isinstance(url, str) and url:
			relative_name = filename.removeprefix("static/").lstrip("/")
			if relative_name:
				font_urls[relative_name] = url

	return font_urls or None


def main() -> int:
	requirements = read_requirements_json()

	if not requirements:
		print("[-] requirements.json is empty or missing.")
		return 1

	for item in requirements:
		if not isinstance(item, dict):
			continue

		kind = item.get("kind")
		name = item.get("name")

		if kind == "font" and isinstance(name, str) and name.strip():
			target_url = parse_font_url(name)
			print(f"[+] Fetching {target_url}")

			status, response = fetch_url_bytes(target_url)
			if status != 200 or not response:
				print(f"[-] Fetching failed, status: {status}")
				continue

			font_urls = parse_font_response(response)
			if not font_urls:
				print(f"[-] No static font files found for '{name}'")
				continue

			base_dir = OUTPUT_DIR[kind].resolve()
			base_dir.mkdir(parents=True, exist_ok=True)

			for filename, download_url in font_urls.items():
				dest_path = (base_dir / filename).resolve()
				if not dest_path.is_relative_to(base_dir):
					print(f"[!] Skipped unsafe path: {filename}")
					continue

				dest_path.parent.mkdir(parents=True, exist_ok=True)

				if dest_path.exists():
					print(f"[+] Download {dest_path.name} skipped, file is exists.")
					continue

				print(f"[+] Downloading {download_url}")

				dl_status, data = fetch_url_bytes(download_url)
				if dl_status != 200 or not data:
					print(f"[!] Download failed, status: {dl_status}")
					continue

				dest_path.write_bytes(data)
				print(f"[+] Saved in {dest_path}")

	return 0


if __name__ == "__main__":
	raise SystemExit(main())