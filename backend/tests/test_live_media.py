import asyncio
import unittest
from uuid import uuid4
from fastapi import HTTPException
import live_media as media


class LiveMediaTests(unittest.TestCase):
    def setUp(self):
        self.session = uuid4()
        media.begin_session(1, self.session)

    def tearDown(self):
        media.end_session(self.session)

    def test_frames_are_patient_specific_and_multipart(self):
        self.assertFalse(media.session_status(2)["active"])
        media.publish_frame(self.session, b"test-jpeg")
        self.assertTrue(media.session_status(1)["has_frame"])
        response = media.video(self.session)

        async def first_chunk():
            chunk = await response.body_iterator.__anext__()
            await response.body_iterator.aclose()
            return chunk

        chunk = asyncio.run(first_chunk())
        sep = bytes((13, 10))
        self.assertEqual(chunk, b"--frame" + sep + b"Content-Type: image/jpeg" + sep + sep + b"test-jpeg" + sep)
        media.end_session(self.session)
        self.assertFalse(media.session_status(1)["active"])
        with self.assertRaises(HTTPException):
            media.video(self.session)

    def test_audio_signaling_requires_enabled_microphone(self):
        peer = uuid4()
        offer = media.Signal(peer_id=peer, description=media.Description(type="offer", sdp="test-offer"))
        with self.assertRaises(HTTPException):
            media.offer(self.session, offer)
        media.microphone(self.session, media.MicrophoneState(enabled=True))
        media.offer(self.session, offer)
        self.assertEqual(media.get_offer(self.session)["peer_id"], str(peer))
        answer = media.Signal(peer_id=peer, description=media.Description(type="answer", sdp="test-answer"))
        media.answer(self.session, answer)
        self.assertEqual(media.get_answer(self.session)["description"]["sdp"], "test-answer")
        media.microphone(self.session, media.MicrophoneState(enabled=False))
        self.assertIsNone(media.get_offer(self.session)["description"])


if __name__ == "__main__":
    unittest.main()
