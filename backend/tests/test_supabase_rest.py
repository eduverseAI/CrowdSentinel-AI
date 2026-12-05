import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi import HTTPException

from app.api.supabase_rest import supabase_request


class SupabaseRestErrorTests(unittest.TestCase):
    def request_failure(
        self,
        *,
        path: str,
        status_code: int,
        body: bytes,
        method: str = "GET",
    ) -> tuple[HTTPException, str]:
        error = HTTPError(
            url=f"https://project.supabase.co/rest/v1/{path}",
            code=status_code,
            msg="Supabase error",
            hdrs=None,
            fp=BytesIO(body),
        )
        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-secret",
            },
        ), patch(
            "app.api.supabase_rest.urlopen",
            side_effect=error,
        ), self.assertLogs("app.api.supabase_rest", level="WARNING") as logs:
            with self.assertRaises(HTTPException) as raised:
                supabase_request(path, method=method)
        return raised.exception, "\n".join(logs.output)

    def test_missing_table_404_names_resource_without_logging_response_fields(self) -> None:
        body = (
            b'{"code":"PGRST205","message":"Could not find table",'
            b'"details":"user@example.com"}'
        )
        error, log_output = self.request_failure(
            path="activity_logs?select=*",
            status_code=404,
            body=body,
        )

        self.assertEqual(error.status_code, 503)
        self.assertIn("resource 'activity_logs'", error.detail)
        self.assertIn("missing table or view", error.detail)
        self.assertIn("PGRST205", error.detail)
        self.assertIn("resource=activity_logs", log_output)
        self.assertIn("error_code=PGRST205", log_output)
        self.assertNotIn("user@example.com", log_output)
        self.assertNotIn("test-service-role-secret", log_output)
        self.assertNotIn("synchronization schema is not installed", error.detail)

    def test_missing_column_404_reports_safe_column_and_relation_identifiers(self) -> None:
        body = (
            b'{"code":"PGRST204","message":'
            b'"Column \'area_id\' of relation \'crowd_observations\' '
            b'was not found in the schema cache"}'
        )
        error, log_output = self.request_failure(
            path="crowd_observations",
            status_code=404,
            body=body,
        )

        self.assertIn("missing column 'area_id' on relation 'crowd_observations'", error.detail)
        self.assertIn("diagnosis=missing column", log_output)

    def test_missing_column_is_classified_when_supabase_returns_http_400(self) -> None:
        body = (
            b'{"code":"PGRST204","message":'
            b'"Column \'area_id\' of relation \'crowd_observations\' '
            b'was not found in the schema cache"}'
        )
        error, log_output = self.request_failure(
            path="crowd_observations",
            status_code=400,
            body=body,
        )

        self.assertEqual(error.status_code, 502)
        self.assertIn("missing column 'area_id'", error.detail)
        self.assertIn("error_code=PGRST204", log_output)

    def test_missing_rpc_404_is_distinguished_from_missing_table(self) -> None:
        error, log_output = self.request_failure(
            path="rpc/record_volunteer_event",
            method="POST",
            status_code=404,
            body=b'{"code":"PGRST202","message":"Could not find function"}',
        )

        self.assertIn("POST resource 'rpc/record_volunteer_event'", error.detail)
        self.assertIn("missing RPC/function", error.detail)
        self.assertIn("resource=rpc/record_volunteer_event", log_output)

    def test_unclassified_404_does_not_claim_schema_is_missing(self) -> None:
        error, log_output = self.request_failure(
            path="venues",
            status_code=404,
            body=b'{"message":"Not found"}',
        )

        self.assertIn("resource not found; Supabase did not identify", error.detail)
        self.assertNotIn("schema is not installed", error.detail)
        self.assertIn("error_code=unavailable", log_output)

    def test_other_http_errors_keep_gateway_and_credential_handling(self) -> None:
        forbidden, forbidden_log = self.request_failure(
            path="venues",
            status_code=403,
            body=b'{"code":"42501","message":"private diagnostic"}',
        )
        upstream, upstream_log = self.request_failure(
            path="activity_logs",
            status_code=500,
            body=b'{"code":"XX000","message":"private diagnostic"}',
        )

        self.assertEqual(forbidden.status_code, 503)
        self.assertIn("rejected the backend data-service credentials", forbidden.detail)
        self.assertEqual(upstream.status_code, 502)
        self.assertIn("HTTP 500", upstream.detail)
        self.assertIn("resource 'activity_logs'", upstream.detail)
        self.assertNotIn("private diagnostic", forbidden_log + upstream_log)
        self.assertIn("http_status=403", forbidden_log)
        self.assertIn("http_status=500", upstream_log)


if __name__ == "__main__":
    unittest.main()
