import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.data.tables import TableClient, TableServiceClient, UpdateMode
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

LOG_PARTITION_KEY = "chat"
METADATA_PARTITION_KEY = "meta"
SESSION_METADATA_PARTITION_KEY = "session"
METADATA_ROW_KEY = "logging"
METADATA_FIELD = "first_log_timestamp"
RETENTION_WINDOW = timedelta(days=30)
SESSION_TIMEOUT = timedelta(minutes=5)
RESERVED_ENTITY_KEYS = {"PartitionKey", "RowKey", "Timestamp"}
INVALID_PARTITION_KEY_CHARS = {"/", "\\", "#", "?"}
TABLE_ENTITY_MAX_STRING_LENGTH = 32_000
TRUNCATION_SUFFIX = " ...[truncated]"

_table_client: Optional[TableClient] = None
_first_log_timestamp: Optional[datetime] = None
_first_log_checked = False
_config_warning_logged = False


def _sanitize_table_key(value: Optional[str], *, default: Optional[str] = None) -> str:
    if not value:
        return default or ""

    sanitized = "".join("_" if char in INVALID_PARTITION_KEY_CHARS else char for char in value)
    if sanitized:
        return sanitized
    return default or ""


def _sanitize_partition_key(value: str) -> str:
    return _sanitize_table_key(value, default=LOG_PARTITION_KEY)


def _sanitize_row_key(value: str) -> str:
    return _sanitize_table_key(value)


def _get_table_client() -> Optional[TableClient]:
    global _table_client, _config_warning_logged
    if _table_client:
        return _table_client

    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    table_name = os.getenv("CHAT_TABLE_NAME")

    if not connection_string or not table_name:
        if not _config_warning_logged:
            logging.warning(
                "Azure Table logging is disabled because AZURE_STORAGE_CONNECTION_STRING or CHAT_TABLE_NAME is missing."
            )
            _config_warning_logged = True
        return None

    try:
        service_client = TableServiceClient.from_connection_string(connection_string)
        service_client.create_table_if_not_exists(table_name=table_name)
        table_client = service_client.get_table_client(table_name)
        _table_client = table_client
    except AzureError:
        logging.exception("Failed to initialize Azure Table client for chat logging.")
        _table_client = None

    return _table_client


def _parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc)

    if not value:
        return None

    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        logging.debug("Unable to parse timestamp value '%s' from logging metadata.", value)
        return None


def _load_first_log_timestamp(table_client: TableClient) -> Optional[datetime]:
    global _first_log_checked, _first_log_timestamp

    if _first_log_checked:
        return _first_log_timestamp

    try:
        entity = table_client.get_entity(
            partition_key=METADATA_PARTITION_KEY,
            row_key=METADATA_ROW_KEY,
        )
        _first_log_timestamp = _parse_timestamp(entity.get(METADATA_FIELD))
    except ResourceNotFoundError:
        _first_log_timestamp = None
    except AzureError:
        logging.exception("Failed to read first log timestamp from Azure Table metadata.")
        _first_log_timestamp = None
    finally:
        _first_log_checked = True

    return _first_log_timestamp


def _persist_first_log_timestamp(table_client: TableClient, timestamp: datetime) -> None:
    entity = {
        "PartitionKey": METADATA_PARTITION_KEY,
        "RowKey": METADATA_ROW_KEY,
        METADATA_FIELD: timestamp.isoformat(),
    }
    try:
        table_client.upsert_entity(entity=entity, mode=UpdateMode.REPLACE)
    except AzureError:
        logging.exception("Failed to upsert Azure Table logging metadata.")


def _get_session_row_key(user_id: Optional[str]) -> Optional[str]:
    if not user_id:
        return None
    sanitized = _sanitize_row_key(user_id)
    return sanitized or None


def _load_session_metadata(
    table_client: TableClient, row_key: str
) -> Dict[str, Any]:
    try:
        entity = table_client.get_entity(
            partition_key=SESSION_METADATA_PARTITION_KEY,
            row_key=row_key,
        )
        return dict(entity) if isinstance(entity, dict) else {}
    except ResourceNotFoundError:
        return {}
    except AzureError:
        logging.exception("Failed to read session metadata for row key '%s'.", row_key)
        return {}


def _persist_session_metadata(
    table_client: TableClient,
    row_key: str,
    *,
    session_id: str,
    last_activity: datetime,
    session_started_at: Optional[datetime] = None,
) -> None:
    entity: Dict[str, Any] = {
        "PartitionKey": SESSION_METADATA_PARTITION_KEY,
        "RowKey": row_key,
        "session_id": session_id,
        "last_activity": last_activity.isoformat(),
    }
    if session_started_at:
        entity["session_started_at"] = session_started_at.isoformat()

    try:
        table_client.upsert_entity(entity=entity, mode=UpdateMode.MERGE)
    except AzureError:
        logging.exception("Failed to persist session metadata for row key '%s'.", row_key)


