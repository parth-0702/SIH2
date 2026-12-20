"""
storage.py — MongoDB GridFS image storage helpers for Netra-Screen.
Stores retinal photographs and generated heatmaps durably without relying on ephemeral disks.
"""
import io
import logging
import time
from typing import Optional, Tuple
import gridfs
from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import AutoReconnect, ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError

logger = logging.getLogger("netrascreen.storage")
RETRIABLE_STORAGE_ERRORS = (AutoReconnect, ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError)


def get_gridfs(db: Database) -> gridfs.GridFS:
    """Return a GridFS bucket instance bound to the provided database."""
    return gridfs.GridFS(db)


def save_image_to_gridfs(
    db: Database,
    image_bytes: bytes,
    filename: str,
    content_type: str,
    metadata: dict,
) -> str:
    """
    Save image bytes to GridFS with associated metadata.
    Returns the string representation of the GridFS file ObjectId.
    """
    # Atlas can briefly change primaries or drop an idle connection. Retry only
    # those transport-level failures. The metadata lookup makes the operation
    # idempotent if MongoDB committed a write before the client lost its reply.
    for attempt in range(1, 4):
        fs = get_gridfs(db)
        try:
            case_id = metadata.get("case_id")
            image_type = metadata.get("type")
            if case_id and image_type:
                existing = fs.find_one({"metadata.case_id": case_id, "metadata.type": image_type})
                if existing is not None:
                    try:
                        logger.info("Reusing existing GridFS image: file_id=%s, case_id=%s, type=%s", existing._id, case_id, image_type)
                        return str(existing._id)
                    finally:
                        existing.close()
            file_id = fs.put(
                image_bytes,
                filename=filename,
                content_type=content_type,
                metadata=metadata,
            )
            logger.info("Saved image to GridFS: file_id=%s, filename=%s, size=%d bytes", file_id, filename, len(image_bytes))
            return str(file_id)
        except RETRIABLE_STORAGE_ERRORS as exc:
            if attempt == 3:
                raise
            logger.warning("Temporary GridFS write failure (attempt %d/3): %s", attempt, exc)
            time.sleep(.35 * attempt)
    raise RuntimeError("GridFS write retry loop ended unexpectedly")


def get_image_from_gridfs(
    db: Database,
    file_id: Optional[str] = None,
    case_id: Optional[str] = None,
    image_type: Optional[str] = None,
) -> Optional[Tuple[bytes, str, str]]:
    """
    Retrieve image bytes, filename, and content_type from GridFS.
    Lookup by file_id (str) or by metadata (case_id + image_type: 'photo' | 'heatmap').
    Returns (image_bytes, filename, content_type) or None if not found.
    """
    fs = get_gridfs(db)
    grid_out = None

    if file_id:
        try:
            oid = ObjectId(file_id)
            if fs.exists(oid):
                grid_out = fs.get(oid)
        except Exception as e:
            logger.warning("Error resolving GridFS file_id %s: %s", file_id, e)

    if grid_out is None and case_id and image_type:
        try:
            grid_out = fs.find_one({"metadata.case_id": case_id, "metadata.type": image_type})
        except Exception as e:
            logger.warning("Error querying GridFS by metadata (%s, %s): %s", case_id, image_type, e)

    if grid_out is None:
        return None

    try:
        content = grid_out.read()
        filename = grid_out.filename or f"{case_id or 'image'}.{image_type or 'png'}"
        content_type = getattr(grid_out, "content_type", None) or "image/png"
        return content, filename, content_type
    finally:
        grid_out.close()


def open_gridfs_stream(
    db: Database,
    file_id: str,
):
    """
    Open a GridFS file stream for chunked/byte-range delivery without loading
    the entire file into memory. Caller must close the returned GridOut.
    Returns (grid_out, filename, content_type) or None if not found.
    """
    fs = get_gridfs(db)
    try:
        oid = ObjectId(file_id)
        if not fs.exists(oid):
            return None
        grid_out = fs.get(oid)
        filename = grid_out.filename or "media.bin"
        content_type = getattr(grid_out, "content_type", None) or "application/octet-stream"
        return grid_out, filename, content_type
    except Exception as e:
        logger.warning("Error opening GridFS stream for file_id %s: %s", file_id, e)
        return None


def delete_image_from_gridfs(db: Database, file_id: str) -> bool:
    """Delete a single file from GridFS by file_id string."""
    fs = get_gridfs(db)
    try:
        oid = ObjectId(file_id)
        if fs.exists(oid):
            fs.delete(oid)
            logger.info("Deleted GridFS file %s", file_id)
            return True
    except Exception as e:
        logger.error("Failed to delete GridFS file %s: %s", file_id, e)
    return False


def delete_case_images(db: Database, case_id: str) -> int:
    """Delete all GridFS files associated with a specific case_id."""
    fs = get_gridfs(db)
    deleted_count = 0
    try:
        for grid_file in fs.find({"metadata.case_id": case_id}):
            fs.delete(grid_file._id)
            deleted_count += 1
        if deleted_count:
            logger.info("Deleted %d GridFS file(s) for case %s", deleted_count, case_id)
    except Exception as e:
        logger.error("Failed to delete GridFS images for case %s: %s", case_id, e)
    return deleted_count
