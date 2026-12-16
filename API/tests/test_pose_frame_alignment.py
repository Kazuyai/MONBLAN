import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import API.detect_movement.similarity_detection as similarity_detection
from API.detect_movement.similarity_detection import DTWPureGreedy3DDetector
from API.pipeline import align_motionbert_result_to_video_frames


def _pose_rows(row_count: int) -> np.ndarray:
    poses = np.zeros((row_count, 17, 3), dtype=np.float32)
    for row_index in range(row_count):
        poses[row_index, :, 0] = row_index + 1
        poses[row_index, :, 1] = np.arange(17, dtype=np.float32)
        poses[row_index, :, 2] = np.arange(17, dtype=np.float32) * 0.5
    return poses


class MotionBertFrameAlignmentTests(unittest.TestCase):
    def test_expands_missing_frames_at_start_middle_and_end(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            result_path = temp_path / "X3D.npy"
            results_path = temp_path / "alphapose-results.json"
            np.save(result_path, _pose_rows(4), allow_pickle=False)
            results_path.write_text(
                json.dumps(
                    [
                        {"image_id": "1.jpg", "idx": 1},
                        {"image_id": "2.jpg", "idx": 1},
                        {"image_id": "4.jpg", "idx": 1},
                        {"image_id": "5.jpg", "idx": 1},
                    ]
                ),
                encoding="utf-8",
            )

            with patch("API.pipeline._get_video_frame_count", return_value=7):
                metadata = align_motionbert_result_to_video_frames(
                    str(result_path), "video.mp4", str(results_path), "1"
                )

            aligned = np.load(result_path, allow_pickle=False)
            self.assertEqual(aligned.shape, (7, 17, 3))
            self.assertTrue(np.isnan(aligned[[0, 3, 6]]).all())
            np.testing.assert_array_equal(aligned[1], _pose_rows(4)[0])
            np.testing.assert_array_equal(aligned[5], _pose_rows(4)[3])
            self.assertEqual(metadata["validFrames"], [2, 3, 5, 6])
            self.assertEqual(metadata["missingFrameCount"], 3)

    def test_keeps_full_frame_result_unchanged(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            result_path = temp_path / "X3D.npy"
            results_path = temp_path / "alphapose-results.json"
            poses = _pose_rows(5)
            np.save(result_path, poses, allow_pickle=False)
            results_path.write_text("[]", encoding="utf-8")

            with patch("API.pipeline._get_video_frame_count", return_value=5):
                align_motionbert_result_to_video_frames(
                    str(result_path), "video.mp4", str(results_path), "1"
                )

            np.testing.assert_array_equal(
                np.load(result_path, allow_pickle=False), poses
            )


class SimilarityMissingFramePolicyTests(unittest.TestCase):
    def test_rejects_template_containing_missing_pose_frame(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result_path = Path(temp_dir) / "X3D.npy"
            poses = _pose_rows(12).astype(np.float64)
            poses[4] = np.nan
            np.save(result_path, poses, allow_pickle=False)

            detector = DTWPureGreedy3DDetector(fps=10.0)
            result = detector.detect(str(result_path), [14, 15], [(0.2, 0.6)])

            self.assertIn("error", result)
            self.assertIn("人物を検出できないフレーム", result["error"])

    def test_coarse_candidates_never_cross_missing_pose_frame(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result_path = Path(temp_dir) / "X3D.npy"
            poses = _pose_rows(14).astype(np.float64)
            poses[6] = np.nan
            np.save(result_path, poses, allow_pickle=False)

            detector = DTWPureGreedy3DDetector(fps=10.0)
            detector.load_pose_data(str(result_path))
            template = np.ones((3, 2), dtype=np.float64)
            features = np.ones((14, 2), dtype=np.float64)
            with patch.object(similarity_detection, "_HAS_NUMBA", False):
                candidates = detector._coarse_candidates(template, features, 3, (0, 1))

            self.assertTrue(candidates)
            self.assertTrue(
                all(not (start <= 6 <= start + length - 1) for start, length, _, _ in candidates)
            )

    def test_full_detection_preserves_frame_timestamps(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result_path = Path(temp_dir) / "X3D.npy"
            np.save(result_path, _pose_rows(8), allow_pickle=False)

            detector = DTWPureGreedy3DDetector(fps=4.0)
            info = detector.load_pose_data(str(result_path))

            self.assertEqual(info["total_frames"], 8)
            self.assertEqual(info["missing_frames"], 0)
            self.assertEqual([frame["source_idx"] for frame in detector.frames], list(range(8)))
            self.assertEqual(detector.frames[-1]["timestamp"], 1.75)


if __name__ == "__main__":
    unittest.main()
