from importlib.metadata import version

import wanger_greensite


def test_package_and_metadata_state_the_same_version() -> None:
    assert wanger_greensite.__version__ == version("wanger-greensite") == "1.1.0rc1"
