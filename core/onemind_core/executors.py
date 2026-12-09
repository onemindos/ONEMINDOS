"""Executors: the only part of the gateway that changes the outside world, and only after approval.

- noop: marks success without touching anything (Mac / compose demos and tests). It records the
  steps it would have taken, including the agent Secret of §11.2 (never the token).
- kubernetes: renders `kubectl kustomize <app>/manifests`, checks every object against the
  install sandbox's rule file (policy.py), then applies the namespace (Pod Security labels), the
  gateway's RoleBinding, the default-deny NetworkPolicy and the checked render with
  `kubectl apply -f -`; removal deletes the workloads and keeps the data volumes. For an app with `spec.agent.principal` it
  creates the agent Secret before the manifests (so the app's pods start with it) and deletes it
  first on removal.
  The app's declared `spec.secrets` (values from the secret store, appsecrets/) are applied the
  same way, server-side, before the manifests; `app.configure` re-applies them and rolls the
  app's workloads.

Outcome rules:
- install sandbox refusal          -> failed, with `violations` in the result (kubectl never ran)
- cluster unreachable / no access  -> failed before anything is applied (`auth can-i`, the check
  the gateway unit used to run as ExecStartPre; the gateway itself keeps serving)
- exit code 0                      -> succeeded
- non-zero exit / kubectl missing  -> failed
- timeout or unexpected exception  -> outcome_unknown (we cannot know what was applied; the
  ledger never re-dispatches by itself, a person decides what to do next)
"""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import os
import socket
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import yaml

from . import placement
from .ca import MESH_DOMAIN
from .hostgrants.kinds import NO_HOST, HostAllowance
from .catalog import AppEntry
from .lifecycle import AppCredentialGrant, ExecContext, plan_images, report_progress
from .netconf import MeshSettings
from .policy import (
    APP_ID,
    BROWSER_PROFILE_LABEL,
    DEPENDENCIES_POLICY,
    Rules,
    SandboxSettings,
    Violation,
    check_kustomization,
    check_objects,
    dependency_policies,
    dependent_policy_name,
    egress_entries,
    enforce_level,
    load_rules,
    network_policies,
    parse_rendered,
    pod_security_level,
    rendered_sha256,
    summarize,
    web_ports,
)

log = logging.getLogger("onemind.executor")


@dataclass
class ExecResult:
    outcome: str  # succeeded | failed | outcome_unknown
    message: str
    steps: list[dict] = field(default_factory=list)
    # Install sandbox (policy.py): the rules an install broke, and what was checked.
    violations: list[dict] | None = None
    plan: dict | None = None
    # Health-gated update: True when the new revision was not healthy and the old one was restored.
    reverted: bool | None = None

    def to_json(self) -> dict:
        out = {"outcome": self.outcome, "message": self.message, "steps": self.steps}
        if self.reverted is not None:
            out["reverted"] = self.reverted
        if self.plan is not None:
            out["plan"] = self.plan
        if self.violations is not None:
            out["violations"] = self.violations
        return out


@dataclass(frozen=True)
class AgentSecret:
    """§11.2: the Secret that hands an app its agent principal.

    For app.install, gateway_url and token are set. For app.remove only the name matters (the
    Secret is deleted). The token never appears in a step, result or log line.
    """

    name: str
    principal_id: str
    gateway_url: str | None = None
    token: str | None = field(default=None, repr=False)
    # H-05: the box CA (PEM, public) when the gateway is served over HTTPS; written as ONEMIND_GATEWAY_CA.
    ca_pem: str | None = None
    # MH-12: the NATS user seed the gateway minted for a harness app (its public half is the registered key).
    nkey_seed: str | None = field(default=None, repr=False)

    def manifest(self, namespace: str, app_id: str) -> str:
        if not self.token or not self.gateway_url:
            raise ValueError("an agent Secret to create needs gateway_url and token")
        data = {"ONEMIND_GATEWAY_URL": _b64(self.gateway_url), "ONEMIND_AGENT_TOKEN": _b64(self.token)}
        if self.ca_pem:
            data["ONEMIND_GATEWAY_CA"] = _b64(self.ca_pem)
        if self.nkey_seed:
            data["ONEMIND_AGENT_NKEY_SEED"] = _b64(self.nkey_seed)
        doc = {
            "apiVersion": "v1",
            "kind": "Secret",
            "type": "Opaque",
            "metadata": {
                "name": self.name,
                "namespace": namespace,
                "labels": {"onemind.io/app": app_id, "onemind.io/agent-principal": "true"},
                "annotations": {"onemind.io/principal": self.principal_id},
            },
            # data (base64), not stringData: the Secret is applied server-side (see plan()), and
            # data round-trips exactly through server-side apply's field ownership.
            "data": data,
        }
        return json.dumps(doc)  # JSON is YAML; no quoting surprises in the token or URL


@dataclass(frozen=True)
class AppSecret:
    """One declared `spec.secrets` Secret with its current values (DEPLOYMENTS.md §7).

    The values never appear in a step, result, repr or log line: steps list the key names only,
    and kubectl output is scrubbed of every value (raw and base64) before it is recorded.
    """

    name: str
    data: dict[str, str] = field(default_factory=dict, repr=False)

    def keys(self) -> list[str]:
        return sorted(self.data)

    def manifest(self, namespace: str, app_id: str) -> str:
        doc = {
            "apiVersion": "v1",
            "kind": "Secret",
            "type": "Opaque",
            "metadata": {
                "name": self.name,
                "namespace": namespace,
                "labels": {"onemind.io/app": app_id, "onemind.io/app-secret": "true"},
            },
            # Server-side apply with one field manager: a key this manager applied before and no
            # longer sends (a cleared value) is removed from the Secret by the API server.
            "data": {k: _b64(v) for k, v in sorted(self.data.items())},
        }
        return json.dumps(doc)


def _b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def _ssa(kubectl: str, ns: str) -> list[str]:
    # Server-side apply: a client-side `kubectl apply` would copy the whole object, values
    # included, into the kubectl.kubernetes.io/last-applied-configuration annotation, where tools
    # that mask Secret data still show it in plain text.
    return [kubectl, "apply", "--server-side", "--field-manager=onemind-gateway", "--force-conflicts", "-n", ns, "-f", "-"]


class Executor:
    name = "base"

    def run(
        self, action_type: str, app: AppEntry, agent: AgentSecret | None = None, ctx: ExecContext | None = None
    ) -> ExecResult:  # pragma: no cover
        raise NotImplementedError


