"""Hash regular files in a candidate output tree."""
import hashlib
import shutil
import stat


IGNORE = shutil.ignore_patterns(".git", ".DS_Store", "._*", "target", ".buildroot")


def manifest(root, *, exclude_source_files=True):
    files = {}

    def visit(directory):
        for path in directory.iterdir():
            if exclude_source_files and IGNORE(directory, [path.name]):
                continue
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                visit(path)
            elif stat.S_ISREG(mode):
                if not exclude_source_files and path.stat().st_nlink != 1:
                    raise ValueError(f"Unexpected hard link {path}")
                h = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(chunk)
                files[path.relative_to(root)] = (mode & 0o111, h.digest())
            else:
                raise ValueError(f"Cannot snapshot symlink or special file {path}")

    visit(root)
    return files
