"""Agent tools: registration, filters, and handlers that always answer JSON."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml
from hermes_sdk.testing import FakeSecrets, FakeServices, TestHost

from osintmap import layers, panels, tools
from osintmap.http import UpstreamError

ROOT = Path(__file__).resolve().parents[1]


def load_package(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
    package = importlib.util.module_from_spec(spec)
    sys.modules[name] = package
    spec.loader.exec_module(package)
    return package


def declared_secrets():
    """Hermes hands a plugin only the names its manifest lists; the plugin reads anything else as unset."""
    manifest = yaml.safe_load((ROOT / "plugin.yaml").read_text(encoding="utf-8"))
    return set(manifest["requires_env"]) | set(manifest["optional_env"])


def item(key, layer="quakes", country=None, lat=10.0, lon=10.0, severity=0.5):
    return {"id": f"{layer}:{key}", "layer": layer, "kind": "k", "lat": lat, "lon": lon, "title": f"Item {key}",
            "subtitle": None, "severity": severity, "time": None, "country": country, "url": None}


@pytest.fixture
def fake_layers(monkeypatch):
    data = {
        "quakes": [item("jp", country="JP", lat=35.6, lon=139.7, severity=0.9), item("cl", country="CL", lat=-33, lon=-70)],
        "incidents": [item("kyiv", "incidents", "UA", 50.45, 30.52, 0.8), item("tokyo", "incidents", "JP", 35.7, 139.8, 0.4)],
    }
    calls = []

    def fetch(layer_id, query=None):
        calls.append((layer_id, query))
        items = data.get(layer_id, [])
        return {"id": layer_id, "status": "ok", "error": None, "updated": 1, "count": len(items), "items": items}

    monkeypatch.setattr(layers, "fetch", fetch)
    return calls


def run(name, args=None):
    return json.loads(tools.HANDLERS[name](args or {}))


def test_register_declares_every_manifest_tool():
    package = load_package("hermes_osint_map_pkg")
    own = importlib.import_module(package.__name__ + ".osintmap.tools")
    manifest = (ROOT / "plugin.yaml").read_text(encoding="utf-8")
    names = [t.name for t in package.plugin.tools]
    assert names == ["osint_situation", "osint_events", "osint_country", "osint_recon", "osint_news", "osint_watch", "osint_show"]
    for tool in package.plugin.tools:
        assert f"  - {tool.name}" in manifest
        assert tool.toolset == "osint_map" and tool.emoji == own.EMOJI.get(tool.name, "🌍")
        assert {"name": tool.name, **tool.schema} == own.SCHEMAS[tool.name]  # what the model reads is the hand-written schema


def test_setup_binds_settings_secrets_and_state():
    package = load_package("hermes_osint_map_setup")
    feeds, own_panels = (importlib.import_module(f"{package.__name__}.osintmap.{m}") for m in ("feeds", "panels"))
    services = FakeServices(settings={"feeds": [{"url": "https://example.com/world.xml"}]},
                            secrets=FakeSecrets({"TWELVEDATA_API_KEY": " key "}, declared=declared_secrets()))
    with TestHost(package.plugin, services=services) as host:
        assert [s["url"] for s in feeds.specs()] == ["https://example.com/world.xml"]
        services.settings.set("feeds", [])
        assert feeds.specs() == []
        services.secrets.set("OSINT_MAP_FEEDS", '[{"url": "https://example.com/env.xml"}]')
        assert [s["url"] for s in feeds.specs()] == ["https://example.com/env.xml"]
        assert own_panels.twelvedata_key() == "key"
        assert json.loads(host.call_tool("osint_show", {"caption": "Yemen", "country": "YE"}))["seq"] == 1
        assert services.state.get("show")["scene"]["focus"] == {"country": "YE"}


def test_saved_watch_jobs_can_pass_numbers_as_text(monkeypatch):
    package = load_package("hermes_osint_map_text")
    own = importlib.import_module(package.__name__ + ".osintmap.tools")
    seen = []
    monkeypatch.setattr(own.watch, "check", lambda state, watch_id, args: seen.append((watch_id, args)) or {
        "text": "ok", "new": 0, "baseline": True, "count": 0, "sources": []})
    with TestHost(package.plugin) as host:
        host.call_tool("osint_watch", {"watch_id": "taiwan", "label": "Taiwan", "lat": "23.7", "lon": 121.0,
                                       "min_magnitude": "5", "layers": '["quakes"]', "country": None})
    assert seen == [("taiwan", {"watch_id": "taiwan", "label": "Taiwan", "lat": 23.7, "lon": 121.0,
                                "min_magnitude": 5, "layers": ["quakes"]})]


def test_the_manifests_agree_on_the_version():
    plugin = next(line.split(":", 1)[1].strip().strip("\"'") for line in
                  (ROOT / "plugin.yaml").read_text(encoding="utf-8").splitlines() if line.startswith("version:"))
    dashboard = json.loads((ROOT / "dashboard" / "manifest.json").read_text(encoding="utf-8"))["version"]
    page = json.loads((ROOT / "desktop-src" / "package.json").read_text(encoding="utf-8"))["version"]
    assert dashboard == page == plugin


def test_events_filters_by_country_and_radius(fake_layers):
    body = run("osint_events", {"country": "jp"})
    assert body["ok"] and body["count"] == 2 and "Item jp" in body["text"] and "Item kyiv" not in body["text"]
    body = run("osint_events", {"lat": 50.4, "lon": 30.5, "radius_km": 50})
    assert body["count"] == 1 and "Item kyiv" in body["text"]
    aircraft = [q for layer_id, q in fake_layers if layer_id == "aircraft"]
    assert aircraft[-1] == {"lat": 50.4, "lon": 30.5, "radius": pytest.approx(50 / 1.852)}


def test_events_bad_arguments_answer_errors(fake_layers):
    assert run("osint_events", {"layer": "ufos"})["ok"] is False
    assert run("osint_events", {"country": "Japan"})["ok"] is False
    assert run("osint_events", {"lat": 10})["ok"] is False


def test_country_brief_survives_missing_sources(fake_layers, monkeypatch):
    monkeypatch.setattr(panels, "country", lambda code: (_ for _ in ()).throw(UpstreamError(503, "World Bank down.")))
    monkeypatch.setattr(panels, "news", lambda q=None, limit=None: {"items": [{"title": "Tokyo story", "source": "BBC World",
                                                                                 "time": None, "url": "https://x"}]})
    body = run("osint_country", {"code": "JP"})
    assert body["ok"] and "World Bank facts unavailable" in body["text"] and "Item jp" in body["text"]
    assert "Tokyo story" in body["text"] and "Item kyiv" not in body["text"]


def test_handlers_never_raise(monkeypatch):
    monkeypatch.setattr(layers, "fetch_many", lambda *a, **k: 1 / 0)
    body = run("osint_situation")
    assert body == {"ok": False, "error": "OSINT Map failed unexpectedly (ZeroDivisionError)."}
    assert run("osint_recon", {"kind": "dns", "target": "localhost"})["ok"] is False
    assert run("osint_recon", {})["ok"] is False
    assert json.loads(tools.HANDLERS["osint_news"](None))  # missing args dict


def test_recon_tool_text(monkeypatch):
    monkeypatch.setattr(tools.recon, "run", lambda kind, target: {"kind": kind, "target": target,
                                                                   "summary": [["A", "93.184.215.14"]], "result": {},
                                                                   "sources": ["Google Public DNS (dns.google)"]})
    body = run("osint_recon", {"kind": "dns", "target": "example.com"})
    assert "- A: 93.184.215.14" in body["text"] and "Google Public DNS" in body["text"]


def test_schemas_are_well_formed():
    for name, schema in tools.SCHEMAS.items():
        assert schema["name"] == name and schema["parameters"]["type"] == "object"
        assert set(schema["parameters"]["required"]) <= set(schema["parameters"]["properties"])


def test_incident_line_flags_country_only_coordinates():
    entry = {"title": "Threaten · Buses vandalized with swastikas", "lat": 39.83, "lon": -98.58,
             "props": [["Type", "Threaten"], ["Place precision", "Country only"]]}
    assert "39.83,-98.58 (country-level accuracy)" in tools._item_line(entry)


def test_incident_line_without_precision_prop_reads_plain():
    entry = {"title": "Fight · Kharkiv, Ukraine", "lat": 49.99, "lon": 36.23, "props": [["Type", "Fight"]]}
    line = tools._item_line(entry)
    assert "49.99,36.23" in line and "country-level" not in line
