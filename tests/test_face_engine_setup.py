import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


class FaceEngineSetupTests(unittest.TestCase):
    def test_only_detection_and_recognition_models_are_used(self):
        app_module = types.ModuleType('insightface.app')
        analysis = MagicMock()
        analysis.return_value.models = {'detection': object(), 'recognition': object()}
        app_module.FaceAnalysis = analysis
        insightface = types.ModuleType('insightface')
        insightface.app = app_module
        with patch.dict(sys.modules, {
            'cv2': MagicMock(),
            'numpy': MagicMock(),
            'insightface': insightface,
            'insightface.app': app_module,
        }):
            sys.modules.pop('backend.face_engine', None)
            try:
                importlib.import_module('backend.face_engine')
                self.assertEqual(analysis.call_args.kwargs['allowed_modules'], ['detection', 'recognition'])
            finally:
                sys.modules.pop('backend.face_engine', None)


if __name__ == '__main__':
    unittest.main()