def _resolve_session_context(
    table_client: TableClient,
    *,
    incoming_session_id: Optional[str],
    user_id: Optional[str],
    timestamp: datetime,
) -> Tuple[str, bool, datetime]:
    """
    Determine which session identifier to persist for a chat entry.

    Returns:
        tuple[str, bool, datetime]: (session_id, is_new_session, session_started_at)
    """
    row_key = _get_session_row_key(user_id)
    session_started_at = timestamp

    if not row_key:
        session_id = incoming_session_id or str(uuid.uuid4())
        return session_id, incoming_session_id is None, session_started_at

    existing_metadata = _load_session_metadata(table_client, row_key)
    existing_session_id = existing_metadata.get("session_id")
    last_activity = _parse_timestamp(existing_metadata.get("last_activity"))
    stored_started_at = _parse_timestamp(existing_metadata.get("session_started_at"))

    if incoming_session_id:
        session_started_at = stored_started_at or session_started_at
        _persist_session_metadata(
            table_client,
            row_key,
            session_id=incoming_session_id,
            last_activity=timestamp,
            session_started_at=session_started_at if stored_started_at is None else None,
        )
        return incoming_session_id, False, session_started_at

    if (
        existing_session_id
        and last_activity
        and timestamp - last_activity <= SESSION_TIMEOUT
    ):
        session_started_at = stored_started_at or session_started_at
        _persist_session_metadata(
            table_client,
            row_key,
            session_id=existing_session_id,
            last_activity=timestamp,
        )
        return existing_session_id, False, session_started_at

    new_session_id = str(uuid.uuid4())
    _persist_session_metadata(
        table_client,
        row_key,
        session_id=new_session_id,
        last_activity=timestamp,
        session_started_at=timestamp,
    )
    return new_session_id, True, timestamp


def _attach_metadata(entity: Dict[str, Any], metadata: Dict[str, Any]) -> None:
    for key, value in metadata.items():
        if value is None:
            continue
        normalized_key = str(key)
        if normalized_key in RESERVED_ENTITY_KEYS:
            logging.debug("Skipping metadata key '%s' because it conflicts with reserved keys.", normalized_key)
            continue
        try:
            entity[normalized_key] = str(value)
        except Exception:
            logging.debug("Skipping metadata key '%s' with unserializable value '%s'.", normalized_key, value)


def save_query(
    message: str,
    *,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Persist a chat query to Azure Table storage.

    Args:
        message: Raw message content submitted by the user.
        session_id: Identifier used to group related messages (e.g., conversation_id).
        user_id: Identifier for the authenticated user, if available.
        metadata: Optional key/value extras to include for analytics purposes.
    """
    table_client = _get_table_client()
    if not table_client:
        return

    sanitized_message = (message or "").strip()
    if not sanitized_message:
        return

    if len(sanitized_message) > TABLE_ENTITY_MAX_STRING_LENGTH:
        allowed_len = TABLE_ENTITY_MAX_STRING_LENGTH - len(TRUNCATION_SUFFIX)
        allowed_len = max(allowed_len, 0)
        sanitized_message = sanitized_message[:allowed_len] + TRUNCATION_SUFFIX

    now = datetime.now(timezone.utc)
    first_log = _load_first_log_timestamp(table_client)

    if first_log and now - first_log >= RETENTION_WINDOW:
        return

    if not first_log:
        _persist_first_log_timestamp(table_client, now)
        # Refresh cached value so subsequent checks see the stored timestamp.
        _load_first_log_timestamp(table_client)

    resolved_session_id, is_new_session, session_started_at = _resolve_session_context(
        table_client,
        incoming_session_id=session_id,
        user_id=user_id,
        timestamp=now,
    )

    partition_key = LOG_PARTITION_KEY
    if resolved_session_id:
        partition_key = _sanitize_partition_key(resolved_session_id)

    entity: Dict[str, Any] = {
        "PartitionKey": partition_key,
        "RowKey": str(uuid.uuid4()),
        "timestamp": now.isoformat(),
        "message": sanitized_message,
    }

    if resolved_session_id:
        entity["session_id"] = resolved_session_id
    if session_started_at:
        entity["session_started_at"] = session_started_at.isoformat()
    if is_new_session:
        entity["session_start"] = "true"
    if user_id:
        entity["user_id"] = user_id

    metadata_values: Dict[str, Any] = {}
    if metadata:
        metadata_values.update(metadata)
    if resolved_session_id and "session_id" not in metadata_values:
        metadata_values["session_id"] = resolved_session_id
    if session_started_at and "session_started_at" not in metadata_values:
        metadata_values["session_started_at"] = session_started_at.isoformat()
    if is_new_session and "session_start" not in metadata_values:
        metadata_values["session_start"] = "true"

    if metadata_values:
        _attach_metadata(entity, metadata_values)

    try:
        table_client.create_entity(entity=entity)
    except AzureError:
        logging.exception("Failed to persist chat query to Azure Table storage.")
