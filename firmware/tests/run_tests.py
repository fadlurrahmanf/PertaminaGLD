import importlib.util
import pathlib
import sys
import traceback


def load_module(path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_known_failures(root: pathlib.Path) -> set:
    path = root / "known_failures.txt"
    if not path.is_file():
        return set()
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return {line for line in lines if line and not line.startswith("#")}


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent
    test_files = sorted(root.glob("test_*.py"))
    failures = 0
    total = 0
    known = load_known_failures(root)
    unexpected = []

    for test_file in test_files:
        module = load_module(test_file)
        for name in sorted(dir(module)):
            if not name.startswith("test_"):
                continue
            fn = getattr(module, name)
            if not callable(fn):
                continue
            total += 1
            try:
                fn()
                print(f"PASS {test_file.name}::{name}")
            except Exception:
                failures += 1
                test_id = f"{test_file.name}::{name}"
                label = "KNOWN-FAIL" if test_id in known else "FAIL"
                if test_id not in known:
                    unexpected.append(test_id)
                print(f"{label} {test_id}")
                traceback.print_exc()

    print(f"\n{total - failures}/{total} tests passed")
    if "--allow-known-failures" in sys.argv:
        if failures - len(unexpected):
            print(f"{failures - len(unexpected)} known failure(s) tolerated (see known_failures.txt)")
        return 1 if unexpected else 0
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
