import unittest
from unittest.mock import AsyncMock

from mcp.types import ReadResourceResult

from onboarding.target import Target, TargetError


class WidgetResourceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.uri = "ui://widget/panel"
        self.target = Target({"url": "http://localhost/mcp"})
        self.meta = {"ui": {"csp": {"resourceDomains": ["https://static.example"]}}}
        self.part = {"uri": self.uri, "mimeType": "text/html;profile=mcp-app",
                     "text": "<p>Panel</p>", "_meta": self.meta}
        self.session = AsyncMock()
        self.target._session = AsyncMock(return_value=self.session)

    async def test_only_matching_html_contents_supply_metadata(self):
        unrelated = {"ui": {"domain": "https://other.example"}}
        self.session.read_resource.return_value = ReadResourceResult.model_validate({
            "_meta": unrelated, "contents": [
                {**self.part, "uri": "ui://widget/other", "_meta": unrelated},
                {**self.part, "mimeType": "text/plain", "_meta": unrelated}, self.part]})
        self.assertEqual(await self.target.read_widget(self.uri), {"html": self.part["text"], "meta": self.meta})
        self.assertEqual(await self.target.read(self.uri), self.part["text"])

    async def test_bearer_in_metadata_is_withheld(self):
        self.target._bearer = "test-only-credential"
        self.part["_meta"] = {"ui": {"domain": "https://test-only-credential.example"}}
        self.session.read_resource.return_value = ReadResourceResult.model_validate({"contents": [self.part]})
        with self.assertRaisesRegex(TargetError, "withheld"):
            await self.target.read_widget(self.uri)
