from flet import *
import asyncio
import websockets
import cv2
import threading
import base64
import time

from gui.resources.resources_path import (ImagePaths, FontsPath)


class Drowsiness:
    def __init__(self, page):
        self.page = page

        self.running = False
        self.video_thread = None
        self._capture_thread = None
        self._frame_lock = threading.Lock()
        self._latest_jpeg = None
        self._latest_frame_id = 0
        self.sketch_image_control = None
        self.original_image_control = None

        self.stop_button = None
        self.start_button = None
        self.camera_dropdown = None

        self.images = ImagePaths()
        self.fonts = FontsPath()

    def main(self):

        self.original_image_control = Image(
            width=640,
            height=480,
            fit=ImageFit.CONTAIN,
            gapless_playback=True,
            src_base64=self.get_placeholder_image()
        )

        self.sketch_image_control = Image(
            width=640,
            height=480,
            fit=ImageFit.CONTAIN,
            gapless_playback=True,
            src_base64=self.get_placeholder_image()
        )

        self.camera_dropdown = Dropdown(
            label="Cámara",
            value="2",
            width=190,
            options=[
                dropdown.Option("0", "Cámara 0 (Laptop)"),
                dropdown.Option("1", "Cámara 1"),
                dropdown.Option("2", "Cámara 2 (Camo)"),
            ],
            bgcolor="#ffffff",
            color="#000000",
        )
        self.start_button = ElevatedButton(
            text="Iniciar",
            on_click=self.start_detection,
            bgcolor='#613bbb',
            color='#FFFFFF',
        )
        self.stop_button = ElevatedButton(
            text="Detener",
            on_click=self.stop_detection,
            bgcolor='#3f64c1',
            color='#FFFFFF',
        )

        left_column = Column(
            controls=[
                Container(height=30),
                self.original_image_control,
                Row(
                    controls=[self.camera_dropdown, self.start_button],
                    alignment='center',
                    spacing=15,
                ),
            ],
            alignment='center',
            horizontal_alignment='center',
            spacing=20,
            expand=True
        )

        right_column = Column(
            controls=[
                Container(height=30),
                self.sketch_image_control,
                self.stop_button,
            ],
            alignment='center',
            horizontal_alignment='center',
            spacing=20,
            expand=True
        )

        elements = Container(
            content=Row(
                controls=[
                    left_column,
                    right_column
                ],
                alignment='spaceEvenly',
                vertical_alignment='center',
            ),
            bgcolor="#807da6",
            padding=0,
            expand=True
        )
        return elements

    def start_detection(self, e):
        if not self.running:
            self.running = True
            self.video_thread = threading.Thread(target=self.run_detection, daemon=True)
            self.video_thread.start()

    def stop_detection(self, e):
        self.running = False
        with self._frame_lock:
            self._latest_jpeg = None
        self.original_image_control.src_base64 = self.get_placeholder_image()
        self.sketch_image_control.src_base64 = self.get_placeholder_image()
        self.page.update()

    def _open_camera(self, cam_index: int):
        cap = cv2.VideoCapture(cam_index, cv2.CAP_MSMF)
        if cap.isOpened():
            for _ in range(5):
                ret, frame = cap.read()
                if ret and frame is not None:
                    return cap
                time.sleep(0.03)
        cap.release()

        cap = cv2.VideoCapture(cam_index, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap
        cap.release()
        return cv2.VideoCapture(cam_index)

    def run_detection(self):
        uri = "ws://localhost:8000/ws_fast"
        cam_index = int(self.camera_dropdown.value) if self.camera_dropdown and self.camera_dropdown.value else 0
        cap = self._open_camera(cam_index)

        with self._frame_lock:
            self._latest_jpeg = None
            self._latest_frame_id = 0

        self._capture_thread = threading.Thread(target=self._capture_loop, args=(cap,), daemon=True)
        self._capture_thread.start()
        try:
            asyncio.run(self.process_video(uri))
        finally:
            self.running = False
            if self._capture_thread is not None:
                self._capture_thread.join(timeout=1.0)
            cap.release()

    def _capture_loop(self, cap):
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), 70]
        consecutive_failures = 0
        while self.running and cap.isOpened():
            ret, frame = cap.read()
            if not ret or frame is None:
                consecutive_failures += 1
                if consecutive_failures >= 30:
                    break
                time.sleep(0.02)
                continue
            consecutive_failures = 0
            h, w = frame.shape[:2]
            if w > 640:
                new_h = int(h * (640.0 / w))
                frame = cv2.resize(frame, (640, new_h), interpolation=cv2.INTER_LINEAR)
            ok, buffer = cv2.imencode('.jpg', frame, encode_params)
            if not ok:
                continue
            jpeg_bytes = buffer.tobytes()
            with self._frame_lock:
                self._latest_jpeg = jpeg_bytes
                self._latest_frame_id += 1
        self.running = False

    def get_placeholder_image(self):
        drowsiness_image = cv2.imread(self.images.image_5)
        _, buffer = cv2.imencode('.jpg', drowsiness_image)
        blank_base64 = base64.b64encode(buffer).decode('utf-8')
        return blank_base64

    async def process_video(self, uri):
        await asyncio.gather(
            self._display_camera_loop(),
            self._inference_loop(uri),
        )

    async def _display_camera_loop(self):
        last_shown_id = 0
        min_interval = 1.0 / 30.0
        last_update = 0.0
        while self.running:
            with self._frame_lock:
                frame_id = self._latest_frame_id
                jpeg_bytes = self._latest_jpeg
            if jpeg_bytes is None or frame_id == last_shown_id:
                await asyncio.sleep(0.005)
                continue

            now = time.perf_counter()
            if now - last_update < min_interval:
                await asyncio.sleep(min_interval - (now - last_update))
                continue

            last_shown_id = frame_id
            last_update = now
            if self.running:
                try:
                    self.original_image_control.src_base64 = base64.b64encode(jpeg_bytes).decode('ascii')
                    self.original_image_control.update()
                except Exception:
                    break

    async def _inference_loop(self, uri):
        last_sent_id = 0
        async with websockets.connect(uri, max_size=None, compression=None) as websocket:
            while self.running:
                with self._frame_lock:
                    frame_id = self._latest_frame_id
                    jpeg_bytes = self._latest_jpeg
                if jpeg_bytes is None or frame_id == last_sent_id:
                    await asyncio.sleep(0.005)
                    continue

                last_sent_id = frame_id
                await websocket.send(jpeg_bytes)
                sketch_bytes = await websocket.recv()

                if self.running:
                    try:
                        self.sketch_image_control.src_base64 = base64.b64encode(sketch_bytes).decode('ascii')
                        self.sketch_image_control.update()
                    except Exception:
                        break
