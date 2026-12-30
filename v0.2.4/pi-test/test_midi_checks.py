"""Disposable directory and mocked debugfs fixtures. No mount or image creation."""
import hashlib
import json
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import midi_checks as checks
import payload


# Only synthetic bytes are pinned in tests. No input from a candidate tree.
F, T, E, U = checks.POLICY
FIXTURE = {F: "#!/bin/sh\n# synthetic firstboot\nexit 1\n",
           T: "/dev/example /data vfat defaults 0 0\n",
           E: "#!/bin/sh\n# synthetic export disabled\nexit 1\n",
           U: "#!/bin/sh\n# synthetic unexport\nexit 1\n"}
HELP = "#!/bin/sh\n# synthetic helper\nexit 1\n"
DEBUG = b"mock debugfs"
COPY = b"mock mcopy"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata(ino, kind, mode, size):
    fast = kind == "symlink"
    times = "".join(f" {k}: 0x00000000:00000000 -- Thu Jan  1 00:00:00 1970\n"
                    for k in ("ctime", "atime", "mtime", "crtime"))
    return (f"Inode: {ino}   Type: {kind}    Mode: {mode}   Flags: {'0x0' if fast else '0x80000'}\n"
            "Generation: 0    Version: 0x00000000:00000000\n"
            f"User: 0   Group: 0   Project: 0   Size: {size}\nFile ACL: 0\n"
            f"Links: {3 if kind == 'directory' else 1}   Blockcount: {0 if fast else 8}\n"
            "Fragment:  Address: 0    Number: 0    Size: 0\n" + times +
            "Size of extra inode fields: 32\nInode checksum: 0xabcd1234\n" +
            ('Fast link dest: "Music/MIDI"\n' if fast else f"EXTENTS:\n(0):{ino + 10}\n"))


class MidiOutputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = work = Path(temp.name).resolve()
        self.target = work/"output/target"
        self.fallback = self.target/"root/Music/MIDI"
        self.link = self.target/"root/MIDI"
        self.images = work/"output/images"
        self.images.mkdir(parents=True)
        self.image = self.images/"rootfs.ext4"
        self.image.write_bytes(b"mock only".ljust(4096 * 80, b" "))
        self.data = work/"data"
        self.score = self.data/"Music/MIDI/compositions/bach/test.mid"
        self.score.parent.mkdir(parents=True)
        self.score.write_bytes(b"fixture score")
        self.expected = {payload.key(self.score.relative_to(self.data)): digest(self.score.read_bytes())}
        self.debug = work/"debugfs"
        self.copy = work/"output/host/bin/mcopy"
        self.copy.parent.mkdir(parents=True)
        for node, data in ((self.debug, DEBUG), (self.copy, COPY)):
            node.write_bytes(data)
            node.chmod(0o755)
        self.production = checks.REVIEWED
        self.pins = {p: digest(s.encode()) for p, s in FIXTURE.items()}
        test_profile = {"Pi4B": (self.pins, digest(DEBUG), digest(COPY))}
        for mock in (patch.object(checks, "DEBUGFS", str(self.debug)),
                     patch.object(checks, "REVIEWED", test_profile)):
            mock.start()
            self.addCleanup(mock.stop)
        self.output = {}
        dirs = checks.DIRECTORIES + checks.PARENTS + (checks.SHARED + "/fonts",)
        inos = dict(zip(dirs, range(12, 12 + len(dirs))))
        for path, ino in inos.items():
            (self.target/path[1:]).mkdir(parents=True, exist_ok=True)
            self.output["stat " + path] = metadata(ino, "directory", "0755", 4096)
        self.link.symlink_to("Music/MIDI")
        self.output["stat " + checks.LINK] = metadata(25, "symlink", "0777", 10)
        self.ls = "ls -p " + checks.SHARED
        self.output[self.ls] = "".join(f"/{inos[path]}/040755/0/0/{name}//\n"
            for name, path in ((".", checks.SHARED), ("..", "/usr/share"),
                               ("fonts", checks.SHARED + "/fonts")))
        for path, text in FIXTURE.items():
            self.policy(path, text)

    def policy(self, path, text):
        node = self.target/path[1:]
        node.write_bytes(text.encode())
        node.chmod(0o644 if path == T else 0o755)
        self.output["cat " + path] = text
        ino = 30 + (checks.POLICY + checks.HELPERS).index(path)
        self.output["stat " + path] = metadata(ino, "regular", "0644" if path == T else "0755",
                                               len(text.encode()))

    def helper(self, path, text):
        self.policy(path, text)
        ino = 34 + checks.HELPERS.index(path)
        self.output[self.ls] += f"/{ino}/100755/0/0/{Path(path).name}/{len(text.encode())}/\n"

    def debugfs(self, args, **kwargs):
        self.assertEqual(args, [checks.DEBUGFS, "-R", args[2], str(self.image)])
        self.assertIn(args[2].split()[0], ("stat", "cat", "ls"))
        self.assertEqual(kwargs["env"], checks.TOOL_ENV)
        return subprocess.CompletedProcess(args, 0, self.output.get(args[2], "").encode(),
                                           b"debugfs 1.47.0 (5-Feb-2023)\n")

    def test_valid_outputs(self):
        verify = self.pipeline()
        verify()
        self.assertEqual(self.production, {})
        with patch.object(checks, "REVIEWED", self.production):
            self.assertRaisesRegex(ValueError, "No reviewed", verify)

    def test_target_requires_literal_link_and_real_fallback(self):
        verify = self.pipeline()
        self.fallback.rmdir()
        self.fallback.symlink_to(self.work)
        self.assertRaisesRegex(ValueError, "symlink", verify)

    def test_ext4_wrong_link_or_directory(self):
        verify = self.pipeline()
        for path in checks.DIRECTORIES:
            with patch.dict(self.output, {"stat " + path: self.output["stat /root/MIDI"]}):
                self.assertRaisesRegex(ValueError, "invalid debugfs stat", verify)

    def test_debugfs_missing_or_silent_failure(self):
        verify = self.pipeline()
        for rc, out, err in [(0,b"",b""),(0,b"partial",b"bad inode"),(1,b"partial",b"")]:
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([],rc,out,err)):
                self.assertRaisesRegex(ValueError, "debugfs stat", verify)
        self.debug.unlink()
        self.assertRaisesRegex(ValueError, "missing", verify)

    def test_separate_bind_rejected_in_both_outputs(self):
        verify = self.pipeline()
        for path, original in FIXTURE.items():
            self.policy(path, original + "mount --bind /data/x /root/MIDI\n")
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            (self.target/path[1:]).write_text(original)
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            self.policy(path, original)

    def test_missing_music_bind(self):
        verify = self.pipeline()
        for p in (F, U):
            self.policy(p, "# mount --bind /data/Music /root/Music")
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            self.policy(p, FIXTURE[p])

    def test_variable_mounts(self):
        verify = self.pipeline()
        for text in ('a=/data/x b=/root/MIDI\nmount --bind "$a" "$b"',
                     'x="mount --bind /data/x /root/MIDI"\n$x'):
            self.policy(E, text)
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)

    def test_shared_policy_in_both_outputs(self):
        verify = self.pipeline()
        for path in checks.HELPERS:
            self.pins[path] = digest(HELP.encode())
            self.helper(path, HELP)
            verify()
            node = self.target/path[1:]
            node.chmod(0o644)
            self.assertRaisesRegex(ValueError, "Wrong mode", verify)
            node.chmod(0o755)
            k = "stat " + path
            with patch.dict(self.output, {k:self.output[k].replace("0755", "0644")}):
                self.assertRaisesRegex(ValueError, "invalid debugfs stat", verify)
            with patch.dict(self.output, {self.ls:self.output[self.ls].replace("100755", "040755")}):
                self.assertRaisesRegex(ValueError, "inconsistent debugfs listing", verify)
            node.unlink()
            self.assertRaises(ValueError, verify)
            node.write_text(HELP)
            node.chmod(0o755)
            with patch.dict(self.output, {k:""}):
                self.assertRaisesRegex(ValueError, "debugfs stat", verify)

    def test_missing_policies(self):
        verify = self.pipeline()
        for path in checks.POLICY:
            node = self.target/path[1:]
            node.unlink()
            self.assertRaisesRegex(ValueError, "missing", verify)
            self.policy(path, FIXTURE[path])
            for verb in ("stat ", "cat "):
                with patch.dict(self.output, {verb+path:""}):
                    self.assertRaisesRegex(ValueError, "debugfs", verify)

    def test_malformed_diagnostics(self):
        verify = self.pipeline()
        for k, bad in [(self.ls,"bad listing"),(self.ls,self.output[self.ls]*2),
                       ("stat /root",self.output["stat /root"]*2),
                       ("stat /root/MIDI",self.output["stat /root/MIDI"]+'Fast link dest: "other"\n')]:
            with patch.dict(self.output,{k:bad}):
                self.assertRaisesRegex(ValueError, "debugfs", verify)

    def test_missing_empty_or_changed_composition(self):
        self.assertRaisesRegex(ValueError, "no MIDI", checks.check_compositions, self.data, {})
        self.score.write_bytes(b"altered")
        self.assertRaisesRegex(ValueError, "changed file.*test.mid", payload.verify_files,
                               self.data, self.expected)
        self.score.write_bytes(b"")
        self.assertRaisesRegex(ValueError, "empty", checks.check_compositions, self.data, self.expected)
        self.score.unlink()
        self.assertRaisesRegex(ValueError, "mismatch", checks.check_compositions, self.data, self.expected)
        self.score.parent.parent.rename(self.data/"misplaced")
        self.assertRaisesRegex(ValueError, "missing Music/MIDI", checks.check_compositions,
                               self.data, self.expected)

    def test_normalized_collisions(self):
        for first, second in [("a.mid", "A.MID"), ("é.mid", "e\u0301.mid"), ("ss.mid", "ß.mid")]:
            self.assertRaisesRegex(ValueError, "collision", payload.manifest_entries,
                                   [(first, "same"), (second, "same")])
        files = {Path("a.mid"): (0, b"a"), Path("A.MID"): (0, b"a")}
        with patch.object(payload, "manifest", return_value=files):
            self.assertRaisesRegex(ValueError, "collision", payload.verify_files, self.data,
                                   {"a.mid": "61", "missing.mid": "61"})
        with patch.object(Path, "rglob", return_value=[self.score, self.score]):
            self.assertRaisesRegex(ValueError, "collision", checks.check_compositions,
                                   self.data, self.expected)

    def test_escape_paths(self):
        for node, check in [(self.target/"etc", lambda: checks.check_target(self.target, self.pins)),
                            (self.data/"Music", lambda: checks.check_compositions(self.data, self.expected)),
                            (self.image, lambda: checks.check_ext4(self.image, self.pins, checks.DEBUGFS))]:
            outside = self.work/("outside-" + node.name)
            node.rename(outside)
            node.symlink_to(outside)
            self.assertRaises(ValueError, check)
            node.unlink()
            outside.rename(node)
        (self.score.parent/"external").symlink_to(self.work)
        self.assertRaisesRegex(ValueError, "symlink", checks.check_compositions, self.data, self.expected)

    def pipeline(self):
        model = "Pi4B"
        source = self.work/"src"
        bundle = self.work/"bundle"
        bundle.mkdir()
        (bundle/"content.json").write_text(json.dumps(self.expected))
        (self.work/".config").write_text('BR2_LINUX_KERNEL_DEFCONFIG="bcm2711"\n'
            'BR2_LINUX_KERNEL_INTREE_DTS_NAME="broadcom/bcm2711-rpi-4-b"\n'
            'BR2_PACKAGE_RPI_FIRMWARE_VARIANT_PI4=y\n')
        for name in ("data.vfat", "boot.vfat"):
            (self.images/name).write_bytes(b"fixture")
        boot = self.work/"boot"
        for name in ("Image", "bcm2711-rpi-4-b.dtb", "start4.elf", "fixup4.dat",
                     "overlays/vc4-kms-v3d.dtbo", "overlays/disable-bt.dtbo", "overlays/dwc2.dtbo",
                     "config.txt", "cmdline.txt"):
            original = self.images/"rpi-firmware"/name
            data = b"mock"
            if name == "Image":
                original, data = self.images/name, bytes(56) + b"ARM\x64"
            elif name.endswith(".dtb"):
                original, data = self.images/name, b"\xd0\x0d\xfe\xedraspberrypi,4-model-b\0"
            elif name == "config.txt":
                original = source/"buildroot/rootfs_overlay/boot/config.txt"
            elif name == "cmdline.txt":
                original = source/"buildroot/board/slowcomputer/cmdline.txt"
            for path in (original, boot/name):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

        def tools(args, **kwargs):
            if args[0] == checks.DEBUGFS:
                return self.debugfs(args, **kwargs)
            self.assertEqual(args[0], str(self.work/"output/host/bin/mcopy"))
            self.assertEqual(args[1:3], ["-s", "-i"])
            self.assertEqual(kwargs["env"], checks.TOOL_ENV)
            folder = {"boot.vfat": boot, "data.vfat": self.data}[Path(args[3]).name]
            shutil.copytree(folder, args[-1], dirs_exist_ok=True, symlinks=True)

        def verify():
            payload.verify_outputs(model, build=self.work, source=source, bundle_dir=bundle)

        mock_tools = patch.object(subprocess, "run", side_effect=tools)
        mock_tools.start()
        self.addCleanup(mock_tools.stop)
        return verify

    def test_verify_outputs_pipeline(self):
        verify = self.pipeline()
        boot = self.work/"boot"
        verify()
        (boot/"Image").unlink()
        (boot/"Image").symlink_to(self.images/"Image")
        self.assertRaisesRegex(ValueError, "symlink", verify)
        (boot/"Image").unlink()
        shutil.copyfile(self.images/"Image", boot/"Image")
        self.link.unlink()
        self.assertRaisesRegex(ValueError, "exact symlink", verify)
        self.link.symlink_to("Music/MIDI")
        with patch.dict(self.output, {"cat /etc/fstab": "/data/Music/MIDI /root/MIDI none bind 0 0"}):
            self.assertRaisesRegex(ValueError, "inconsistent byte count", verify)

        with patch.dict(self.output, {"ls -p " + checks.SHARED: "/2/040755/0/0/.//\n/1/040755/0/0/..//\n"}):
            self.assertRaisesRegex(ValueError, "inconsistent debugfs listing", verify)
        self.score.write_bytes(b"wrong")
        self.assertRaisesRegex(ValueError, "changed file", verify)
        self.score.unlink()
        self.assertRaisesRegex(ValueError, "composition mismatch", verify)

    def test_pipeline_unsafe_operands(self):
        verify = self.pipeline()
        for snippet, prior_diagnostic in [
            ('src=/data/other dst=/root/MIDI\nmount --bind "$src" "$dst"', "separate MIDI"),
            ('export DATA_MNT=/data BINDINGS="Music MIDI"\n'
             'for n in $BINDINGS; do mount --bind "$DATA_MNT/$n" "/root/$n"; done',
             "unknown BINDINGS"),
            ('mount --bind /data/other /root/MI\\\nDI', "separate MIDI"),
            ('mount --bind /data/other "${HOME_DIR}/${name:-MIDI}"', "unsupported mount"),
            ('mount --bind /data/other "$unknown"', "unsupported mount"),
            ('dst=/root/MIDI\nexport dst=/root/Music alias=$dst\n'
             'mount --bind /data/other "$alias"', "separate MIDI"),
            ('n=Music\nfor n in Music MIDI; do mount --bind /data/$n /root/$n; done',
             "unsupported mount"),
            ('echo "$(mount --bind /data/other /root/MIDI)"', "unsupported substitution"),
            ('mount --bind /data/other /root/"MI"DI', "separate MIDI"),
            ('x=/root/MIDI; mount --bind /data/other "$x"', "separate MIDI"),
            ('BINDINGS="Books Music"\nmount --bind "$DATA_MNT/$src" "$HOME_DIR/$name"',
             "unsupported mount"),
        ]:
            with self.subTest(snippet=snippet, prior=prior_diagnostic):
                self.policy(checks.POLICY[2], snippet)
                self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)

    def test_pipeline_requires_real_command(self):
        verify = self.pipeline()
        for path in (checks.FIRSTBOOT, checks.UNEXPORT):
            original = self.output["cat " + path]
            for snippet in ['echo mount --bind /data/Music /root/Music',
                            'printf "%s" "mount --bind /data/Music /root/Music"',
                            "mount --bind '$DATA_MNT/Music' '$HOME_DIR/Music'",
                            '# no rebind', 'mount --bind /data/Music /root/Music-old']:
                with self.subTest(path=path, snippet=snippet):
                    self.policy(path, snippet)
                    self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            self.policy(path, original)

    def test_pipeline_allowed_commands_and_logging(self):
        # Previously accepted syntax is still unreviewed drift.
        verify = self.pipeline()
        for snippet in [
            'mount -o bind /data/Music /root/Music',
            'mount --bind /data/Music /root/Music; true',
            'mount --bind /data/Music /root/Music && mkdir -p /root/Music/MIDI',
            'export DATA_MNT=/data BINDINGS="Books Music"\n'
            'src=$DATA_MNT/Music dst=/root/Music\nmount --bind "$src" "$dst"',
        ]:
            with self.subTest(snippet=snippet):
                self.policy(checks.FIRSTBOOT, snippet + '\n'
                            'echo "mount --bind /data/MIDI /root/MIDI"; echo usb.sh\n'
                            'mount --bind /data/MIDI-backups /root/MIDI-backups')
                self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)


    def test_pipeline_helper_reference_and_drift(self):
        verify = self.pipeline()
        self.policy(E, '. /usr/share/slowos/"us""b.sh"')
        self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
        self.policy(E, FIXTURE[E])
        self.helper(checks.HELPERS[0], HELP)
        self.assertRaisesRegex(ValueError, "inventory", verify)
        self.pins[checks.HELPERS[0]] = digest(HELP.encode())
        verify()
        for path in (checks.HELPERS[0], U, T):
            k = "cat " + path
            with patch.dict(self.output,{k:"X" + self.output[k][1:]}):
                self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)

    def test_pipeline_ext4_diagnostics(self):
        verify = self.pipeline()
        k = "stat /root"
        stat = self.output[k]
        for bad in (stat+"bad inode", stat+"Links: 3   Blockcount: 8\n",
                    stat.replace("0x00000000:00000000","0x:::"),
                    stat.split("(0)")[0], stat.replace("4096","0"),
                    stat.replace("Inode: 12","Inode: 13"), stat.replace("(0):22","(0):23"),
                    stat.replace("(0):22","(0):99999"), stat.replace("Flags: 0x80000","bad inode")):
            with patch.dict(self.output,{k:bad}):
                self.assertRaisesRegex(ValueError, "invalid debugfs stat", verify)
        for bad in ("",self.output[self.ls].replace("040755","100644"),
                    self.output[self.ls].replace("/19/","/0/")):
            with patch.dict(self.output,{self.ls:bad}):
                self.assertRaisesRegex(ValueError, "debugfs", verify)

    def test_pipeline_exact_link_and_payload(self):
        verify = self.pipeline()
        for dest in ("./Music/MIDI", "Music//MIDI", "/root/Music/MIDI", "Music/MIDI/"):
            with self.subTest(dest=dest):
                self.link.unlink()
                self.link.symlink_to(dest)
                self.assertRaisesRegex(ValueError, "exact symlink", verify)
                self.link.unlink()
                self.link.symlink_to("Music/MIDI")
                key = "stat /root/MIDI"
                with patch.dict(self.output, {key: self.output[key].replace("Music/MIDI", dest)}):
                    self.assertRaisesRegex(ValueError, "rootfs.ext4", verify)
        for name in ("Books/._unexpected", "Music/MIDI/compositions/target/extra.txt",
                     "Music/MIDI/compositions/extra.midi", "Pictures/.git/extra"):
            with self.subTest(name=name):
                node = self.data/name
                node.parent.mkdir(parents=True, exist_ok=True)
                node.write_bytes(b"extra")
                self.assertRaisesRegex(ValueError, "unexpected filenames|composition mismatch", verify)
                node.unlink()
        self.score.write_bytes(b"")
        self.assertRaisesRegex(ValueError, "empty", verify)

    def test_review_gate_drift(self):
        verify = self.pipeline()
        bad = "mount --bind /data/x /root/MIDI"
        good = "mount --bind /data/Music /root/Music"
        for path in (F, E, U):
            for suffix in ("# ignored \\\n"+bad, "("+bad+")", "exit 0\n"+good,
                           "x='"+bad+"'\n$x", good+"\nmount --bind /data/x /root/Music",
                           "d=/root/MIDI\nif false; then d=/root/Music; fi\nmount --bind /data/x $d",
                           "/usr/share/slowos/./usb.sh", "bash /usr/share/slowos/usb.sh",
                           "# harmless", "echo ok"):
                with self.subTest(path=path, suffix=suffix):
                    self.policy(path, FIXTURE[path] + suffix)
                    self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            self.policy(path, FIXTURE[path].replace("\n", "\r\n"))
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            self.policy(path, FIXTURE[path])
        for text in ("# disabled", "tmpfs /tmp tmpfs defaults", "x swapgarbage none defaults"):
            self.policy(T, text)
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)

    def test_review_gate_modes(self):
        verify = self.pipeline()
        for path in checks.POLICY:
            node = self.target/path[1:]
            node.chmod(0o600)
            self.assertRaisesRegex(ValueError, "Wrong mode", verify)
            self.policy(path, FIXTURE[path])
            k = "stat " + path
            with patch.dict(self.output, {k:self.output[k].replace("0755","0600").replace("0644","0600")}):
                self.assertRaisesRegex(ValueError, "invalid debugfs stat", verify)
            with patch.dict(self.output, {k:metadata(30+checks.POLICY.index(path), "regular",
                                                   "0644" if path == T else "0755", 0)}):
                self.assertRaisesRegex(ValueError, "invalid debugfs stat", verify)

    def test_review_gate_tools(self):
        verify = self.pipeline()
        for node in (self.copy, self.debug):
            data = node.read_bytes()
            node.write_bytes(b"other")
            self.assertRaisesRegex(ValueError, "Unreviewed tool", verify)
            node.write_bytes(data)
            node.chmod(0o644)
            self.assertRaisesRegex(ValueError, "Unreviewed tool", verify)
            node.unlink()
            self.assertRaisesRegex(ValueError, "missing", verify)
            node.symlink_to(self.image)
            self.assertRaisesRegex(ValueError, "symlink", verify)
            node.unlink()
            node.write_bytes(data)
            node.chmod(0o755)
        subprocess.run.assert_not_called()
        verify()

    def test_review_gate_escapes(self):
        verify = self.pipeline()
        for node in (self.copy.parent, self.work/"src", self.work/"bundle", self.work/"output",
                     self.target/"usr/share", self.images/"rpi-firmware", self.target/F[1:]):
            outside = self.work/"moved"
            node.rename(outside)
            node.symlink_to(outside)
            self.assertRaisesRegex(ValueError, "symlink", verify)
            node.unlink()
            outside.rename(node)
        (self.work/"boot/.extra").symlink_to(self.work)
        self.assertRaisesRegex(ValueError, "symlink", verify)

    def test_review_gate_helper_inventory(self):
        verify = self.pipeline()
        for path in checks.HELPERS:
            self.pins[path] = digest(HELP.encode())
            self.assertRaisesRegex(ValueError, "inventory", verify)
            before = self.output[self.ls]
            self.helper(path, HELP)
            with patch.dict(self.output, {self.ls:before}):
                self.assertRaisesRegex(ValueError, "inconsistent debugfs listing", verify)
            for field in ("100755", str(len(HELP.encode())), Path(path).name):
                with patch.dict(self.output, {self.ls:self.output[self.ls].replace(field,"999")}):
                    self.assertRaisesRegex(ValueError, "inconsistent debugfs listing", verify)
            verify()

    def test_review_gate_candidate_unapproved(self):
        verify = self.pipeline()
        br = Path(__file__).resolve().parents[1]/"buildroot"
        post = (br/"board/slowcomputer/post-build.sh").read_text()
        self.policy(F, post.split("<< 'FIRSTBOOT'\n",1)[1].split("\nFIRSTBOOT\n",1)[0]+"\n")
        for path in (E,U):
            self.policy(path, (br/"rootfs_overlay"/path[1:]).read_text())
        self.assertEqual(self.output["cat "+E], '#!/bin/sh\necho "USB export disabled pending review" >&2\nexit 1\n')
        self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
        subprocess.run.assert_not_called()

    def test_review_gate_defaults(self):
        import launch
        with patch.object(checks, "REVIEWED", self.production), patch.object(subprocess, "run") as run:
            for board in payload.BOARDS:
                self.assertRaisesRegex(ValueError, "No reviewed", payload.verify_outputs, board)
            self.assertRaisesRegex(RuntimeError, "disabled", launch.build)
            run.assert_not_called()
        verify = self.pipeline()
        for p in checks.POLICY:
            with patch.dict(self.pins):
                del self.pins[p]
                self.assertRaisesRegex(ValueError, "Incomplete", verify)
        subprocess.run.assert_not_called()

    def test_review_gate_helper_bytes(self):
        verify = self.pipeline()
        for path in checks.HELPERS:
            self.pins[path] = digest(HELP.encode())
            self.helper(path, HELP)
            verify()
            node = self.target/path[1:]
            changed = HELP.replace("exit 1", "exit 0")
            node.write_text(changed)
            self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
            node.write_text(HELP)
            with patch.dict(self.output, {"cat " + path:changed}):
                self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)

    def test_review_gate_policy_image_sizes(self):
        verify = self.pipeline()
        for path in checks.POLICY:
            with patch.dict(self.output, {"cat " + path:FIXTURE[path]+"\n"}):
                self.assertRaisesRegex(ValueError, "inconsistent byte count", verify)
            with patch.dict(self.output, {"cat " + path:"X"+FIXTURE[path][1:]}):
                self.assertRaisesRegex(ValueError, "Unreviewed policy", verify)
