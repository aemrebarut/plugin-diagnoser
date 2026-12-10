import unittest

from host.widget_policy import widget_csp


def directives(meta):
    return dict(directive.split(" ", 1) for directive in widget_csp(meta).split("; "))


class WidgetPolicyTest(unittest.TestCase):
    def test_asset_and_connection_origins_are_separate(self):
        cdn = "https://static.example"
        api = "http://127.0.0.1:8890"
        policy = directives({"ui": {"csp": {"resourceDomains": [cdn, cdn + "/"], "connectDomains": [api],
                                            "frameDomains": [cdn], "baseUriDomains": [cdn]}}})
        for name in ("script-src", "style-src", "img-src", "font-src", "media-src"):
            self.assertEqual(policy[name].split().count(cdn), 1)
            self.assertNotIn(api, policy[name])
        self.assertEqual(policy["connect-src"], api)
        self.assertEqual(policy["sandbox"], "allow-scripts")
        for name in ("default-src", "base-uri", "form-action", "worker-src", "frame-src"):
            self.assertEqual(policy[name], "'none'")

    def test_legacy_fields_and_standard_precedence(self):
        legacy = {"openai/widgetCSP": {"resource_domains": ["https://cdn.example"],
                                       "connect_domains": ["https://api.example"]}}
        standard = {"ui": {"csp": {"resourceDomains": ["https://cdn.example"],
                                   "connectDomains": ["https://api.example"]}}}
        self.assertEqual(widget_csp(legacy), widget_csp(standard))
        for csp in ({}, None, [], {"resourceDomains": [], "connectDomains": "https://api.example"}):
            self.assertEqual(widget_csp({**legacy, "ui": {"csp": csp}}), widget_csp({}))

    def test_only_complete_literal_origins_reach_header(self):
        invalid = ["*", "https:", "'self'", "https://*.example", "https://example:*", "data:",
                   " https://safe.example", "https://safe.example\n", "https://safe.example; default-src *",
                   "https://safe.example https://other.example", "https://user@safe.example",
                   "https://safe.example/path", "https://safe.example?q", "https://safe.example#fragment",
                   "https://safe.example:65536", [], None, 1]
        self.assertEqual(widget_csp({"ui": {"csp": {"resourceDomains": invalid, "connectDomains": invalid}}}),
                         widget_csp({}))

    def test_inline_panel_defaults(self):
        policy = directives({})
        self.assertEqual(policy["connect-src"], "'none'")
        self.assertEqual(policy["script-src"], "'unsafe-inline'")
        self.assertEqual(policy["style-src"], "'unsafe-inline'")
        self.assertEqual(policy["img-src"], "data: blob:")
        self.assertEqual(policy["font-src"], "data:")

    def test_sources_match_browser_origin_serialization(self):
        policy = directives({"ui": {"csp": {"connectDomains": ["HTTPS://API.example:443/",
                                                                "http://localhost:080"]}}})
        self.assertEqual(policy["connect-src"], "https://api.example http://localhost")
