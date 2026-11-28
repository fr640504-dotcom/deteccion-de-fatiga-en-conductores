import os
import time
import asyncio
import subprocess
import threading
import cv2
import base64
import httpx
try:
    import winsound
except ImportError:
    winsound = None
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from drowsiness_processor.main import DrowsinessDetectionSystem


REALTIME_SERVER_URL = os.getenv("REALTIME_SERVER_URL", "http://127.0.0.1:3000/api/telemetry")


class VoiceAlert:
    def __init__(self, cooldown_seconds: float = 2.0):
        self.cooldown_seconds = cooldown_seconds
        self._lock = threading.Lock()
        self._last_spoken_at = 0.0
        self.wav_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alerts", "levantate.wav")
        self._ensure_wav("¡Levántate!")

    def _ensure_wav(self, message: str = "¡Levántate!"):
        if os.path.exists(self.wav_path) and os.path.getsize(self.wav_path) > 0:
            return
        os.makedirs(os.path.dirname(self.wav_path), exist_ok=True)
        escaped_path = self.wav_path.replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$es = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1; "
            "if ($es) { $s.SelectVoice($es.VoiceInfo.Name) }; "
            "$s.Volume = 100; "
            "$s.Rate = 1; "
            f"$s.SetOutputToWaveFile('{escaped_path}'); "
            f"$s.Speak('{message}'); "
            "$s.Dispose()"
        )
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
                timeout=15,
                check=False,
            )
        except Exception:
            pass

    def trigger(self, message: str = "¡Levántate!"):
        now = time.monotonic()
        with self._lock:
            if (now - self._last_spoken_at) < self.cooldown_seconds:
                return
            self._last_spoken_at = now

        if winsound is not None and os.path.exists(self.wav_path) and os.path.getsize(self.wav_path) > 0:
            try:
                winsound.PlaySound(self.wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                return
            except Exception:
                pass

        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$es = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1; "
            "if ($es) { $s.SelectVoice($es.VoiceInfo.Name) }; "
            f"$s.Speak('{message}')"
        )
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", ps_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
        except Exception:
            pass


class TelemetryPublisher:
    def __init__(self, url: str):
        self.url = url
        self._queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=32)
        self._worker_task: asyncio.Task | None = None
        self._last_sent_at: float = 0.0
        self._last_signature: tuple | None = None

    def _ensure_worker(self):
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker())

    async def _worker(self):
        async with httpx.AsyncClient(timeout=0.5) as client:
            while True:
                payload = await self._queue.get()
                try:
                    await client.post(self.url, json=payload)
                except httpx.HTTPError:
                    pass
                except Exception:
                    pass
                finally:
                    self._queue.task_done()

    def publish(self, telemetry: dict):
        if not telemetry:
            return
        self._ensure_worker()
        m = telemetry.get("metricas", {})
        signature = (
            telemetry.get("rostro_detectado"),
            m.get("frotar_ojo_mano_1", {}).get("activo"),
            m.get("frotar_ojo_mano_1", {}).get("conteo"),
            m.get("frotar_ojo_mano_2", {}).get("activo"),
            m.get("frotar_ojo_mano_2", {}).get("conteo"),
            m.get("parpadeo", {}).get("ojos_cerrados"),
            m.get("parpadeo", {}).get("conteo"),
            m.get("microsueno", {}).get("conteo"),
            m.get("cabeceo", {}).get("cabeza_abajo"),
            m.get("cabeceo", {}).get("conteo"),
            m.get("bostezo", {}).get("boca_abierta"),
            m.get("bostezo", {}).get("conteo"),
        )
        now = time.monotonic()
        has_events = bool(telemetry.get("eventos"))
        if not has_events and signature == self._last_signature and (now - self._last_sent_at) < 0.15:
            return

        self._last_signature = signature
        self._last_sent_at = now
        if self._queue.full():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except asyncio.QueueEmpty:
                pass
        try:
            self._queue.put_nowait(telemetry)
        except asyncio.QueueFull:
            pass


app = FastAPI()
telemetry_publisher = TelemetryPublisher(REALTIME_SERVER_URL)
voice_alert = VoiceAlert()


def _check_microsleep_voice(telemetry: dict):
    for ev in telemetry.get("eventos", []):
        if ev.get("tipo") == "microsueno":
            voice_alert.trigger("¡Levántate!")
            break


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    drowsiness_detection_system = DrowsinessDetectionSystem()

    await websocket.accept()
    try:
        while True:
            # read data
            data = await websocket.receive_text()

            # decode data
            original_image, sketch, json_report = drowsiness_detection_system.run(data)
            telemetry_publisher.publish(drowsiness_detection_system.last_telemetry)
            _check_microsleep_voice(drowsiness_detection_system.last_telemetry)

            _, buffer_sketch = cv2.imencode('.jpg', sketch, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            sketch_base64 = base64.b64encode(buffer_sketch).decode('utf-8')

            _, buffer_original_image = cv2.imencode('.jpg', original_image, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            original_image_base64 = base64.b64encode(buffer_original_image).decode('utf-8')

            # send answer
            await websocket.send_json({
                "json_report": json_report,
                "sketch_image": sketch_base64,
                "original_image": original_image_base64,
            })

    except WebSocketDisconnect:
        print("disconnect client")


@app.websocket("/ws_fast")
async def websocket_fast_endpoint(websocket: WebSocket):
    drowsiness_detection_system = DrowsinessDetectionSystem()
    encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), 70]

    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_bytes()
            _, sketch, _ = drowsiness_detection_system.run_bytes(data)
            telemetry_publisher.publish(drowsiness_detection_system.last_telemetry)
            _check_microsleep_voice(drowsiness_detection_system.last_telemetry)
            _, buffer_sketch = cv2.imencode('.jpg', sketch, encode_params)
            await websocket.send_bytes(buffer_sketch.tobytes())

    except WebSocketDisconnect:
        print("disconnect fast client")

