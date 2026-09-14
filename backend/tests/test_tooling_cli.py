"""
Operator CLI smoke check (`scripts/delete_user_data.py`) -- marked `tooling`.

The operator data-deletion CLI is not a product surface (no PRD describes its
arg-parsing), so per the V&V audit it stays out of the product regression net:
one smoke case that the happy path parses is enough. The deletion BEHAVIOR the
CLI drives is covered by test_data_deletion.py.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from scripts.delete_user_data import _parse_args

pytestmark = pytest.mark.tooling


def test_delete_user_data_cli_parses_a_bare_user_id_as_a_real_run():
    user_id = uuid4()
    parsed_id, dry_run = _parse_args([str(user_id)])
    assert parsed_id == user_id
    assert dry_run is False
