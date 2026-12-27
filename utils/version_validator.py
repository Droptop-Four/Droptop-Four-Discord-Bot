import logging

_logger = logging.getLogger(__name__)


def version_validator(version):
    """
    Checks if the version is written in a proper way.

    Args:
        version (str): The version to check

    Returns:
        is_valid (bool): True if the version is valid, False if not
    """

    version_numbers = version.split(".")
    for element in version_numbers:
        if element.isdigit():
            if len(version_numbers[0]) == 1 and len(version_numbers[1]) == 3:
                is_valid = True
            else:
                is_valid = False
                break
        else:
            is_valid = False
            break

    return is_valid


def is_legacy_version(version):
    """
    Checks if the version belongs to the Rainmeter 4.5 line (below 4.500).

    Args:
        version (str): The version to check, without the mini version

    Returns:
        is_legacy (bool): True if the version is below 4.500, False if not
    """

    return tuple(map(int, version.split("."))) < (4, 500)


def release_type(version, miniversion):
    """
    Tells the type of a release from its number.

    The mini version counts the betas only from 4.450: before that, stable
    releases used it too (ex. 4.420.59).

    Args:
        version (str): The version of the release
        miniversion (str): The mini version of the release

    Returns:
        type (str): The type of the release [beta, legacy, main]
    """

    if tuple(map(int, version.split("."))) >= (4, 450) and int(miniversion) != 0:
        return "beta"
    if is_legacy_version(version):
        return "legacy"
    return "main"