class NoopExecutor(Executor):
    def configure_plugin(self, app: AppEntry, settings: dict) -> ExecResult:
        return ExecResult("succeeded", "noop executor: plugin settings recorded, nothing changed", [
            {"would": f"apply ConfigMap plugin-settings in app-{app.id}", "keys": ["settings.json"]},
        ])

    name = "noop"

    def run(
        self, action_type: str, app: AppEntry, agent: AgentSecret | None = None, ctx: ExecContext | None = None
    ) -> ExecResult:
        steps: list[dict] = []
        ns = f"app-{app.id}"
        ctx = ctx or ExecContext()
        report_progress(f"{action_type} started", 10)
        if agent is not None and action_type == "app.install":
            steps.append({
                "would": f"create Secret {agent.name} in {ns}",
                "keys": ["ONEMIND_GATEWAY_URL", "ONEMIND_AGENT_TOKEN", *(["ONEMIND_GATEWAY_CA"] if agent.ca_pem else []),
                         *(["ONEMIND_AGENT_NKEY_SEED"] if agent.nkey_seed else [])],
                "principal": agent.principal_id,
                **({"keys": agent.keys()} if hasattr(agent, "keys") else {}),
            })
        if ctx.credentials is not None and action_type == "app.install":
            steps.append({"would": f"create Secret {ctx.credentials.secret_name} in {ns}", "keys": ["USERNAME", "PASSWORD"]})
        if action_type in ("app.install", "app.configure"):
            for sec in ctx.secrets:
                steps.append({"would": f"apply Secret {sec.name} in {ns} (server-side)", "keys": sec.keys()})
        for provider, port in ctx.dependency_paths:  # §12.22, the plan's network_paths
            steps.append({"would": f"open network path {ns} -> app-{provider} on TCP {port} (NetworkPolicies "
                                   f"{DEPENDENCIES_POLICY} in {ns}, {dependent_policy_name(app.id)} in app-{provider})"})
        if action_type in ("app.install", "app.update", "app.start", "app.rollback"):
            if action_type in ("app.update", "app.rollback") and ctx.data_step is not None:
                steps.append({"would": f"scale the workloads of {app.id} in {ns} to zero and wait for its pods to stop"})
                why = ctx.data_step(steps)
                if why is not None:
                    steps.append({"would": f"start the workloads of {app.id} again as they were"})
                    return ExecResult("failed", f"noop executor: {why}; nothing else changed", steps)
            if action_type == "app.rollback" and ctx.settings:
                steps.append({"would": f"apply ConfigMap {SETTINGS_CONFIGMAP} ({len(ctx.settings)} settings) in {ns}",
                              "keys": sorted(ctx.settings)})
            steps.append({"would": f"apply manifests of {app.id} in {ns}"})
            if action_type == "app.update":
                steps.append({"would": f"wait until every workload of {app.id} is ready; restore the previous revision if not"})
            if action_type == "app.rollback":
                steps.append({"would": f"wait until every workload of {app.id} is ready"})
        elif action_type == "app.stop":
            steps.append({"would": f"scale the workloads of {app.id} in {ns} to zero; data kept"})
        elif action_type == "app.restart":
            steps.append({"would": f"roll the workloads of {app.id} in {ns}"})
        elif action_type == "app.configure":
            if ctx.settings:
                steps.append({
                    "would": f"apply ConfigMap {SETTINGS_CONFIGMAP} ({len(ctx.settings)} settings) in {ns}"
                             + (", then roll the workloads" if ctx.restart else "; the workloads are not restarted"),
                    "keys": sorted(ctx.settings),
                })
            if not ctx.settings or (ctx.secrets and not ctx.restart):  # a changed Secret is read only at start
                steps.append({"would": f"roll the workloads of {app.id} in {ns}"})
        elif action_type == "app.remove":
            if agent is not None:
                steps.append({"would": f"delete Secret {agent.name} in {ns}", "principal": agent.principal_id})
            steps.append({"would": f"delete the workloads of {app.id} in {ns}; its data (PersistentVolumeClaims) is kept"})
            if ctx.dependency_sync:
                steps.append({"would": f"close every network path of {ns} to the apps it depends on"})
        elif action_type == "app.delete_data":
            steps.append({"would": f"delete namespace {ns} with all its PersistentVolumeClaims"})
        report_progress(f"{action_type} done", 100)
        return ExecResult("succeeded", f"noop executor: {action_type} {app.id} recorded, nothing changed", steps)


Runner = Callable[..., subprocess.CompletedProcess]

# The ConfigMap the gateway writes for app.configure; manifests read it with envFrom (optional: true).
SETTINGS_CONFIGMAP = "onemind-settings"

# NET-TOR-01 (#284): the gateway's path to the dashboard for the Tor app, and only for it. The
# gateway writes this ConfigMap (the dashboard's ip:port, which the app reads with envFrom) and adds
# one egress allowance to that address and port. The ids are fixed here, in the gateway, so an app
# cannot ask for the path in its own manifest.
GATEWAY_PATH_CONFIGMAP = "onemind-gateway-path"
GATEWAY_PATH_APPS = frozenset({"tor-remote-access"})

# Namespaced kinds app.remove deletes: the app kinds of sdk/policy/app-objects.yaml minus
# PersistentVolumeClaim (data is kept, contract 12.5) and minus RoleBinding (the gateway's own
# binding lives there). Pods go with their controllers.
REMOVABLE_KINDS = (
    "deployments", "statefulsets", "jobs", "cronjobs", "services", "configmaps", "secrets",
    "serviceaccounts", "poddisruptionbudgets", "horizontalpodautoscalers", "roles",
)
WORKLOAD_KINDS = "deployments,statefulsets"
REPLICAS_ANNOTATION = "onemind.io/replicas-before-stop"


def _tail(text: str | bytes | None, limit: int = 2000) -> str:
    if text is None:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return text[-limit:]


