def test_standalone_test_modules_have_unique_import_names(pytestconfig):
    tests = pytestconfig.rootpath / "tests"
    modules = {}
    for pattern in pytestconfig.getini("python_files"):
        for path in tests.rglob(pattern):
            if (path.parent / "__init__.py").is_file():
                continue
            previous = modules.setdefault(path.stem, path)
            assert previous == path, (
                f"pytest imports both {previous.relative_to(tests)} and "
                f"{path.relative_to(tests)} as {path.stem}"
            )
