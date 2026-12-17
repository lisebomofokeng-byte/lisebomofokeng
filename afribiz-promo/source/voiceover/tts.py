import sys, soundfile as sf
from kokoro_onnx import Kokoro
import os; M=os.environ.get('KOKORO_DIR','models')+'/'
k=Kokoro(M+'kokoro-v1.0.onnx',M+'voices-v1.0.bin')
voice=sys.argv[1]; speed=float(sys.argv[2]); out=sys.argv[3]; text=sys.argv[4]
lang='en-gb' if voice.startswith('b') else 'en-us'
s,sr=k.create(text,voice=voice,speed=speed,lang=lang)
sf.write(out,s,sr); print(out, round(len(s)/sr,2))
