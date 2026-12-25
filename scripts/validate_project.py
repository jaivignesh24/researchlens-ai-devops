"""Static verification suite for ResearchLens-AI DevOps project assets.

Checks:
1. All Python files compile cleanly (syntax check).
2. All YAML files parse cleanly (including multi-document Kubernetes manifests).
3. All JSON files parse cleanly (including the Grafana dashboard).
4. Every ResearchLens Prometheus metric referenced in Grafana & Prometheus alerts
   exists in research_lens/app/metrics.py.
5. Dockerfiles, Compose file, Nginx config, and Kustomize resources reference existing files.
"""
import json
import os
import py_compile
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check_python_syntax() -> int:
    count = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv", "venv", "htmlcov"}]
        for name in filenames:
            if name.endswith(".py"):
                path = os.path.join(dirpath, name)
                py_compile.compile(path, doraise=True)
                count += 1
    print(f"[ok] Python syntax compiled for {count} files")
    return count


def check_yaml_files() -> int:
    import yaml

    count = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
        for name in filenames:
            if name.endswith((".yml", ".yaml")):
                path = os.path.join(dirpath, name)
                with open(path, "r", encoding="utf-8") as fh:
                    docs = list(yaml.safe_load_all(fh))
                assert any(d is not None for d in docs), f"Empty YAML file: {path}"
                count += 1
    print(f"[ok] YAML syntax parsed for {count} files")
    return count


def check_json_files() -> int:
    count = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
        for name in filenames:
            if name.endswith(".json"):
                path = os.path.join(dirpath, name)
                with open(path, "r", encoding="utf-8") as fh:
                    json.load(fh)
                count += 1
    print(f"[ok] JSON syntax parsed for {count} files")
    return count


def check_metrics_cross_references() -> int:
    metrics_py = os.path.join(ROOT, "research_lens", "app", "metrics.py")
    with open(metrics_py, "r", encoding="utf-8") as fh:
        src = fh.read()
    defined = set(re.findall(r'"(research_lens_[a-z0-9_]+)"', src))
    # Histogram families automatically expose _bucket, _sum, _count suffixes in Prometheus
    expanded = set(defined)
    for m in list(defined):
        if m.endswith("_seconds"):
            expanded.update({f"{m}_bucket", f"{m}_sum", f"{m}_count"})

    targets = [
        os.path.join(ROOT, "monitoring", "prometheus", "alerts.yml"),
        os.path.join(ROOT, "monitoring", "grafana", "dashboards", "research-lens-dashboard.json"),
    ]
    checked = 0
    for target in targets:
        with open(target, "r", encoding="utf-8") as fh:
            text = fh.read()
        refs = set(re.findall(r"\bresearch_lens_[a-z0-9_]+\b", text))
        missing = sorted(refs - expanded)
        if missing:
            raise AssertionError(f"Undefined Prometheus metric(s) in {target}: {missing}")
        checked += len(refs)
    print(f"[ok] Verified {checked} Prometheus metric references against metrics.py ({len(defined)} defined)")
    return checked


def check_kustomization_and_compose_refs() -> None:
    import yaml

    kustom_path = os.path.join(ROOT, "k8s", "kustomization.yaml")
    with open(kustom_path, "r", encoding="utf-8") as fh:
        kustom = yaml.safe_load(fh)
    for res in kustom["resources"]:
        full = os.path.join(ROOT, "k8s", res)
        assert os.path.isfile(full), f"Missing Kustomize resource: {full}"

    compose_path = os.path.join(ROOT, "docker-compose.yml")
    with open(compose_path, "r", encoding="utf-8") as fh:
        compose = yaml.safe_load(fh)
    services = compose["services"]
    declared_networks = set(compose.get("networks", {}).keys())
    for svc_name, svc in services.items():
        if "build" in svc:
            ctx = os.path.join(ROOT, svc["build"]["context"])
            df = os.path.join(ctx, svc["build"]["dockerfile"])
            assert os.path.isdir(ctx), f"Missing build context for {svc_name}: {ctx}"
            assert os.path.isfile(df), f"Missing Dockerfile for {svc_name}: {df}"
            target = svc["build"].get("target")
            if target:
                with open(df, "r", encoding="utf-8") as fh:
                    df_text = fh.read()
                stages = set(re.findall(r"(?im)^FROM\s+\S+\s+AS\s+([a-z0-9_-]+)\s*$", df_text))
                assert target in stages, f"Missing target stage '{target}' in {df}; found {sorted(stages)}"
        depends = svc.get("depends_on", {})
        dep_names = depends.keys() if isinstance(depends, dict) else depends
        for dep in dep_names:
            assert dep in services, f"Service '{svc_name}' depends_on unknown service '{dep}'"
        for net in svc.get("networks", []):
            assert net in declared_networks, f"Service '{svc_name}' uses undeclared network '{net}'"
        for vol in svc.get("volumes", []):
            if isinstance(vol, str) and vol.startswith("./"):
                host_part = vol.split(":")[0]
                assert os.path.exists(os.path.join(ROOT, host_part)), f"Missing bind mount path: {host_part}"
    # Verify required network connectivity between paired services
    fe_nets = set(services["frontend"].get("networks", []))
    be_nets = set(services["backend"].get("networks", []))
    ngx_nets = set(services["nginx"].get("networks", []))
    prom_nets = set(services["prometheus"].get("networks", []))
    graf_nets = set(services["grafana"].get("networks", []))
    assert fe_nets & be_nets, "frontend and backend must share a network"
    assert ngx_nets & fe_nets and ngx_nets & be_nets, "nginx must share a network with frontend and backend"
    assert prom_nets & be_nets, "prometheus and backend must share a network"
    assert graf_nets & prom_nets, "grafana and prometheus must share a network"
    print(f"[ok] Verified {len(kustom['resources'])} Kustomize resources, {len(services)} Compose services, targets, and networks")


def main() -> int:
    check_python_syntax()
    check_yaml_files()
    check_json_files()
    check_metrics_cross_references()
    check_kustomization_and_compose_refs()
    print("[pass] All static DevOps validations succeeded")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[fail] {exc}", file=sys.stderr)
        raise SystemExit(1)
