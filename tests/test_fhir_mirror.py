import unittest
from copy import deepcopy
from unittest.mock import Mock, patch
from urllib.parse import urlencode

import requests

from db import fhir_mirror as mirror


def fixture(kind="Organization", resource_id="synthetic-1"):
    resource = {"resourceType": kind, "id": resource_id, "meta": {"tag": [{
        "system": mirror.PROJECT_TAG_SYSTEM, "code": mirror.PROJECT_TAG_CODE,
    }]}}
    if kind == 'DocumentReference':
        resource.update({'status': 'current', 'date': '2026-10-20T10:00:00Z',
                         'subject': {'reference': 'Patient/synthetic-1'},
                         'author': [{'reference': 'Practitioner/synthetic-1'}],
                         'content': [{'attachment': {'title': 'synthetic.pdf', 'contentType': 'application/pdf',
                                                    'size': 12, 'data': 'PRIVATE_BASE64_SENTINEL'}}],
                         'text': {'div': 'PRIVATE_NARRATIVE_SENTINEL'}})
    return resource


def bundle(resources=(), total=None, next_link=None):
    result = {"resourceType": "Bundle", "type": "searchset",
              "entry": [{"resource": item} for item in resources]}
    if total is not None:
        result["total"] = total
    if next_link is not None:
        result["link"] = [{"relation": "next", "url": next_link}]
    return result


