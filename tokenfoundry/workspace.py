import difflib
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAX_FILE_BYTES = 32_768


def atomic_write(path, content, original_mode=None):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".tokenfoundry-", delete=False) as tmp:
        temp_path = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            if original_mode is not None:
                temp_path.chmod(stat.S_IMODE(original_mode))
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)


@dataclass(frozen=True)
class WorkspaceFile:
    root: Path
    path: Path
    raw: bytes
    text: str

    @property
    def name(self):
        return self.path.relative_to(self.root).as_posix()

    @classmethod
    def read(cls, root, file):
        root = Path(root).resolve(strict=True)
        path = Path(file).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("Choose a file inside the current workspace.")
        if ".git" in path.relative_to(root).parts:
            raise ValueError("Choose a source file outside the .git directory.")
        with path.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError("Choose a text file smaller than 32 KiB.")
        if b"\0" in raw:
            raise ValueError("Choose a UTF-8 text file.")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Choose a UTF-8 text file.") from error
        return cls(root, path, raw, text)

    def updated_bytes(self, replacement):
        if "\0" in replacement:
            raise ValueError("The proposed file contains a null byte.")
        normalized = replacement.replace("\r\n", "\n").replace("\r", "\n")
        if b"\r\n" in self.raw and b"\n" not in self.raw.replace(b"\r\n", b""):
            normalized = normalized.replace("\n", "\r\n")
        encoding = "utf-8-sig" if self.raw.startswith(b"\xef\xbb\xbf") else "utf-8"
        return normalized.encode(encoding)

    def diff(self, replacement):
        updated = self.updated_bytes(replacement).decode("utf-8-sig")
        original_lines = self.text.splitlines(keepends=True)
        updated_lines = updated.splitlines(keepends=True)
        return list(
            difflib.unified_diff(
                original_lines,
                updated_lines,
                f"a/{self.name}",
                f"b/{self.name}",
            )
        )

    def apply(self, replacement):
        current = self.read(self.root, self.path)
        if current.path != self.path or current.raw != self.raw:
            raise ValueError(
                "The file changed on disk. Generate a new proposal from its latest version."
            )
        atomic_write(self.path, self.updated_bytes(replacement), self.path.stat().st_mode)
