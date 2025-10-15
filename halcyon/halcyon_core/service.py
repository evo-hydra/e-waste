"""
Implementation of the Halcyon Core Service daemon.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Iterable, Optional, List
import uuid

from .anno_bridge import AnnoIngestionBridge
from .config import HalcyonSettings
from .capsules import CapsuleManager
from .telemetry import TelemetryRecorder
from .intents import IntentParseError, load_intent
from .execution_loop import ExecutionLoop
from .project_config import ProjectConfiguration

LOGGER = logging.getLogger("halcyon.core")

COMMAND_PHASE_MAP = {
    "TODO_INJECT": "develop",
    "RUN_TESTS": "test",
    "APPLY_PATCH": "harden",
    "DOCUMENT_RUN": "document",
}


class HalcyonCoreService:
    """Central orchestrator accepting adapter attachments and issuing tasks."""

    def __init__(self, settings: Optional[HalcyonSettings] = None) -> None:
        self.settings = settings or HalcyonSettings()
        self.settings.prepare()
        self.capsules = CapsuleManager(self.settings.paths.capsules_dir)
        self.telemetry = TelemetryRecorder(self.settings.paths.logs_dir / "telemetry.log")
        self.execution_loop = ExecutionLoop(self.settings.paths.logs_dir / "fdmc_runs.jsonl")
        self.task_log_path = self.settings.paths.logs_dir / "task_events.jsonl"
        self.anno_bridge = AnnoIngestionBridge(
            self.settings,
            self.capsules,
            self.telemetry,
            Path("system_log.md"),
        )
        self.phase_chains = DEFAULT_PHASE_CHAIN
        self._project_phase_cache: Dict[str, Dict[str, List[str]]] = {}
        self._run_phase_chains: Dict[str, Dict[str, List[str]]] = {}
        self._run_followup_progress: Dict[str, Dict[str, int]] = {}
        self._server: Optional[asyncio.AbstractServer] = None
        self._projects: Dict[str, "ProjectSession"] = {}
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        """Start listening for adapter connections."""
        await self._start_server()
        LOGGER.info("Halcyon Core Service listening on %s", self._describe_endpoint())
        await self._stop_event.wait()

    async def stop(self) -> None:
        """Signal the server to shut down."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        self._stop_event.set()
        LOGGER.info("Halcyon Core Service stopped.")

    async def _start_server(self) -> None:
        """Configure listener based on transport mode."""
        transport = self.settings.transport
        if transport.mode == "unix":
            endpoint = str(transport.socket_path)
            self._server = await asyncio.start_unix_server(
                self._handle_client, path=endpoint
            )
        else:
            self._server = await asyncio.start_server(
                self._handle_client, host=transport.host, port=transport.port
            )

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Handle lifecycle for a single adapter connection."""
        peer_info = writer.get_extra_info("peername")
        LOGGER.debug("Connection opened from %s", peer_info)
        session: Optional[ProjectSession] = None
        try:
            raw = await self._read_message(reader)
            message = json.loads(raw)
            kind = message.get("type")
            if kind == "AttachRequest":
                session = await self._handle_attach(message, writer)
                if not session:
                    return
                await session.event_loop(reader, writer)
            elif kind == "ControlRequest":
                await self._handle_control_request(message, writer)
            else:
                await self._send_error(writer, f"Unsupported initial message type: {kind}")
                return
        except asyncio.CancelledError:  # pragma: no cover - runtime cancel path
            LOGGER.info("Client connection cancelled.")
        except Exception as exc:  # pragma: no cover - defensive catch
            LOGGER.exception("Error while handling client: %s", exc)
        finally:
            writer.close()
            await writer.wait_closed()
            LOGGER.debug("Connection closed for %s", peer_info)
            if session:
                await session.close()
                self._update_session_manifest(session.project_id, {"detached_at": iso_now()})
                self._projects.pop(session.project_id, None)

    async def _handle_attach(
        self, message: Dict[str, Any], writer: asyncio.StreamWriter
    ) -> Optional["ProjectSession"]:
        """Process an attach request and register the project session."""
        project_id = message["payload"]["project_id"]
        LOGGER.info("Adapter attach request for project '%s'", project_id)
        capsules = self.capsules.list_capsules(project_id)
        session = ProjectSession(
            project_id=project_id,
            session_token=create_session_token(project_id),
            config_hash=message["payload"].get("config_hash"),
            metadata=message["payload"],
            on_task_result=self._handle_task_result,
        )
        self._projects[project_id] = session
        self._project_phase_cache.pop(project_id, None)
        self._persist_session_manifest(session)
        response = {
            "type": "AttachResponse",
            "payload": {
                "session_token": session.session_token,
                "policy_version": "0.1-draft",
                "policy_delta": {},
                "capsule_manifest": [capsule.__dict__ for capsule in capsules],
                "tasks_supported": [
                    "TODO_INJECT",
                    "RUN_TESTS",
                    "APPLY_PATCH",
                    "COMMIT",
                ],
                "heartbeat_interval_sec": self.settings.heartbeat_interval_sec,
                "timestamp": iso_now(),
            },
        }
        await self._write_message(writer, response)
        return session

    async def _send_error(self, writer: asyncio.StreamWriter, message: str) -> None:
        LOGGER.warning("Error sent to client: %s", message)
        payload = {"type": "Error", "payload": {"message": message}}
        await self._write_message(writer, payload)

    async def _read_message(self, reader: asyncio.StreamReader) -> str:
        """Read a length-prefixed message from the stream."""
        length_prefix = await reader.readline()
        if not length_prefix:
            raise ConnectionError("Stream closed while reading length prefix")
        length = int(length_prefix.strip())
        data = await reader.readexactly(length)
        return data.decode("utf-8")

    async def _write_message(self, writer: asyncio.StreamWriter, message: Dict[str, Any]) -> None:
        """Write a JSON message with a length prefix."""
        data = json.dumps(message).encode("utf-8")
        writer.write(f"{len(data)}\n".encode("ascii") + data)
        await writer.drain()

    def _describe_endpoint(self) -> str:
        transport = self.settings.transport
        if transport.mode == "unix":
            return f"unix://{transport.socket_path}"
        return f"tcp://{transport.host}:{transport.port}"

    async def _handle_task_result(self, project_id: str, payload: Dict[str, Any]) -> None:
        """Record telemetry for completed tasks."""
        self.telemetry.record_task_result(project_id, payload)
        self._append_task_event(project_id, payload)
        execution_run_id = payload.get("execution_run_id")
        command = (payload.get("command") or "").upper()
        if execution_run_id and command:
            phase = COMMAND_PHASE_MAP.get(command)
            if phase:
                summary = payload.get("summary", "")
                metadata = {
                    "project_id": project_id,
                    "status": payload.get("status"),
                }
                try:
                    self.execution_loop.record_phase(
                        execution_run_id,
                        phase,
                        payload.get("status", "UNKNOWN"),
                        summary,
                        metadata=metadata,
                    )
                    status = payload.get("status", "UNKNOWN")
                    if status in {"FAILED", "BLOCKED"}:
                        self.execution_loop.finalize(execution_run_id, status, summary)
                        self._cleanup_run_state(execution_run_id)
                    elif phase == "document":
                        self.execution_loop.finalize(execution_run_id, status, summary)
                        self._cleanup_run_state(execution_run_id)
                    else:
                        if status == "SUCCESS":
                            scheduled = await self._schedule_next_phase(
                                project_id,
                                execution_run_id,
                                command,
                                payload,
                            )
                            if not scheduled:
                                self.execution_loop.finalize(execution_run_id, status, summary)
                                self._cleanup_run_state(execution_run_id)
                        else:
                            self.execution_loop.finalize(execution_run_id, status, summary)
                            self._cleanup_run_state(execution_run_id)
                except KeyError:
                    LOGGER.debug("Unknown execution run id %s", execution_run_id)

    async def _schedule_next_phase(
        self,
        project_id: str,
        run_id: str,
        command: str,
        payload: Dict[str, Any],
    ) -> bool:
        chain = self._run_phase_chains.get(run_id) or self.phase_chains
        sequence = chain.get(command.upper()) if chain else None
        if not sequence:
            return False
        progress = self._run_followup_progress.setdefault(run_id, {})
        idx = progress.get(command.upper(), 0)
        if idx >= len(sequence):
            return False
        next_command = sequence[idx]
        progress[command.upper()] = idx + 1
        session = self._projects.get(project_id)
        if not session or not session.is_active:
            LOGGER.debug(
                "Cannot schedule follow-up command %s for project %s (session inactive).",
                next_command,
                project_id,
            )
            return False
        task_id = str(uuid.uuid4())
        task_payload: Dict[str, Any] = {
            "task_id": task_id,
            "project_id": project_id,
            "command": next_command,
            "parameters": {},
            "policy_flags": {},
            "execution_run_id": run_id,
        }
        intent_payload = payload.get("intent")
        if intent_payload:
            task_payload["intent"] = intent_payload
        if next_command == "DOCUMENT_RUN":
            task_payload["parameters"] = {
                "run_id": run_id,
                "summary": payload.get("summary", ""),
                "status": payload.get("status", "UNKNOWN"),
            }
        try:
            await session.send_task(task_payload)
            LOGGER.info(
                "Scheduled follow-up command %s for run %s on project %s",
                next_command,
                run_id,
                project_id,
            )
        except Exception as exc:
            LOGGER.warning(
                "Failed to dispatch follow-up command %s for project %s: %s",
                next_command,
                project_id,
                exc,
            )
            return False
        return True

    def _resolve_phase_chain(
        self,
        project_id: str,
        override: Optional[Dict[str, List[str]]],
    ) -> Dict[str, List[str]]:
        base_chain = self._normalize_chain(DEFAULT_PHASE_CHAIN)
        project_chain = self._project_phase_cache.get(project_id)
        if project_chain is None:
            project_chain = self._load_project_phase_chain(project_id)
            self._project_phase_cache[project_id] = project_chain
        combined = {**base_chain, **project_chain}
        if override:
            combined.update(self._normalize_chain(override))
        return combined

    def _load_project_phase_chain(self, project_id: str) -> Dict[str, List[str]]:
        session = self._projects.get(project_id)
        if not session:
            return {}
        root = session.metadata.get("root_path")
        if not root:
            return {}
        config_path = Path(root) / ".halcyon_config.yaml"
        if not config_path.exists():
            return {}
        try:
            config = ProjectConfiguration.load(config_path)
        except ValueError as exc:
            LOGGER.warning("Failed to load project config for phases: %s", exc)
            return {}
        return self._normalize_chain(config.phases or {})

    def _normalize_chain(self, chain: Dict[str, Iterable[str]]) -> Dict[str, List[str]]:
        if not isinstance(chain, dict):
            raise ValueError("Phase chain overrides must be a mapping of command -> sequence")
        normalized: Dict[str, List[str]] = {}
        for key, value in chain.items():
            if not isinstance(value, (list, tuple)):
                raise ValueError(f"Phase chain entry for '{key}' must be a list")
            sequence = [str(item).upper() for item in value]
            normalized[str(key).upper()] = sequence
        return normalized

    def _cleanup_run_state(self, run_id: str) -> None:
        self._run_phase_chains.pop(run_id, None)
        self._run_followup_progress.pop(run_id, None)

    def _persist_session_manifest(self, session: "ProjectSession") -> None:
        """Write session metadata to storage."""
        manifest = {
            "project_id": session.project_id,
            "session_token": session.session_token,
            "config_hash": session.config_hash,
            "attached_at": iso_now(),
            "adapter_id": session.metadata.get("adapter_id"),
            "root_path": session.metadata.get("root_path"),
        }
        path = self.settings.paths.sessions_dir / f"{session.project_id}.json"
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def _update_session_manifest(self, project_id: str, updates: Dict[str, Any]) -> None:
        path = self.settings.paths.sessions_dir / f"{project_id}.json"
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(updates)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _append_task_event(self, project_id: str, payload: Dict[str, Any]) -> None:
        event = {
            "timestamp": iso_now(),
            "project_id": project_id,
            "task_id": payload.get("task_id"),
            "command": payload.get("command"),
            "status": payload.get("status"),
            "summary": payload.get("summary"),
            "agent": payload.get("provenance", {}).get("agent"),
            "model": payload.get("provenance", {}).get("model"),
        }
        self.task_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.task_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")

    def ingest_anno_events(
        self,
        project_id: str,
        source_url: str,
        events: Iterable[str],
        tool_status: Optional[Dict[str, object]] = None,
    ) -> None:
        """
        Convert an Anno NDJSON stream into a capsule plus log/telemetry record.
        """

        result = self.anno_bridge.ingest_stream(
            project_id=project_id,
            source_url=source_url,
            events=events,
            tool_status=tool_status,
        )
        LOGGER.info(
            "Anno ingestion complete for project %s: %s nodes captured in capsule %s",
            project_id,
            result.node_count,
            result.capsule.capsule_id,
        )

    async def _handle_control_request(
        self, message: Dict[str, Any], writer: asyncio.StreamWriter
    ) -> None:
        """Handle control plane messages such as dispatching tasks."""
        payload = message.get("payload", {})
        action = payload.get("action")
        if action == "DISPATCH_TASK":
            await self._handle_dispatch_task(payload, writer)
            return
        response = {
            "type": "ControlResponse",
            "payload": {"status": "ERROR", "message": f"Unknown control action: {action}"},
        }
        await self._write_message(writer, response)

    async def _handle_dispatch_task(
        self, payload: Dict[str, Any], writer: asyncio.StreamWriter
    ) -> None:
        project_id = payload.get("project_id")
        task = dict(payload.get("task") or {})
        task_id = task.get("task_id")
        if not project_id or not task_id:
            response = {
                "type": "ControlResponse",
                "payload": {"status": "ERROR", "message": "project_id and task.task_id required"},
            }
            await self._write_message(writer, response)
            return
        execution_run_id: Optional[str] = None
        phase_chain_override = task.get("phase_chain")
        intent_payload = task.get("intent")
        if intent_payload:
            try:
                intent = load_intent(intent_payload)
                task["intent"] = intent.to_dict()
                resolved_chain = self._resolve_phase_chain(project_id, phase_chain_override)
                run = self.execution_loop.start_run(intent)
                execution_run_id = run.run_id
                task["execution_run_id"] = execution_run_id
                self._run_phase_chains[execution_run_id] = resolved_chain
                self._run_followup_progress[execution_run_id] = {}
            except IntentParseError as exc:
                response = {
                    "type": "ControlResponse",
                    "payload": {
                        "status": "ERROR",
                        "task_id": task_id,
                        "message": f"Invalid intent payload: {exc}",
                    },
                }
                await self._write_message(writer, response)
                return
            except ValueError as exc:
                response = {
                    "type": "ControlResponse",
                    "payload": {
                        "status": "ERROR",
                        "task_id": task_id,
                        "message": str(exc),
                    },
                }
                await self._write_message(writer, response)
                return
        elif phase_chain_override:
            response = {
                "type": "ControlResponse",
                "payload": {
                    "status": "ERROR",
                    "task_id": task_id,
                    "message": "phase_chain override requires an intent to initiate FDMC run",
                },
            }
            await self._write_message(writer, response)
            return
        task.pop("phase_chain", None)
        session = self._projects.get(project_id)
        if not session or not session.is_active:
            response = {
                "type": "ControlResponse",
                "payload": {"status": "NOT_ATTACHED", "task_id": task_id},
            }
            await self._write_message(writer, response)
            return
        try:
            await session.send_task(task)
            response = {
                "type": "ControlResponse",
                "payload": {
                    "status": "DISPATCHED",
                    "task_id": task_id,
                    "execution_run_id": execution_run_id,
                },
            }
        except Exception as exc:  # pragma: no cover - defensive logging
            LOGGER.exception("Failed to dispatch task %s: %s", task_id, exc)
            response = {
                "type": "ControlResponse",
                "payload": {"status": "ERROR", "task_id": task_id, "message": str(exc)},
            }
        await self._write_message(writer, response)


def iso_now() -> str:
    """Return a UTC ISO timestamp."""
    return datetime.now(tz=timezone.utc).isoformat()


def create_session_token(project_id: str) -> str:
    """Create a simple session token placeholder."""
    timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"halcyon-{project_id}-{timestamp}"


@dataclass
class ProjectSession:
    """State for an attached project adapter connection."""

    project_id: str
    session_token: str
    config_hash: Optional[str]
    metadata: Dict[str, Any]
    on_task_result: Optional[
        Callable[[str, Dict[str, Any]], Awaitable[None]]
    ] = field(default=None, repr=False)
    last_heartbeat: Optional[str] = None
    writer: Optional[asyncio.StreamWriter] = field(default=None, repr=False)
    _write_lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.writer is not None and not self.writer.is_closing()

    async def close(self) -> None:
        """Clean up session state."""
        self.writer = None

    async def event_loop(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Loop receiving messages until detach or disconnect."""
        self.writer = writer
        while True:
            try:
                raw = await reader.readline()
                if not raw:
                    LOGGER.info("Adapter '%s' closed connection.", self.project_id)
                    break
                length = int(raw.strip())
                data = await reader.readexactly(length)
                message = json.loads(data.decode("utf-8"))
                await self._handle_message(message)
            except ConnectionError:
                LOGGER.warning("Connection lost with project '%s'", self.project_id)
                break
            except Exception as exc:
                LOGGER.exception("Error in session loop for '%s': %s", self.project_id, exc)
                break

    async def _handle_message(self, message: Dict[str, Any]) -> None:
        """Dispatch message based on type."""
        kind = message.get("type")
        if kind == "HealthBeat":
            self.last_heartbeat = message["payload"]["timestamp"]
            LOGGER.debug("Heartbeat from %s at %s", self.project_id, self.last_heartbeat)
            ack = {"type": "Ack", "payload": {"received": kind, "timestamp": iso_now()}}
            await self._write(ack)
        elif kind == "TaskResult":
            summary = message["payload"].get("summary", "")
            LOGGER.info("TaskResult from %s: %s", self.project_id, summary)
            if self.on_task_result:
                await self.on_task_result(self.project_id, message["payload"])
            ack = {
                "type": "Ack",
                "payload": {"received": kind, "task_id": message["payload"]["task_id"]},
            }
            await self._write(ack)
        elif kind == "Detach":
            LOGGER.info("Adapter '%s' detaching: %s", self.project_id, message["payload"]["reason"])
            goodbye = {
                "type": "Ack",
                "payload": {"received": kind, "timestamp": iso_now()},
            }
            await self._write(goodbye)
        else:
            LOGGER.warning("Unknown message type '%s' from project '%s'", kind, self.project_id)
            error = {
                "type": "Error",
                "payload": {"message": f"Unknown message type: {kind}"},
            }
            await self._write(error)

    async def _write(self, message: Dict[str, Any]) -> None:
        if not self.writer:
            return
        data = json.dumps(message).encode("utf-8")
        async with self._write_lock:
            self.writer.write(f"{len(data)}\n".encode("ascii") + data)
            await self.writer.drain()

    async def send_task(self, task: Dict[str, Any]) -> None:
        """Send a task request to the adapter."""
        payload = {
            "type": "TaskRequest",
            "payload": {
                **task,
                "timestamp": iso_now(),
            },
        }
        await self._write(payload)


DEFAULT_PHASE_CHAIN: Dict[str, Iterable[str]] = {
    "TODO_INJECT": ["RUN_TESTS", "DOCUMENT_RUN"],
    "RUN_TESTS": ["DOCUMENT_RUN"],
    "APPLY_PATCH": ["RUN_TESTS", "DOCUMENT_RUN"],
}
DEFAULT_PHASE_CHAIN: Dict[str, Iterable[str]] = {
    "TODO_INJECT": ["RUN_TESTS", "DOCUMENT_RUN"],
    "RUN_TESTS": ["DOCUMENT_RUN"],
    "APPLY_PATCH": ["RUN_TESTS", "DOCUMENT_RUN"],
}
