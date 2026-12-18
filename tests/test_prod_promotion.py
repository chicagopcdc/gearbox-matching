"""Unit tests for promote_object_to_prod (no database or AWS needed)."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from gearbox.util import bucket_utils

KEYS = ["a.json", "b.json"]
SRC, DEST = "stage-bucket", "prod-bucket"


class FakeS3:
    def __init__(self, fail_copy_to=None, fail_delete=False):
        self.calls = []
        self.fail_copy_to = fail_copy_to
        self.fail_delete = fail_delete

    def copy_object(self, Bucket, Key, CopySource):
        self.calls.append(("copy", Bucket, Key, dict(CopySource)))
        if self.fail_copy_to == Key and CopySource["Bucket"] == SRC:
            raise RuntimeError("boom")

    def delete_object(self, Bucket, Key):
        self.calls.append(("delete", Bucket, Key))
        if self.fail_delete:
            raise RuntimeError("no delete")


class FakeStaging:
    def __init__(self, missing=()):
        self.missing = missing

    def head_object(self, Bucket, Key):
        if Key in self.missing:
            raise RuntimeError("404")
        return {"VersionId": f"v-{Key}"}


def make_request(staging):
    boto_manager = SimpleNamespace(
        assume_role=lambda arn, role_session_name: {
            "Credentials": {"AccessKeyId": "k", "SecretAccessKey": "s", "SessionToken": "t"}
        },
        s3_client=staging,
    )
    return SimpleNamespace(app=SimpleNamespace(boto_manager=boto_manager))


def run(s3, staging=None):
    with patch.object(bucket_utils, "boto3_client", return_value=s3):
        return bucket_utils.promote_object_to_prod(
            make_request(staging or FakeStaging()), SRC, KEYS, DEST, "arn:role", actor="user:1"
        )


def test_success_pins_versions_backs_up_and_cleans_up():
    s3 = FakeS3()
    result = run(s3)
    assert result["source_versions"] == {"a.json": "v-a.json", "b.json": "v-b.json"}
    copies = [c for c in s3.calls if c[0] == "copy"]
    promoted = [c for c in copies if c[3]["Bucket"] == SRC]
    assert [c[2] for c in promoted] == KEYS
    assert all(c[1] == DEST and c[3]["VersionId"] == f"v-{c[2]}" for c in promoted)
    backups = [c for c in copies if c[3]["Bucket"] == DEST]
    assert len(backups) == 2 and all(c[2].startswith("_deploy_backups/") for c in backups)
    # backups are removed one object at a time, by their full key
    deletes = [c[2] for c in s3.calls if c[0] == "delete"]
    assert sorted(deletes) == sorted(b[2] for b in backups)
    assert all(len(d) > 1 for d in deletes)


def test_failed_copy_restores_prod_and_returns_500():
    s3 = FakeS3(fail_copy_to="b.json")
    with pytest.raises(HTTPException) as err:
        run(s3)
    assert err.value.status_code == 500
    restores = [c for c in s3.calls if c[0] == "copy" and c[3]["Bucket"] == DEST and not c[2].startswith("_deploy_backups/")]
    assert [c[2] for c in restores] == KEYS
    assert not [c for c in s3.calls if c[0] == "delete"]


def test_missing_source_key_touches_nothing_in_prod():
    s3 = FakeS3()
    with pytest.raises(HTTPException):
        run(s3, FakeStaging(missing=("b.json",)))
    assert s3.calls == []


def test_backup_cleanup_failure_does_not_fail_the_promotion():
    s3 = FakeS3(fail_delete=True)
    assert run(s3)["deploy_id"]
