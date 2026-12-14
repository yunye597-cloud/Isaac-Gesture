from pathlib import Path
import hashlib
import urllib.request

URL = 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'
TARGET = Path(__file__).resolve().parent/'models'/'hand_landmarker.task'


def main():
    expected = (TARGET.parent/'SHA256.txt').read_text().split()[0]
    if TARGET.exists() and hashlib.sha256(TARGET.read_bytes()).hexdigest() == expected:
        print('Model already present; SHA256 verified')
        return
    TARGET.parent.mkdir(exist_ok=True)
    with urllib.request.urlopen(URL, timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError('Model checksum mismatch; existing file was not replaced')
    temp = TARGET.with_suffix('.download')
    temp.write_bytes(data)
    temp.replace(TARGET)
    print('Official model downloaded; SHA256 verified')


if __name__ == '__main__':
    main()
