"""Read-only checks for resolved Linux outputs and their payload inventory."""
import json
from pathlib import Path
import subprocess
import tempfile
import unicodedata

from midi_checks import require
from stage import manifest
import midi_checks

BOARDS = {
    "Pi4B": ("bcm2711", "bcm2711-rpi-4-b", "PI4", b"raspberrypi,4-model-b"),
    "Zero2W": ("bcmrpi3", "bcm2710-rpi-zero-2-w", "PI", b"raspberrypi,model-zero-2-w"),
}


def key(path):
    return unicodedata.normalize("NFC", str(path)).casefold()


def verify_files(directory, expected):
    require(directory.is_dir() and not directory.is_symlink(), f"Unsafe payload directory {directory}")
    actual = manifest(directory, exclude_source_files=False)
    names = {key(path) for path in actual}
    require(len(names) == len(actual), "Normalized filename collision in payload")
    require(names == set(expected), "Missing or unexpected filenames in payload")
    for path, (_, checksum) in actual.items():
        require(expected.get(key(path)) == checksum.hex(), f"Unexpected or changed file {path}")


def resolved(model, config):
    kernel, dt, variant, _ = BOARDS[model]
    lines = config.splitlines()
    for name, value in (("BR2_LINUX_KERNEL_DEFCONFIG", f'"{kernel}"'),
                        ("BR2_LINUX_KERNEL_INTREE_DTS_NAME", f'"broadcom/{dt}"'),
                        ("BR2_PACKAGE_RPI_FIRMWARE_VARIANT_" + variant, "y")):
        require([line for line in lines if line.startswith(name + "=")] == [name + "=" + value],
                f"Resolved {name} does not match {model}")
    variants = [line for line in lines if line.startswith("BR2_PACKAGE_RPI_FIRMWARE_VARIANT_")
                and line.endswith("=y")]
    require(len(variants) == 1, "Ambiguous firmware selection")


def verify_boot(model, boot, images, source):
    _, dt, _, compatible = BOARDS[model]
    dtb = dt + ".dtb"
    blob = midi_checks.local_node(boot, dtb).read_bytes()
    require(blob.startswith(b"\xd0\x0d\xfe\xed") and compatible + b"\0" in blob,
            "Wrong board device tree")
    with midi_checks.local_node(boot, "Image").open("rb") as kernel:
        require(kernel.read(64)[56:60] == b"ARM\x64", "Expected an ARM64 kernel")
    firmware = ["start4.elf", "fixup4.dat"] if model == "Pi4B" else [
        "bootcode.bin", "start.elf", "fixup.dat"]
    files = {"Image": images/"Image", dtb: images/dtb,
             "config.txt": source/"buildroot/rootfs_overlay/boot/config.txt",
             "cmdline.txt": source/"buildroot/board/slowcomputer/cmdline.txt"}
    for name in firmware + ["overlays/vc4-kms-v3d.dtbo", "overlays/disable-bt.dtbo", "overlays/dwc2.dtbo"]:
        files[name] = images/"rpi-firmware"/name
    for name, original in files.items():
        base = images if images in original.parents else source
        midi_checks.regular(midi_checks.local_node(base, original.relative_to(base)))
        extracted = midi_checks.local_node(boot, name)
        require(original.stat().st_size and extracted.read_bytes() == original.read_bytes(),
                f"Incorrect boot file {name}")


def manifest_entries(pairs):
    expected = {}
    for path, digest in pairs:
        name = key(path)
        require(name not in expected, f"Normalized filename collision in content.json: {path}")
        expected[name] = digest
    return expected


def verify_outputs(model, *, build=Path("."), source=Path("/work/src"), bundle_dir=Path("/bundle")):
    files, debug_pin, copy_pin = midi_checks.profile(model)
    images = midi_checks.local_node(build, "output/images")
    midi_checks.local_node(source, ".")
    index = midi_checks.regular(midi_checks.local_node(bundle_dir, "content.json"))
    resolved(model, midi_checks.regular(midi_checks.local_node(build, ".config")).read_text())
    policies = midi_checks.check_target(build/"output/target", files)
    debug = midi_checks.tool(Path(midi_checks.DEBUGFS), debug_pin)
    mcopy = midi_checks.tool(build/"output/host/bin/mcopy", copy_pin)
    installed = midi_checks.check_ext4(images/"rootfs.ext4", files, debug)
    differences = sorted(p for p in policies.keys() | installed.keys()
                         if policies.get(p) != installed.get(p))
    require(not differences, f"Mount policy files differ in target and ext4: {differences}")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve(strict=True)
        for name in ("boot", "data"):
            folder = Path(tmp)/name
            folder.mkdir()
            image = midi_checks.local_node(images, name+".vfat")
            midi_checks.regular(image)
            subprocess.run([mcopy, "-s", "-i", str(image),
                            "::/*", str(folder)], check=True, env=midi_checks.TOOL_ENV, timeout=120)
        # Include unreferenced and hidden boot paths in the special-file check.
        manifest(Path(tmp)/"boot", exclude_source_files=False)
        verify_boot(model, Path(tmp)/"boot", images, source)
        expected = json.loads(index.read_text(), object_pairs_hook=manifest_entries)
        midi_checks.check_compositions(Path(tmp)/"data", expected)
        verify_files(Path(tmp)/"data", expected)
    print(f"Validated {model} boot files and bundled content.")
