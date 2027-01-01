"""Tenant-aware LangGraph checkpoint saver on the application's own PostgreSQL tables (Phase F).

Every read and write runs in a TenantSession, so RLS confines a thread to its tenant. A thread
id from another tenant finds nothing, even if the caller guesses it. Rows are append-only.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from typing import Any

import sqlalchemy as sa
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession


class TenantCheckpointSaver(BaseCheckpointSaver[str]):
    """Checkpoints for one tenant. Build one per tenant; never share across tenants."""

    def __init__(self, engine: Engine, *, tenant_id: uuid.UUID, actor_id: uuid.UUID | None):
        super().__init__()
        self._engine = engine
        self._tenant_id = tenant_id
        self._actor_id = actor_id

    def _session(self) -> TenantSession:
        return TenantSession(self._engine, scope=TenantContext(self._tenant_id, self._actor_id))

    @staticmethod
    def _key(config: dict[str, Any]) -> tuple[str, str]:
        configurable = config.get("configurable", {})
        thread_id = configurable.get("thread_id")
        if not thread_id:
            raise ValueError("thread_id is required")
        return str(thread_id), str(configurable.get("checkpoint_ns", ""))

    def _load(self, row: Any, thread_id: str, checkpoint_ns: str) -> CheckpointTuple:
        checkpoint = self.serde.loads_typed((row["checkpoint_type"], bytes(row["checkpoint_blob"])))
        metadata = self.serde.loads_typed((row["metadata_type"], bytes(row["metadata_blob"])))
        parent = row["parent_checkpoint_id"]
        with self._session() as s, s.begin():
            writes = s.execute(
                sa.text(
                    "SELECT task_id, channel, value_type, value_blob FROM agent_checkpoint_writes "
                    "WHERE thread_id = :t AND checkpoint_ns = :n AND checkpoint_id = :c "
                    "AND tenant_id = :tenant ORDER BY task_id, write_idx"
                ),
                {
                    "t": thread_id,
                    "n": checkpoint_ns,
                    "c": row["checkpoint_id"],
                    "tenant": self._tenant_id,
                },
            ).all()
        pending = [
            (task_id, channel, self.serde.loads_typed((vtype, bytes(vblob))))
            for task_id, channel, vtype, vblob in writes
        ]
        config = {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": row["checkpoint_id"],
            }
        }
        parent_config = (
            {
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": parent,
                }
            }
            if parent
            else None
        )
        return CheckpointTuple(config, checkpoint, metadata, parent_config, pending)

    def get_tuple(self, config: dict[str, Any]) -> CheckpointTuple | None:
        thread_id, checkpoint_ns = self._key(config)
        checkpoint_id = config.get("configurable", {}).get("checkpoint_id")
        with self._session() as s, s.begin():
            if checkpoint_id:
                row = (
                    s.execute(
                        sa.text(
                            "SELECT * FROM agent_checkpoints WHERE thread_id = :t "
                            "AND checkpoint_ns = :n AND checkpoint_id = :c AND tenant_id = :tenant"
                        ),
                        {
                            "t": thread_id,
                            "n": checkpoint_ns,
                            "c": str(checkpoint_id),
                            "tenant": self._tenant_id,
                        },
                    )
                    .mappings()
                    .one_or_none()
                )
            else:
                row = (
                    s.execute(
                        sa.text(
                            "SELECT * FROM agent_checkpoints WHERE thread_id = :t "
                            "AND checkpoint_ns = :n AND tenant_id = :tenant "
                            "ORDER BY created_at DESC, checkpoint_id DESC LIMIT 1"
                        ),
                        {"t": thread_id, "n": checkpoint_ns, "tenant": self._tenant_id},
                    )
                    .mappings()
                    .one_or_none()
                )
        return None if row is None else self._load(row, thread_id, checkpoint_ns)

    def list(
        self,
        config: dict[str, Any] | None,
        *,
        filter: dict[str, Any] | None = None,  # noqa: A002 - signature from the base class
        before: dict[str, Any] | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        if config is None:
            return
        thread_id, checkpoint_ns = self._key(config)
        with self._session() as s, s.begin():
            rows = (
                s.execute(
                    sa.text(
                        "SELECT * FROM agent_checkpoints WHERE thread_id = :t "
                        "AND checkpoint_ns = :n AND tenant_id = :tenant "
                        "ORDER BY created_at DESC, checkpoint_id DESC"
                    ),
                    {"t": thread_id, "n": checkpoint_ns, "tenant": self._tenant_id},
                )
                .mappings()
                .all()
            )
        count = 0
        for row in rows:
            if limit is not None and count >= limit:
                return
            yield self._load(row, thread_id, checkpoint_ns)
            count += 1

    def put(
        self,
        config: dict[str, Any],
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,  # noqa: ARG002 - required by the base class
    ) -> dict[str, Any]:
        thread_id, checkpoint_ns = self._key(config)
        checkpoint_id = str(checkpoint["id"])
        parent = config.get("configurable", {}).get("checkpoint_id")
        ctype, cblob = self.serde.dumps_typed(checkpoint)
        mtype, mblob = self.serde.dumps_typed(metadata)
        with self._session() as s, s.begin():
            s.execute(
                sa.text(
                    "INSERT INTO agent_checkpoints (tenant_id, thread_id, checkpoint_ns, "
                    "checkpoint_id, parent_checkpoint_id, checkpoint_type, checkpoint_blob, "
                    "metadata_type, metadata_blob) VALUES (:tenant, :t, :n, :c, :p, :ct, :cb, "
                    ":mt, :mb)"
                ),
                {
                    "tenant": self._tenant_id,
                    "t": thread_id,
                    "n": checkpoint_ns,
                    "c": checkpoint_id,
                    "p": str(parent) if parent else None,
                    "ct": ctype,
                    "cb": cblob,
                    "mt": mtype,
                    "mb": mblob,
                },
            )
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    def put_writes(
        self,
        config: dict[str, Any],
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",  # noqa: ARG002 - required by the base class
    ) -> None:
        thread_id, checkpoint_ns = self._key(config)
        checkpoint_id = str(config["configurable"]["checkpoint_id"])
        with self._session() as s, s.begin():
            for idx, (channel, value) in enumerate(writes):
                write_idx = WRITES_IDX_MAP.get(channel, idx)
                vtype, vblob = self.serde.dumps_typed(value)
                s.execute(
                    sa.text(
                        "INSERT INTO agent_checkpoint_writes (tenant_id, thread_id, "
                        "checkpoint_ns, checkpoint_id, task_id, write_idx, channel, value_type, "
                        "value_blob) VALUES (:tenant, :t, :n, :c, :task, :idx, :ch, :vt, :vb) "
                        "ON CONFLICT DO NOTHING"
                    ),
                    {
                        "tenant": self._tenant_id,
                        "t": thread_id,
                        "n": checkpoint_ns,
                        "c": checkpoint_id,
                        "task": task_id,
                        "idx": write_idx,
                        "ch": channel,
                        "vt": vtype,
                        "vb": vblob,
                    },
                )
