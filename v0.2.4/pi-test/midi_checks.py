"""Read-only checks for the SlowOS MIDI paths in Linux build outputs."""
import hashlib
import stat
import os
from pathlib import Path
import re
import subprocess
from unicodedata import normalize


LINK = "/root/MIDI"
DIRECTORIES = ("/root", "/root/Music", "/root/Music/MIDI")
FIRSTBOOT = "/etc/init.d/S01firstboot"
POLICY = (FIRSTBOOT, "/etc/fstab", "/usr/bin/slowos-usb-export",
          "/usr/bin/slowos-usb-unexport")
SHARED = "/usr/share/slowos"
HELPERS = (SHARED + "/usb.sh", SHARED + "/preserve-music.sh")
DEBUGFS = "/usr/sbin/debugfs"


# No production approvals. Only a separate review of the complete policy set
# and builder tools may add a profile here. Never learn pins from the build.
REVIEWED = {}
UNEXPORT = POLICY[3]
PARENTS = ("/etc", "/etc/init.d", "/usr", "/usr/bin", "/usr/share", SHARED)
TOOL_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
            "MTOOLSRC": "/dev/null"}


def profile(model):
    approved = REVIEWED.get(model)
    require(approved is not None, f"No reviewed policy for {model}. Export disabled.")
    files, debugfs, mcopy = approved
    require(set(POLICY) <= files.keys() <= set(POLICY + HELPERS)
            and all(re.fullmatch("[0-9a-f]{64}", v) for v in (*files.values(), debugfs, mcopy)),
            "Incomplete reviewed profile")
    return approved


def local_node(root, relative):
    root = root.absolute()
    require(".." not in root.parts and all(not p.is_symlink() for p in (*reversed(root.parents), root))
            and root.is_dir(), f"Unsafe output directory or symlink {root}")
    node = root
    for part in Path(relative).parts:
        require(part not in ("/", ".."), f"Unsafe relative path {relative}")
        node = node / part
        require(not node.is_symlink(), f"{node}: expected real directory or file, found symlink")
    return node


def regular(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1
            and path.stat().st_size > 0, f"{path}: missing or invalid regular file")
    return path


def tool(path, digest):
    path = regular(local_node(path.parent, path.name))
    require(stat.S_IMODE(path.stat().st_mode) == 0o755 and
            hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"Unreviewed tool {path}")
    return str(path)


def permissions(path):
    return 0o644 if path == "/etc/fstab" else 0o755


def reviewed(path, data, files):
    require(path in files and b"\0" not in data and data.strip()
            and hashlib.sha256(data).hexdigest() == files[path], f"Unreviewed policy {path}")
    return data


def check_target(target, files):
    for path in DIRECTORIES + PARENTS:
        require(local_node(target, path[1:]).is_dir(), f"{target}{path}: expected real directory")
    link = target / LINK[1:]
    require(link.is_symlink() and os.readlink(link) == "Music/MIDI",
            f"{link}: expected exact symlink /root/MIDI -> Music/MIDI")
    shared = target / SHARED[1:]
    require({p.name for p in shared.iterdir()} == {"fonts"} | {
        Path(p).name for p in HELPERS if p in files} and
        local_node(shared, "fonts").is_dir(), "Unreviewed shared directory inventory")
    result = {}
    for path in files:
        node = regular(local_node(target, path[1:]))
        require(stat.S_IMODE(node.stat().st_mode) == permissions(path), f"Wrong mode {path}")
        result[path] = reviewed(path, node.read_bytes(), files)
    return result


