from importlib.metadata import version

from wanger_greensite import __version__


def test_package_exposes_version() -> None:
    assert __version__ == "0.1.0"


def test_exposed_version_matches_installed_distribution() -> None:
    assert version("wanger-greensite") == __version__
