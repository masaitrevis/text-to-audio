"""Private CPU speech worker. One inference at a time and no speech logging."""
import io
import json
import math
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro


def load():
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    session = ort.InferenceSession('/models/kokoro-v1.0.onnx', sess_options=opts,
                                   providers=['CPUExecutionProvider'])
    return Kokoro.from_session(session, '/models/voices-v1.0.bin')


def speak(model, request):
    text, voice = request['input'], request['voice']
    speed = float(request.get('speed', 1))
    style = request.get('delivery', 'conversation')
    if not isinstance(text, str) or not text.strip() or len(text)>420:
        raise ValueError('Invalid passage')
    if not isinstance(voice,str) or voice not in model.voices.files or voice[0] not in 'ab':
        raise ValueError('Unknown voice')
    if not math.isfinite(speed) or not 0.8 <= speed <= 1.25:
        raise ValueError('Invalid speed')
    pause, clause = {'conversation':(.22,.08),'story':(.34,.13),'energy':(.16,.06)}[style]
    samples, rate = model.create(text,voice,speed=speed,lang='en-gb' if voice[0]=='b' else 'en-us',
                                 sentence_pause=pause,clause_pause=clause)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError('No audio')
    buf = io.BytesIO()
    with wave.open(buf,'wb') as out:
        out.setparams((1,2,rate,0,'NONE','NONE'))
        out.writeframes((np.clip(samples, -1, 1)*32767).astype('<i2').tobytes())
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/health':
            return self.send_error(404)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'ready')

    def do_POST(self):
        if self.path != '/v1/audio/speech':
            return self.send_error(404)
        try:
            n = int(self.headers.get('Content-Length',0))
            if not 0 < n <= 8192:
                return self.send_error(413)
            data = speak(engine,json.loads(self.rfile.read(n)))
        except (KeyError,TypeError,ValueError):
            return self.send_error(422,'Check the text and voice settings.')
        except Exception as err:
            print('Speech error:', type(err).__name__)
            return self.send_error(500,'Speech synthesis failed.')
        self.send_response(200)
        self.send_header('Content-Type','audio/wav')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self,*args):
        pass


if __name__ == '__main__':
    engine = load()
    speak(engine, dict(input='Ready.', voice='af_heart'))
    HTTPServer(('0.0.0.0',8880),Handler).serve_forever()
