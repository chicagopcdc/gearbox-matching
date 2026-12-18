from datetime import datetime
import uuid
from typing import List

from boto3 import client as boto3_client
from fastapi import HTTPException
import requests
from gearboxdatamodel.util import status
from gearboxdatamodel.util.bucket_utils import get_bucket_name
from gearbox import config
from gearbox.routers import logger

def put_object(request, bucket_name, key_name, expires, config, contents):
    try:
        request.app.boto_manager.put_object(
            bucket_name, key_name, expires, config, contents
        )
    except Exception as ex:
        logger.error(f"Error putting object {bucket_name}: {ex}.")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"Error putting object {bucket_name}: {ex}.",
        )


def get_object(request, bucket_name, key_name, expires, boto_params=[], method=None):

    if config.DUMMY_S3:
        try:
            presigned_url = request.app.boto_manager.presigned_url(
                bucket_name,
                key_name,
                config.S3_PRESIGNED_URL_EXPIRES,
                boto_params,
                method,
                dummy_s3=config.DUMMY_S3,
            )
            start_idx = presigned_url.find("Signature")
            end_idx = presigned_url.find("&", start_idx)
            presigned_url = presigned_url[:start_idx] + presigned_url[end_idx + 1 :]
        except Exception as ex:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"Error creating presigned_url for {bucket_name} {ex}.",
            )
        try:
            response = requests.get(presigned_url)
            response.raise_for_status()
            return response
        except requests.exceptions.HTTPError as ex:
            logger.info(
                f"HTTP Error: {ex} fetching bucket: {bucket_name} key: {key_name}"
            )
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"Failed to get object: {key_name} from bucket: {bucket_name} exception: {ex}",
            )
        except Exception as ex:
            logger.exception(ex)
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"Failed to get object: {key_name} from bucket: {bucket_name} exception: {ex}",
            )

    else:
        try:
            expires = 300
            response = request.app.boto_manager.get_object(
                bucket=bucket_name, key=key_name, expires=expires, config=boto_params
            )

            return response
        except Exception as ex:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"Error getting object {bucket_name}: {ex}.",
            )


def _copy(s3, source_bucket, source_key, dest_bucket, dest_key=None, version_id=None):
    copy_source = {"Bucket": source_bucket, "Key": source_key}
    if version_id:
        copy_source["VersionId"] = version_id
    s3.copy_object(Bucket=dest_bucket, Key=dest_key or source_key, CopySource=copy_source)


def promote_object_to_prod(
    request,
    source_bucket: str,
    source_keys: List[str],
    dest_bucket: str,
    prod_role_arn: str,
    actor: str = "unknown",
):
    """
    Copies objects from a staging S3 bucket to a production S3 bucket
    using cross-account role assumption.

    The staging version of every key is read first and the copy is pinned to
    that exact version, so a save in staging while the promotion runs cannot
    leak into prod or mix versions. The current prod objects are backed up
    under _deploy_backups/<deploy_id>/ and restored if a copy fails.

    Returns {"deploy_id": ..., "source_versions": {key: version_id}}.
    """
    deploy_id = f"{datetime.utcnow().isoformat()}-{uuid.uuid4()}"
    backup_prefix = f"_deploy_backups/{deploy_id}"
    try:
        sts = request.app.boto_manager.assume_role(prod_role_arn, role_session_name="staging-promote")["Credentials"]
        prod_s3 = boto3_client(
            "s3",
            aws_access_key_id=sts["AccessKeyId"],
            aws_secret_access_key=sts["SecretAccessKey"],
            aws_session_token=sts["SessionToken"],
        )

        # Read the staging versions with the app's own credentials. head_object
        # also fails if a key is missing, before anything in prod is touched.
        source_versions = {}
        for key in source_keys:
            head = request.app.boto_manager.s3_client.head_object(Bucket=source_bucket, Key=key)
            source_versions[key] = head.get("VersionId")

        logger.info(
            f"PROD_PROMOTION start deploy_id={deploy_id} actor={actor} "
            f"source={source_bucket} dest={dest_bucket} versions={source_versions}"
        )

        # backup the current prod objects
        for key in source_keys:
            _copy(prod_s3, dest_bucket, key, dest_bucket, dest_key=f"{backup_prefix}/{key}")

        try:
            for key in source_keys:
                _copy(prod_s3, source_bucket, key, dest_bucket, version_id=source_versions[key])
        except Exception:
            logger.error(f"PROD_PROMOTION failed deploy_id={deploy_id} actor={actor}, restoring backup")
            for key in source_keys:
                _copy(prod_s3, dest_bucket, f"{backup_prefix}/{key}", dest_bucket, dest_key=key)
            raise

        # The promotion is done; a failed cleanup must not turn it into an
        # error. Leftovers expire through the _deploy_backups/ lifecycle rule.
        for key in source_keys:
            try:
                prod_s3.delete_object(Bucket=dest_bucket, Key=f"{backup_prefix}/{key}")
            except Exception as ex:
                logger.warning(f"Could not delete promotion backup {backup_prefix}/{key}: {ex}")

        logger.info(f"PROD_PROMOTION done deploy_id={deploy_id} actor={actor}")
        return {"deploy_id": deploy_id, "source_versions": source_versions}

    except Exception as ex:
        logger.exception(f"Error promoting data to production (deploy_id={deploy_id} actor={actor}): {ex}")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"Error promoting data to production from {source_bucket} to {dest_bucket} {ex}.",
        )
