"""Local, synthetic-only OTLP gateway for the proactive demo.

The product exports standard OpenTelemetry log records via HTTP/protobuf.
The gateway accepts only registered demo identities and known product events.
In collector mode the actual Collector forwards those records to this gateway.
"""
import os
import secrets
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import SimpleLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
    ExportLogsServiceRequest, ExportLogsServiceResponse,
)
from google.protobuf.message import DecodeError
from cdp import event_doc, TENANT

SERVICES = {"sample-cloud-app": "sync", "sample-document-app": "document",
            "sample-notification-app": "notification"}

class TelemetryGateway:
    def __init__(self, collector=False, port=0):
        self.collector = collector
        self.token = os.getenv("AURALIS_TELEMETRY_TOKEN") if collector else secrets.token_urlsafe(24)
        if not self.token:
            raise ValueError("Collector mode requires AURALIS_TELEMETRY_TOKEN")
        self.routes = {}
        self.receipts = {}
        self.lock = threading.RLock()

        gateway = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                if self.path != "/v1/logs":
                    self.send_error(404)
                    return
                if not secrets.compare_digest(self.headers.get("X-Auralis-Telemetry-Key", ""), gateway.token):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 65536 or self.headers.get("Content-Type") != "application/x-protobuf":
                        raise ValueError("Unsupported request")
                    if self.headers.get("Content-Encoding", "identity") != "identity":
                        raise ValueError("Unsupported content encoding")
                    payload = ExportLogsServiceRequest.FromString(self.rfile.read(size))
                    gateway.accept(payload)
                except (ValueError, DecodeError, OverflowError, OSError):
                    self.send_error(400, "Invalid demo telemetry")
                    return
                data = ExportLogsServiceResponse().SerializeToString()
                self.send_response(200)
                self.send_header("Content-Type", "application/x-protobuf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.05), daemon=True)
        self.thread.start()
        self.ingress = f"http://127.0.0.1:{self.server.server_port}/v1/logs"
        self.endpoint = "http://127.0.0.1:4318/v1/logs" if collector else self.ingress
        self.mode = "OpenTelemetry Collector" if collector else "OpenTelemetry SDK / OTLP gateway"

    def register(self, profile, service, enqueue):
        with self.lock:
            if profile in self.routes or service not in SERVICES:
                raise ValueError("Invalid route")
            self.routes[profile] = (service, enqueue)
            self.receipts[profile] = {}

    def unregister(self, profile):
        with self.lock:
            self.routes.pop(profile, None)
            self.receipts.pop(profile, None)

    def received(self, profile, event_id):
        with self.lock:
            return self.receipts.get(profile, {}).get(event_id, 0)

    def count(self, profile):
        with self.lock:
            return sum(self.receipts.get(profile, {}).values())

    @staticmethod
    def attributes(values):
        result = {}
        for item in values:
            kind = item.value.WhichOneof("value")
            if item.key in result or kind not in {"string_value", "int_value", "bool_value"}:
                raise ValueError("Invalid attribute")
            result[item.key] = getattr(item.value, kind)
        return result

    def accept(self, payload):
        pending = []
        with self.lock:
            for resource in payload.resource_logs:
                # SDK resource metadata may contain additional attributes.
                service = next((a.value.string_value for a in resource.resource.attributes if a.key == "service.name"), "")
                if service not in SERVICES:
                    raise ValueError("Unknown service")
                for scope in resource.scope_logs:
                    for record in scope.log_records:
                        a = self.attributes(record.attributes)
                        profile = a.get("auralis.profile_id")
                        attempt = a.get("auralis.attempt")
                        result = a.get("auralis.result")
                        phase = a.get("auralis.phase")
                        event_id = a.get("auralis.event_id")
                        detail = record.body.string_value
                        if (not isinstance(profile, str) or profile not in self.routes
                            or self.routes[profile][0] != service
                            or type(attempt) is not int or not 1 <= attempt <= 4
                            or result not in {"failed", "ok"} or phase not in {"before", "after"}
                            or (phase == "after") != (attempt == 4)
                            or event_id != f"{profile}-{attempt}"
                            or not detail or len(detail) > 180 or not record.time_unix_nano):
                            raise ValueError("Unrecognized demo event")
                        timestamp = datetime.fromtimestamp(record.time_unix_nano / 1e9, timezone.utc).isoformat()
                        event = event_doc(f"product.{SERVICES[service]}.{result}", profile,
                            {"result": result, "phase": phase, "attempt": attempt, "detail": detail},
                            timestamp=timestamp, eid=event_id, source=service)
                        pending.append((profile, event_id, event))
            if not pending or len(pending) > 32:
                raise ValueError("Invalid batch")
            for profile, eid, event in pending:
                receipts = self.receipts[profile]
                if receipts.get(eid, 0) >= 5:
                    continue  # bound synthetic duplicate traffic
                self.routes[profile][1](event)
                receipts[eid] = receipts.get(eid, 0) + 1

    def close(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class ProductTelemetry:
    def __init__(self, gateway, profile, service):
        self.gateway, self.profile, self.service = gateway, profile, service
        self.provider = LoggerProvider(resource=Resource.create({"service.name": service}),
                                       shutdown_on_exit=False)
        self.provider.add_log_record_processor(SimpleLogRecordProcessor(OTLPLogExporter(
            endpoint=gateway.endpoint, headers={"X-Auralis-Telemetry-Key": gateway.token}, timeout=3)))
        self.logger = self.provider.get_logger("auralis.sample-product")

    def publish(self, event):
        from time import time_ns
        d = event[TENANT]
        previous = self.gateway.received(self.profile, event["_id"])
        self.logger.emit(timestamp=time_ns(), body=d["detail"],
            attributes={"auralis.profile_id": self.profile, "auralis.event_id": event["_id"],
                        "auralis.attempt": d["attempt"], "auralis.phase": d["phase"],
                        "auralis.result": d["result"]})
        # A successful export alone does not prove the gateway consumed the event.
        if self.gateway.received(self.profile, event["_id"]) <= previous:
            raise RuntimeError("Telemetry not received; stopping demo")

    def close(self):
        self.provider.shutdown()
