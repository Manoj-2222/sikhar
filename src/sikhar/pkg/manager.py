"""
Sikhar Package Manager Implementation
Handles dependency management, sikhar.toml manipulation, real local path & git
dependency installation, deterministic sikhar.lock generation, and project packaging.
"""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

LOCKFILE_NAME = "sikhar.lock"


def _hash_directory(directory: Path) -> str:
    """Compute a deterministic SHA-256 hash of all files in a package directory."""
    hasher = hashlib.sha256()
    if directory.is_file():
        hasher.update(directory.read_bytes())
        return hasher.hexdigest()

    for file_path in sorted(p for p in directory.rglob("*") if p.is_file()):
        if ".git" in file_path.parts or "__pycache__" in file_path.parts:
            continue
        rel = file_path.relative_to(directory).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(file_path.read_bytes())
    return hasher.hexdigest()


def load_lockfile(root_dir: Optional[Path] = None) -> Dict[str, Any]:
    root = root_dir or Path.cwd()
    lock_path = root / LOCKFILE_NAME
    if not lock_path.exists():
        return {"version": 1, "packages": {}}
    try:
        return json.loads(lock_path.read_text(encoding="utf-8"))
    except Exception:
        return {"version": 1, "packages": {}}


def save_lockfile(root_dir: Path, packages: Dict[str, Dict[str, str]]) -> Path:
    lock_path = root_dir / LOCKFILE_NAME
    payload = {"version": 1, "packages": dict(sorted(packages.items()))}
    lock_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return lock_path


def _install_path_dependency(dep_name: str, raw_path: str, root: Path, target_dep: Path) -> Dict[str, str]:
    src = Path(raw_path)
    if not src.is_absolute():
        src = (root / src).resolve()

    if not src.exists():
        raise FileNotFoundError(f"Local dependency '{dep_name}' not found at '{src}'")

    if target_dep.exists():
        shutil.rmtree(target_dep)

    if src.is_dir():
        shutil.copytree(
            src,
            target_dep,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".sikhar", "dist"),
        )
    else:
        target_dep.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target_dep / f"{dep_name}.sk")

    return {
        "name": dep_name,
        "source": "path",
        "spec": f"path:{raw_path}",
        "resolved": str(src),
        "hash": _hash_directory(target_dep),
    }


def _install_git_dependency(dep_name: str, raw_spec: str, target_dep: Path) -> Dict[str, str]:
    url = raw_spec
    ref: Optional[str] = None
    if "#" in raw_spec:
        url, ref = raw_spec.split("#", 1)

    if target_dep.exists():
        shutil.rmtree(target_dep)

    cmd = ["git", "clone", "--depth", "1"]
    if ref:
        cmd.extend(["--branch", ref])
    cmd.extend([url, str(target_dep)])

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to clone git dependency '{dep_name}' from '{url}': {proc.stderr.strip()}")

    rev_proc = subprocess.run(["git", "-C", str(target_dep), "rev-parse", "HEAD"], capture_output=True, text=True)
    commit = rev_proc.stdout.strip() if rev_proc.returncode == 0 else "unknown"

    return {
        "name": dep_name,
        "source": "git",
        "spec": f"git:{raw_spec}",
        "resolved": commit,
        "hash": _hash_directory(target_dep),
    }


def load_manifest(manifest_path: Path) -> Dict[str, Any]:
    if not manifest_path.exists():
        return {}
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    data: Dict[str, Any] = {"dependencies": {}}
    current_section = "root"

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current_section = stripped[1:-1].strip()
            if current_section not in data:
                data[current_section] = {}
            continue

        if "=" in stripped:
            k, v = stripped.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if current_section == "root":
                data[k] = v
            else:
                data[current_section][k] = v

    return data


def save_manifest(manifest_path: Path, data: Dict[str, Any]) -> None:
    lines = []
    # Root section
    for k, v in data.items():
        if k != "dependencies" and not isinstance(v, dict):
            lines.append(f'{k} = "{v}"')

    lines.append("")
    lines.append("[dependencies]")
    deps = data.get("dependencies", {})
    for dep_name, dep_ver in sorted(deps.items()):
        lines.append(f'{dep_name} = "{dep_ver}"')

    lines.append("")
    manifest_path.write_text("\n".join(lines), encoding="utf-8")