class KubernetesExecutor(Executor):
    """Installs through the install sandbox (H-01..H-04, docs/leap/core/SANDBOX.md).

    app.install: refuse remote or escaping kustomize references, render with `kubectl kustomize`,
    check every rendered object against the rule file, and only then: namespace (with its Pod
    Security labels), the gateway's RoleBinding in it (H-03), the default-deny NetworkPolicy
    (H-04), the agent Secret (§11.2), and finally `kubectl apply -f -` with exactly the rendered
    bytes that were checked. A violation fails the action before kubectl touches the cluster.
    """

    def configure_plugin(self, app: AppEntry, settings: dict) -> ExecResult:
        ns = f"app-{app.id}"
        doc = json.dumps({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {
            "name": "plugin-settings", "namespace": ns, "labels": {"onemind.io/app": app.id}},
            "data": {"settings.json": json.dumps(settings, sort_keys=True, separators=(",", ":"))}})
        steps: list[dict] = []
        refused = self.ready(steps)
        if refused is not None:
            return refused
        _, error = self._exec(_ssa(self.kubectl, ns), doc, app, None, steps, keep_stdout=False)
        return error or ExecResult("succeeded", "plugin settings applied", steps)


    name = "kubernetes"

    def __init__(
        self,
        kubectl: str = "kubectl",
        timeout_s: float = 300,
        runner: Runner = subprocess.run,
        *,
        sandbox: SandboxSettings | None = None,
        rules: Rules | None = None,
        sleep: Callable[[float], None] = time.sleep,
        health_timeout_s: float = 120,
        resolve: Callable[[str], list[str]] | None = None,
        hub_addresses: Callable[[], list[str]] | None = None,
        static_hosts: dict[str, list[str]] | None = None,
        dashboard_url: str | None = None,
        tor_port: int = 0,
        check_access: bool = False,
    ):
        self.kubectl = kubectl
        # Gate review #1458: the permission check that used to be the gateway unit's ExecStartPre.
        # It runs before an approved action instead, so the gateway (Stop, sign-in, the dashboard)
        # starts and serves when k3s is down or the credential is missing; only actions wait.
        self.check_access = check_access
        self._access_ok = False
        # The URL whose host the gateway is reached on, and the port of its Tor listener (netconf
        # tor_port): plain HTTP, every request classified as the Tor path (netpath.py, serve.py).
        # The scheme and port of the URL are not used: the onion forward is raw TCP and the origin is http://.
        self.dashboard_url = dashboard_url
        self.tor_port = tor_port
        self.timeout_s = timeout_s
        self.runner = runner
        self.sandbox = sandbox or SandboxSettings()
        if rules is None:
            path = self.sandbox.rules_path()
            if path is None:
                raise ValueError(
                    "the kubernetes executor needs the install sandbox rules "
                    "(sdk/policy/app-objects.yaml; set ONEMIND_SANDBOX_RULES)"
                )
            rules = load_rules(path)
        self.rules = rules
        self.sleep = sleep
        self.health_timeout_s = health_timeout_s
        self.resolve = resolve or _resolve
        # Names the gateway knows without asking host DNS (hub.onemind.internal -> the hub's mesh IP).
        self.static_hosts = {h.lower(): list(v) for h, v in (static_hosts or {}).items()}
        self.hub_addresses = hub_addresses or (lambda: [])
        # #186 E2: the app's owner-approved host grants, asked at every render (hostgrants/broker.py sets it).
        self.host_grants: Callable[[str], HostAllowance] = lambda _app_id: NO_HOST
        self.mode_profile = None

    # ---- the documents the gateway itself writes ---------------------------------------------
    def namespace_doc(self, app: AppEntry, level: str) -> str:
        doc = {
            "apiVersion": "v1", "kind": "Namespace",
            "metadata": {"name": f"app-{app.id}", "labels": {
                "onemind.io/app": app.id,
                "pod-security.kubernetes.io/enforce": level,
                "pod-security.kubernetes.io/enforce-version": "latest",
                "pod-security.kubernetes.io/audit": "restricted",
                "pod-security.kubernetes.io/warn": "restricted",
            }},
        }
        return json.dumps(doc)

    def rolebinding_doc(self, app: AppEntry) -> str | None:
        if not self.sandbox.gateway_sa:
            return None
        sa_ns, sa_name = self.sandbox.gateway_sa.split("/", 1)
        doc = {
            "apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
            "metadata": {"name": "onemind-gateway", "namespace": f"app-{app.id}",
                         "labels": {"onemind.io/app": app.id, "onemind.io/managed-by": "onemind-gateway"}},
            "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": self.sandbox.deployer_role},
            "subjects": [{"kind": "ServiceAccount", "name": sa_name, "namespace": sa_ns}],
        }
        return json.dumps(doc)

    def _gateway_egress(self, agent: AgentSecret | None) -> list[tuple[str, int | None]]:
        """An agent app must reach the gateway, which `internet` excludes when it is on the LAN."""
        if agent is None or not agent.gateway_url:
            return []
        parts = urlsplit(agent.gateway_url)
        if not parts.hostname:
            return []
        port = parts.port or (443 if parts.scheme == "https" else 80)
        out = []
        for ip in self.static_hosts.get(parts.hostname.lower()) or self.resolve(parts.hostname):
            addr = ipaddress.ip_address(ip)
            out.append((f"{addr}/{32 if addr.version == 4 else 128}", port))
        return out

    def gateway_path(self, app: AppEntry) -> tuple[str, int] | None:
        """(IPv4 address, port of the Tor listener) for an app allowed the gateway path, else None.

        Only IPv4, one address: the app's egress opens to exactly that address and port.
        """
        if app.id not in GATEWAY_PATH_APPS or not self.dashboard_url or not self.tor_port:
            return None
        parts = urlsplit(self.dashboard_url)
        if not parts.hostname:
            return None
        port = self.tor_port
        for ip in self.static_hosts.get(parts.hostname.lower()) or self.resolve(parts.hostname):
            addr = ipaddress.ip_address(ip)
            if addr.version == 4 and not (addr.is_loopback or addr.is_unspecified):
                return str(addr), port
        return None

    def gateway_path_doc(self, app: AppEntry) -> str | None:
        path = self.gateway_path(app)
        if path is None:
            return None
        return json.dumps({
            "apiVersion": "v1", "kind": "ConfigMap",
            "metadata": {"name": GATEWAY_PATH_CONFIGMAP, "namespace": f"app-{app.id}",
                         "labels": {"onemind.io/app": app.id, "onemind.io/managed-by": "onemind-gateway"}},
            "data": {"ONEMIND_DASHBOARD_TARGET": f"{path[0]}:{path[1]}"},
        })

    def _netpols(self, app: AppEntry, egress: list[str] | None, agent: AgentSecret | None,
                 rendered: str | None) -> list[dict]:
        """Default-deny plus the allowances; the hub's host address may reach only the web port.

        The gateway is a host process on the hub, so for an app whose pod runs on another node its
        traffic arrives over the pod network from the hub's host addresses, which the namespace
        rule does not match.
        """
        ports: list[int] = []
        try:
            ports = web_ports(app.manifest, parse_rendered(rendered or ""))
        except yaml.YAMLError:
            pass
        sources = self.hub_addresses() if ports else []
        extra = self._gateway_egress(agent)
        path = self.gateway_path(app)
        if path is not None:  # the dashboard's address and port only, never the LAN
            extra.append((f"{path[0]}/32", path[1]))
        browser = isinstance((app.manifest.get("spec") or {}).get("browser"), dict)
        return network_policies(app.id, egress or [], self.rules, extra, sources, ports, browser=browser)

    def plan(
        self, action_type: str, app: AppEntry, agent: AgentSecret | None = None, *,
        rendered: str | None = None, level: str = "restricted", egress: list[str] | None = None,
    ) -> list[tuple[list[str], str | None]]:
        """The cluster commands after the checks passed, as (argv, stdin).

        stdin is never recorded in a step, so the agent token stays out of the ledger and audit.
        """
        ns = f"app-{app.id}"
        k = self.kubectl
        if action_type == "app.install":
            if rendered is None:
                raise ValueError("app.install needs the checked render")
            steps: list[tuple[list[str], str | None]] = [([k, "apply", "-f", "-"], self.namespace_doc(app, level))]
            rb = self.rolebinding_doc(app)
            if rb is not None:
                steps.append(([k, "apply", "-n", ns, "-f", "-"], rb))
            netpols = self._netpols(app, egress, agent, rendered)
            steps.append(([k, "apply", "-n", ns, "-f", "-"], "\n---\n".join(json.dumps(d) for d in netpols)))
            gp = self.gateway_path_doc(app)
            if gp is not None:  # before the manifests, so the pods start with the address
                steps.append(([k, "apply", "-n", ns, "-f", "-"], gp))
            if agent is not None:  # before the manifests, so the pods start with the Secret
                # Server-side apply: a client-side `kubectl apply` would copy the whole object,
                # token included, into the kubectl.kubernetes.io/last-applied-configuration
                # annotation, where tools that mask Secret data still show it in plain text.
                steps.append((
                    [k, "apply", "--server-side", "--field-manager=onemind-gateway", "--force-conflicts",
                     "-n", ns, "-f", "-"],
                    agent.manifest(ns, app.id),
                ))
            steps.append(([k, "apply", "-n", ns, "-f", "-"], rendered))  # exactly the checked bytes
            return steps
        if action_type == "app.remove":
            first = []
            if agent is not None:
                first = [([k, "delete", "secret", agent.name, "-n", ns, "--ignore-not-found=true"], None)]
            # Contract 12.5: a plain app.remove keeps the app's data. Deleting the namespace would
            # delete its PersistentVolumeClaims, and k3s's local-path volumes are reclaimed on
            # delete. So delete every kind an app may ship (sdk/policy/app-objects.yaml) except
            # PersistentVolumeClaim, and keep the namespace, the gateway's own RoleBinding and the
            # default-deny NetworkPolicies. Reinstalling picks the volumes up again. No re-render:
            # a changed or broken manifest cannot block removal.
            kinds = ",".join(REMOVABLE_KINDS)
            return first + [([k, "delete", kinds, "--all", "-n", ns, "--ignore-not-found=true"], None)]
        if action_type == "app.delete_data":
            # Only reachable from status `removed` (the gateway checks). The namespace takes the
            # PersistentVolumeClaims, the gateway's RoleBinding and the NetworkPolicies with it.
            return [([k, "delete", "namespace", ns, "--ignore-not-found=true"], None)]
        if action_type == "app.stop":
            return [([k, "scale", WORKLOAD_KINDS, "--all", "--replicas=0", "-n", ns], None)]
        raise ValueError(f"unsupported action type {action_type}")

    # ---- running ------------------------------------------------------------------------------
    ACCESS_CHECK = ("--request-timeout=5s", "auth", "can-i", "create", "namespaces", "--quiet")

    def ready(self, steps: list[dict]) -> ExecResult | None:
        """None when the scoped cluster credential can deploy apps, else the failed result.

        Nothing has touched the cluster when this refuses, so the action is `failed` (never
        `outcome_unknown`). Only a pass is remembered: a cluster that comes up later is used
        without restarting the gateway.
        """
        if not self.check_access or self._access_ok:
            return None
        argv = [self.kubectl, *self.ACCESS_CHECK]
        step: dict = {"argv": argv, "check": "cluster access"}
        steps.append(step)
        why = ""
        try:
            cp = self.runner(argv, capture_output=True, text=True, timeout=15, check=False)
        except FileNotFoundError:
            why = f"{self.kubectl} not found"
        except subprocess.TimeoutExpired:
            why = "the cluster did not answer in time"
        else:
            step["returncode"] = cp.returncode
            step["stderr"] = _tail(cp.stderr)
            if cp.returncode == 0:
                self._access_ok = True
                return None
            why = (_tail(cp.stderr, 300).strip() or "the gateway credential may not create app namespaces")
        step["error"] = why
        return ExecResult("failed", "the app cluster is not reachable or the gateway may not deploy apps "
                                    f"({why}); nothing was changed. Check k3s and /etc/onemind/gateway.kubeconfig, "
                                    "then approve again", steps)

    def _exec(self, argv: list[str], stdin: str | None, app: AppEntry, agent: AgentSecret | None,
              steps: list[dict], *, keep_stdout: bool = True, retry_forbidden: bool = False,
              secrets: Sequence[AppSecret] = ()):
        """Run one command. Returns (CompletedProcess, None) or (None, ExecResult to return)."""
        step = {"argv": _display(argv, app)}
        steps.append(step)
        hidden = _sensitive(agent, secrets)
        attempts = 5 if retry_forbidden else 1
        for attempt in range(attempts):
            try:
                cp = self.runner(argv, input=stdin, capture_output=True, text=True, timeout=self.timeout_s, check=False)
            except FileNotFoundError:
                step["error"] = "kubectl not found"
                return None, ExecResult("failed", f"{self.kubectl} not found on PATH", steps)
            except subprocess.TimeoutExpired as exc:
                step["error"] = f"timeout after {self.timeout_s}s"
                step["stderr"] = _tail(_scrub(exc.stderr, hidden))
                return None, ExecResult("outcome_unknown", f"kubectl timed out after {self.timeout_s}s", steps)
            # A RoleBinding just created may take a moment to reach the API server's authorizer.
            if cp.returncode != 0 and attempt + 1 < attempts and "forbidden" in _tail(cp.stderr).lower():
                self.sleep(1.0)
                continue
            break
        step["returncode"] = cp.returncode
        step["stdout"] = _tail(_scrub(cp.stdout, hidden)) if keep_stdout else f"<{len(cp.stdout or '')} bytes>"
        step["stderr"] = _tail(_scrub(cp.stderr, hidden))
        if cp.returncode != 0:
            return None, ExecResult("failed", f"kubectl exited {cp.returncode}", steps)
        return cp, None

    # ---- §12.22 dependency network paths ------------------------------------------------------
    def _pod_port(self, app: AppEntry, provider: str, port: int, steps: list[dict]) -> tuple[int | None, str]:
        """The provider's pod port behind its Service port (NetworkPolicy matches after translation)."""
        pns = f"app-{provider}"
        cp, err = self._exec([self.kubectl, "get", "services", "-n", pns, "-o", "json"], None, app, None, steps,
                             keep_stdout=False)
        if err is not None:
            return None, f"could not read the Services of {pns}"
        try:
            services = json.loads(cp.stdout or "{}").get("items") or []
        except ValueError:
            return None, f"could not read the Services of {pns}"
        target = None
        for svc in services:
            for sp in ((svc.get("spec") or {}).get("ports") or []):
                if sp.get("port") == port and (sp.get("protocol") or "TCP") == "TCP":
                    target = sp.get("targetPort", port)
                    break
            if target is not None:
                break
        if target is None:
            return None, f"no Service in {pns} exposes TCP {port}"
        if isinstance(target, int) and not isinstance(target, bool):
            return (target, "") if 1 <= target <= 65535 else (None, f"bad targetPort in {pns}")
        # A named targetPort: the container port of that name (pods are read-only to the gateway).
        cp, err = self._exec([self.kubectl, "get", "pods", "-n", pns, "-o", "json"], None, app, None, steps,
                             keep_stdout=False)
        if err is not None:
            return None, f"could not read the pods of {pns}"
        try:
            pods = json.loads(cp.stdout or "{}").get("items") or []
        except ValueError:
            return None, f"could not read the pods of {pns}"
        found = {cport.get("containerPort") for pod in pods for c in ((pod.get("spec") or {}).get("containers") or [])
                 for cport in (c.get("ports") or []) if cport.get("name") == target and (cport.get("protocol") or "TCP") == "TCP"}
        found = {n for n in found if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 65535}
        if len(found) != 1:
            return None, f"the named port {target!r} in {pns} does not resolve to one container port"
        return found.pop(), ""

    def _linked_providers(self, app: AppEntry, steps: list[dict]) -> tuple[set[str] | None, ExecResult | None]:
        """The providers the app's own onemind-dependencies policy opens today (what to close).

        None (and no error) when the app has no such policy.
        """
        ns = f"app-{app.id}"
        cp, err = self._exec([self.kubectl, "get", "networkpolicy", DEPENDENCIES_POLICY, "-n", ns, "-o", "json",
                              "--ignore-not-found=true"], None, app, None, steps, keep_stdout=False)
        if err is not None:
            return None, err
        if not (cp.stdout or "").strip():
            return None, None
        try:
            doc = json.loads(cp.stdout)
        except ValueError:
            return None, ExecResult("failed", f"could not read NetworkPolicy {DEPENDENCIES_POLICY} in {ns}", steps)
        out = set()
        for rule in ((doc.get("spec") or {}).get("egress") or []):
            for peer in rule.get("to") or []:
                name = ((peer.get("namespaceSelector") or {}).get("matchLabels") or {}).get("kubernetes.io/metadata.name")
                if isinstance(name, str) and name.startswith("app-") and APP_ID.match(name[4:]):
                    out.add(name[4:])
        return out, None

    def _sync_dependencies(self, app: AppEntry, ctx: ExecContext, steps: list[dict], *, remove: bool = False
                           ) -> ExecResult | None:
        """Open the approved paths (ctx.dependency_paths) and close every other path of this app.

        Returns an ExecResult to stop with, or None. A path whose pod port cannot be resolved is
        not opened (recorded in the steps). Closing in a provider namespace the gateway can no
        longer reach (its data was deleted) is recorded and does not fail the action.
        """
        if not ctx.dependency_sync and not ctx.dependency_paths:
            return None
        ns = f"app-{app.id}"
        k = self.kubectl
        before, err = self._linked_providers(app, steps)
        if err is not None:
            return err
        if before is None and not ctx.dependency_paths:  # nothing open, nothing to open
            return None
        resolved: list[tuple[str, int]] = []
        for provider, port in (() if remove else ctx.dependency_paths):
            pod_port, why = self._pod_port(app, provider, port, steps)
            if pod_port is None:
                steps.append({"network_path": f"{ns} -> app-{provider} TCP {port}", "opened": False, "reason": why})
                continue
            resolved.append((provider, pod_port))
        docs = dependency_policies(app.id, resolved)
        for doc in docs:
            dns = doc["metadata"]["namespace"]
            _, err = self._exec([k, "apply", "-n", dns, "-f", "-"], json.dumps(doc), app, None, steps)
            if err is not None:
                return err
        if not docs and before is not None:
            _, err = self._exec([k, "delete", "networkpolicy", DEPENDENCIES_POLICY, "-n", ns, "--ignore-not-found=true"],
                                None, app, None, steps)
            if err is not None:
                return err
        for provider in sorted((before or set()) - {p for p, _ in resolved}):
            _, err = self._exec([k, "delete", "networkpolicy", dependent_policy_name(app.id), "-n", f"app-{provider}",
                                 "--ignore-not-found=true"], None, app, None, steps)
            if err is not None:  # an allowance alone opens nothing: the dependent's egress is closed
                steps[-1]["ignored"] = True
        return None

    def _check(self, app: AppEntry, steps: list[dict], sched: dict | None = None):
        """Render and check. Returns (rendered, level, egress, plan) or an ExecResult to return."""
        rules = self.rules
        try:
            mdir = app.manifests_dir
        except ValueError as exc:
            return ExecResult("failed", str(exc), steps)
        violations = check_kustomization(mdir, app.dir, rules)
        level, gv = pod_security_level(app.id, app.manifest, rules)
        host = self.host_grants(app.id)
        level = enforce_level(level, host)
        egress, ev = egress_entries(app.id, app.manifest, rules)
        plan = {"policy_version": rules.version, "pod_security": level, "egress": egress}
        if host:  # the install approval is bound to the grants active at render
            plan["host_grants"] = host.to_json()
        if violations:  # never render something that could fetch or read outside the app folder
            return _refused(app, violations + ([gv] if gv else []) + ev, plan, steps)
        argv = [self.kubectl, "kustomize", "--load-restrictor=LoadRestrictionsRootOnly", str(mdir)]
        cp, err = self._exec(argv, None, app, None, steps, keep_stdout=False)
        if err is not None:
            err.message = f"rendering the manifests failed: {err.message}"
            return err
        rendered = cp.stdout or ""
        try:
            docs = parse_rendered(rendered)
        except yaml.YAMLError:
            return _refused(app, [Violation("G-02", "?", app.id, rules.msg("G-02"))], plan, steps)
        if sched:  # CORE-FABRIC-4: the machine and GPU request go in before the sandbox looks at the objects
            docs = placement.apply(docs, sched)
            rendered = yaml.safe_dump_all(docs, sort_keys=False)
            plan["placement"] = sched
        if self.mode_profile is not None:
            from .mode_effects import workload_defaults
            workload_defaults(docs, self.mode_profile())
            rendered = yaml.safe_dump_all(docs, sort_keys=False)
        plan.update(summarize(docs))
        plan["rendered_sha256"] = rendered_sha256(rendered)
        violations = check_objects(docs, app.id, app.manifest, rules, host) + ev
        # S-02: the approval showed plan_images(app); a render that runs any other image (a kustomize images: or
        # patch rewrite) is not what the owner approved.
        shown = set(plan_images(app))
        violations += [Violation("I-02", "App", app.id, rules.msg("I-02", i), "spec.manifests")
                       for i in plan["images"] if i not in shown]
        if violations:
            return _refused(app, violations, plan, steps)
        return rendered, level, egress, plan

    # ---- lifecycle helpers ---------------------------------------------------------------------
    def settings_doc(self, app: AppEntry, settings: dict) -> str:
        doc = {
            "apiVersion": "v1", "kind": "ConfigMap",
            "metadata": {"name": SETTINGS_CONFIGMAP, "namespace": f"app-{app.id}",
                         "labels": {"onemind.io/app": app.id, "onemind.io/managed-by": "onemind-gateway"}},
            "data": {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in sorted(settings.items())},
        }
        return json.dumps(doc)

    def credentials_doc(self, app: AppEntry, grant: AppCredentialGrant) -> str:
        data = {"PASSWORD": _b64(grant.password)}
        if grant.username:
            data["USERNAME"] = _b64(grant.username)
        return json.dumps({
            "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
            "metadata": {"name": grant.secret_name, "namespace": f"app-{app.id}",
                         "labels": {"onemind.io/app": app.id, "onemind.io/credentials": "true"}},
            "data": data,
        })

    def _workloads(self, app: AppEntry, steps: list[dict], *, skip: frozenset[str] = frozenset({"person"}),
                   roles: bool = False):
        """(refs, error): the app's Deployments and StatefulSets as [(ref, replicas, saved_replicas)].

        A browser app (#692) has two kinds the lifecycle must not treat as its own workloads:
        "template", its Deployment that mounts the shared profile volume and runs no replica, and
        "person", each person's browser-<key> Deployment (BROWSER_PROFILE_LABEL). `skip` leaves
        those roles out; roles=True adds the role (None for an ordinary workload) as a fourth item.
        """
        cp, err = self._exec([self.kubectl, "get", WORKLOAD_KINDS, "-n", f"app-{app.id}", "-o", "json"],
                             None, app, None, steps, keep_stdout=False)
        if err is not None:
            return None, err
        try:
            items = json.loads(cp.stdout or "{}").get("items") or []
            out = []
            for it in items:
                kind = "statefulset" if it.get("kind") == "StatefulSet" else "deployment"
                role = _browser_role(app, it)
                if role in skip:
                    continue
                ann = (it.get("metadata") or {}).get("annotations") or {}
                saved = ann.get(REPLICAS_ANNOTATION)
                row = (f"{kind}/{it['metadata']['name']}", int((it.get("spec") or {}).get("replicas", 1)),
                       int(saved) if saved is not None else None)
                out.append((*row, role) if roles else row)
            return out, None
        except (ValueError, KeyError, TypeError, AttributeError):
            return None, ExecResult("failed", "could not read the app's workloads", steps)

    def _rollout_wait(self, app: AppEntry, refs: list[str], steps: list[dict]) -> ExecResult | None:
        """The health gate: every workload must report a finished rollout. None = healthy."""
        for ref in refs:
            argv = [self.kubectl, "rollout", "status", ref, "-n", f"app-{app.id}", f"--timeout={int(self.health_timeout_s)}s"]
            _, err = self._exec(argv, None, app, None, steps)
            if err is not None:
                return err
        return None

    def _lifecycle(self, action_type: str, app: AppEntry, ctx: ExecContext, steps: list[dict]) -> ExecResult:
        ns = f"app-{app.id}"
        k = self.kubectl
        if action_type == "app.configure":
            err = self._sync_dependencies(app, ctx, steps)
            if err is not None:
                return err
            # Secrets first, server-side (values on stdin only, scrubbed from recorded output).
            for sec in ctx.secrets:
                report_progress("writing secrets", 15)
                _, err = self._exec(_ssa(k, ns), sec.manifest(ns, app.id), app, None, steps, secrets=ctx.secrets)
                if err is not None:
                    return err
            if ctx.settings:  # none stored and none sent: a secrets-only change on a plain app
                report_progress("writing settings", 20)
                _, err = self._exec([k, "apply", "-n", ns, "-f", "-"], self.settings_doc(app, ctx.settings), app, None, steps, secrets=ctx.secrets)
                if err is not None:
                    return err
            if not ctx.restart and not ctx.secrets:
                # every changed setting is read live (§12.22 restart: false); a changed Secret is read
                # only at start, so a secret change always rolls the workloads
                report_progress("done", 100)
                return ExecResult("succeeded", f"app.configure {app.id}: settings applied, no restart needed", steps)
        report_progress("reading workloads", 30)
        # A browser app's template never runs (its shared profile must not), and a person's browser
        # is started only by that person (browsers.py): start and restart leave both alone; stop also
        # stops every person's browser, without a remembered count, so start does not bring it back.
        skip = frozenset({"template"}) if action_type == "app.stop" else frozenset({"template", "person"})
        work, err = self._workloads(app, steps, skip=skip, roles=True)
        if err is not None:
            return err
        for i, (ref, replicas, saved, role) in enumerate(work):
            report_progress(f"{action_type.split('.')[1]} {ref}", 40 + int(40 * i / max(1, len(work))))
            if action_type == "app.stop":
                cmds = []
                if replicas > 0 and role is None:  # remember the count; a second stop must not overwrite it with 0
                    cmds.append([k, "annotate", ref, f"{REPLICAS_ANNOTATION}={replicas}", "--overwrite", "-n", ns])
                cmds.append([k, "scale", ref, "--replicas=0", "-n", ns])
            elif action_type == "app.start":
                cmds = [[k, "scale", ref, f"--replicas={saved if saved else 1}", "-n", ns]]
            else:
                cmds = [[k, "rollout", "restart", ref, "-n", ns]]
            for argv in cmds:
                _, err = self._exec(argv, None, app, None, steps, secrets=ctx.secrets)
                if err is not None:
                    return err
        if action_type != "app.stop" and work:
            report_progress("waiting for the workloads", 85)
            err = self._rollout_wait(app, [w[0] for w in work], steps)
            if err is not None:
                return err
        report_progress("done", 100)
        return ExecResult("succeeded", f"{action_type} {app.id} applied to namespace {ns}", steps)

    def _scale_to(self, app: AppEntry, counts: list[tuple[str, int]], steps: list[dict]) -> ExecResult | None:
        for ref, n in counts:
            _, err = self._exec([self.kubectl, "scale", ref, f"--replicas={n}", "-n", f"app-{app.id}"], None, app, None, steps)
            if err is not None:
                return err
        return None

    def _stop_for_data(self, app: AppEntry, steps: list[dict]) -> tuple[list[tuple[str, int]] | None, ExecResult | None]:
        """Scale the app's workloads to zero and wait until its namespace has no pods, so its data is still while
        it is copied. Returns the replica counts to bring back, or the result to return (the app runs again)."""
        ns = f"app-{app.id}"
        work, err = self._workloads(app, steps)
        if err is not None:
            return None, err
        counts = [(ref, replicas if replicas > 0 else (saved or 1)) for ref, replicas, saved in work]
        report_progress("stopping the app so its data holds still", 15)
        for ref, _ in counts:
            _, err = self._exec([self.kubectl, "scale", ref, "--replicas=0", "-n", ns], None, app, None, steps)
            if err is not None:
                self._scale_to(app, counts, steps)
                return None, err
        for _ in range(max(1, int(self.health_timeout_s // 2))):
            cp, err = self._exec([self.kubectl, "get", "pods", "-n", ns, "-o", "name"], None, app, None, steps)
            if err is not None:
                self._scale_to(app, counts, steps)
                return None, err
            if not (cp.stdout or "").strip():
                return counts, None
            self.sleep(2.0)
        back = self._scale_to(app, counts, steps)
        return None, ExecResult("failed" if back is None else "outcome_unknown",
                                "the app's pods did not stop in time, so its data was not touched; the app was started "
                                "again" if back is None else "the app's pods did not stop in time, and starting it again "
                                "failed", steps)

    def _update(self, app: AppEntry, agent: AgentSecret | None, steps: list[dict], ctx: ExecContext | None = None,
                *, rollback: bool = False) -> ExecResult:
        """Check, apply the new render, wait for health; restore the previous revision if unhealthy.

        rollback (app.rollback): `app` is the kept copy of an earlier release. Its settings ConfigMap is written
        again and an unhealthy result is not undone (undoing would bring back the version being rolled back).
        With ctx.data_step the app is stopped first and the step runs on still data (appstore/releases.py)."""
        ns = f"app-{app.id}"
        k = self.kubectl
        report_progress("checking the release against the install rules", 10)
        checked = self._check(app, steps, ctx.placement if ctx else None)
        if isinstance(checked, ExecResult):
            return checked
        rendered, _level, egress, plan_info = checked
        counts: list[tuple[str, int]] | None = None
        if ctx is not None and ctx.data_step is not None:
            counts, err = self._stop_for_data(app, steps)
            if err is not None:
                err.plan = plan_info
                return err
            report_progress("putting the earlier data back" if rollback else "taking a snapshot of the app's data", 25)
            why = ctx.data_step(steps)
            if why is not None:
                back = self._scale_to(app, counts, steps)
                if back is not None:
                    return ExecResult("outcome_unknown", f"{why}; starting the app again failed", steps, plan=plan_info)
                return ExecResult("failed", f"{why}; the app was started again as it was and nothing else changed",
                                  steps, plan=plan_info)
        if rollback and ctx is not None and ctx.settings:
            _, err = self._exec([k, "apply", "-n", ns, "-f", "-"], self.settings_doc(app, ctx.settings), app, None, steps)
            if err is not None:
                err.plan = plan_info
                return err
        report_progress("applying the earlier release" if rollback else "applying the new version", 35)
        netpols = self._netpols(app, egress, agent, rendered)
        gp = self.gateway_path_doc(app)
        for argv, stdin in (
            ([k, "apply", "-n", ns, "-f", "-"], "\n---\n".join(json.dumps(d) for d in netpols)),
            *((([k, "apply", "-n", ns, "-f", "-"], gp),) if gp is not None else ()),
            ([k, "apply", "-n", ns, "-f", "-"], rendered),  # exactly the checked bytes
        ):
            if stdin is rendered:  # the paths before the new version starts (§12.22)
                err = self._sync_dependencies(app, ctx or ExecContext(), steps)
                if err is not None:
                    err.plan = plan_info
                    return err
            _, err = self._exec(argv, stdin, app, agent, steps)
            if err is not None:
                err.plan = plan_info
                return err
        if counts:  # the release is applied: start it with the replica counts the app had
            err = self._scale_to(app, counts, steps)
            if err is not None:
                err.plan = plan_info
                return err
        work, err = self._workloads(app, steps)
        if err is not None:
            err.plan = plan_info
            return err
        refs = [w[0] for w in work]
        report_progress("waiting for the release to become healthy", 60)
        unhealthy = self._rollout_wait(app, refs, steps)
        verb = "app.rollback" if rollback else "app.update"
        if unhealthy is None:
            report_progress("healthy", 100)
            return ExecResult("succeeded", f"{verb} {app.id} applied and healthy", steps, plan=plan_info, reverted=False)
        if unhealthy.outcome == "outcome_unknown":  # timed out talking to kubectl: we cannot tell
            unhealthy.plan = plan_info
            return unhealthy
        if rollback:
            return ExecResult("failed", "the earlier release did not become healthy; it is left in place and every "
                              "copy of the app's data is kept", steps, plan=plan_info, reverted=False)
        report_progress("not healthy: restoring the previous revision", 75)
        for ref in refs:
            _, err = self._exec([k, "rollout", "undo", ref, "-n", ns], None, app, None, steps)
            if err is not None:  # could not restore: do not claim anything about the app
                return ExecResult(
                    "outcome_unknown", "the update was not healthy and the revert did not finish", steps,
                    plan=plan_info,
                )
        back = self._rollout_wait(app, refs, steps)
        if back is not None:
            return ExecResult(
                "outcome_unknown", "the update was not healthy; the previous revision was restored but is not ready",
                steps, plan=plan_info,
            )
        report_progress("previous revision restored", 100)
        return ExecResult(
            "failed", "the new version was not healthy; the previous revision was restored", steps,
            plan=plan_info, reverted=True,
        )

    def run(
        self, action_type: str, app: AppEntry, agent: AgentSecret | None = None, ctx: ExecContext | None = None
    ) -> ExecResult:
        steps: list[dict] = []
        ctx = ctx or ExecContext()
        refused = self.ready(steps)
        if refused is not None:
            return refused
        if action_type == "app.update":
            return self._update(app, agent, steps, ctx)
        if action_type == "app.rollback":
            return self._update(app, agent, steps, ctx, rollback=True)
        if action_type in ("app.stop", "app.start", "app.restart", "app.configure"):
            return self._lifecycle(action_type, app, ctx, steps)
        plan_info: dict | None = None
        kwargs: dict = {}
        if action_type == "app.install":
            report_progress("checking the app against the install rules", 10)
            checked = self._check(app, steps, ctx.placement)
            if isinstance(checked, ExecResult):
                return checked
            rendered, level, egress, plan_info = checked
            kwargs = {"rendered": rendered, "level": level, "egress": egress}
        try:
            commands = self.plan(action_type, app, agent, **kwargs)
        except ValueError as exc:
            return ExecResult("failed", str(exc), steps, plan=plan_info)
        if action_type == "app.install":
            ns = f"app-{app.id}"
            extra: list[tuple[list[str], str | None]] = []
            if ctx.credentials is not None:  # same server-side apply as the agent Secret (no last-applied copy)
                extra.append(([self.kubectl, "apply", "--server-side", "--field-manager=onemind-gateway",
                               "--force-conflicts", "-n", ns, "-f", "-"], self.credentials_doc(app, ctx.credentials)))
            for sec in ctx.secrets:  # declared spec.secrets, server-side, before the manifests
                extra.append((_ssa(self.kubectl, ns), sec.manifest(ns, app.id)))
            if ctx.settings:
                extra.append(([self.kubectl, "apply", "-n", ns, "-f", "-"], self.settings_doc(app, ctx.settings)))
            commands = commands[:-1] + extra + commands[-1:]  # before the manifests, so pods start with them
        bound = False
        total = max(1, len(commands))
        for n, (argv, stdin) in enumerate(commands):
            report_progress(f"{action_type.split('.')[1]} step {n + 1} of {total}", 20 + int(75 * n / total))
            if action_type == "app.install" and n == len(commands) - 1:  # paths before the pods start
                err = self._sync_dependencies(app, ctx, steps)
                if err is not None:
                    err.plan = plan_info
                    return err
            _, err = self._exec(argv, stdin, app, agent, steps, retry_forbidden=bound, secrets=ctx.secrets)
            if err is not None:
                err.plan = plan_info
                return err
            if stdin is not None and '"kind": "RoleBinding"' in stdin:
                bound = True  # later steps may race the new binding
        if action_type == "app.remove":  # §12.22: removing the dependent closes all its paths
            err = self._sync_dependencies(app, ctx, steps, remove=True)
            if err is not None:
                return err
        report_progress("done", 100)
        return ExecResult(
            "succeeded", f"{action_type} {app.id} applied to namespace app-{app.id}", steps, plan=plan_info
        )


def _browser_role(app: AppEntry, item: dict) -> str | None:
    """"person", "template" or None: the role of a workload of a browser app (#692; browsers.py)."""
    browser = (app.manifest.get("spec") or {}).get("browser")
    if not isinstance(browser, dict) or item.get("kind", "Deployment") != "Deployment":
        return None
    if BROWSER_PROFILE_LABEL in ((item.get("metadata") or {}).get("labels") or {}):
        return "person"
    pod = ((item.get("spec") or {}).get("template") or {}).get("spec") or {}
    for vol in pod.get("volumes") or []:
        if vol.get("name") == browser.get("profileVolume") and (vol.get("persistentVolumeClaim") or {}).get("claimName"):
            return "template"
    return None


def _refused(app: AppEntry, violations: list[Violation], plan: dict, steps: list[dict]) -> ExecResult:
    n = len(violations)
    return ExecResult(
        "failed", f"app {app.id!r} breaks {n} install rule{'s' if n != 1 else ''}", steps,
        violations=[v.to_json() for v in violations], plan=plan,
    )


def _resolve(host: str) -> list[str]:
    try:
        return sorted({str(ipaddress.ip_address(host))})
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return []
    return sorted({info[4][0].split("%", 1)[0] for info in infos})


def _sensitive(agent: AgentSecret | None, secrets: Sequence[AppSecret]) -> list[str]:
    values = [agent.token] if agent is not None and agent.token else []
    values += [agent.nkey_seed] if agent is not None and agent.nkey_seed else []
    values += [v for s in secrets for v in s.data.values() if v]
    # Longest first, so a value that contains another is redacted whole.
    return sorted({form for v in values for form in (v, _b64(v))}, key=len, reverse=True)


def _scrub(text: str | bytes | None, hidden: Sequence[str]) -> str:
    # kubectl does not echo Secret data, but an error message must never carry a value anyway.
    # Scrub the whole output before _tail cuts it: a value cut at the tail's edge would no
    # longer match and its end would be kept.
    if text is None:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    for form in hidden:
        text = text.replace(form, "[redacted]")
    return text


def _display(argv: Sequence[str], app: AppEntry) -> list[str]:
    # Rewrite the apps folder prefix, so the audit log and API never leak host paths.
    root = str(app.dir.resolve().parent)
    return [a.replace(root, "$ONEMIND_APPS_DIR", 1) if a.startswith(root) else a for a in argv]


def _ipv4_of(name: str) -> str | None:
    """The IPv4 address of interface `name` (SIOCGIFADDR on an AF_INET socket: no netlink needed)."""
    import fcntl
    import struct

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            raw = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name.encode()[:15]))
        except OSError:  # no IPv4 address on it
            return None
    return socket.inet_ntoa(raw[20:24])


def _read(path: str) -> str:
    with open(path, encoding="ascii", errors="replace") as f:
        return f.read()


def local_flannel_addresses(*, names: Callable[[], list[str]] | None = None,
                            ipv4_of: Callable[[str], str | None] = _ipv4_of,
                            inet6: Callable[[], str] = lambda: _read("/proc/net/if_inet6"),
                            ) -> Callable[[], list[str]]:
    """The addresses a pod on another node sees for traffic from this host (the hub).

    The gateway runs on the hub host. Host-originated traffic to a pod on another node leaves
    from the address of the local flannel interface (flannel-wg for wireguard-native, flannel.1
    for vxlan, flannel-v6 and so on), which `ip route get <remote pod ip>` shows (VERIFIED in the
    2-VM CI run). So these are the addresses on local interfaces named `flannel*`.

    They are read without netlink: the gateway's unit allows only AF_INET, AF_INET6 and AF_UNIX
    sockets (RestrictAddressFamilies), so `ip addr` fails there (it needs AF_NETLINK; seen in the
    2-VM run as a policy with no hub rule). Interface names come from /sys/class/net, IPv4 from
    the SIOCGIFADDR ioctl, IPv6 from /proc/net/if_inet6. Empty on any failure, which leaves the
    policy closed. Read each time the policy is rendered, since the interface appears only after
    k3s is up.
    """
    list_names = names or (lambda: sorted(os.listdir("/sys/class/net")))

    def find() -> list[str]:
        try:
            flannel = [n for n in list_names() if n.startswith("flannel")]
        except OSError:
            return []
        out: list[str] = []
        for n in flannel:
            try:
                a = ipv4_of(n)
                if a:
                    a = str(ipaddress.ip_address(a))
                    if a not in out:
                        out.append(a)
            except (OSError, ValueError):
                continue
        if flannel:
            try:
                text = inet6()
            except OSError:
                text = ""
            for line in text.splitlines():
                f = line.split()
                if len(f) != 6 or f[5] not in flannel or len(f[0]) != 32:
                    continue
                try:
                    a = str(ipaddress.IPv6Address(bytes.fromhex(f[0])))
                except ValueError:
                    continue
                if not ipaddress.IPv6Address(a).is_link_local and a not in out:
                    out.append(a)
        return out

    return find


def mesh_static_hosts(mesh: MeshSettings) -> dict[str, list[str]]:
    """hub.onemind.internal -> the hub's mesh IP, when the mesh is on and the IP is a valid address.

    Pods dial the gateway by this name (ONEMIND_AGENT_URL); host DNS need not know it, and
    MagicDNS names are node-<x>.onemind.internal, not hub.
    """
    if not mesh.enabled or not mesh.hub_ip:
        return {}
    try:
        ip = str(ipaddress.ip_address(mesh.hub_ip))
    except ValueError:
        return {}
    return {f"hub.{MESH_DOMAIN}": [ip]}


def make_executor(
    name: str, kubectl: str = "kubectl", timeout_s: float = 300, sandbox: SandboxSettings | None = None,
    static_hosts: dict[str, list[str]] | None = None, dashboard_url: str | None = None, tor_port: int = 0,
) -> Executor:
    if name == "kubernetes":
        return KubernetesExecutor(kubectl=kubectl, timeout_s=timeout_s, sandbox=sandbox,
                                  hub_addresses=local_flannel_addresses(), static_hosts=static_hosts,
                                  dashboard_url=dashboard_url, tor_port=tor_port, check_access=True)
    return NoopExecutor()
