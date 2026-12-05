"""Tests for the video analysis result merger."""

import json
import unittest
from unittest.mock import patch

from app.video.schemas import (
    AnalysisSummary,
    ExperimentalAbnormalFlowResult,
    ExperimentalAnalysisStatus,
    ExperimentalFailureCode,
    ExperimentalSpatialConcentrationResult,
    FrameAnalysis,
    PersonDetection,
    VideoAnalysisResult,
    FlowPairResult,
)

from app.video.merger import (
    merge_analysis_results,
    create_not_requested_flow_result,
    create_insufficient_frames_flow_result,
    create_failed_flow_result,
    build_flow_result_from_compute,
)


class MergerTests(unittest.TestCase):
    """Tests for the video analysis result merger."""

    def setUp(self) -> None:
        self.summary = AnalysisSummary(
            video_duration_seconds=10.0,
            sampled_frames=10,
            maximum_observed_count=5,
            average_observed_count=3.5,
            average_detection_confidence=0.8,
            processing_duration_seconds=2.0,
            model_name="yolo11n",
            model_license="AGPL-3.0",
        )
        self.frames = [
            FrameAnalysis(
                timestamp_seconds=1.0,
                person_count=3,
                detections=[
                    PersonDetection(x1=10, y1=10, x2=20, y2=20, confidence=0.9),
                    PersonDetection(x1=30, y1=30, x2=40, y2=40, confidence=0.8),
                ],
                mean_detection_confidence=0.85,
            )
        ]

    def test_merge_with_only_yolo_results(self) -> None:
        """Merge with only YOLO results (no experimental data)."""
        result = merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=None,
            experimental_abnormal_flow=None,
        )

        self.assertEqual(result["summary"], self.summary.model_dump(mode="json"))
        self.assertEqual(len(result["frames"]), 1)
        self.assertIsNone(result["experimental_spatial_concentration"])
        self.assertIsNone(result["experimental_abnormal_flow"])

    def test_merge_with_spatial_concentration_only(self) -> None:
        """Merge with spatial concentration but no abnormal flow."""
        spatial = ExperimentalSpatialConcentrationResult(
            label="experimental_spatial_concentration",
            disclaimer="test",
            relative_concentration=[[0.1] * 16 for _ in range(16)],
            peak_cell=(0, 0),
            total_frames_analyzed=10,
            frames_with_detections=5,
            frames_used_for_averaging=5,
        )
        result = merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=spatial,
            experimental_abnormal_flow=None,
        )

        self.assertIsNotNone(result["experimental_spatial_concentration"])
        self.assertEqual(
            result["experimental_spatial_concentration"]["label"],
            "experimental_spatial_concentration",
        )
        self.assertIsNone(result["experimental_abnormal_flow"])

    def test_merge_with_abnormal_flow_only(self) -> None:
        """Merge with abnormal flow but no spatial concentration."""
        from app.video.schemas import ExperimentalAbnormalFlowResult, ExperimentalAnalysisStatus

        flow_result = ExperimentalAbnormalFlowResult(
            status=ExperimentalAnalysisStatus.COMPLETED,
            pairs_analyzed=5,
            mean_magnitude=1.5,
            magnitude_grid=[[0.1] * 4 for _ in range(4)],
            mean_directional_entropy=1.0,
            dominant_direction_deg=45.0,
            temporal_magnitude_variation=0.1,
            temporal_entropy_variation=0.05,
            analysis_width=160,
            analysis_height=120,
            effective_pairs_per_second=3.5,
            processing_duration_seconds=2.0,
        )
        result = merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=None,
            experimental_abnormal_flow=flow_result,
        )

        self.assertIsNotNone(result["experimental_abnormal_flow"])
        self.assertEqual(
            result["experimental_abnormal_flow"]["status"], "completed"
        )
        self.assertIsNone(result["experimental_spatial_concentration"])

    def test_merge_with_both_experimental_results(self) -> None:
        """Merge with both experimental results present."""
        from app.video.schemas import (
            ExperimentalAbnormalFlowResult,
            ExperimentalAnalysisStatus,
            ExperimentalSpatialConcentrationResult,
        )

        spatial = ExperimentalSpatialConcentrationResult(
            label="experimental_spatial_concentration",
            disclaimer="test",
            relative_concentration=[[0.1] * 16 for _ in range(16)],
            peak_cell=(0, 0),
            total_frames_analyzed=10,
            frames_with_detections=5,
            frames_used_for_averaging=5,
        )
        flow_result = ExperimentalAbnormalFlowResult(
            status=ExperimentalAnalysisStatus.COMPLETED,
            pairs_analyzed=5,
            mean_magnitude=1.5,
            magnitude_grid=[[0.1] * 4 for _ in range(4)],
            mean_directional_entropy=1.0,
            dominant_direction_deg=45.0,
            temporal_magnitude_variation=0.1,
            temporal_entropy_variation=0.05,
            analysis_width=160,
            analysis_height=120,
            effective_pairs_per_second=3.5,
            processing_duration_seconds=2.0,
        )
        result = merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=spatial,
            experimental_abnormal_flow=flow_result,
        )

        self.assertIsNotNone(result["experimental_spatial_concentration"])
        self.assertIsNotNone(result["experimental_abnormal_flow"])

    def test_merge_preserves_existing_fields(self) -> None:
        """Merger preserves all existing YOLO result fields."""
        spatial = None  # type: ignore
        flow = None  # type: ignore
        result = merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=spatial,
            experimental_abnormal_flow=flow,
        )

        # Check that all original fields are present
        self.assertEqual(
            result["summary"]["maximum_observed_count"], 5
        )
        self.assertEqual(
            result["summary"]["average_observed_count"], 3.5
        )
        self.assertEqual(result["frames"][0]["person_count"], 3)
        self.assertEqual(
            result["frames"][0]["mean_detection_confidence"], 0.85
        )

    def test_not_requested_flow_result(self) -> None:
        """create_not_requested_flow_result creates correct NOT_REQUESTED object."""
        from app.video.merger import create_not_requested_flow_result
        from app.video.schemas import ExperimentalAnalysisStatus

        result = create_not_requested_flow_result()

        self.assertEqual(result.status, ExperimentalAnalysisStatus.NOT_REQUESTED)
        self.assertIsNone(result.failure_code)
        self.assertIsNone(result.error_message)
        self.assertIsNone(result.pairs_analyzed)
        self.assertIsNone(result.mean_magnitude)
        self.assertIsNone(result.magnitude_grid)
        self.assertIsNone(result.mean_directional_entropy)
        self.assertIsNone(result.dominant_direction_deg)
        self.assertIsNone(result.temporal_magnitude_variation)
        self.assertIsNone(result.temporal_entropy_variation)

    def test_insufficient_frames_flow_result(self) -> None:
        """create_insufficient_frames_flow_result creates correct object."""
        from app.video.merger import create_insufficient_frames_flow_result
        from app.video.schemas import ExperimentalAnalysisStatus

        result = create_insufficient_frames_flow_result()

        self.assertEqual(result.status, ExperimentalAnalysisStatus.INSUFFICIENT_FRAMES)
        self.assertIsNone(result.failure_code)
        self.assertIsNone(result.error_message)

    def test_failed_flow_result(self) -> None:
        """create_failed_flow_result creates correct FAILED object."""
        from app.video.merger import create_failed_flow_result
        from app.video.schemas import ExperimentalFailureCode

        result = create_failed_flow_result(
            failure_code="seek_failed",
            error_message="Could not seek to frame 48",
            analysis_width=160,
            analysis_height=120,
        )

        from app.video.schemas import ExperimentalAnalysisStatus, ExperimentalFailureCode

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failure_code, ExperimentalFailureCode.SEEK_FAILED)
        self.assertEqual(result.error_message, "Could not seek to frame 48")
        self.assertEqual(result.analysis_width, 160)
        self.assertEqual(result.analysis_height, 120)
        self.assertIsNone(result.pairs_analyzed)

    def test_build_flow_result_from_compute(self) -> None:
        """build_flow_result_from_compute passes through the result."""
        from app.video.merger import build_flow_result_from_compute
        from app.video.schemas import (
            ExperimentalAbnormalFlowResult,
            ExperimentalAnalysisStatus,
        )

        flow_result = ExperimentalAbnormalFlowResult(
            status=ExperimentalAnalysisStatus.COMPLETED,
            pairs_analyzed=5,
            mean_magnitude=1.5,
            magnitude_grid=[[0.1] * 4 for _ in range(4)],
            mean_directional_entropy=1.0,
            dominant_direction_deg=45.0,
            temporal_magnitude_variation=0.1,
            temporal_entropy_variation=0.05,
            analysis_width=160,
            analysis_height=120,
            effective_pairs_per_second=3.5,
            processing_duration_seconds=2.0,
        )

        result = build_flow_result_from_compute(flow_result)
        self.assertIs(result, flow_result)

    def test_legacy_payload_deserialization(self) -> None:
        """Legacy payloads without experimental_abnormal_flow deserialize correctly."""
        payload = {
            "summary": {
                "video_duration_seconds": 10.0,
                "sampled_frames": 10,
                "maximum_observed_count": 5,
                "average_observed_count": 3.5,
                "average_detection_confidence": 0.8,
                "processing_duration_seconds": 2.0,
                "model_name": "yolo11n",
                "model_license": "AGPL-3.0",
            },
            "frames": [
                {
                    "timestamp_seconds": 1.0,
                    "person_count": 3,
                    "detections": [],
                    "mean_detection_confidence": None,
                }
            ],
            "experimental_spatial_concentration": None,
        }

        result = VideoAnalysisResult.model_validate(payload)
        self.assertIsNone(result.experimental_abnormal_flow)
        self.assertIsNone(result.experimental_spatial_concentration)

    def test_full_result_serialization_roundtrip(self) -> None:
        """Full result with both experimental fields serializes and deserializes."""
        import json
        from app.video.schemas import (
            ExperimentalAbnormalFlowResult,
            ExperimentalAnalysisStatus,
            ExperimentalSpatialConcentrationResult,
        )

        flow = ExperimentalAbnormalFlowResult(
            status="completed",
            pairs_analyzed=5,
            mean_magnitude=1.5,
            magnitude_grid=[[0.1] * 4 for _ in range(4)],
            mean_directional_entropy=1.0,
            dominant_direction_deg=45.0,
            temporal_magnitude_variation=0.1,
            temporal_entropy_variation=0.05,
            analysis_width=160,
            analysis_height=120,
            effective_pairs_per_second=3.5,
            processing_duration_seconds=2.0,
        )
        spatial = ExperimentalSpatialConcentrationResult(
            label="experimental_spatial_concentration",
            disclaimer="test",
            relative_concentration=[[0.1] * 16 for _ in range(16)],
            peak_cell=(0, 0),
            total_frames_analyzed=10,
            frames_with_detections=5,
            frames_used_for_averaging=5,
        )
        result = VideoAnalysisResult(
            summary={
                "video_duration_seconds": 10.0,
                "sampled_frames": 10,
                "maximum_observed_count": 5,
                "average_observed_count": 3.5,
                "average_detection_confidence": 0.8,
                "processing_duration_seconds": 2.0,
                "model_name": "yolo11n",
                "model_license": "AGPL-3.0",
            },
            frames=[],
            experimental_spatial_concentration=spatial,
            experimental_abnormal_flow=flow,
        )

        # Serialize and deserialize
        json_str = json.dumps(result.model_dump(mode="json"))
        parsed = json.loads(json_str)
        reparsed = VideoAnalysisResult.model_validate(parsed)

        self.assertEqual(
            reparsed.experimental_abnormal_flow.status, "completed"
        )
        self.assertEqual(
            reparsed.experimental_abnormal_flow.pairs_analyzed, 5
        )
        self.assertEqual(
            reparsed.experimental_spatial_concentration.peak_cell, (0, 0)
        )

    def test_zero_motion_completed_flow_result(self) -> None:
        """Zero-motion COMPLETED result has correct fields."""
        from app.video.schemas import (
            ExperimentalAbnormalFlowResult,
            ExperimentalAnalysisStatus,
        )

        result = ExperimentalAbnormalFlowResult(
            status=ExperimentalAnalysisStatus.COMPLETED,
            pairs_analyzed=3,
            mean_magnitude=0.0,
            magnitude_grid=[[0.0] * 4 for _ in range(4)],
            mean_directional_entropy=0.0,
            dominant_direction_deg=None,
            temporal_magnitude_variation=0.0,
            temporal_entropy_variation=0.0,
            analysis_width=160,
            analysis_height=120,
            effective_pairs_per_second=3.0,
            processing_duration_seconds=1.5,
        )

        data = result.to_dict()
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["pairs_analyzed"], 3)
        self.assertEqual(data["mean_magnitude"], 0.0)
        self.assertIsNone(data["dominant_direction_deg"])
        self.assertEqual(data["mean_directional_entropy"], 0.0)

    def test_flow_result_zero_motion_serialization(self) -> None:
        """FlowPairResult with zero motion serializes correctly."""
        from app.video.schemas import FlowPairResult

        pair = FlowPairResult(
            timestamp_seconds=1.5,
            mean_magnitude=0.0,
            magnitude_grid=[[0.0] * 4 for _ in range(4)],
            directional_entropy=0.0,
            dominant_direction_deg=None,
            valid_pixels=100,
            total_pixels=100,
        )
        data = pair.to_dict()
        self.assertEqual(data["mean_magnitude"], 0.0)
        self.assertIsNone(data["dominant_direction_deg"])
        self.assertEqual(data["directional_entropy"], 0.0)

    def test_merger_does_not_mutate_inputs(self) -> None:
        """Merger does not mutate input objects."""
        from copy import deepcopy

        summary_copy = deepcopy(self.summary)
        frames_copy = deepcopy(self.frames)

        merge_analysis_results(
            summary=self.summary,
            frames=self.frames,
            experimental_spatial_concentration=None,
            experimental_abnormal_flow=None,
        )

        self.assertEqual(self.summary, summary_copy)
        self.assertEqual(self.frames, frames_copy)


if __name__ == "__main__":
    unittest.main()