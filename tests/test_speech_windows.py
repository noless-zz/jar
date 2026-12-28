"""Windows' own voices, for real (CI's windows job): the script runs, and a voice makes a WAV the pendant can play."""

import io
import sys
import unittest
import wave

from worker import speech


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsVoice(unittest.TestCase):
    def test_a_voice_speaks(self):
        found = speech.voices()
        print("voices:", found)
        if not found:
            self.skipTest("this Windows has no voices")
        wav = speech.speak("Two things need you. At 17:30: call Dana.", found[0][:2])
        with wave.open(io.BytesIO(wav)) as f:
            seconds, loudest = f.getnframes() / f.getframerate(), max(f.readframes(f.getnframes())[1::2])
        print(f"{seconds:.1f} seconds")
        self.assertGreater(seconds, 1)
        self.assertGreater(loudest, 5)

    def test_a_missing_voice_says_where_to_add_it(self):
        with self.assertRaisesRegex(speech.SpeechError, "Settings"):
            speech.speak("hello", "xx")


if __name__ == "__main__":
    unittest.main()
