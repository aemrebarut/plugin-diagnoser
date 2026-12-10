"""Build a widget response's CSP from its own resources/read contents metadata."""
import re


# Accept exact HTTP(S) origins only. Raw metadata must never become a CSP
# keyword, a scheme source, a wildcard host/port, or another directive.
_ORIGIN = re.compile(r"(https?://[a-z0-9-]+(?:\.[a-z0-9-]+)*)(?::([0-9]{1,5}))?/?", re.I | re.ASCII)


def _origins(values):
    sources = []
    if isinstance(values, list):
        for value in values:
            match = _ORIGIN.fullmatch(value) if isinstance(value, str) else None
            if not match:
                continue
            address, port = match.groups()
            origin = address.lower()
            if port is not None:
                if not 0 < int(port) <= 65535:
                    continue
                default_port = 443 if origin.startswith("https://") else 80
                if int(port) != default_port:
                    origin += f":{int(port)}"
            sources.append(origin)
    return " ".join(dict.fromkeys(sources))


def widget_csp(meta):
    ui = meta.get("ui", {})
    if isinstance(ui, dict) and "csp" in ui:
        policy = ui["csp"]
        assets_key, api_key = "resourceDomains", "connectDomains"
    else:
        policy = meta.get("openai/widgetCSP")
        assets_key, api_key = "resource_domains", "connect_domains"
    policy = policy if isinstance(policy, dict) else {}
    assets = _origins(policy.get(assets_key))
    api = _origins(policy.get(api_key))
    # worker-src falls back to script-src without an explicit directive.
    return "; ".join((
        "sandbox allow-scripts", "default-src 'none'",
        f"script-src 'unsafe-inline' {assets}".rstrip(),
        f"style-src 'unsafe-inline' {assets}".rstrip(),
        f"img-src data: blob: {assets}".rstrip(), f"font-src data: {assets}".rstrip(),
        "media-src " + (assets or "'none'"), "connect-src " + (api or "'none'"),
        "frame-src 'none'", "worker-src 'none'", "frame-ancestors 'self'",
        "base-uri 'none'", "form-action 'none'",
    ))