def inspect(image, command, binary):
    try:
        result = subprocess.run([binary, "-R", command, str(image)], capture_output=True,
                                env=TOOL_ENV, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Cannot run reviewed debugfs") from exc
    require(not result.returncode and re.fullmatch(
        rb"(?:debugfs [0-9]+(?:\.[0-9]+)+ \([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4}\)\n)?",
        result.stderr) and result.stdout.strip(), f"{image}: debugfs {command} failed")
    if command.startswith("cat "):
        return result.stdout
    return result.stdout.decode("ascii")


# Intentionally narrow mock-tested dialect. Require the complete record in
# order, including allocation details. Only one 4 KiB extent is supported.
TIME = (r" +0x[0-9a-f]{8}:[0-9a-f]{8} +-- +(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +(?:[1-9]|[12][0-9]|3[01]) "
        r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9] [0-9]{4}\n")
RECORD = re.compile(
    r"Inode: +([1-9][0-9]*) +Type: +(directory|regular|symlink) +Mode: +(0[0-7]{3}) +Flags: (0x80000|0x0)\n"
    r"Generation: +[0-9]+ +Version: +0x[0-9a-f]{8}:[0-9a-f]{8}\n"
    r"User: +0 +Group: +0 +Project: +0 +Size: +([1-9][0-9]*)\n"
    r"File ACL: +0\nLinks: +([1-9][0-9]*) +Blockcount: +(0|8)\n"
    r"Fragment: +Address: +0 +Number: +0 +Size: +0\n"
    + "".join(" *" + name + ":" + TIME for name in ("ctime", "atime", "mtime", "crtime"))
    + r"Size of extra inode fields: +32\nInode checksum: +0x[0-9a-f]{8}\n"
    r'(?:EXTENTS:\n\(0\):([1-9][0-9]*)\n|Fast link dest: "Music/MIDI"\n)'
)


def check_ext4(image, files, binary):
    local_node(image.parent, ".")
    if image.is_symlink():
        require(os.readlink(image) == "rootfs.ext2", "Unsafe image symlink")
        regular(image.parent / "rootfs.ext2")
    else:
        regular(image)
    inodes, blocks = {}, set()

    def record(path, kind, modes):
        match = RECORD.fullmatch(inspect(image, "stat " + path, binary))
        error = f"{image}:{path}: invalid debugfs stat"
        require(match, error)
        ino, typ, mode, flags, size, links, count, block = match.groups()
        size = int(size)
        require(typ == kind and int(mode, 8) in modes and ino not in inodes.values()
                and int(ino) > 2 and (int(links) >= 2 if kind == "directory" else links == "1"), error)
        if kind == "symlink":
            require(not block and flags == "0x0" and count == "0" and size == len("Music/MIDI"), error)
        else:
            require(block and block not in blocks and count == "8" and flags == "0x80000"
                    and (int(block) + 1) * 4096 <= image.stat().st_size
                    and (size == 4096 if kind == "directory" else size <= 4096), error)
            blocks.add(block)
        inodes[path] = ino
        return size

    for path in DIRECTORIES + PARENTS + (SHARED + "/fonts",):
        record(path, "directory", (0o700, 0o755) if path == "/root" else (0o755,))
    record(LINK, "symlink", (0o777,))
    result = {}
    for path in files:
        size = record(path, "regular", (permissions(path),))
        data = inspect(image, "cat " + path, binary)
        require(len(data) == size, f"{image}:{path}: inconsistent byte count")
        result[path] = reviewed(path, data, files)

    listing = inspect(image, "ls -p " + SHARED, binary)
    entries = {".": SHARED, "..": "/usr/share", "fonts": SHARED + "/fonts"}
    entries.update({Path(p).name: p for p in HELPERS if p in files})
    rows = []
    for name, path in entries.items():
        mode, size = ("100755", len(result[path])) if path in result else ("040755", "")
        rows.append(f"/{inodes[path]}/{mode}/0/0/{name}/{size}/")
    require(listing.endswith("\n") and sorted(listing[:-1].split("\n")) == sorted(rows),
            f"{image}: inconsistent debugfs listing")
    return result


def check_compositions(data, expected):
    data = data.absolute()
    directory = local_node(data, "Music/MIDI/compositions")
    require(directory.is_dir() and not directory.is_symlink(),
            "data.vfat: missing Music/MIDI/compositions directory")
    scores = {name for name in expected if name.startswith("music/midi/compositions/")
              and name.endswith((".mid", ".midi"))}
    require(scores, "content.json: no MIDI compositions expected for data.vfat")
    # FAT can change case. The full manifest comparison also checks every hash.
    seen = set()
    for score in directory.rglob("*"):
        require(not score.is_symlink(), f"data.vfat: unsafe symlink {score}")
        if score.suffix.lower() in (".mid", ".midi"):
            require(score.is_file() and not score.is_symlink() and score.stat().st_size > 0,
                    f"data.vfat: empty or invalid composition {score.name}")
            name = normalize("NFC", str(score.relative_to(data))).casefold()
            require(name not in seen, f"data.vfat: normalized composition collision at {name}")
            seen.add(name)
    if seen != scores:
        raise ValueError(f"data.vfat: MIDI composition mismatch at {min(seen ^ scores)}")


def require(ok, message):
    if not ok:
        raise ValueError(message)
