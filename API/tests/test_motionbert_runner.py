import os
import types
import unittest
from unittest.mock import patch

from API import motionbert_runner


class MotionBertRunnerTests(unittest.TestCase):
    def test_disables_unused_visualization_with_headless_backend(self):
        visualization_module = types.SimpleNamespace(
            render_and_save=lambda *args, **kwargs: "rendered"
        )

        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(
                motionbert_runner.importlib,
                "import_module",
                return_value=visualization_module,
            ) as import_module,
        ):
            motionbert_runner._disable_motionbert_visualization()

            self.assertEqual(os.environ["MPLBACKEND"], "Agg")
            self.assertIsNone(visualization_module.render_and_save("poses", "X3D.mp4"))
            import_module.assert_called_once_with("lib.utils.vismo")


if __name__ == "__main__":
    unittest.main()
