import asyncio
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import cv2
import numpy as np
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies import (
    _supabase_user_for_token,
    require_authenticated_user,
    require_committee_user,
)
from app.video.aggregation import aggregate_results, make_frame_analysis
from app.video.detectors.base import Detection
from app.video.pipeline import analyze_video
from app.video.schemas import FrameAnalysis
from app.video.storage import UploadTooLargeError, copy_upload
from app.video.store import VideoJobStore
from app.video.validation import VideoMetadata, VideoValidationError, validate_video


class FakeDetector:
    name = "Test person detector"

    def detect(self, frame: np.ndarray) -> list[Detection]:
        return [
            Detection(
                x1=12,
                y1=10,
                x2=48,
                y2=90,
                confidence=0.9,
            ),
            Detection(
                x1=80,
                y1=10,
                x2=120,
                y2=90,
                confidence=0.7,
            ),
        ]


class VideoPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)
        self.video_path = self.root / "sample.mp4"
        writer = cv2.VideoWriter(
            str(self.video_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            2.0,
            (160, 120),
        )
        self.assertTrue(writer.isOpened())
        for index in range(8):
            frame = np.full((120, 160, 3), 30 + index * 10, dtype=np.uint8)
            writer.write(frame)
        writer.release()

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def test_video_is_validated_and_sampled_in_a_cpu_pipeline(self) -> None:
        metadata = validate_video(self.video_path, "sample.mp4")
        self.assertEqual(metadata.frame_count, 8)
        self.assertAlmostEqual(metadata.duration_seconds, 4.0)

        annotated_path = self.root / "annotated.mp4"
        result = analyze_video(
            input_path=self.video_path,
            annotated_path=annotated_path,
            metadata=metadata,
            detector=FakeDetector(),
        )

        self.assertEqual(result.summary.sampled_frames, 4)
        self.assertEqual(result.summary.maximum_observed_count, 2)
        self.assertEqual(result.summary.average_observed_count, 2.0)
        self.assertEqual(result.summary.average_detection_confidence, 0.8)
        self.assertEqual([frame.person_count for frame in result.frames], [2] * 4)
        self.assertTrue(annotated_path.is_file())
        annotated_capture = cv2.VideoCapture(str(annotated_path))
        try:
            self.assertTrue(annotated_capture.isOpened())
            self.assertEqual(
                int(annotated_capture.get(cv2.CAP_PROP_FRAME_COUNT)),
                4,
            )
        finally:
            annotated_capture.release()

    def test_video_validation_rejects_non_video_input(self) -> None:
        with self.assertRaises(VideoValidationError):
            validate_video(self.video_path, "sample.txt")

    def test_upload_copy_enforces_the_size_limit(self) -> None:
        destination = self.root / "large.mp4"
        with self.assertRaises(UploadTooLargeError):
            copy_upload(BytesIO(b"12345"), destination, max_bytes=4)
        self.assertFalse(destination.exists())

    def test_counts_are_aggregated_over_observed_sampled_frames(self) -> None:
        frames = [
            make_frame_analysis(0.0, [Detection(0, 0, 5, 5, 0.5)]),
            FrameAnalysis(timestamp_seconds=1.0, person_count=0, detections=[]),
        ]
        summary = aggregate_results(
            frames=frames,
            video_duration_seconds=2.0,
            processing_duration_seconds=0.5,
            model_name="Test model",
        )
        self.assertEqual(summary.maximum_observed_count, 1)
        self.assertEqual(summary.average_observed_count, 0.5)
        self.assertEqual(summary.average_detection_confidence, 0.5)


class VideoJobStoreTests(unittest.TestCase):
    def test_jobs_are_isolated_by_owner_and_active_jobs_are_bounded(self) -> None:
        store = VideoJobStore()
        metadata = VideoMetadata(1.0, 1.0, 1, 16, 16)
        first_id = str(uuid4())
        second_id = str(uuid4())
        store.add(
            job_id=first_id,
            owner_id="committee-a",
            filename="one.mp4",
            original_path="original.mp4",
            annotated_path="annotated.mp4",
            metadata=metadata,
        )
        store.add(
            job_id=second_id,
            owner_id="committee-a",
            filename="two.mp4",
            original_path="original2.mp4",
            annotated_path="annotated2.mp4",
            metadata=metadata,
        )
        self.assertEqual(len(store.list_for_owner("committee-a")), 2)
        self.assertEqual(store.list_for_owner("committee-b"), [])
        self.assertIsNone(store.get(first_id, "committee-b"))


class CommitteeVideoAuthTests(unittest.TestCase):
    def test_supabase_session_validation_uses_the_user_token(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"id":"committee-id","app_metadata":{"role":"committee"}}'

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
            },
        ), patch(
            "app.api.dependencies.urlopen",
            return_value=FakeResponse(),
        ) as open_url:
            user = _supabase_user_for_token("user-access-token")

        request = open_url.call_args.args[0]
        self.assertEqual(user["id"], "committee-id")
        self.assertEqual(request.get_header("Authorization"), "Bearer user-access-token")
        self.assertEqual(request.get_header("Apikey"), "test-publishable-key")

    def test_supabase_auth_uses_anon_key_when_publishable_key_is_missing(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"id":"committee-id","app_metadata":{"role":"committee"}}'

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "",
                "SUPABASE_ANON_KEY": "test-anon-key",
            },
        ), patch(
            "app.api.dependencies.urlopen",
            return_value=FakeResponse(),
        ) as open_url:
            _supabase_user_for_token("user-access-token")

        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("Apikey"), "test-anon-key")

    def test_only_server_verified_committee_role_is_accepted(self) -> None:
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="valid-token",
        )

        async def fake_threadpool(*_: object) -> dict[str, object]:
            return {
                "id": "committee-id",
                "app_metadata": {"role": "committee"},
            }

        with patch(
            "app.api.dependencies.run_in_threadpool",
            side_effect=fake_threadpool,
        ):
            principal = asyncio.run(require_authenticated_user(credentials))
        committee = asyncio.run(require_committee_user(principal))
        self.assertEqual(committee.user_id, "committee-id")

        async def volunteer_threadpool(*_: object) -> dict[str, object]:
            return {
                "id": "volunteer-id",
                "app_metadata": {"role": "volunteer"},
            }

        with patch(
            "app.api.dependencies.run_in_threadpool",
            side_effect=volunteer_threadpool,
        ):
            volunteer = asyncio.run(require_authenticated_user(credentials))
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(require_committee_user(volunteer))
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