def response(page):
    result = Mock(status_code=200)
    result.json.return_value = page
    return result


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.patch = patch.object(mirror.requests, "get")
        self.get = self.patch.start()
        self.addCleanup(self.patch.stop)
        self.query = urlencode({"_tag": mirror.PROJECT_TOKEN, "_count": 20})
        self.next = "?" + self.query + "&_getpagesoffset=20"

    def collect_pages(self, *pages):
        self.get.side_effect = [response(page) for page in pages]
        return mirror.collect_project_resources()

    def test_all_types_and_relative_pagination(self):
        first, second = fixture(), fixture(resource_id="synthetic-2")
        result = self.collect_pages(
            bundle([first], 2, self.next), bundle([second], 2),
            *[bundle([fixture(kind)], 1) for kind in mirror.RESOURCE_TYPES[1:]],
        )
        self.assertEqual(result["resources"]["Organization"], [first, second])
        self.assertTrue(result["metadata"]["complete"])
        self.assertEqual(result['metadata']['collected_resource_types'], list(mirror.RESOURCE_TYPES))
        self.assertNotIn('PRIVATE_BASE64_SENTINEL', str(result))
        self.assertNotIn('PRIVATE_NARRATIVE_SENTINEL', str(result))
        self.assertEqual(result['resources']['DocumentReference'][0]['_mirror_projection'], 'document-metadata-v1')
        self.assertEqual(self.get.call_count, 9)
        for call in self.get.call_args_list:
            self.assertFalse(call.kwargs["allow_redirects"])
            self.assertEqual(call.kwargs["timeout"], 15)

    def test_identical_duplicates_deduplicated(self):
        result = self.collect_pages(bundle([fixture(), fixture()], 1),
                                    *[bundle(total=0) for _ in mirror.RESOURCE_TYPES[1:]])
        self.assertEqual(len(result["resources"]["Organization"]), 1)

    def test_conflicting_duplicates(self):
        changed = deepcopy(fixture())
        changed["meta"]["versionId"] = "2"
        with self.assertRaises(RuntimeError):
            self.collect_pages(bundle([fixture()], next_link=self.next), bundle([changed]))

    def test_foreign_tag_wrong_type_invalid_id_excluded_by_failure(self):
        for bad in ({**fixture(), "meta": {}}, fixture("Patient"), fixture(resource_id="bad/id")):
            with self.subTest(resource=bad), self.assertRaises(RuntimeError):
                self.collect_pages(bundle([bad]))

    def test_malformed_pages_and_missing_records(self):
        for bad in ([], {}, {"resourceType": "Bundle", "type": "collection"},
                    {**bundle(), "entry": None}, bundle(total=2),
                    {**bundle(), "entry": [{"resource": {"resourceType": "OperationOutcome"}}]},
                    {**bundle(), "link": [{"relation": "next"}]}):
            with self.subTest(page=bad), self.assertRaises(RuntimeError):
                self.collect_pages(bad)

    def test_unsafe_next_links(self):
        endpoint = mirror.FHIR_BASE_URL.rstrip('/')
        for link in (
            "https://foreign.invalid/fhir/Organization?" + self.query,
            endpoint + "/Patient?" + self.query,
            "?_tag=other&_count=20", "?_getpages=opaque",
            "?" + self.query + "&name=changed",
            "?" + self.query + "&_tag=other",
            "?" + self.query + "#fragment",
        ):
            with self.subTest(link=link), self.assertRaises(RuntimeError):
                self.collect_pages(bundle(next_link=link))
            self.assertEqual(self.get.call_count, 1)
            self.get.reset_mock()

    def test_loop_and_page_limit(self):
        with self.assertRaises(RuntimeError):
            self.collect_pages(bundle(next_link=self.next), bundle(next_link=self.next))
        self.get.side_effect = [response(bundle(next_link=self.next))]
        with self.assertRaises(RuntimeError):
            mirror.collect_project_resources(max_pages=1)

    def test_later_page_network_failure(self):
        for error in (requests.exceptions.Timeout(), requests.exceptions.ConnectionError(),
                      requests.exceptions.HTTPError(response=Mock(status_code=500))):
            self.get.side_effect = [response(bundle([fixture()], next_link=self.next)), error]
            with self.assertRaises(RuntimeError):
                mirror.collect_project_resources()

    def test_redirect_and_invalid_json(self):
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=302)
        with self.assertRaises(RuntimeError):
            mirror.collect_project_resources()
        self.get.return_value = Mock(status_code=200)
        self.get.return_value.json.side_effect = ValueError()
        with self.assertRaises(RuntimeError):
            mirror.collect_project_resources()

    def cursor(self, **changes):
        params = {"_getpages": "synthetic-cursor-1", "_getpagesoffset": "20",
                  "_count": "20", "_bundletype": "searchset"}
        params.update(changes)
        return mirror.FHIR_BASE_URL + "?" + urlencode(params)

    def test_hapi_root_cursor(self):
        result = self.collect_pages(
            bundle([fixture()], 2, self.cursor()),
            bundle([fixture(resource_id="synthetic-2")], 2),
            *[bundle(total=0) for _ in mirror.RESOURCE_TYPES[1:]],
        )
        self.assertEqual(result["metadata"]["resource_statistics"]["Organization"]["pages"], 2)
        self.assertEqual(len(result["resources"]["Organization"]), 2)

    def test_cursor_requires_validated_chain(self):
        endpoint = mirror.FHIR_BASE_URL.rstrip('/') + '/Organization'
        with self.assertRaises(RuntimeError):
            mirror._safe_url(self.cursor(), endpoint, endpoint, 20)

    def test_document_duplicate_content_conflict_before_projection(self):
        original = fixture('DocumentReference')
        changed = deepcopy(original)
        changed['content'][0]['attachment']['data'] = 'DIFFERENT_PRIVATE_CONTENT'
        with self.assertRaisesRegex(RuntimeError, 'Conflicting duplicate'):
            self.collect_pages(
                *[bundle(total=0) for _ in mirror.RESOURCE_TYPES[:-1]],
                bundle([original], next_link='?' + self.query + '&_getpagesoffset=20'),
                bundle([changed]),
            )

    def test_invalid_document_metadata_fails_entire_collection(self):
        document = fixture('DocumentReference')
        document['author'] = [{'reference': 'Organization/wrong-type'}]
        with self.assertRaisesRegex(RuntimeError, 'Invalid DocumentReference'):
            self.collect_pages(
                *[bundle(total=0) for _ in mirror.RESOURCE_TYPES[:-1]],
                bundle([document], total=1),
            )

    def test_cursor_base_root_with_and_without_trailing_slash(self):
        root = mirror.FHIR_BASE_URL.rstrip('/')
        query = self.cursor().split('?', 1)[1]
        endpoint = root + '/Organization'
        for path in (root, root + '/'):
            with self.subTest(path=path):
                accepted = mirror._safe_url(
                    path + '?' + query, endpoint, endpoint, 20,
                    allow_hapi_cursor=True,
                )
                self.assertTrue(accepted.startswith(path + '?'))
        for path in (root + '//', root + '/other', root + '-other', root + '/Patient'):
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                mirror._safe_url(
                    path + '?' + query, endpoint, endpoint, 20,
                    allow_hapi_cursor=True,
                )

    def test_malicious_cursor_links(self):
        for link in (
            self.cursor(_getpages=""), self.cursor(_getpages="bad/token"),
            self.cursor(_getpagesoffset="-1"), self.cursor(_getpagesoffset="1.2"),
            self.cursor(_count="200"), self.cursor(_bundletype="history"),
            self.cursor(_tag="other"), self.cursor(name="changed"),
            self.cursor(_format="xml"), self.cursor(_pretty="invalid"),
            self.cursor() + "#fragment", self.cursor() + "&_count=20",
            self.cursor().replace('://', '://user:password@', 1),
            self.cursor().replace('://', '://external.invalid/', 1),
            self.cursor().replace('/fhir/', '/other/'),
        ):
            with self.subTest(case=link.split('?')[0]), self.assertRaises(RuntimeError):
                self.collect_pages(bundle(next_link=link))
            self.assertEqual(self.get.call_count, 1)
            self.get.reset_mock()

    def test_cursor_later_foreign_or_wrong_type(self):
        for bad in ({**fixture(), "meta": {}}, fixture("Patient")):
            with self.assertRaises(RuntimeError):
                self.collect_pages(bundle(next_link=self.cursor()), bundle([bad]))

    def test_cursor_loop_and_later_failure(self):
        with self.assertRaises(RuntimeError):
            self.collect_pages(bundle(next_link=self.cursor()), bundle(next_link=self.cursor()))
        self.get.side_effect = [response(bundle(next_link=self.cursor())), requests.exceptions.Timeout()]
        with self.assertRaises(RuntimeError):
            mirror.collect_project_resources()


if __name__ == "__main__":
    unittest.main()