def add_dependency(package_name: str, version: str = "*", root_dir: Optional[Path] = None) -> int:
    root = root_dir or Path.cwd()
    manifest_path = root / "sikhar.toml"

    if not manifest_path.exists():
        # Auto-create manifest if none exists
        manifest_path.write_text(
            f'name = "{root.name}"\nversion = "0.1.0"\nmain = "src/main.sk"\n\n[dependencies]\n',
            encoding="utf-8",
        )

    data = load_manifest(manifest_path)
    if "dependencies" not in data:
        data["dependencies"] = {}

    data["dependencies"][package_name] = version
    save_manifest(manifest_path, data)

    print(f"Added dependency: {package_name} = \"{version}\" to sikhar.toml")
    return 0


def install_dependencies(root_dir: Optional[Path] = None) -> int:
    root = root_dir or Path.cwd()
    manifest_path = root / "sikhar.toml"

    if not manifest_path.exists():
        print("Error: No 'sikhar.toml' found in current directory.", file=sys.stderr)
        return 1

    data = load_manifest(manifest_path)
    deps = data.get("dependencies", {})

    pkg_dir = root / ".sikhar" / "packages"
    pkg_dir.mkdir(parents=True, exist_ok=True)

    if not deps:
        print("No dependencies defined in sikhar.toml.")
        return 0

    print(f"Resolving {len(deps)} dependencies:")
    locked_packages: Dict[str, Dict[str, str]] = {}
    for dep_name, dep_ver in sorted(deps.items()):
        target_dep = pkg_dir / dep_name
        try:
            if dep_ver.startswith("path:"):
                raw_path = dep_ver[len("path:") :].strip()
                entry = _install_path_dependency(dep_name, raw_path, root, target_dep)
                locked_packages[dep_name] = entry
                print(f"  [+] {dep_name} (path:{raw_path}) installed in .sikhar/packages/{dep_name}/")
            elif dep_ver.startswith("git:"):
                raw_git = dep_ver[len("git:") :].strip()
                entry = _install_git_dependency(dep_name, raw_git, target_dep)
                locked_packages[dep_name] = entry
                print(f"  [+] {dep_name} (git:{entry['resolved'][:8]}) installed in .sikhar/packages/{dep_name}/")
            else:
                target_dep.mkdir(parents=True, exist_ok=True)
                init_file = target_dep / f"{dep_name}.sk"
                if not init_file.exists():
                    init_file.write_text(
                        f'# Package {dep_name} v{dep_ver}\npathaau sthayi VERSION = "{dep_ver}"\n',
                        encoding="utf-8",
                    )
                locked_packages[dep_name] = {
                    "name": dep_name,
                    "source": "stub",
                    "spec": dep_ver,
                    "resolved": dep_ver,
                    "hash": _hash_directory(target_dep),
                }
                print(f"  [+] {dep_name}@{dep_ver} installed in .sikhar/packages/{dep_name}/ (offline stub)")
        except Exception as e:
            print(f"  [!] Failed to install {dep_name}: {e}", file=sys.stderr)
            return 1

    lock_path = save_lockfile(root, locked_packages)
    print(f"\nWrote lockfile: {lock_path.name}")
    print("All dependencies successfully installed!")
    return 0


def publish_package(root_dir: Optional[Path] = None) -> int:
    root = root_dir or Path.cwd()
    manifest_path = root / "sikhar.toml"

    if not manifest_path.exists():
        print("Error: No 'sikhar.toml' found to publish.", file=sys.stderr)
        return 1

    data = load_manifest(manifest_path)
    pkg_name = data.get("name")
    pkg_ver = data.get("version", "1.0.0")

    if not pkg_name:
        print("Error: Manifest must specify a 'name'.", file=sys.stderr)
        return 1

    print(f"[*] Packaging {pkg_name} v{pkg_ver} for publication...")
    dist_dir = root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    from ..builder.bundle import build_standalone
    main_file = data.get("main", "src/main.sk")
    if (root / main_file).exists():
        out_pkg = dist_dir / f"{pkg_name}-{pkg_ver}.pyz"
        build_standalone(str(root / main_file), str(out_pkg))
        print(f"  [+] Created package distribution: {out_pkg}")
    else:
        print(f"  [+] Validated package metadata for {pkg_name}@{pkg_ver}")

    print("Package publication check passed!")
    return 0

