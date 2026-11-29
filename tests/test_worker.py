import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import worker


class SpaceProtocolTests(unittest.TestCase):
    def test_downloads_imagesr_member_after_queue(self):
        session = MagicMock()
        upload, queued = MagicMock(), MagicMock()
        upload.json.return_value = ["/tmp/gradio/input.png"]
        queued.json.return_value = {"event_id": "123"}
        session.post.side_effect = [upload, queued]
        events, download = MagicMock(), MagicMock()
        session.get.side_effect = [events, download]
        result = [[{"url": "/gradio_api/file=bicubic.png"},
                   {"url": "/gradio_api/file=imagesr.png"}], "64 × 64 → 128 × 128"]
        events.__enter__.return_value.iter_lines.return_value = [
            "event: heartbeat", "data: null", "", "event: complete", "data: " + json.dumps(result), ""]
        download.__enter__.return_value.iter_content.return_value = [b"model", b" result"]
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "sample.png", Path(tmp) / "result.png"
            source.write_bytes(b"photo")
            worker.hosted(source, output, 2, 3, session)
            self.assertEqual(output.read_bytes(), b"model result")
        args, kwargs = session.post.call_args_list[1]
        self.assertEqual(args[0], worker.SPACE + "/gradio_api/call/enhance")
        file_data, scale, creativity = kwargs["json"]["data"]
        self.assertEqual((file_data["path"], scale, creativity), ("/tmp/gradio/input.png", 2, 3))
        self.assertEqual(session.get.call_args.args[0], worker.SPACE + "/gradio_api/file=imagesr.png")

    def test_quota_errors_reach_the_window(self):
        with self.assertRaisesRegex(RuntimeError, "quota"):
            worker.model_file(["event: error", 'data: {"error":"GPU quota exceeded"}'])

    def test_disconnect_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "disconnected"):
            worker.model_file(["event: heartbeat", "data: null"])


if __name__ == "__main__":
    unittest.main()
